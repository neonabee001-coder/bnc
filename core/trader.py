"""
자동매매 실행 엔진 (비동기 엔터프라이즈 버전)
리스크 관리 + 포지션 관리 + 주문 실행 통합
"""
import asyncio
import logging
import time
from typing import Optional, List, Dict
from datetime import datetime, date, timedelta, timezone

from core.exchange import BinanceClient
from core.strategy import Signal
from core.config import CFG
import core.stats as stats_store
from core.logger import log_trade as csv_log
from core.alert import send_telegram_alert

logger = logging.getLogger(__name__)


class AutoTrader:
    """
    비동기 자동매매 엔진
    Scanner.on_signal 콜백으로 신호를 받아 리스크 체크 후 실거래 실행
    """

    def __init__(self, client: BinanceClient):
        self.client = client
        self.cfg = CFG
        self._lock = None

        self.enabled: bool = False
        self.allow_long: bool = True
        self.allow_short: bool = True

        import sys
        if "pytest" not in sys.modules:
            _s = stats_store.load_stats()
            self.orders_today: int = _s.get("orders_today", 0)
            self.daily_pnl_usdt: float = _s.get("daily_pnl_usdt", 0.0)
        else:
            self.orders_today = 0
            self.daily_pnl_usdt = 0.0
            _s = {}
        self.trade_log: List[Dict] = []
        self._today: date = (datetime.utcnow() + timedelta(hours=9)).date()

        self.recently_entered: Dict[str, datetime] = {}
        self.pending_entry_locks: Dict[str, datetime] = {}
        self.position_strategies: Dict[str, str] = {}
        self.position_atr_activations: Dict[str, float] = {}  # [v2.14.3] 심볼별 ATR 동적 trailing activation
        self.position_exit_profiles: Dict[str, str] = {}  # ATR 또는 SL/TP
        self.global_cooldown_until: Optional[datetime] = None
        self.symbol_cooldown_until: Dict[str, datetime] = {}
        self._daily_loss_alert_sent = False
        self._last_risk_balance: Optional[Dict] = None

        # [v2.15.0] 영구 보존 복구 수행 (테스트 실행 환경에서는 복구 생략)
        import sys
        if "pytest" not in sys.modules:
            self.load_active_positions()
            self.load_cooldowns(_s)

    @property
    def lock(self) -> asyncio.Lock:
        if self._lock is None:
            self._lock = asyncio.Lock()
        return self._lock

    def enable(self):
        self.enabled = True
        logger.info("[TRADER] 자동매매 활성화 (Async)")

    def disable(self):
        self.enabled = False
        logger.info("[TRADER] 자동매매 비활성화")

    def trigger_global_cooldown(self, seconds: int = 60):
        self.global_cooldown_until = datetime.now() + timedelta(seconds=seconds)
        logger.info(f"[COOLDOWN] 글로벌 쿨다운 설정 완료 ({seconds}초간 새로운 진입 차단)")
        self.save_cooldowns()

    def trigger_symbol_cooldown(self, symbol: str, seconds: int = 60):
        self.symbol_cooldown_until[symbol] = datetime.now() + timedelta(seconds=seconds)
        logger.info(f"[COOLDOWN] {symbol} 종목별 쿨다운 설정 완료 ({seconds}초간 진입 차단)")
        self.save_cooldowns()

    def get_global_cooldown_left(self) -> float:
        """글로벌 쿨다운 잔여 시간(초)을 반환. 만료 시 0."""
        if self.global_cooldown_until:
            remaining = (self.global_cooldown_until - datetime.now()).total_seconds()
            return max(0.0, remaining)
        return 0.0

    def get_symbol_cooldown_left(self, symbol: str) -> float:
        """특정 종목의 쿨다운 잔여 시간(초)을 반환. 만료 시 0."""
        until = self.symbol_cooldown_until.get(symbol)
        if until:
            remaining = (until - datetime.now()).total_seconds()
            return max(0.0, remaining)
        return 0.0

    @property
    def cooldowns(self) -> Dict[str, datetime]:
        """현재 활성 종목별 쿨다운 딕셔너리 반환."""
        return self.symbol_cooldown_until

    def load_active_positions(self):
        try:
            import os
            import json
            if os.path.exists("data/active_positions.json"):
                with open("data/active_positions.json", "r", encoding="utf-8") as f:
                    data = json.load(f)
                for sym, val in data.items():
                    self.position_strategies[sym] = val.get("strategy_type", "Breakout")
                    self.position_atr_activations[sym] = val.get("atr_activation", getattr(self.cfg, 'TRAILING_ACTIVATE_PCT', 0.015))
                    self.position_exit_profiles[sym] = val.get("exit_profile", "SL/TP")
                logger.info(f"[PERSIST] 활성 포지션 상태 복구 완료 ({len(data)}건)")
        except Exception as e:
            logger.error(f"[PERSIST ERROR] 활성 포지션 상태 복구 실패: {e}")

    def save_active_positions(self):
        try:
            import os
            import json
            os.makedirs("data", exist_ok=True)
            data = {}
            for sym in list(self.position_strategies.keys()):
                data[sym] = {
                    "strategy_type": self.position_strategies.get(sym),
                    "atr_activation": self.position_atr_activations.get(sym, getattr(self.cfg, 'TRAILING_ACTIVATE_PCT', 0.015)),
                    "exit_profile": self.position_exit_profiles.get(sym, "SL/TP"),
                }
            with open("data/active_positions.json", "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=4)
            logger.info("[PERSIST] 활성 포지션 상태 저장 완료")
        except Exception as e:
            logger.error(f"[PERSIST ERROR] 활성 포지션 상태 저장 실패: {e}")

    def sync_active_positions(self, actual_positions: List[Dict]):
        actual_symbols = {p["symbol"] for p in actual_positions}
        removed_any = False
        for sym in list(self.position_strategies.keys()):
            if sym not in actual_symbols:
                logger.info(f"[PERSIST] {sym} 포지션이 거래소에 존재하지 않음 (오프라인 청산 감지) → 상태 삭제")
                self.position_strategies.pop(sym, None)
                self.position_atr_activations.pop(sym, None)
                self.position_exit_profiles.pop(sym, None)
                removed_any = True
        
        for p in actual_positions:
            sym = p["symbol"]
            if sym not in self.position_strategies:
                logger.warning(f"[PERSIST] {sym} 포지션이 거래소에 존재하나 로컬 메타데이터가 없음 → 기본값(Breakout) 부여")
                self.position_strategies[sym] = "Breakout"
                self.position_atr_activations[sym] = getattr(self.cfg, 'TRAILING_ACTIVATE_PCT', 0.015)
                self.position_exit_profiles[sym] = "SL/TP"
                removed_any = True
                
        if removed_any:
            self.save_active_positions()

    def load_cooldowns(self, stats_data: Dict):
        try:
            g_cd = stats_data.get("global_cooldown_until")
            if g_cd:
                dt = datetime.fromisoformat(g_cd)
                if dt > datetime.now():
                    self.global_cooldown_until = dt
                    logger.info(f"[PERSIST] 글로벌 쿨다운 복구 완료 (만료: {self.global_cooldown_until})")
            
            s_cd = stats_data.get("symbol_cooldown_until", {})
            for sym, iso_str in s_cd.items():
                dt = datetime.fromisoformat(iso_str)
                if dt > datetime.now():
                    self.symbol_cooldown_until[sym] = dt
                    logger.info(f"[PERSIST] {sym} 종목별 쿨다운 복구 완료 (만료: {dt})")
        except Exception as e:
            logger.error(f"[PERSIST ERROR] 쿨다운 복구 실패: {e}")

    def save_cooldowns(self):
        try:
            data = stats_store.load_stats()
            now = datetime.now()
            self.symbol_cooldown_until = {sym: dt for sym, dt in self.symbol_cooldown_until.items() if dt > now}
            
            data["global_cooldown_until"] = self.global_cooldown_until.isoformat() if self.global_cooldown_until and self.global_cooldown_until > now else None
            data["symbol_cooldown_until"] = {sym: dt.isoformat() for sym, dt in self.symbol_cooldown_until.items()}
            stats_store.save_stats(data)
            logger.info("[PERSIST] 쿨다운 상태 stats.json에 영구 보존 완료")
        except Exception as e:
            logger.error(f"[PERSIST ERROR] 쿨다운 상태 저장 실패: {e}")

    async def on_signal(self, sig: Signal):
        if not self.enabled:
            return
        if sig.direction == "none":
            return

        async with self.lock:
            self._reset_daily_if_needed()

            try:
                passed, reason = await self._risk_check(sig)
                if not passed:
                    logger.warning(f"[RISK BLOCK] {sig.symbol} — {reason}")
                    self._log_trade(sig, status="BLOCKED", reason=reason)
                    return
            except Exception as e:
                logger.error(f"[RISK ERROR] {sig.symbol} 리스크 체크 중 예외 발생: {e}")
                self._log_trade(sig, status="FAILED", reason=f"API 조회 오류 ({e})")
                return

            if sig.direction == "long" and not self.allow_long:
                return
            if sig.direction == "short" and not self.allow_short:
                return

            now_time = datetime.now()
            # [v2.15.0] recently_entered를 정적 120초 대신 거래소 싱크 확인 기반으로 동적 관리
            try:
                positions = await self.client.get_positions()
                symbols_held = {p["symbol"] for p in positions}
                
                recently_entered_changed = False
                for sym in list(self.recently_entered.keys()):
                    if sym in symbols_held:
                        logger.info(f"[SYNC] {sym} 포지션 거래소 반영 확인 → recently_entered 락 해제")
                        self.recently_entered.pop(sym, None)
                        recently_entered_changed = True
                    else:
                        # API 누락/취소 대비 10분 강제 락 해제 가드
                        ts = self.recently_entered[sym]
                        if (now_time - ts).total_seconds() > 600:
                            logger.warning(f"[SYNC TIMEOUT] {sym} 10분간 포지션 미감지 → recently_entered 락 강제 해제")
                            self.recently_entered.pop(sym, None)
                            recently_entered_changed = True

                # 진입 주문 in-flight 락이 비정상적으로 남는 경우 자동 해제 (2분)
                for sym in list(self.pending_entry_locks.keys()):
                    lock_ts = self.pending_entry_locks[sym]
                    if (now_time - lock_ts).total_seconds() > 120:
                        logger.warning(f"[ENTRY LOCK TIMEOUT] {sym} pending entry lock 120초 초과 → 자동 해제")
                        self.pending_entry_locks.pop(sym, None)
                        recently_entered_changed = True
                
                if recently_entered_changed:
                    try:
                        from core.engine import QuantumEngine
                        QuantumEngine.get_instance().save_engine_states()
                    except Exception as persist_err:
                        logger.error(f"recently_entered 변경 저장 실패: {persist_err}")

                if sig.symbol in symbols_held or sig.symbol in self.recently_entered or sig.symbol in self.pending_entry_locks:
                    logger.info(f"[SKIP] {sig.symbol} — 이미 포지션 보유 중이거나 진입 주문이 전송되었습니다.")
                    return

                effective_count = len(symbols_held) + len(self.recently_entered)
                if effective_count >= self.cfg.MAX_POSITIONS:
                    logger.info(f"[SKIP] 최대 포지션 수 도달: {effective_count}/{self.cfg.MAX_POSITIONS}")
                    return
            except Exception as e:
                logger.error(f"[TRADER ERROR] 포지션 체크 중 예외 발생: {e}")
                self._log_trade(sig, status="FAILED", reason=f"포지션 조회 오류 ({e})")
                return

            side = "buy" if sig.direction == "long" else "sell"
            # 주문 API 호출 전에 선(先)락을 걸어 다중 인스턴스/지연 상황의 중복 진입 가능성 완화
            self.pending_entry_locks[sig.symbol] = datetime.now()
            
            # [Dynamic Compounding Margin]
            margin_source = "fixed"
            if getattr(self.cfg, "USE_AUTO_COMPOUND", False):
                balance = self._last_risk_balance
                margin_source = "compound_cached"
                if not isinstance(balance, dict):
                    try:
                        balance = await self.client.get_balance()
                        margin_source = "compound_live"
                    except Exception as e:
                        logger.error(f"[COMPOUND ERROR] 잔고 조회 실패로 진입 차단: {e}")
                        self.pending_entry_locks.pop(sig.symbol, None)
                        self._log_trade(sig, status="FAILED", reason=f"복리 잔고 조회 실패 ({e})")
                        return

                total_bal = float(balance.get("total", 0.0) or 0.0)
                if total_bal <= 0:
                    logger.error("[COMPOUND ERROR] 총잔고(total)가 0 이하로 확인되어 진입 차단")
                    self.pending_entry_locks.pop(sig.symbol, None)
                    self._log_trade(sig, status="FAILED", reason="복리 잔고값 비정상(total<=0)")
                    return

                compound_pct = float(getattr(self.cfg, "AUTO_COMPOUND_PCT", 18.0))
                margin_usdt = round(total_bal * (compound_pct / 100.0), 2)
                logger.info(
                    f"[COMPOUND] 자동 복리 마진 적용: 총 잔고 ${total_bal:.2f}, 비율 {compound_pct:.2f}% "
                    f"-> 1회 진입 증거금 ${margin_usdt:.2f} USDT"
                )
            else:
                margin_usdt = self.cfg.MARGIN_USDT

            logger.info(
                f"[MARGIN DECISION] symbol={sig.symbol} source={margin_source} "
                f"margin={margin_usdt:.2f} auto_compound={getattr(self.cfg, 'USE_AUTO_COMPOUND', False)} "
                f"compound_pct={float(getattr(self.cfg, 'AUTO_COMPOUND_PCT', 18.0)):.2f} "
                f"fixed_margin={float(getattr(self.cfg, 'MARGIN_USDT', 0.0)):.2f}"
            )

            if margin_usdt < 1.0:
                logger.warning(f"[SKIP] 증거금 설정 오류 (최소 $1): {margin_usdt:.2f} USDT")
                return

            if sig.strategy_type == "Mean Reversion":
                dynamic_sl_pct = getattr(self.cfg, "MR_STOP_LOSS_PCT", 0.02)
                # [v2.14.3 개선③] MR 전략 TP → BB 중심선 절대가격 사용 (고정 % 제거)
                # 교과서 권고(Bollinger 원저자): MR 전략 익절 = BB 중간선(SMA20) 복귀 시 청산
                if sig.bb_mid > 0 and sig.close > 0:
                    # bb_mid가 유효한 경우: 절대가격 기반 할인율 산입 후 exchange에 전달
                    dynamic_tp_pct = abs(sig.bb_mid - sig.close) / sig.close
                    # 다만 최소 0.3% ~ 최대 3% 제한 (API 범위 보호)
                    dynamic_tp_pct = max(0.003, min(0.03, dynamic_tp_pct))
                    logger.info(
                        f"[MR TP] {sig.symbol} BB중심선 기반 TP 적용: "
                        f"close={sig.close:.4f}, bb_mid={sig.bb_mid:.4f}, "
                        f"tp_pct={dynamic_tp_pct*100:.2f}%"
                    )
                else:
                    dynamic_tp_pct = getattr(self.cfg, "MR_TAKE_PROFIT_PCT", 0.01)
                logger.info(f"[MEAN REVERSION SL/TP] {sig.symbol} -> SL={dynamic_sl_pct*100:.2f}%, TP={dynamic_tp_pct*100:.2f}%")
            else:
                if getattr(self.cfg, "USE_DYNAMIC_SLTP", False) and sig.atr > 0 and sig.close > 0:
                    atr_pct = sig.atr / sig.close
                    # [v3.0.0] 동적 손익절 최소 하한선 가드 장치 도입 (SL 최소 0.3%, TP 최소 0.5%)
                    max_sl_pct = getattr(self.cfg, "STOP_LOSS_PCT", 0.01)
                    dynamic_sl_pct = min(max_sl_pct, max(0.003, atr_pct * getattr(self.cfg, "ATR_SL_MULT", 1.5)))
                    dynamic_tp_pct = max(0.005, atr_pct * getattr(self.cfg, "ATR_TP_MULT", 2.0))
                    logger.info(f"[DYNAMIC SL/TP] {sig.symbol} ATR={sig.atr:.4f} ({atr_pct*100:.2f}%) -> SL={dynamic_sl_pct*100:.2f}%, TP={dynamic_tp_pct*100:.2f}%")
                else:
                    dynamic_sl_pct = getattr(self.cfg, "STOP_LOSS_PCT", 0.01)
                    dynamic_tp_pct = getattr(self.cfg, "TAKE_PROFIT_PCT", 0.015)

            result = None
            try:
                result = await self.client.place_order(
                    symbol=sig.symbol,
                    side=side,
                    margin_usdt=margin_usdt,
                    stop_loss_pct=dynamic_sl_pct,
                    take_profit_pct=dynamic_tp_pct
                )
            except Exception as e:
                logger.error(f"[ORDER TIMEOUT/ERROR] {sig.symbol} 진입 주문 API 에러 발생: {e}")
                # 타임아웃/에러 시 거래소 포지션을 즉시 조회하여 실제 체결 여부 검증
                await asyncio.sleep(2.0)  # 체결 반영 싱크 대기
                try:
                    positions = await self.client.get_positions()
                    matching_pos = [p for p in positions if p["symbol"] == sig.symbol and p["side"] == ("long" if side == "buy" else "short")]
                    if matching_pos:
                        pos = matching_pos[0]
                        logger.warning(f"[ORDER RECOVERY] {sig.symbol} API 에러가 발생했으나 실제 거래소에 포지션이 체결되어 있음 감지! 복구를 진행합니다.")
                        result = {
                            "order_id": f"RECOV-{int(time.time())}",
                            "symbol": sig.symbol,
                            "side": pos["side"],
                            "entry_price": pos["entry_price"],
                            "amount": pos["size"],
                            "sl_price": pos["entry_price"] * (1 - dynamic_sl_pct) if side == "buy" else pos["entry_price"] * (1 + dynamic_sl_pct),
                            "tp_price": pos["entry_price"] * (1 + dynamic_tp_pct) if side == "buy" else pos["entry_price"] * (1 - dynamic_tp_pct),
                            "usdt_margin": pos["margin"],
                        }
                    else:
                        logger.info(f"[ORDER RECOVERY] {sig.symbol} 실제 거래소에도 포지션이 체결되지 않음 확인 완료.")
                except Exception as recov_err:
                    logger.error(f"[ORDER RECOVERY FAILED] {sig.symbol} 포지션 복구 조회 실패: {recov_err}")

            if result:
                self.pending_entry_locks.pop(sig.symbol, None)
                self.recently_entered[sig.symbol] = datetime.now()
                self.position_strategies[sig.symbol] = sig.strategy_type
                self.position_exit_profiles[sig.symbol] = "ATR" if bool(getattr(self.cfg, "USE_DYNAMIC_SLTP", True)) else "SL/TP"
                # [v2.14.3 개선④] ATR 기반 동적 trailing activation 저장
                # 심볼별 변동성을 반영하여 트레일링 스탑 조기첩산 방지
                if sig.atr > 0 and sig.close > 0:
                    atr_pct = sig.atr / sig.close
                    # 활성화 기준: ATR의 1.5배 (컴파 1.0~5.0% 클램핑)
                    dynamic_activation = max(0.010, min(0.05, atr_pct * 1.5))
                    self.position_atr_activations[sig.symbol] = dynamic_activation
                    logger.info(
                        f"[ATR TRAIL ACT] {sig.symbol} ATR기반 활성화 기준 저장: "
                        f"atr_pct={atr_pct*100:.2f}% → activation={dynamic_activation*100:.2f}%"
                    )
                else:
                    # ATR 정보 없으면 config 기본값 사용
                    self.position_atr_activations[sig.symbol] = getattr(self.cfg, 'TRAILING_ACTIVATE_PCT', 0.015)
                
                # 활성 포지션 영구 상태 저장
                self.save_active_positions()
                try:
                    from core.engine import QuantumEngine
                    QuantumEngine.get_instance().save_engine_states()
                except Exception as persist_err:
                    logger.error(f"주문 완료 후 최근 진입 상태 저장 실패: {persist_err}")
                
                self.orders_today += 1
                stats_store.record_order()
                self._log_trade(sig, status="EXECUTED", result=result)
                logger.info(f"[ORDER] {sig.symbol} {sig.direction.upper()} 실행 완료")
                
                csv_log({
                    "timestamp": datetime.now(timezone(timedelta(hours=9))),
                    "symbol": sig.symbol,
                    "type": "진입",
                    "side": sig.direction,
                    "price": result.get("entry_price", 0),
                    "amount": result.get("amount", 0),
                    "pnl_usdt": 0,
                    "pnl_pct": 0,
                    "exit_type": self.position_exit_profiles.get(sig.symbol, "SL/TP"),
                    "leverage": self.cfg.LEVERAGE,
                    "order_id": result.get("order_id", ""),
                })

                # 진입 성공 텔레그램 알림
                actual_margin = result.get('usdt_margin', margin_usdt)
                send_telegram_alert(
                    f"🟢 *[포지션 진입 완료]*\n"
                    f"종목: {sig.symbol}\n"
                    f"구분: {sig.direction.upper()} 진입\n"
                    f"진입가: {result.get('entry_price', 0)} USDT\n"
                    f"증거금: {actual_margin:.2f} USDT\n"
                    f"레버리지: {self.cfg.LEVERAGE}x\n"
                    f"수량: {result.get('amount', 0)}\n"
                    f"익절 목표: {result.get('tp_price', 0):.6f}\n"
                    f"손절 설정: {result.get('sl_price', 0):.6f}"
                )
            else:
                self.pending_entry_locks.pop(sig.symbol, None)
                self._log_trade(sig, status="FAILED", reason="주문 API 오류")

    async def _risk_check(self, sig: Signal) -> tuple[bool, str]:
        now = datetime.now()
        if self.global_cooldown_until and now < self.global_cooldown_until:
            remaining = (self.global_cooldown_until - now).total_seconds()
            return False, f"글로벌 쿨다운 진행 중 (남은 시간: {remaining:.1f}초)"

        if sig.symbol in self.symbol_cooldown_until:
            until = self.symbol_cooldown_until[sig.symbol]
            if now < until:
                remaining = (until - now).total_seconds()
                return False, f"{sig.symbol} 종목별 쿨다운 진행 중 (남은 시간: {remaining:.1f}초)"
            else:
                self.symbol_cooldown_until.pop(sig.symbol, None)

        if self.daily_pnl_usdt <= -self.cfg.DAILY_LOSS_LIMIT_USDT:
            if not getattr(self, "_daily_loss_alert_sent", False):
                self._daily_loss_alert_sent = True
                send_telegram_alert(
                    f"🚨 *[RISK ALERT]* 일일 손실 한도 초과! 자동매매 신규 진입이 차단됩니다.\n"
                    f"금일 누적 손익: {self.daily_pnl_usdt:.2f} USDT (한도: {self.cfg.DAILY_LOSS_LIMIT_USDT} USDT)"
                )
            return False, f"일일 손실 한도 초과: {self.daily_pnl_usdt:.2f} USDT"

        balance = await self.client.get_balance()
        self._last_risk_balance = balance
        total = balance.get("total", 0)
        if total < self.cfg.MIN_REQUIRED_BALANCE_USDT:
            return False, f"잔고 부족 (< {self.cfg.MIN_REQUIRED_BALANCE_USDT} USDT)"

        try:
            _stats = stats_store.load_stats()
            seed_money = _stats.get("seed_money", 0)
            if seed_money > 0:
                drawdown_pct = (seed_money - total) / seed_money
                if drawdown_pct >= self.cfg.MAX_DRAWDOWN_PCT:
                    return False, f"최대 낙폭 초과: {drawdown_pct*100:.1f}%"
        except Exception as e:
            logger.warning(f"[RISK] MDD 체크 중 예외: {e}")

        required_strength = 90 if sig.strategy_type == "Mean Reversion" else 100
        if sig.strength < required_strength:
            return False, f"신호 강도 부족: {sig.strength}% (필요 강도: {required_strength}%)"

        free = balance.get("free", 0)
        # [v2.15.0] 가용 증거금 평가 기준 정렬 (Compounding Margin alignment)
        if getattr(self.cfg, "USE_AUTO_COMPOUND", False):
            compound_pct = float(getattr(self.cfg, "AUTO_COMPOUND_PCT", 18.0))
            required_margin = round(total * (compound_pct / 100.0), 2)
        else:
            required_margin = self.cfg.MARGIN_USDT

        if free < required_margin:
            return False, f"가용 증거금 부족: {free:.2f} < {required_margin:.2f} (복리 계산 기준)"

        return True, "OK"

    def _reset_daily_if_needed(self):
        today = (datetime.utcnow() + timedelta(hours=9)).date()
        if today != self._today:
            self.daily_pnl_usdt = 0.0
            self.orders_today = 0
            self._daily_loss_alert_sent = False
            self._today = today
            _s = stats_store.load_stats()
            _s["orders_today"] = 0
            _s["daily_pnl_usdt"] = 0.0
            stats_store.save_stats(_s)

    def _log_trade(self, sig: Signal, status: str, reason: str = "", result: Optional[Dict] = None):
        entry = {
            "timestamp": datetime.utcnow() + timedelta(hours=9),
            "symbol": sig.symbol,
            "direction": sig.direction,
            "strength": sig.strength,
            "status": status,
            "reason": reason,
            "entry_price": result.get("entry_price", 0) if result else 0,
            "sl_price": result.get("sl_price", 0) if result else 0,
            "tp_price": result.get("tp_price", 0) if result else 0,
        }
        self.trade_log.append(entry)
        if len(self.trade_log) > 500:
            self.trade_log = self.trade_log[-500:]

    async def get_trade_log(self) -> List[Dict]:
        async with self.lock:
            return list(reversed(self.trade_log))
