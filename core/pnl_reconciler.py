import logging
import time
import asyncio
import inspect
from datetime import datetime, timezone, timedelta
from typing import Optional, List, Dict
import core.stats as stats_store
from core.logger import log_trade as csv_log
from core.alert import send_telegram_alert
from core.history_helper import (
    compact_local_trade_history,
    get_position_direction,
    load_local_trade_history,
    _normalize_id,
    _trade_dedupe_key,
)

logger = logging.getLogger(__name__)

class PnLReconciler:
    def __init__(self, engine):
        self.engine = engine

    async def sync_trades_async(self) -> int:
        if not self.engine.client:
            return 0

        removed = 0
        try:
            removed = compact_local_trade_history()
            if removed:
                logger.info(f"로컬 CSV 중복 거래 {removed}건 정리 완료")
        except Exception as e:
            logger.error(f"로컬 CSV 중복 정리 실패: {e}")

        local_trades = load_local_trade_history()
        logged_keys = {_trade_dedupe_key(t) for t in local_trades}
        lots = self.engine._remaining_lots(local_trades)
        target_symbols = {t["symbol"] for t in local_trades[-80:]}

        try:
            positions = await self.engine._maybe_await(self.engine.client.get_positions())
            for p in positions:
                target_symbols.add(p["symbol"])
        except Exception as e:
            logger.error(f"동기화 대상 포지션 조회 실패: {e}")

        if not target_symbols:
            return removed

        exchange_trades = []
        for symbol in sorted(target_symbols):
            try:
                trades = await self.engine._maybe_await(self.engine.client.get_trade_history(symbol=symbol, limit=1000))
                exchange_trades.extend(trades or [])
                await asyncio.sleep(0.05)
            except Exception as e:
                logger.error(f"{symbol} 거래소 체결 이력 조회 실패: {e}")

        new_count = 0
        for trade in sorted(exchange_trades, key=lambda x: x.get("timestamp")):
            key = self.engine._exchange_trade_key(trade)
            if key in logged_keys:
                continue

            category = self.engine._infer_trade_category(trade, lots)
            leverage = self.engine.cfg.LEVERAGE
            entry_price = None
            if category == "청산":
                for local in reversed(local_trades):
                    if local["symbol"] == trade["symbol"] and local["category"] in ("진입", "*진입"):
                        leverage = local.get("leverage") or leverage
                        entry_price = local.get("price")
                        break

            pnl = float(trade.get("pnl") or 0.0)
            cost = float(trade.get("cost") or 0.0)
            pnl_pct = float(trade.get("pnl_pct") or 0.0)
            if category == "청산" and pnl != 0:
                amount = float(trade.get("amount", 0) or 0)
                if entry_price and float(entry_price) > 0 and leverage and cost > 0 and amount > 0:
                    exit_price = float(trade.get("price", 0) or 0)
                    contract_size = 1.0
                    if self.engine.client._markets and trade["symbol"] in self.engine.client._markets:
                        contract_size = float(self.engine.client._markets[trade["symbol"]].get('contractSize', 1.0))
                    elif exit_price > 0:
                        contract_size = cost / (exit_price * amount)
                    
                    margin_est = (float(entry_price) * amount * contract_size) / float(leverage)
                else:
                    margin_est = cost / float(leverage) if leverage else 0
                
                if margin_est > 0:
                    pnl_pct = (pnl / margin_est) * 100

            is_ts_val = "✅" if trade["symbol"] in self.engine._ts_triggered else ""
            exit_type = self.engine._infer_exit_type(trade["symbol"], bool(is_ts_val), local_trades)
            if trade["symbol"] in self.engine._ts_triggered:
                self.engine._ts_triggered.discard(trade["symbol"])

            csv_log({
                "timestamp": trade["timestamp"],
                "symbol": trade["symbol"],
                "type": category,
                "side": trade.get("side", ""),
                "price": trade.get("price", 0),
                "amount": trade.get("amount", 0),
                "pnl_usdt": pnl,
                "pnl_pct": pnl_pct,
                "is_ts": is_ts_val,
                "exit_type": exit_type,
                "leverage": leverage,
                "order_id": _normalize_id(trade.get("order_id") or trade.get("order")),
                "trade_id": _normalize_id(trade.get("trade_id") or trade.get("id")),
            })

            logged_keys.add(key)
            local_record = {
                "timestamp": trade["timestamp"],
                "symbol": trade["symbol"],
                "category": category,
                "side": trade.get("side", ""),
                "price": float(trade.get("price") or 0),
                "amount": float(trade.get("amount") or 0),
                "pnl": pnl,
                "pnl_pct": pnl_pct,
                "exit_type": exit_type,
                "leverage": leverage,
                "order_id": _normalize_id(trade.get("order_id") or trade.get("order")),
                "trade_id": _normalize_id(trade.get("trade_id") or trade.get("id")),
            }
            local_trades.append(local_record)
            self.engine._apply_trade_to_lots(local_record, category, lots)
            new_count += 1

            if category == "청산":
                stats_store.record_result(pnl)
                trade_ts = trade.get("timestamp")
                if trade_ts:
                    if isinstance(trade_ts, datetime):
                        trade_date = trade_ts.date()
                    else:
                        trade_sec = trade_ts / 1000.0 if trade_ts > 10000000000 else trade_ts
                        trade_dt = datetime.fromtimestamp(trade_sec, timezone.utc) + timedelta(hours=9)
                        trade_date = trade_dt.date()
                    
                    today_kst = (datetime.utcnow() + timedelta(hours=9)).date()
                    if trade_date == today_kst and self.engine.trader:
                        self.engine.trader.daily_pnl_usdt = round(self.engine.trader.daily_pnl_usdt + pnl, 4)

        if new_count:
            logger.info(f"로컬 CSV에 {new_count}개의 새로운 거래 내역을 추가 동기화했습니다.")
        return removed + new_count

    async def reconcile_daily_pnl_async(self):
        if not self.engine.client or not self.engine.trader:
            return
        try:
            logger.info("[RECONCILER] 당일 청산 PnL 복구 시작...")
            today_kst = (datetime.utcnow() + timedelta(hours=9)).date()
            local_trades = load_local_trade_history()
            daily_pnl = 0.0
            
            for t in local_trades:
                ts = t.get("timestamp")
                if isinstance(ts, str):
                    try:
                        dt = datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")
                        trade_date = dt.date()
                    except ValueError:
                        continue
                elif isinstance(ts, datetime):
                    trade_date = ts.date()
                else:
                    continue
                    
                if trade_date == today_kst and t.get("category") in ("청산", "청산(로테이션)"):
                    daily_pnl += float(t.get("pnl") or t.get("pnl_usdt") or 0.0)
            
            self.engine.trader.daily_pnl_usdt = round(daily_pnl, 4)
            logger.info(f"[RECONCILER] 당일 청산 PnL 복구 완료: {self.engine.trader.daily_pnl_usdt:.4f} USDT")
        except Exception as e:
            logger.error(f"[RECONCILER] PnL 복구 실패: {e}")
