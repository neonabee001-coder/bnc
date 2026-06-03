"""
Binance Exchange 연동 모듈 (비동기 엔터프라이즈 버전)
ccxt.async_support 라이브러리 기반 Binance Futures API 래퍼
"""
import ccxt.async_support as ccxt_async
import ccxt
import pandas as pd
import asyncio
import logging
from typing import Optional, Dict, List, Tuple
from core.config import CFG

logger = logging.getLogger(__name__)

EXCLUDED_USDT_SWAP_SYMBOLS = set()

__all__ = ["BinanceClient", "MexcClient", "EXCLUDED_USDT_SWAP_SYMBOLS"]

class BinanceClient:
    """Binance Futures API 클라이언트 (비동기)"""

    def __init__(self, api_key: str, secret_key: str, passphrase: Optional[str] = None):
        self.exchange = ccxt_async.binance({
            "apiKey": api_key,
            "secret": secret_key,
            "options": {
                "defaultType": "swap",
                "adjustForTimeDifference": True,
                "recvWindow": 60000,
            },
            "enableRateLimit": True,
            "rateLimit": 200,
        })
        self._markets: Dict = {}
        self._symbol_map: Dict[str, str] = {}

    async def close(self):
        """비동기 세션 종료"""
        if self.exchange:
            await self.exchange.close()

    async def _execute_with_retry(self, func, *args, max_retries=3, initial_delay=1.0, **kwargs):
        """지수 백오프 기반 비동기 재시도 (서킷 브레이커 대체용 기본 뼈대)"""
        delay = initial_delay
        for attempt in range(max_retries):
            try:
                import inspect
                result = func(*args, **kwargs)
                if inspect.iscoroutine(result):
                    return await result
                return result
            except (ccxt.RateLimitExceeded, ccxt.DDoSProtection) as e:
                logger.warning(f"[API RateLimit] {func.__name__} API 제한 감지. {attempt + 1}/{max_retries}. {delay}초 대기... 오류: {e}")
                await asyncio.sleep(delay)
                delay *= 2.0
            except (ccxt.NetworkError, ccxt.RequestTimeout) as e:
                logger.warning(f"[API NetworkError] {func.__name__} 네트워크 오류 감지. {attempt + 1}/{max_retries}. {delay}초 대기... 오류: {e}")
                await asyncio.sleep(delay)
                delay *= 1.5
            except ccxt.ExchangeError as e:
                err_msg = str(e)
                if "timestamp" in err_msg.lower() or "signature" in err_msg.lower():
                    logger.warning(f"[Time Sync Error] {func.__name__} 시간 비동기화 감지. {attempt + 1}/{max_retries}. 1초 대기...")
                    try:
                        await self.exchange.load_time_difference()
                    except Exception as te:
                        logger.error(f"시간 차이 재계산 실패: {te}")
                    await asyncio.sleep(1.0)
                    continue
                raise e
        result = func(*args, **kwargs)
        import inspect
        if inspect.iscoroutine(result):
            return await result
        return result

    async def load_markets(self) -> bool:
        try:
            self._markets = await self._execute_with_retry(self.exchange.load_markets)
            self._symbol_map = {}
            for official_sym in self._markets.keys():
                self._symbol_map[official_sym.upper()] = official_sym
                if ":" in official_sym:
                    self._symbol_map[official_sym.split(":")[0].upper()] = official_sym
                no_slash = official_sym.replace("/", "")
                if ":" in no_slash:
                    no_slash_no_colon = no_slash.split(":")[0]
                    self._symbol_map[no_slash_no_colon.upper()] = official_sym
                else:
                    self._symbol_map[no_slash.upper()] = official_sym
            logger.info(f"마켓 로드 완료: {len(self._markets)}개 종목")
            return True
        except Exception as e:
            logger.error(f"마켓 로드 실패: {e}")
            return False

    async def get_balance(self) -> Dict:
        try:
            bal = await self._execute_with_retry(self.exchange.fetch_balance)
            usdt = bal.get("USDT", {})
            return {
                "total": round(usdt.get("total", 0) or 0, 4),
                "free": round(usdt.get("free", 0) or 0, 4),
                "used": round(usdt.get("used", 0) or 0, 4),
                "pnl": round(usdt.get("info", {}).get("unrealizedPnl", 0) or 0, 4)
            }
        except Exception as e:
            logger.error(f"잔고 조회 실패: {e}")
            raise e

    async def get_positions(self) -> List[Dict]:
        try:
            positions = await self._execute_with_retry(self.exchange.fetch_positions)
            active = []
            for p in positions:
                info = p.get("info") or {}
                signed_amount = None
                for raw_signed in (info.get("positionAmt"), info.get("pos"), p.get("amount"), info.get("position")):
                    try:
                        if raw_signed is not None and str(raw_signed) != "":
                            signed_amount = float(raw_signed)
                            break
                    except (TypeError, ValueError):
                        continue

                contracts = abs(float(p.get("contracts") or p.get("size") or signed_amount or p.get("amount") or 0))
                if contracts > 0:
                    entry = p.get("entryPrice") or 0
                    current = p.get("markPrice") or p.get("lastPrice") or 0
                    side = p.get("side")
                    position_side = str(info.get("positionSide") or info.get("positionType") or "").upper()
                    if not side or str(side).lower() == "both":
                        if position_side in ("LONG", "SHORT", "1", "2"):
                            if position_side == "1" or position_side == "LONG": side = "long"
                            else: side = "short"
                        elif signed_amount is not None and abs(signed_amount) > 0:
                            side = "long" if signed_amount > 0 else "short"
                        else:
                            raw_amt = p.get("contracts") or p.get("amount") or 0
                            side = "long" if float(raw_amt) > 0 else "short"
                    side = str(side).lower()
                    if side in ("buy", "long"):
                        side = "long"
                    elif side in ("sell", "short"):
                        side = "short"
                    elif side in ("both",):
                        side = "both"
                    
                    lev = float(p.get("leverage") or CFG.LEVERAGE)
                    if entry and current:
                        raw = (float(current) - float(entry)) / float(entry)
                        pct = raw * lev if side == "long" else -raw * lev
                    else:
                        pct = 0.0
                    market = self._markets.get(p.get("symbol", ""), {})
                    contract_size = market.get("contractSize", 1.0) or 1.0
                    coins = float(contracts) * contract_size
                    entry_val = float(entry) * coins
                    
                    active.append({
                        "symbol": p.get("symbol", ""),
                        "side": side,
                        "size": float(contracts),
                        "coins": coins,
                        "entry_price": float(entry),
                        "mark_price": float(current),
                        "pnl_pct": round(pct * 100, 2),
                        "pnl_usdt": round(float(p.get("unrealizedPnl", 0) or 0), 4),
                        "leverage": p.get("leverage") or CFG.LEVERAGE,
                        "margin": round(float(p.get("info", {}).get("isolatedWallet", p.get("initialMargin", 0)) or 0), 4),
                        "timestamp": p.get("timestamp"),
                        "amount_usdt": round(entry_val, 2),
                        "position_side": position_side,
                    })
            return active
        except Exception as e:
            logger.error(f"포지션 조회 실패: {e}")
            raise e

    async def get_open_orders(self) -> List[Dict]:
        try:
            orders = await self._execute_with_retry(self.exchange.fetch_open_orders)
            return [
                {
                    "id": o["id"],
                    "symbol": o["symbol"],
                    "side": o["side"],
                    "type": o["type"],
                    "price": o.get("price"),
                    "amount": o.get("amount"),
                    "status": o.get("status"),
                }
                for o in orders
            ]
        except Exception as e:
            logger.error(f"미체결 주문 조회 실패: {e}")
            return []

    async def get_trade_history(self, symbol: Optional[str] = None, limit: int = 50) -> List[Dict]:
        if symbol is None:
            return []
        try:
            trades = await self._execute_with_retry(self.exchange.fetch_my_trades, symbol=symbol, limit=limit)
            result = []
            for t in trades:
                info = t.get("info", {})
                side = t.get("side", "").lower()
                position_side = str(info.get("positionSide", info.get("positionType", ""))).upper()
                pnl = float(info.get("realizedPnl", info.get("realizedProfit", 0)) or 0)
                reduce_only_raw = info.get("reduceOnly", False)
                reduce_only = str(reduce_only_raw).lower() == "true" if isinstance(reduce_only_raw, str) else bool(reduce_only_raw)
                
                is_exit = False
                if position_side == "LONG" and side == "sell":
                    is_exit = True
                elif position_side == "SHORT" and side == "buy":
                    is_exit = True
                elif reduce_only or pnl != 0:
                    is_exit = True
                    
                category = "청산" if is_exit else "진입"
                
                cost = float(t.get("cost", 0) or 0)
                pnl_pct = 0.0
                if category == "청산" and pnl != 0 and cost > 0:
                    margin_est = cost / CFG.LEVERAGE
                    if margin_est > 0:
                        pnl_pct = (pnl / margin_est) * 100
                result.append({
                    "id": t.get("id"),
                    "timestamp": pd.to_datetime(t["timestamp"], unit="ms") + pd.Timedelta(hours=9),
                    "symbol": t["symbol"],
                    "category": category,
                    "side": side,
                    "price": round(t.get("price", 0), 6),
                    "amount": t.get("amount", 0),
                    "cost": round(cost, 4),
                    "pnl": round(pnl, 4),
                    "pnl_pct": round(pnl_pct, 2),
                    "fee": round((t.get("fee") or {}).get("cost", 0), 6),
                    "order_id": t.get("order"),
                    "trade_id": t.get("id"),
                    "reduce_only": reduce_only,
                    "position_side": info.get("positionSide", info.get("positionType", "")),
                })
            return result
        except Exception as e:
            logger.error(f"거래 이력 조회 실패: {e}")
            return []

    async def get_closed_positions_pnl(self, limit=20) -> List[Dict]:
        try:
            trades = await self._execute_with_retry(self.exchange.fetch_my_trades, limit=limit)
            res = []
            for t in trades:
                info = t.get("info", {})
                pnl = float(info.get("realizedPnl", info.get("realizedProfit", 0)) or 0)
                if pnl != 0:
                    res.append({
                        'symbol': t.get('symbol', ''), 
                        'pnl_usdt': pnl
                    })
            return res
        except Exception as e:
            logger.error(f'closed pnl error: {e}')
            return []

    async def get_ohlcv(self, symbol: str, timeframe: Optional[str] = None, limit: int = 300) -> pd.DataFrame:
        if timeframe is None:
            timeframe = CFG.TIMEFRAME
        try:
            if limit <= 300:
                raw = await self._execute_with_retry(self.exchange.fetch_ohlcv, symbol, timeframe=timeframe, limit=limit)
            else:
                tf_ms = self.exchange.parse_timeframe(timeframe) * 1000
                since = self.exchange.milliseconds() - (limit * tf_ms)
                raw = []
                while len(raw) < limit:
                    fetch_limit = min(300, limit - len(raw))
                    chunk = await self._execute_with_retry(self.exchange.fetch_ohlcv, symbol, timeframe=timeframe, since=since, limit=fetch_limit)
                    if not chunk:
                        break
                    raw.extend(chunk)
                    since = chunk[-1][0] + tf_ms
                    await asyncio.sleep(0.1)
            df = pd.DataFrame(raw, columns=["timestamp", "open", "high", "low", "close", "volume"])
            df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
            df = df.set_index("timestamp").sort_index()
            return df.astype(float)
        except Exception as e:
            logger.error(f"OHLCV 조회 실패 ({symbol}): {e}")
            return pd.DataFrame()

    async def get_tickers(self) -> Dict[str, Dict]:
        try:
            raw_tickers = await self._execute_with_retry(self.exchange.fetch_tickers)
            tickers = {}
            for sym, t in raw_tickers.items():
                last_price = t.get("last", 0) or 0
                usdt_vol = t.get("quoteVolume")
                if not usdt_vol:
                    base_vol = t.get("baseVolume", 0) or 0
                    usdt_vol = base_vol * last_price if base_vol and last_price else 0
                
                official_sym = self._symbol_map.get(sym.upper(), sym)
                tickers[official_sym] = {
                    "symbol": official_sym,
                    "last": last_price,
                    "bid": t.get("bid", 0) or 0,
                    "ask": t.get("ask", 0) or 0,
                    "volume": usdt_vol,
                    "change_pct": round(t.get("percentage", 0) or 0, 2),
                }
            return tickers
        except Exception as e:
            logger.error(f"Tickers 일괄 조회 실패: {e}")
            return {}

    async def get_ticker(self, symbol: str) -> Dict:
        try:
            t = await self._execute_with_retry(self.exchange.fetch_ticker, symbol)
            last_price = t.get("last", 0)
            usdt_vol = t.get("quoteVolume")
            if not usdt_vol:
                base_vol = t.get("baseVolume", 0)
                usdt_vol = base_vol * last_price if base_vol and last_price else 0

            return {
                "symbol": symbol,
                "last": last_price,
                "bid": t.get("bid", 0),
                "ask": t.get("ask", 0),
                "volume": usdt_vol,
                "change_pct": round(t.get("percentage", 0) or 0, 2),
            }
        except Exception as e:
            logger.error(f"Ticker 조회 실패 ({symbol}): {e}")
            return {}

    def get_all_usdt_swap_symbols(self) -> List[str]:
        symbols = []
        for sym, mkt in self._markets.items():
            if sym in EXCLUDED_USDT_SWAP_SYMBOLS:
                continue
            if mkt.get("quote") == "USDT" and mkt.get("type") == "swap" and mkt.get("active", False):
                symbols.append(sym)
        return sorted(symbols)

    async def set_margin_mode(self, symbol: str, margin_mode: str = "isolated") -> bool:
        try:
            await self.exchange.set_margin_mode(margin_mode.upper(), symbol)
            logger.info(f"마진 모드 설정 완료: {symbol} {margin_mode}")
            return True
        except Exception as e:
            logger.debug(f"마진 모드 설정 무시/실패 ({symbol}): {e}")
            return False

    async def set_leverage(self, symbol: str, leverage: int) -> bool:
        try:
            await self.exchange.set_leverage(leverage, symbol)
            logger.info(f"레버리지 설정 완료: {symbol} {leverage}x")
            return True
        except Exception as e:
            logger.error(f"레버리지 설정 실패 ({symbol}): {e}")
            return False

    def get_market_max_leverage(self, symbol: str) -> int:
        try:
            market = self._markets.get(symbol, {})
            limits = market.get("limits", {})
            leverage = limits.get("leverage", {})
            max_lvl = leverage.get("max")
            if max_lvl is not None:
                return int(max_lvl)
            if "BTC" in symbol or "ETH" in symbol:
                return 100
            return 20
        except Exception:
            return 20

    async def cancel_algo_orders(self, symbol: str) -> bool:
        try:
            for attempt in range(3):
                try:
                    await self._execute_with_retry(self.exchange.cancel_all_orders, symbol, max_retries=1)
                    logger.info(f"보호/미체결 주문 취소 완료: {symbol}")
                    return True
                except Exception as cancel_error:
                    logger.warning(f"보호/미체결 주문 취소 재시도 {attempt + 1}/3 실패 ({symbol}): {cancel_error}")
                    if attempt < 2:
                        await asyncio.sleep(0.5)
            return False
        except Exception as e:
            logger.error(f"보호/미체결 주문 취소 실패 ({symbol}): {e}")
            return False

    async def cancel_all_orders(self, symbol: str) -> bool:
        try:
            await self._execute_with_retry(self.exchange.cancel_all_orders, symbol, max_retries=1)
            logger.info(f"모든 주문 취소 완료: {symbol}")
            return True
        except Exception as e:
            logger.error(f"주문 취소 실패 ({symbol}): {e}")
            return False

    async def place_order(self, symbol: str, side: str, margin_usdt: float, stop_loss_pct: float = CFG.STOP_LOSS_PCT, take_profit_pct: float = CFG.TAKE_PROFIT_PCT) -> Optional[Dict]:
        try:
            policy_max = self.get_market_max_leverage(symbol)
            applied_leverage = min(CFG.LEVERAGE, policy_max)
            await self.set_margin_mode(symbol, CFG.MARGIN_MODE)
            lev_ok = await self.set_leverage(symbol, applied_leverage)
            if not lev_ok:
                return None

            ticker = await self.get_ticker(symbol)
            price = ticker.get("last", 0)
            if not price:
                raise ValueError("현재가 조회 실패")

            market = self._markets.get(symbol, {})
            contract_size = market.get("contractSize", 1.0) or 1.0
            notional = margin_usdt * applied_leverage
            exact_amount = notional / (price * contract_size)

            amount_step = market.get("precision", {}).get("amount")
            if amount_step:
                rounded_amount = round(exact_amount / amount_step) * amount_step
                amount_str = self.exchange.amount_to_precision(symbol, rounded_amount)
            else:
                amount_str = self.exchange.amount_to_precision(symbol, exact_amount)
            
            amount_float = float(amount_str)
            actual_notional = amount_float * price * contract_size
            actual_margin = actual_notional / applied_leverage if applied_leverage > 0 else margin_usdt

            order = await self.exchange.create_order(symbol=symbol, type="market", side=side, amount=amount_float)
            entry_price = float(order.get("average") or order.get("price") or price)

            if side == "buy":
                sl_price = entry_price * (1 - stop_loss_pct)
                tp_price = entry_price * (1 + take_profit_pct)
                close_side = "sell"
                pos_side = "long"
            else:
                sl_price = entry_price * (1 + stop_loss_pct)
                tp_price = entry_price * (1 - take_profit_pct)
                close_side = "buy"
                pos_side = "short"

            sl_price = float(self.exchange.price_to_precision(symbol, sl_price))
            tp_price = float(self.exchange.price_to_precision(symbol, tp_price))

            sl_success = False
            try:
                await self.exchange.create_order(
                    symbol=symbol, 
                    type="STOP_MARKET", 
                    side=close_side, 
                    amount=float(amount_float), 
                    params={"stopPrice": sl_price, "reduceOnly": True}
                )
                sl_success = True
            except Exception as sle:
                logger.error(f"Stop Loss 설정 실패 ({symbol}): {sle}")

            tp_success = False
            try:
                await self.exchange.create_order(
                    symbol=symbol, 
                    type="TAKE_PROFIT_MARKET", 
                    side=close_side, 
                    amount=float(amount_float), 
                    params={"stopPrice": tp_price, "reduceOnly": True}
                )
                tp_success = True
            except Exception as tpe:
                logger.error(f"Take Profit 설정 실패 ({symbol}): {tpe}")

            if not sl_success or not tp_success:
                logger.error(f"보호주문(SL/TP) 설정 실패로 인한 포지션 롤백(강제청산) 실행: {symbol}")
                await asyncio.sleep(1.0)
                await self.close_position(symbol, side=pos_side)
                return None

            result = {
                "order_id": order.get("id"),
                "symbol": symbol,
                "side": pos_side,
                "entry_price": entry_price,
                "amount": amount_float,
                "sl_price": sl_price,
                "tp_price": tp_price,
                "usdt_margin": actual_margin,
            }
            return result
        except Exception as e:
            logger.error(f"주문 실패 ({symbol} {side}): {e}")
            return None

    async def rearm_position_protection(self, symbol: str, side: str, entry_price: float) -> bool:
        """트레일링 스탑 실패 등 비상 상황 시 보호주문(SL/TP)을 다시 설정"""
        try:
            positions = await self.get_positions()
            target = next((p for p in positions if p["symbol"] == symbol), None)
            if not target:
                logger.warning(f"보호주문 재설정 실패: {symbol} 포지션 없음")
                return False

            amount = target["size"]
            close_side = "sell" if side == "long" else "buy"
            
            sl_pct = CFG.STOP_LOSS_PCT
            tp_pct = CFG.TAKE_PROFIT_PCT
            
            if side == "long":
                sl_price = entry_price * (1 - sl_pct)
                tp_price = entry_price * (1 + tp_pct)
            else:
                sl_price = entry_price * (1 + sl_pct)
                tp_price = entry_price * (1 - tp_pct)
                
            sl_price = float(self.exchange.price_to_precision(symbol, sl_price))
            tp_price = float(self.exchange.price_to_precision(symbol, tp_price))

            success = True
            try:
                await self.exchange.create_order(
                    symbol=symbol, type="STOP_MARKET", side=close_side, 
                    amount=float(amount), 
                    params={"stopPrice": sl_price, "reduceOnly": True}
                )
            except Exception as e:
                logger.error(f"재설정 SL 실패: {e}")
                success = False

            try:
                await self.exchange.create_order(
                    symbol=symbol, type="TAKE_PROFIT_MARKET", side=close_side, 
                    amount=float(amount), 
                    params={"stopPrice": tp_price, "reduceOnly": True}
                )
            except Exception as e:
                logger.error(f"재설정 TP 실패: {e}")
                success = False
                
            return success
        except Exception as e:
            logger.error(f"보호주문 재설정 중 예외 ({symbol}): {e}")
            return False

    async def close_position(self, symbol: str, side: str) -> bool:
        try:
            await self.cancel_algo_orders(symbol)
            positions = await self.get_positions()
            target = next((p for p in positions if p["symbol"] == symbol), None)
            if not target:
                logger.info(f"청산 대상 포지션 없음(이미 종료됨으로 간주): {symbol}")
                return True
            target_side = str(target.get("side") or side or "").lower()
            if target_side in ("buy", "long"):
                close_side = "sell"
                position_side = "LONG"
            elif target_side in ("sell", "short"):
                close_side = "buy"
                position_side = "SHORT"
            else:
                requested_side = str(side).lower()
                if requested_side not in ("buy", "long", "sell", "short"):
                    logger.error(f"청산 방향 판별 실패 ({symbol}): target_side={target_side}, input_side={side}")
                    return False
                close_side = "sell" if requested_side in ("buy", "long") else "buy"
                position_side = "BOTH"

            params = {"reduceOnly": True}
            
            param_attempts = [params, {}]
            
            last_error = None
            for attempt_params in param_attempts:
                try:
                    await self.exchange.create_order(
                        symbol=symbol,
                        type="market",
                        side=close_side,
                        amount=target["size"],
                        params=attempt_params,
                    )
                    last_error = None
                    break
                except Exception as order_error:
                    last_error = order_error
                    logger.warning(f"청산 주문 재시도 예정 ({symbol}, params={attempt_params}): {order_error}")
            if last_error:
                raise last_error

            for _ in range(6):
                await asyncio.sleep(0.25)
                latest = await self.get_positions()
                latest_target = next((p for p in latest if p["symbol"] == symbol), None)
                if not latest_target or float(latest_target.get("size", 0) or 0) <= 1e-12:
                    return True

            logger.error(f"청산 주문 후 포지션 잔존 감지: {symbol}")
            return False
        except Exception as e:
            logger.error(f"청산 실패 ({symbol}): {e}")
            return False

    async def close_all_positions(self) -> int:
        positions = await self.get_positions()
        if not positions:
            return 0

        initial_symbols = {p["symbol"] for p in positions}
        tasks = [self.close_position(p["symbol"], p["side"]) for p in positions]
        first_results = await asyncio.gather(*tasks, return_exceptions=True)
        for pos, res in zip(positions, first_results):
            if isinstance(res, Exception):
                logger.error(f"일괄청산 1차 예외 ({pos['symbol']}): {res}")

        await asyncio.sleep(0.75)
        latest_positions = await self.get_positions()
        remaining = {p["symbol"]: p for p in latest_positions if p["symbol"] in initial_symbols}

        for retry in range(2):
            if not remaining:
                break
            logger.warning(f"일괄청산 잔여 포지션 재시도 {retry + 1}/2: {list(remaining.keys())}")
            for pos in list(remaining.values()):
                try:
                    await self.close_position(pos["symbol"], pos["side"])
                except Exception as e:
                    logger.error(f"일괄청산 잔여 재시도 예외 ({pos['symbol']}): {e}")
                await asyncio.sleep(0.2)

            await asyncio.sleep(0.75)
            latest_positions = await self.get_positions()
            remaining = {p["symbol"]: p for p in latest_positions if p["symbol"] in initial_symbols}

        closed_count = len(initial_symbols) - len(remaining)
        if remaining:
            logger.error(f"일괄청산 후 잔여 포지션 감지: {list(remaining.keys())}")
            return -1 if closed_count > 0 else 0
        return len(initial_symbols)


MexcClient = BinanceClient
