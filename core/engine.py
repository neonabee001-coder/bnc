"""
AI QUANTUM — Orchestration Engine (v2 Async Enterprise)
모든 모듈을 통합 관리하는 중앙 컨트롤러. 비동기 이벤트 루프를 백그라운드 스레드에서 구동하여 UI 블로킹 방지.
"""
import logging
import threading
import asyncio
import time
import inspect
import concurrent.futures
from enum import Enum, auto
from typing import Optional, List, Dict
from datetime import datetime, timezone, timedelta

from core.exchange import BinanceClient
from core.scanner import Scanner
from core.trader import AutoTrader
from core.config import CFG
import core.stats as stats_store
from core.logger import log_trade as csv_log
from core.trailing_stop_manager import TrailingStopManager
from core.pnl_reconciler import PnLReconciler
from core.history_helper import (
    compact_local_trade_history,
    get_position_direction,
    load_local_trade_history,
    _normalize_id,
    _trade_dedupe_key,
)
from core.alert import send_telegram_alert

logger = logging.getLogger(__name__)

class EngineState(Enum):
    IDLE = auto()
    CONNECTING = auto()
    CONNECTED = auto()
    SCANNING = auto()
    TRADING = auto()
    ERROR = auto()
    RECOVERING = auto()

_TRANSITIONS = {
    EngineState.IDLE:       {EngineState.CONNECTING},
    EngineState.CONNECTING: {EngineState.CONNECTED, EngineState.ERROR},
    EngineState.CONNECTED:  {EngineState.SCANNING, EngineState.IDLE, EngineState.CONNECTING, EngineState.ERROR},
    EngineState.SCANNING:   {EngineState.TRADING, EngineState.CONNECTED, EngineState.ERROR, EngineState.CONNECTING},
    EngineState.TRADING:    {EngineState.SCANNING, EngineState.CONNECTED, EngineState.ERROR, EngineState.CONNECTING},
    EngineState.ERROR:      {EngineState.RECOVERING, EngineState.IDLE, EngineState.CONNECTING},
    EngineState.RECOVERING: {EngineState.CONNECTED, EngineState.ERROR, EngineState.IDLE, EngineState.CONNECTING},
}

class QuantumEngine:
    _instance = None
    _instance_lock = threading.Lock()

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            with cls._instance_lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    def __init__(self):
        self.client: Optional[BinanceClient] = None
        self.scanner: Optional[Scanner] = None
        self.trader: Optional[AutoTrader] = None
        self.cfg = CFG

        self._initialized = False
        self._prev_position_symbols: set = set()
        self._ts_triggered: set = set()
        self._trailing_highs: Dict[str, float] = {}
        self._trailing_lows: Dict[str, float] = {}
        self._timeout_cooldowns: Dict[str, float] = {}
        self._timeout_failure_counts: Dict[str, int] = {}  # [v2.15.0] 강제청산 연속 실패 횟수 추적
        self.closing_symbols: Dict[str, float] = {}  # [v2.15.0] 브라우저 세션 대신 engine에 보존되는 청산 중 캐시
        # [v2.8.0] per-symbol 청산 중 락: 이중 클릭 및 스캔 루프와 충돌 방지
        self._closing_in_progress: Dict[str, float] = {}  # symbol -> 청산 시작 timestamp
        # 대시보드 API 캐싱 변수
        self._cached_balance = None
        self._cached_positions = None

        self._state = EngineState.IDLE
        self._state_lock = threading.Lock()
        self._error_msg = ""
        self._recovery_attempts = 0
        self._max_recovery_attempts = 3

        self._api_key = ""
        self._secret_key = ""
        self._passphrase = ""

        self._loop = asyncio.new_event_loop()
        self._loop_thread = threading.Thread(target=self._start_loop, daemon=True)
        self._loop_thread.start()
        
        self._async_lock = None 
        self.pnl_reconciler = PnLReconciler(self)
        self.trailing_stop_manager = TrailingStopManager(self)

    def _start_loop(self):
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def _infer_exit_type(self, symbol: str, is_ts: bool, local_trades: Optional[List[Dict]] = None) -> str:
        if is_ts:
            return "T/S"
        if self.trader:
            profile = getattr(self.trader, "position_exit_profiles", {}).get(symbol)
            if profile in ("ATR", "SL/TP"):
                return profile
        lookup = local_trades if local_trades is not None else load_local_trade_history()
        for t in reversed(lookup):
            if t.get("symbol") != symbol:
                continue
            if t.get("category") not in ("진입", "*진입"):
                continue
            et = str(t.get("exit_type", "")).strip()
            if et in ("ATR", "SL/TP"):
                return et
        return "SL/TP"

    def save_engine_states(self):
        try:
            import os
            import json
            os.makedirs("data", exist_ok=True)
            data = {
                "trailing_highs": self._trailing_highs,
                "trailing_lows": self._trailing_lows,
                "prev_position_symbols": list(self._prev_position_symbols),
                "recently_entered": {
                    sym: dt.isoformat() for sym, dt in self.trader.recently_entered.items()
                } if self.trader else {}
            }
            with open("data/engine_states.json", "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=4)
            logger.info("[PERSIST] 엔진 상태(트레일링 픽, 이전 포지션 심볼, recently_entered) 저장 완료")
        except Exception as e:
            logger.error(f"[PERSIST ERROR] 엔진 상태 저장 실패: {e}")

    def load_engine_states(self):
        try:
            import os
            import json
            if os.path.exists("data/engine_states.json"):
                with open("data/engine_states.json", "r", encoding="utf-8") as f:
                    data = json.load(f)
                self._trailing_highs = data.get("trailing_highs", {})
                self._trailing_lows = data.get("trailing_lows", {})
                self._prev_position_symbols = set(data.get("prev_position_symbols", []))
                if self.trader:
                    # 재시작 시 트레일링 상태와 활성 포지션 메타데이터 정합성 보정
                    valid_syms = set(getattr(self.trader, "position_strategies", {}).keys())
                    if valid_syms:
                        self._trailing_highs = {k: v for k, v in self._trailing_highs.items() if k in valid_syms}
                        self._trailing_lows = {k: v for k, v in self._trailing_lows.items() if k in valid_syms}
                    rec_ent = data.get("recently_entered", {})
                    for sym, dt_str in rec_ent.items():
                        try:
                            self.trader.recently_entered[sym] = datetime.fromisoformat(dt_str)
                        except Exception:
                            pass
                logger.info("[PERSIST] 엔진 상태(트레일링 픽, 이전 포지션 심볼, recently_entered) 복구 완료")
        except Exception as e:
            logger.error(f"[PERSIST ERROR] 엔진 상태 복구 실패: {e}")


    # --- Sync Wrappers for Streamlit UI ---

    def initialize(self, api_key: str, secret_key: str, passphrase: str) -> tuple[bool, str]:
        future = asyncio.run_coroutine_threadsafe(self._initialize_async(api_key, secret_key, passphrase), self._loop)
        return future.result()

    def start_scanner(self):
        asyncio.run_coroutine_threadsafe(self._start_scanner_async(), self._loop)

    def stop_scanner(self):
        future = asyncio.run_coroutine_threadsafe(self._stop_scanner_async(), self._loop)
        future.result()

    def enable_trading(self):
        future = asyncio.run_coroutine_threadsafe(self._enable_trading_async(), self._loop)
        future.result()

    def disable_trading(self):
        future = asyncio.run_coroutine_threadsafe(self._disable_trading_async(), self._loop)
        future.result()

    def attempt_recovery(self) -> tuple[bool, str]:
        future = asyncio.run_coroutine_threadsafe(self._attempt_recovery_async(), self._loop)
        return future.result()

    def get_dashboard_data(self) -> Dict:
        future = asyncio.run_coroutine_threadsafe(self._get_dashboard_data_async(), self._loop)
        return future.result()

    def get_scanner_logs(self, last_n: int = 50) -> list[str]:
        if not self.scanner:
            return ["[SYS] 엔진 미연결"]
        future = asyncio.run_coroutine_threadsafe(self.scanner.get_logs(last_n), self._loop)
        return future.result()

    def clear_scanner_cache(self) -> None:
        if self.scanner:
            future = asyncio.run_coroutine_threadsafe(self.scanner.clear_cache(), self._loop)
            future.result()

    def close_position(self, symbol: str, side: str) -> bool:
        if not self.is_ready:
            return False

        # [v2.8.0] per-symbol 청산 진행 락: 10초 이내 동일 심볼 이중 청산 차단
        now_sec = time.time()
        last_close = self._closing_in_progress.get(symbol, 0.0)
        if (now_sec - last_close) < 10.0:
            logger.warning(f"[CLOSE GUARD] {symbol} 청산 진행 중 (이중 요청 차단, 남은: {10.0 - (now_sec - last_close):.1f}초)")
            return False
        self._closing_in_progress[symbol] = now_sec

        future = asyncio.run_coroutine_threadsafe(self.client.close_position(symbol, side), self._loop)
        try:
            res = future.result(timeout=15)  # [v2.5.6] 무한 블로킹 방지: 15초 타임아웃
            if res:
                self._trailing_highs.pop(symbol, None)
                self._trailing_lows.pop(symbol, None)
                self._timeout_cooldowns.pop(symbol, None)
                self._timeout_failure_counts.pop(symbol, None)
                # 캐시 즉시 무효화
                self._cached_positions = None
                self._cached_balance = None
                if self.trader:
                    self.trader.position_strategies.pop(symbol, None)
                    if hasattr(self.trader, 'position_atr_activations'):
                        self.trader.position_atr_activations.pop(symbol, None)
                    self.trader.save_active_positions()
                self.save_engine_states()
            # [v2.8.0] 성공/실패 모두 락 해제
            self._closing_in_progress.pop(symbol, None)
            return res
        except concurrent.futures.TimeoutError:
            logger.error(f"[CLOSE TIMEOUT] {symbol} 청산 API 응답 없음 (15초 초과) — 청산 실패 처리")
            self._closing_in_progress.pop(symbol, None)  # [v2.8.0] 락 해제
            return False
        except Exception as e:
            logger.error(f"[CLOSE ERROR] {symbol} 청산 중 예외: {e}")
            self._closing_in_progress.pop(symbol, None)  # [v2.8.0] 락 해제
            return False

    def close_all_positions(self) -> int:
        """
        [v2.8.0] 일괄청산 래퍼
        - exchange.close_all_positions가 asyncio.gather 병렬화되어 실제 N개 포지션도 ~18초 내 완료
        - timeout: 45초 (병렬 처리로 30초도 충분하지만 API 스파이크 대비 15초 여유)
        - timeout 발생 시 -1 반환: 부분 청산 가능성 시그널 (UI에서 ⚠️ 쯔피션 비교 권고)
        """
        if not self.is_ready:
            return 0
        future = asyncio.run_coroutine_threadsafe(self.client.close_all_positions(), self._loop)
        try:
            count = future.result(timeout=45)  # [v2.8.0] 30초 → 45초 (병렬화후 여유부 확장)
            if count > 0 or count == -1:
                self._trailing_highs.clear()
                self._trailing_lows.clear()
                self._timeout_cooldowns.clear()
                self._closing_in_progress.clear()  # [v2.8.0] 모든 락 해제
                # 캐시 즉시 무효화
                self._cached_positions = None
                self._cached_balance = None
                self.save_engine_states()
            return count
        except concurrent.futures.TimeoutError:
            logger.error("[CLOSE ALL TIMEOUT] 일괄청산 API 응답 없음 (45초 초과) — 부분 청산 가능성 있음")
            self._closing_in_progress.clear()  # [v2.8.0] 타임아웃시도 락 해제
            return -1  # [v2.8.0] 0 → -1: 부분 청산 시그널
        except Exception as e:
            logger.error(f"[CLOSE ALL ERROR] 일괄청산 중 예외: {e}")
            self._closing_in_progress.clear()  # [v2.8.0] 예외시도 락 해제
            return 0

    def get_scan_results(self) -> List[Dict]:
        if not self.scanner: return []
        future = asyncio.run_coroutine_threadsafe(self.scanner.get_results(), self._loop)
        return future.result()

    def get_ohlcv(self, symbol: str, timeframe: str = "1m", limit: int = 80):
        """UI에서 hover 미니 차트를 그릴 때 쓰는 안전한 동기 OHLCV 조회 래퍼."""
        if not self.is_ready or not self.client:
            return None
        future = asyncio.run_coroutine_threadsafe(
            self.client.get_ohlcv(symbol, timeframe=timeframe, limit=limit),
            self._loop,
        )
        try:
            return future.result(timeout=8)
        except concurrent.futures.TimeoutError:
            logger.warning(f"[OHLCV TIMEOUT] {symbol} {timeframe} {limit}개 캔들 조회 지연")
            return None
        except Exception as e:
            logger.warning(f"[OHLCV ERROR] {symbol} hover 차트 조회 실패: {e}")
            return None

    def get_system_logs(self, limit: int = 50) -> List[str]:
        if not self.scanner: return []
        future = asyncio.run_coroutine_threadsafe(self.scanner.get_logs(limit), self._loop)
        return future.result()

    def get_trader_logs(self) -> List[Dict]:
        if not self.trader: return []
        future = asyncio.run_coroutine_threadsafe(self.trader.get_trade_log(), self._loop)
        return future.result()

    def get_trade_history(self, symbol: Optional[str] = None, limit: int = 50) -> List[Dict]:
        if not self.client: return []
        future = asyncio.run_coroutine_threadsafe(self.client.get_trade_history(symbol, limit), self._loop)
        return future.result()

    def sync_trades_to_csv(self) -> int:
        if not self.is_ready:
            return 0
        future = asyncio.run_coroutine_threadsafe(self.pnl_reconciler.sync_trades_async(), self._loop)
        return future.result()

    def _check_closed_positions(self):
        if not self.is_ready:
            return
        future = asyncio.run_coroutine_threadsafe(self._check_closed_positions_async(), self._loop)
        return future.result()

    def get_health(self) -> Dict:
        return {
            "engine_state": self._state.name,
            "api_connected": self.is_ready,
            "scanner_running": self.scanner.is_running if self.scanner else False,
            "trading_enabled": self.trader.enabled if self.trader else False,
            "recovery_attempts": self._recovery_attempts,
            "last_error": self._error_msg,
            "scan_count": self.scanner.scan_count if self.scanner else 0,
        }

    @property
    def state(self) -> EngineState:
        return self._state
        
    @property
    def is_ready(self) -> bool:
        return self._initialized and self.client is not None

    def _transition(self, new_state: EngineState, reason: str = ""):
        with self._state_lock:
            allowed = _TRANSITIONS.get(self._state, set())
            if new_state not in allowed:
                logger.warning(f"[FSM] 유효하지 않은 전이: {self._state.name} → {new_state.name}")
                return False
            old = self._state
            self._state = new_state
            logger.info(f"[FSM] {old.name} → {new_state.name} | {reason}")
            
            # 텔레그램 메시지 알림 (핵심 상태 전이 대상)
            if new_state == EngineState.ERROR:
                send_telegram_alert(f"🚨 *[AI QUANTUM] 엔진 에러 상태 전이*\n이전 상태: {old.name}\n사유: {reason or self._error_msg}")
            elif new_state == EngineState.CONNECTED and old == EngineState.RECOVERING:
                send_telegram_alert(f"✅ *[AI QUANTUM] 엔진 자가 복구 성공*\n시도 횟수: {self._recovery_attempts}회")
            
            return True

    # --- Async Implementations ---

    async def _initialize_async(self, api_key: str, secret_key: str, passphrase: str) -> tuple[bool, str]:
        if self._initialized and self._state != EngineState.ERROR and self._api_key == api_key and self._secret_key == secret_key:
            return True, "✅ 엔진이 이미 활성화되어 있습니다."

        self._transition(EngineState.CONNECTING, "API 연결 시도")
        self._api_key = api_key
        self._secret_key = secret_key
        self._passphrase = passphrase

        if self._async_lock is None:
            self._async_lock = asyncio.Lock()

        async with self._async_lock:
            try:
                self.client = BinanceClient(api_key, secret_key, passphrase)
                if await self.client.load_markets():
                    self.scanner = Scanner(self.client)
                    self.trader = AutoTrader(self.client)
                    self.load_engine_states()

                    self.scanner.on_signal = self.trader.on_signal
                    self.scanner.on_scan_complete = self._check_closed_positions_async

                    self._initialized = True
                    self._recovery_attempts = 0
                    self._transition(EngineState.CONNECTED, "마켓 로드 성공")
                    
                    # 초기 캐시 로드
                    try:
                        self._cached_balance = await self.client.get_balance()
                        self._cached_positions = await self.client.get_positions()
                        if self.trader:
                            self.trader.sync_active_positions(self._cached_positions)
                    except Exception as ce:
                        logger.warning(f"초기 대시보드 데이터 캐싱 및 동기화 실패: {ce}")

                    # 당일 누적 PnL 동기화 및 복구 실행 (PnL Reconciler)
                    try:
                        await self.pnl_reconciler.sync_trades_async()
                        await self.pnl_reconciler.reconcile_daily_pnl_async()
                    except Exception as re:
                        logger.error(f"초기 PnL Reconcile 실패: {re}")
                    
                    send_telegram_alert("🤖 *[AI QUANTUM]* Binance 자동매매 엔진 초기화 및 가동 성공")
                    asyncio.create_task(self._health_check_loop())
                    return True, "✅ 엔진 초기화 및 마켓 로드 성공"

                self._error_msg = "마켓 정보 로드 실패"
                self._transition(EngineState.ERROR, self._error_msg)
                return False, f"❌ {self._error_msg}"
            except Exception as e:
                logger.error(f"엔진 초기화 실패: {e}")
                self._transition(EngineState.ERROR, f"초기화 실패: {e}")
                return False, f"❌ 마켓 정보 로드 실패: {str(e)}"

    async def _start_scanner_async(self):
        if self.scanner and not self.scanner.is_running:
            self.scanner.start()
            self._transition(EngineState.SCANNING, "스캐너 시작")

    async def _stop_scanner_async(self):
        if self.scanner:
            await self.scanner.stop()
            if self._state == EngineState.TRADING:
                await self._disable_trading_async()
            if self.is_ready:
                self._transition(EngineState.CONNECTED, "스캐너 중지")

    async def _enable_trading_async(self):
        if self.trader:
            self.trader.enable()
            if self._state == EngineState.SCANNING:
                self._transition(EngineState.TRADING, "자동매매 활성화")

    async def _disable_trading_async(self):
        if self.trader:
            self.trader.disable()
            if self._state == EngineState.TRADING:
                self._transition(EngineState.SCANNING, "자동매매 비활성화")

    async def _attempt_recovery_async(self) -> tuple[bool, str]:
        if self._state != EngineState.ERROR:
            return False, "ERROR 상태가 아님"

        if self._recovery_attempts >= self._max_recovery_attempts:
            return False, f"최대 복구 횟수 초과 ({self._max_recovery_attempts}회)"

        self._transition(EngineState.RECOVERING, f"복구 시도 #{self._recovery_attempts + 1}")
        self._recovery_attempts += 1

        wait = min(2 ** self._recovery_attempts, 30)
        logger.info(f"[RECOVERY] {wait}초 대기 후 재연결...")
        await asyncio.sleep(wait)

        if self._api_key:
            success, msg = await self._initialize_async(self._api_key, self._secret_key, self._passphrase)
            if success:
                return True, f"✅ 복구 성공 (시도 #{self._recovery_attempts})"

        self._transition(EngineState.ERROR, "복구 실패")
        return False, f"❌ 복구 실패 (시도 #{self._recovery_attempts})"

    async def _get_dashboard_data_async(self) -> Dict:
        if not self.is_ready:
            return {}

        try:
            if self._cached_balance is None:
                self._cached_balance = await self.client.get_balance()
            if self._cached_positions is None:
                self._cached_positions = await self.client.get_positions()
        except Exception as e:
            logger.error(f"대시보드 데이터 조회 실패: {e}")
            self._error_msg = str(e)
            if self._state not in (EngineState.ERROR, EngineState.RECOVERING):
                self._transition(EngineState.ERROR, f"데이터 조회 실패: {e}")
            return {}

        return {
            "total_balance": self._cached_balance.get("total", 0) if self._cached_balance else 0.0,
            "free_margin": self._cached_balance.get("free", 0) if self._cached_balance else 0.0,
            "used_margin": self._cached_balance.get("used", 0) if self._cached_balance else 0.0,
            "realized_pnl": self._cached_balance.get("pnl", 0) if self._cached_balance else 0.0,
            "positions": self._cached_positions or [],
            "is_scanning": self.scanner.is_running if self.scanner else False,
            "is_trading": self.trader.enabled if self.trader else False,
            "engine_state": self._state.name,
        }

    async def _health_check_loop(self):
        while True:
            await asyncio.sleep(60)
            if not self.is_ready or self._state == EngineState.ERROR:
                continue
            try:
                await self.client.get_balance()
            except Exception as e:
                logger.error(f"[HEALTH CHECK] 연결 유실 감지: {e}")
                self._error_msg = str(e)
                self._transition(EngineState.ERROR, "Health Check 실패")
                await self._attempt_recovery_async()

    async def _check_closed_positions_async(self):
        if not self.is_ready:
            return
        try:
            raw_positions = await self._maybe_await(self.client.get_positions())
            self._cached_positions = raw_positions # 백그라운드 캐시 업데이트
            
            # 잔고도 백그라운드에서 실시간 동기 업데이트
            try:
                raw_balance = await self._maybe_await(self.client.get_balance())
                self._cached_balance = raw_balance
            except Exception as be:
                logger.error(f"백그라운드 잔고 동기화 실패: {be}")

            current = {p["symbol"] for p in raw_positions}
            closed = self._prev_position_symbols - current

            if closed:
                for sym in closed:
                    exit_profile = "SL/TP"
                    if self.trader:
                        exit_profile = getattr(self.trader, "position_exit_profiles", {}).get(sym, "SL/TP")
                    # [v2.14.6] 외부 청산 시 잔여 OCO/알고리즘 주문 취소 보완
                    try:
                        logger.info(f"[ALGO CLOSE] {sym} 외부 청산 감지 → 잔여 알고 주문 취소 시도")
                        await self.client.cancel_algo_orders(sym)
                    except Exception as ae:
                        logger.error(f"[ALGO CLOSE] {sym} 외부 청산 감지 후 알고 주문 취소 실패: {ae}")

                    self._timeout_cooldowns.pop(sym, None)
                    self._timeout_failure_counts.pop(sym, None)
                    if self.trader:
                        self.trader.position_strategies.pop(sym, None)
                        if hasattr(self.trader, 'position_atr_activations'):
                            self.trader.position_atr_activations.pop(sym, None)
                        if hasattr(self.trader, 'position_exit_profiles'):
                            self.trader.position_exit_profiles[sym] = exit_profile
                        self.trader.save_active_positions()
                    
                    pnl = 0.0
                    pnl_pct_val = 0.0
                    exit_trade = None
                    try:
                        await asyncio.sleep(1.5)
                        recent_trades = await self._maybe_await(self.client.get_trade_history(symbol=sym, limit=20))
                        exit_trades = [t for t in recent_trades if t.get("category") == "청산"]
                        
                        try:
                            local_trades = load_local_trade_history()
                        except Exception as le:
                            logger.error(f"로컬 거래 내역 로드 실패: {le}")
                            local_trades = []
                            
                        is_ts = "✅" if sym in self._ts_triggered else ""
                        exit_type = self._infer_exit_type(sym, bool(is_ts), local_trades)
                        
                        unlogged_exits = [t for t in exit_trades if not self._is_trade_logged(t)]
                        if not unlogged_exits:
                            continue
                            
                        # Group exit trades by order_id to merge partial fills
                        grouped_exits = {}
                        for t in unlogged_exits:
                            oid = t.get("order_id") or "unknown"
                            if oid not in grouped_exits:
                                grouped_exits[oid] = []
                            grouped_exits[oid].append(t)
                        
                        total_pnl = 0.0
                        latest_exit_trade = None
                        latest_pnl_pct_val = 0.0
                        
                        for oid, trades_group in grouped_exits.items():
                            grp_amount = 0.0
                            grp_cost = 0.0
                            grp_pnl = 0.0
                            weighted_price_num = 0.0
                            
                            for t in trades_group:
                                amt = float(t.get("amount", 0))
                                prc = float(t.get("price", 0))
                                grp_amount += amt
                                grp_cost += float(t.get("cost", 0) or 0)
                                grp_pnl += float(t.get("pnl", 0))
                                weighted_price_num += (amt * prc)
                                
                            grp_price = weighted_price_num / grp_amount if grp_amount > 0 else 0.0
                            last_t = trades_group[-1]
                            
                            # 로컬 거래 내역에서 진입가와 레버리지를 탐색하여 정확한 margin_est 산출
                            entry_price = None
                            leverage = self.cfg.LEVERAGE
                            for local in reversed(local_trades):
                                if local["symbol"] == sym and local["category"] in ("진입", "*진입"):
                                    leverage = local.get("leverage") or leverage
                                    entry_price = local.get("price")
                                    break
                            
                            if entry_price and float(entry_price) > 0 and leverage and grp_cost > 0 and grp_amount > 0:
                                contract_size = 1.0
                                if self.client._markets and sym in self.client._markets:
                                    contract_size = float(self.client._markets[sym].get('contractSize', 1.0))
                                elif grp_price > 0:
                                    contract_size = grp_cost / (grp_price * grp_amount)
                                
                                margin_est = (float(entry_price) * grp_amount * contract_size) / float(leverage)
                            else:
                                margin_est = grp_cost / float(leverage) if leverage else 0
                            
                            grp_pnl_pct = (grp_pnl / margin_est) * 100 if margin_est > 0 else 0.0
                            
                            total_pnl += grp_pnl
                            latest_exit_trade = last_t
                            latest_pnl_pct_val = grp_pnl_pct
                            
                            combined_tids = "|".join([str(t.get("trade_id") or t.get("id") or "") for t in trades_group])

                            csv_log({
                                "timestamp": last_t.get("timestamp", datetime.now(timezone(timedelta(hours=9)))),
                                "symbol": sym,
                                "type": "청산",
                                "side": last_t.get("side", ""),
                                "price": round(grp_price, 6),
                                "amount": grp_amount,
                                "pnl_usdt": grp_pnl,
                                "pnl_pct": grp_pnl_pct,
                                "exit_type": exit_type,
                                "is_ts": is_ts,
                                "leverage": leverage,
                                "order_id": oid,
                                "trade_id": combined_tids,
                            })
                            
                        if sym in self._ts_triggered:
                            self._ts_triggered.discard(sym)
                            
                        pnl = total_pnl
                        exit_trade = latest_exit_trade
                        pnl_pct_val = latest_pnl_pct_val
                        if self.trader and hasattr(self.trader, "position_exit_profiles"):
                            self.trader.position_exit_profiles.pop(sym, None)
                    except Exception as e:
                        logger.error(f"청산 CSV 기록 실패: {e}")

                    stats_store.record_result(pnl)
                    if self.trader:
                        self.trader.daily_pnl_usdt = round(self.trader.daily_pnl_usdt + pnl, 4)
                        self.trader.trigger_symbol_cooldown(sym, 60)
                    
                    # 청산 알림 발송
                    side_str = exit_trade.get("side", "") if exit_trade else ""
                    price_str = exit_trade.get("price", 0.0) if exit_trade else 0.0
                    emoji = "🔥" if pnl >= 0 else "❄️"
                    send_telegram_alert(
                        f"{emoji} *[포지션 청산 완료]*\n"
                        f"종목: {sym}\n"
                        f"구분: {side_str.upper()} 청산\n"
                        f"청산가: {price_str}\n"
                        f"실현 손익: {pnl:+.4f} USDT\n"
                        f"수익률: {pnl_pct_val:+.2f}%"
                    )
                    logger.info(f"[CLOSED] {sym} PnL={pnl:+.4f} -> {'WIN' if pnl >= 0 else 'LOSS'}")

            if self.cfg.MAX_HOLDING_HOURS > 0:
                now_ms = time.time() * 1000
                timeout_ms = self.cfg.MAX_HOLDING_HOURS * 3600 * 1000
                for p in raw_positions:
                    entry_ts = p.get("timestamp")
                    if entry_ts and (now_ms - entry_ts) > timeout_ms:
                        sym = p["symbol"]
                        side = p["side"]
                        now_sec = time.time()
                        if sym in self._timeout_cooldowns and (now_sec - self._timeout_cooldowns[sym]) < 30.0:
                            logger.info(f"[TIMEOUT COOLDOWN] {sym} 강제청산 실패 쿨다운 대기 중... 남은 시간: {30.0 - (now_sec - self._timeout_cooldowns[sym]):.1f}초")
                            continue

                        logger.warning(f"[TIMEOUT] {sym} {side} - {self.cfg.MAX_HOLDING_HOURS}시간 초과 강제청산 실행")
                        success = await self._maybe_await(self.client.close_position(sym, side))
                        if success:
                            self._timeout_cooldowns.pop(sym, None)
                            self._timeout_failure_counts.pop(sym, None)
                            if self.trader:
                                self.trader.trigger_symbol_cooldown(sym, 60)
                        else:
                            self._timeout_cooldowns[sym] = now_sec
                            self._timeout_failure_counts[sym] = self._timeout_failure_counts.get(sym, 0) + 1
                            logger.error(f"[TIMEOUT ERROR] {sym} 강제청산 실패 - 30초 쿨다운 적용 (연속 실패: {self._timeout_failure_counts[sym]}/10)")
                            
                            # 10회 연속 실패 시 봇의 자동매매를 정지하고 경보 발송
                            if self._timeout_failure_counts[sym] >= 10:
                                logger.critical(f"[FAIL-SAFE HALT] {sym} 강제청산 10회 연속 실패! 시스템 안전을 위해 자동매매를 긴급 정지합니다.")
                                send_telegram_alert(
                                    f"🚨🚨🚨 *[긴급 자동매매 정지 (FAIL-SAFE)]*\n"
                                    f"종목: {sym}\n"
                                    f"사유: 최대 보유시간 초과 강제청산 10회 연속 실패\n"
                                    f"결과: 자동매매를 긴급 비활성화 하였습니다. 계정 상태 및 API를 즉시 점검하십시오."
                                )
                                if self.trader:
                                    self.trader.disable()

            if self._prev_position_symbols != current:
                self._prev_position_symbols = current
                self.save_engine_states()
            await self._run_position_rotation_check_async(raw_positions)
            await self.trailing_stop_manager.check_async(raw_positions)
        except Exception as e:
            logger.error(f"청산 감지 오류: {e}")



    async def _run_position_rotation_check_async(self, raw_positions: List[Dict]):
        if not self.cfg.ROTATION_ENABLED:
            return

        scan_results = await self._maybe_await(self.scanner.get_results())
        scan_signals = [s for s in scan_results if s.get("signal") in ("long", "short") and s.get("strength", 0) >= 60]
        if len(scan_signals) < self.cfg.ROTATION_MIN_SIGNALS:
            return

        now_ms = time.time() * 1000
        stale_limit_ms = self.cfg.ROTATION_STALE_HOURS * 3600 * 1000

        for p in raw_positions:
            entry_ts = p.get("timestamp")
            if not entry_ts:
                continue

            if (now_ms - entry_ts) > stale_limit_ms:
                if await self._is_flow_bad_async(p):
                    sym = p["symbol"]
                    side = p["side"]
                    pnl = float(p.get("pnl_usdt", 0.0))
                    pnl_pct = float(p.get("pnl_pct", 0.0))
                    
                    logger.warning(f"[ROTATION] {sym} {side} 정체 포지션 감지. 시장가 청산 실행.")
                    
                    close_res = False
                    for retry in range(3):
                        close_res = await self._maybe_await(self.client.close_position(sym, side))
                        if close_res:
                            break
                        logger.warning(f"[ROTATION RETRY] {sym} 청산 시도 {retry+1}/3 실패")
                        await asyncio.sleep(3.0)

                    if close_res:
                        if self.trader:
                            self.trader.trigger_symbol_cooldown(sym, 60)
                        csv_log({
                            "timestamp": datetime.now(timezone(timedelta(hours=9))),
                            "symbol": sym,
                            "type": "청산(로테이션)",
                            "side": side,
                            "price": p.get("mark_price", 0.0),
                            "amount": p.get("size", 0.0),
                            "pnl_usdt": pnl,
                            "pnl_pct": pnl_pct,
                            "leverage": p.get("leverage", self.cfg.LEVERAGE),
                            "order_id": f"ROT-{int(now_ms)}",
                            "trade_id": f"ROT-{int(now_ms)}",
                        })
                        stats_store.record_result(pnl)
                        if self.trader:
                            self.trader.daily_pnl_usdt = round(self.trader.daily_pnl_usdt + pnl, 4)

    async def _maybe_await(self, value):
        if inspect.isawaitable(value):
            return await value
        return value

    def _logged_trade_keys(self) -> set:
        try:
            return {_trade_dedupe_key(t) for t in load_local_trade_history()}
        except Exception as e:
            logger.error(f"로컬 거래 키 로드 실패: {e}")
            return set()

    def _exchange_trade_key(self, trade: Dict):
        normalized = {
            "timestamp": trade.get("timestamp"),
            "symbol": trade.get("symbol"),
            "category": trade.get("category"),
            "side": trade.get("side"),
            "price": trade.get("price"),
            "amount": trade.get("amount"),
            "pnl": trade.get("pnl"),
            "order_id": _normalize_id(trade.get("order_id") or trade.get("order")),
            "trade_id": _normalize_id(trade.get("trade_id") or trade.get("id")),
        }
        return _trade_dedupe_key(normalized)

    def _is_trade_logged(self, trade: Dict) -> bool:
        return self._exchange_trade_key(trade) in self._logged_trade_keys()

    @staticmethod
    def _remaining_lots(local_trades: List[Dict]) -> Dict[tuple, float]:
        lots: Dict[tuple, float] = {}
        for trade in sorted(local_trades, key=lambda x: x["timestamp"]):
            direction = get_position_direction(trade["category"], trade["side"])
            key = (trade["symbol"], direction)
            amount = float(trade.get("amount") or 0)
            if trade["category"] in ("진입", "*진입"):
                lots[key] = lots.get(key, 0.0) + amount
            elif trade["category"] in ("청산", "청산(로테이션)"):
                lots[key] = max(0.0, lots.get(key, 0.0) - amount)
        return lots

    @staticmethod
    def _infer_trade_category(trade: Dict, lots: Dict[tuple, float]) -> str:
        reported = trade.get("category")
        if reported in ("청산", "청산(로테이션)"):
            return "청산"

        side = str(trade.get("side", "")).lower()
        symbol = trade.get("symbol")
        if side == "sell" and lots.get((symbol, "LONG"), 0.0) > 1e-8:
            return "청산"
        if side == "buy" and lots.get((symbol, "SHORT"), 0.0) > 1e-8:
            return "청산"
        return "진입"

    @staticmethod
    def _apply_trade_to_lots(trade: Dict, category: str, lots: Dict[tuple, float]) -> None:
        symbol = trade.get("symbol")
        amount = float(trade.get("amount") or 0)
        direction = get_position_direction(category, trade.get("side", ""))
        key = (symbol, direction)
        if category == "진입":
            lots[key] = lots.get(key, 0.0) + amount
        else:
            lots[key] = max(0.0, lots.get(key, 0.0) - amount)

    async def _is_flow_bad_async(self, p: Dict) -> bool:
        symbol = p["symbol"]
        side = p["side"]
        entry_price = float(p.get("entry_price") or 0.0)
        current_price = float(p.get("mark_price") or p.get("current_price") or 0.0)
        
        if entry_price <= 0 or current_price <= 0:
            return False

        check_type = self.cfg.ROTATION_FLOW_CHECK
        if check_type == "momentum":
            try:
                df = await self._maybe_await(self.client.get_ohlcv(symbol, timeframe="15m", limit=50))
                if not df.empty and len(df) >= 20:
                    ema = df["close"].ewm(span=20, adjust=False).mean().iloc[-1]
                    if "long" in side.lower() or "buy" in side.lower():
                        return current_price < ema
                    else:
                        return current_price > ema
            except Exception:
                return False
        elif check_type == "flat":
            try:
                entry_ts = p.get("timestamp")
                if entry_ts:
                    now_ms = time.time() * 1000
                    duration_min = int((now_ms - entry_ts) / 60000)
                    limit = min(max(duration_min, 10), 200)
                    df = await self._maybe_await(self.client.get_ohlcv(symbol, timeframe="1m", limit=limit))
                    if not df.empty:
                        highs = df["high"].max()
                        lows = df["low"].min()
                        amplitude = (highs - lows) / entry_price
                        return amplitude < 0.0025
            except Exception:
                return False
        elif check_type == "time":
            pnl_pct = float(p.get("pnl_pct") or 0.0)
            return -2.0 <= pnl_pct <= 1.0

        return False
