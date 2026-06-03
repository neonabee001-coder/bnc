"""
AI QUANTUM — Binance Auto-Trading System
핵심 설정 파라미터 (하드코딩 제거 및 JSON 연동판)
"""
from dataclasses import dataclass, field, asdict
from typing import List
import json
import os
import logging

logger = logging.getLogger(__name__)

CONFIG_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.json")

@dataclass
class TradingConfig:
    # ── 거래소 ──────────────────────────────────────────
    EXCHANGE_ID: str = "binance"
    BASE_URL: str = "https://fapi.binance.com"

    # ── 포지션 설정 ──────────────────────────────────────
    LEVERAGE: int = 10
    MARGIN_MODE: str = "isolated"
    MARGIN_USDT: float = 5.0
    USE_AUTO_COMPOUND: bool = False
    AUTO_COMPOUND_PCT: float = 18.0
    MAX_POSITIONS: int = 5
    MAX_HOLDING_HOURS: float = 2.0
    ALLOW_LONG: bool = True
    ALLOW_SHORT: bool = True

    # ── 전략 필터 모드 ──────────────────────────────────
    USE_EMA200_FILTER: bool = True
    USE_RSI_FILTER: bool = True
    USE_VOL_FILTER: bool = True
    VOL_MA_PERIOD: int = 20
    VOL_SURGE_MULT: float = 1.2
    SHORT_VOL_SURGE_MULT: float = 0.8
    USE_ADX_FILTER: bool = True
    ADX_PERIOD: int = 14
    REGIME_ADX_THRESHOLD: float = 20.0

    # ── 손익 설정 ──────────────────────────────────────
    STOP_LOSS_PCT: float = 0.01
    TAKE_PROFIT_PCT: float = 0.015
    MR_TAKE_PROFIT_PCT: float = 0.01    # 역추세 익절 1.0%
    MR_STOP_LOSS_PCT: float = 0.02      # 역추세 손절 2.0%
    USE_TRAILING_STOP: bool = True
    TRAILING_ACTIVATE_PCT: float = 0.015
    TRAILING_CALLBACK_PCT: float = 0.006
    AUTO_TUNE_SL_TP: bool = False
    USE_DYNAMIC_SLTP: bool = True
    ATR_SL_MULT: float = 1.5
    ATR_TP_MULT: float = 2.0

    # ── 리스크 한도 ────────────────────────────────────
    MAX_DRAWDOWN_PCT: float = 0.1
    DAILY_LOSS_LIMIT_USDT: float = 7.0
    DAILY_PROFIT_LIMIT_USDT: float = 0.8
    MIN_REQUIRED_BALANCE_USDT: float = 1.0

    # ── 포지션 로테이션 ────────────────────────────────
    ROTATION_ENABLED: bool = False
    ROTATION_MIN_SIGNALS: int = 3
    ROTATION_STALE_HOURS: float = 1.5
    ROTATION_FLOW_CHECK: str = "momentum"

    # ── 스캐너 설정 ────────────────────────────────────
    SCAN_INTERVAL_SEC: int = 10
    MIN_VOLUME_USDT: float = 5000000.0
    MAX_SPREAD_PCT: float = 0.3
    SCAN_TOP_N: int = 25
    QUOTE_CURRENCY: str = "USDT"
    MARKET_TYPE: str = "swap"

    # ── 지표 파라미터 ──────────────────────────────────
    EMA_PERIOD: int = 139
    BB_PERIOD: int = 20
    BB_STD: float = 2.5
    TTM_KC_MULT: float = 1.5
    SQUEEZE_LOOKBACK: int = 12
    MACD_FAST: int = 12
    MACD_SLOW: int = 26
    MACD_SIGNAL: int = 9
    SSL_PERIOD: int = 10
    TIMEFRAME: str = "15m"
    RSI_PERIOD: int = 13
    RSI_OVERBOUGHT: float = 75.0
    RSI_OVERSOLD: float = 25.0
    MOMENTUM_WINDOW: int = 3
    TTM_MOM_PERIOD: int = 20

    # ── 백테스트 설정 ──────────────────────────────────
    BT_COMMISSION: float = 0.0005
    BT_SLIPPAGE: float = 0.0003

    # ── 기타 ──────────────────────────────────────────
    TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    TELEGRAM_CHAT_ID: str = os.getenv("TELEGRAM_CHAT_ID", "")
    AUTO_TRADING: bool = True

    def copy(self):
        """현재 인스턴스의 얕은 복사본(Shallow Copy)을 반환합니다."""
        import copy
        return copy.copy(self)

    def save_settings(self):
        """현재 인스턴스의 설정값을 config.json에 영구 저장합니다."""
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(asdict(self), f, indent=4, ensure_ascii=False)
        except Exception as e:
            logger.error(f"설정 파일 저장 실패: {e}")
            print(f"Error saving config: {e}")

    @classmethod
    def load_settings(cls):
        inst = cls()
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                for k, v in data.items():
                    if hasattr(inst, k):
                        setattr(inst, k, v)
            except Exception as e:
                logger.error(f"설정 파일 읽기 실패, 초기값 사용: {e}")
                print(f"Error loading config, using defaults: {e}")
        else:
            logger.warning("config.json 파일이 존재하지 않습니다. 초기값으로 시작합니다.")
            inst.save_settings()
        return inst

    def reset_to_defaults(self):
        """모든 설정을 기본값으로 되돌리고 저장합니다."""
        defaults = TradingConfig()
        for k, v in asdict(defaults).items():
            setattr(self, k, v)
        self.save_settings()
        logger.info("[CONFIG] 모든 설정이 초기 기본값으로 리셋되었습니다.")

# ── 전역 설정 인스턴스 ────────────────────────────────
CFG = TradingConfig.load_settings()
