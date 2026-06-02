import logging
import asyncio
from typing import List, Dict
from core.alert import send_telegram_alert

logger = logging.getLogger(__name__)

class TrailingStopManager:
    def __init__(self, engine):
        self.engine = engine

    async def _handle_trailing_fail_safe(self, symbol: str, side: str, entry_price: float) -> bool:
        """
        트레일링 청산 3회 실패 시 fail-safe:
        1) 긴급 알림
        2) 보호주문 점검/재설정 시도
        3) 보호 복구 실패 시 자동매매 중지
        """
        send_telegram_alert(
            f"⚠️ *[TRAILING FAIL-SAFE]*\n"
            f"종목: {symbol}\n"
            f"방향: {side}\n"
            f"상태: 트레일링 청산 3회 실패\n"
            f"조치: TP/SL 보호주문 점검/재설정 시도"
        )

        protect_ok = False
        try:
            if hasattr(self.engine.client, "cancel_algo_orders"):
                await self.engine._maybe_await(self.engine.client.cancel_algo_orders(symbol))
        except Exception as ce:
            logger.warning(f"[TRAILING FAIL-SAFE] {symbol} 기존 알고주문 취소 실패: {ce}")

        try:
            if hasattr(self.engine.client, "rearm_position_protection"):
                protect_ok = await self.engine._maybe_await(
                    self.engine.client.rearm_position_protection(symbol, side, entry_price)
                )
        except Exception as pe:
            logger.error(f"[TRAILING FAIL-SAFE] {symbol} 보호주문 재설정 예외: {pe}")
            protect_ok = False

        if protect_ok:
            send_telegram_alert(
                f"✅ *[TRAILING FAIL-SAFE]*\n"
                f"종목: {symbol}\n"
                f"결과: TP/SL 보호주문 재설정 성공\n"
                f"자동매매: 계속 유지"
            )
            return True

        send_telegram_alert(
            f"🚨 *[TRAILING FAIL-SAFE CRITICAL]*\n"
            f"종목: {symbol}\n"
            f"결과: 보호주문 재설정 실패\n"
            f"조치: 자동매매 중지"
        )
        if self.engine.trader:
            self.engine.trader.disable()
        return False

    async def check_async(self, raw_positions: List[Dict]):
        if not getattr(self.engine.cfg, "USE_TRAILING_STOP", False):
            return

        activate_pct_default = getattr(self.engine.cfg, "TRAILING_ACTIVATE_PCT", 0.015)
        callback_pct = getattr(self.engine.cfg, "TRAILING_CALLBACK_PCT", 0.003)

        current_symbols = {p["symbol"] for p in raw_positions}
        state_changed = False
        for sym in list(self.engine._trailing_highs.keys()):
            if sym not in current_symbols:
                self.engine._trailing_highs.pop(sym, None)
                state_changed = True
        for sym in list(self.engine._trailing_lows.keys()):
            if sym not in current_symbols:
                self.engine._trailing_lows.pop(sym, None)
                state_changed = True

        for p in raw_positions:
            sym = p["symbol"]
            side = p["side"]
            
            # 역추세 단타 전략은 트레일링 스톱 추적 스킵 (고정 TP/SL로 청산 대기)
            if self.engine.trader and getattr(self.engine.trader, 'position_strategies', {}).get(sym) == "Mean Reversion":
                continue

            if self.engine.trader and hasattr(self.engine.trader, 'position_atr_activations'):
                activate_pct = self.engine.trader.position_atr_activations.get(sym, activate_pct_default)
            else:
                activate_pct = activate_pct_default

            entry_price = float(p.get("entry_price", 0.0))
            mark_price = float(p.get("mark_price", 0.0))
            if entry_price <= 0 or mark_price <= 0:
                continue

            raw_move = (mark_price - entry_price) / entry_price
            if side == "short":
                raw_move = -raw_move

            if side == "long":
                if sym not in self.engine._trailing_highs:
                    self.engine._trailing_highs[sym] = mark_price
                    state_changed = True
                else:
                    if mark_price > self.engine._trailing_highs[sym]:
                        self.engine._trailing_highs[sym] = mark_price
                        state_changed = True

                highest = self.engine._trailing_highs[sym]
                highest_move = (highest - entry_price) / entry_price
                if highest_move >= activate_pct:
                    trigger_price = highest * (1 - callback_pct)
                    if mark_price <= trigger_price:
                        logger.warning(f"[TRAILING STOP] {sym} 롱 청산 발동! (최고수익률 {highest_move*100:.2f}%, 고점 {highest}, 현재 {mark_price} <= 트리거 {trigger_price})")

                        success = False
                        for retry in range(3):
                            success = await self.engine._maybe_await(self.engine.client.close_position(sym, side))
                            if success:
                                break
                            logger.warning(f"[TRAILING STOP RETRY] {sym} 롱 청산 시도 {retry+1}/3 실패")
                            await asyncio.sleep(3.0)

                        if success:
                            self.engine._ts_triggered.add(sym)
                            self.engine._trailing_highs.pop(sym, None)
                            state_changed = True
                            if self.engine.trader:
                                self.engine.trader.trigger_symbol_cooldown(sym, 60)
                        else:
                            await self._handle_trailing_fail_safe(sym, side, entry_price)

            elif side == "short":
                if sym not in self.engine._trailing_lows:
                    self.engine._trailing_lows[sym] = mark_price
                    state_changed = True
                else:
                    if mark_price < self.engine._trailing_lows[sym]:
                        self.engine._trailing_lows[sym] = mark_price
                        state_changed = True

                lowest = self.engine._trailing_lows[sym]
                lowest_move = (entry_price - lowest) / entry_price
                if lowest_move >= activate_pct:
                    trigger_price = lowest * (1 + callback_pct)
                    if mark_price >= trigger_price:
                        logger.warning(f"[TRAILING STOP] {sym} 숏 청산 발동! (최저수익률 {lowest_move*100:.2f}%, 저점 {lowest}, 현재 {mark_price} >= 트리거 {trigger_price})")

                        success = False
                        for retry in range(3):
                            success = await self.engine._maybe_await(self.engine.client.close_position(sym, side))
                            if success:
                                break
                            logger.warning(f"[TRAILING STOP RETRY] {sym} 숏 청산 시도 {retry+1}/3 실패")
                            await asyncio.sleep(3.0)

                        if success:
                            self.engine._ts_triggered.add(sym)
                            self.engine._trailing_lows.pop(sym, None)
                            state_changed = True
                            if self.engine.trader:
                                self.engine.trader.trigger_symbol_cooldown(sym, 60)
                        else:
                            await self._handle_trailing_fail_safe(sym, side, entry_price)

        if state_changed:
            self.engine.save_engine_states()
