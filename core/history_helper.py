"""
매매 이력 파싱, 병합 및 진입/청산 페어링 헬퍼 모듈
"""
import os
import pandas as pd
from typing import List, Dict, Optional
import core.logger as logger_store
from core.config import CFG

CSV_COLUMNS = {
    "timestamp": "시간",
    "symbol": "심볼",
    "category": "유형",
    "side": "방향",
    "price": "가격",
    "amount": "수량",
    "pnl": "수익(USDT)",
    "pnl_pct": "수익률(%)",
    "exit_type": "청산유형",
    "is_ts": "T/S",
    "leverage": "레버리지",
    "order_id": "주문ID",
    "trade_id": "체결ID",
}


def _normalize_id(value) -> str:
    """CSV/거래소에서 온 주문·체결 ID를 비교 가능한 문자열로 정규화."""
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in ("", "nan", "none"):
        return ""
    if text.startswith("ID_"):
        text = text[3:]
    try:
        num = float(text)
        if num.is_integer():
            return str(int(num))
    except (TypeError, ValueError):
        pass
    return text


def _trade_dedupe_key(trade: Dict):
    trade_id = _normalize_id(trade.get("trade_id"))
    if trade_id:
        return ("trade_id", trade.get("symbol"), trade_id)

    timestamp = trade.get("timestamp")
    if hasattr(timestamp, "strftime"):
        timestamp = timestamp.strftime("%Y-%m-%d %H:%M:%S")
    return (
        "fallback",
        timestamp,
        trade.get("symbol"),
        str(trade.get("side", "")).lower(),
        round(float(trade.get("price") or 0), 12),
        round(float(trade.get("amount") or 0), 12),
        round(float(trade.get("pnl") or 0), 12),
        _normalize_id(trade.get("order_id")),
    )


def _row_to_trade(row) -> Optional[Dict]:
    try:
        order_id = _normalize_id(row.get(CSV_COLUMNS.get("order_id", "주문ID"), ""))
        if "MOCK" in order_id or order_id == "":
            return None

        pnl_val = row.get(CSV_COLUMNS.get("pnl", "수익(USDT)"), 0.0)
        pnl = 0.0 if pd.isna(pnl_val) else float(pnl_val)

        pnl_pct_val = row.get(CSV_COLUMNS.get("pnl_pct", "수익률(%)"), 0.0)
        pnl_pct = 0.0 if pd.isna(pnl_pct_val) else float(pnl_pct_val)

        lev_val = row.get(CSV_COLUMNS.get("leverage", "레버리지"))
        exit_type_col = CSV_COLUMNS.get("exit_type", "청산유형")
        exit_type_val = row.get(exit_type_col, "")
        legacy_ts_val = row.get(CSV_COLUMNS.get("is_ts", "T/S"), "")
        exit_type = "" if pd.isna(exit_type_val) else str(exit_type_val).strip()
        legacy_ts = "" if pd.isna(legacy_ts_val) else str(legacy_ts_val).strip()
        if not exit_type and legacy_ts:
            exit_type = "T/S" if legacy_ts in ("✅", "Y", "1", "True", "true", "T/S") else legacy_ts

        # If order_id or trade_id was shifted into lev_val, try to recover or ignore
        if str(lev_val).startswith("ID_"):
            # This means the columns were shifted left by 1 because T/S is missing.
            # We can recover order_id and trade_id from the shifted columns.
            order_id = _normalize_id(lev_val)
            trade_id_val = row.get(CSV_COLUMNS.get("order_id", "주문ID"), "")
            trade_id = _normalize_id(trade_id_val)
            # 구버전 CSV에서 청산유형(T/S) 컬럼이 없을 때 발생한 시프트 복구
            try:
                leverage = CFG.LEVERAGE if pd.isna(legacy_ts_val) or str(legacy_ts_val).strip() == "" else int(float(legacy_ts_val))
            except ValueError:
                leverage = CFG.LEVERAGE
            exit_type = ""
        else:
            trade_id_val = row.get(CSV_COLUMNS.get("trade_id", "체결ID"), "")
            trade_id = _normalize_id(trade_id_val)
            try:
                leverage = CFG.LEVERAGE if pd.isna(lev_val) or str(lev_val).strip() == "" else int(float(lev_val))
            except ValueError:
                leverage = CFG.LEVERAGE

        return {
            "timestamp": pd.to_datetime(row[CSV_COLUMNS["timestamp"]]),
            "symbol": str(row[CSV_COLUMNS["symbol"]]),
            "category": str(row[CSV_COLUMNS["category"]]),
            "side": str(row[CSV_COLUMNS["side"]]),
            "price": float(row[CSV_COLUMNS["price"]]),
            "amount": float(row[CSV_COLUMNS["amount"]]),
            "pnl": pnl,
            "pnl_pct": pnl_pct,
            "exit_type": exit_type,
            "leverage": leverage,
            "order_id": order_id,
            "trade_id": trade_id,
        }
    except Exception as e:
        # If row is completely malformed, skip it
        return None


def get_position_direction(category: str, side: str) -> str:
    """유형(진입/청산)과 방향(buy/sell/long/short) 조합으로 포지션 방향 판별"""
    cat = category.strip()
    s = side.strip().lower()
    
    # 만약 방향 자체가 long/short으로 명시되어 있다면 직접 반환
    if s in ("long", "l"):
        return "LONG"
    if s in ("short", "s"):
        return "SHORT"
    
    # buy/sell인 경우 유형(진입/청산) 기준으로 판별
    if cat in ("진입", "*진입"):
        return "LONG" if s == "buy" else "SHORT"
    else:  # 청산
        # 롱 포지션 청산은 매도(sell), 숏 포지션 청산은 매수(buy)
        return "LONG" if s == "sell" else "SHORT"

def load_local_trade_history() -> List[Dict]:
    """local trade_history.csv 로드하여 원본 데이터 리스트 반환 (모의 거래 필터링 포함)"""
    if not os.path.exists(logger_store.LOG_FILE):
        return []
    try:
        df = pd.read_csv(logger_store.LOG_FILE, encoding="utf-8-sig")
        df.columns = [c.strip() for c in df.columns]
        
        trades = []
        seen = set()
        for _, row in df.iterrows():
            trade = _row_to_trade(row)
            if trade is None:
                continue
            key = _trade_dedupe_key(trade)
            if key in seen:
                continue
            seen.add(key)
            trades.append(trade)
        return trades
    except Exception as e:
        print(f"[HISTORY_HELPER] 로컬 CSV 로드 실패: {e}")
        return []


def compact_local_trade_history() -> int:
    """trade_history.csv의 중복 행 및 체결ID 없는 임시 기록(Placeholder)을 제거합니다."""
    path = logger_store.LOG_FILE
    if not os.path.exists(path):
        return 0

    try:
        df = pd.read_csv(path, encoding="utf-8-sig")
        df.columns = [c.strip() for c in df.columns]
    except Exception as e:
        print(f"[HISTORY_HELPER] CSV 로드 실패 (compact): {e}")
        return 0

    # 1단계: 실제 체결ID가 존재하는 주문ID(order_id) 목록 수집
    valid_order_ids = set()
    for _, row in df.iterrows():
        trade = _row_to_trade(row)
        if trade and trade.get("trade_id") and trade.get("order_id"):
            valid_order_ids.add(trade["order_id"])

    seen = set()
    keep_indices = []

    for idx, row in df.iterrows():
        trade = _row_to_trade(row)
        if trade is None:
            keep_indices.append(idx)
            continue
            
        # [핵심] 실제 체결 이력이 존재하는 주문의 임시 기록(체결ID 없음)은 중복 방지를 위해 제거
        if not trade.get("trade_id") and trade.get("order_id") in valid_order_ids:
            continue

        key = _trade_dedupe_key(trade)
        if key in seen:
            continue
        seen.add(key)
        keep_indices.append(idx)

    removed = len(df) - len(keep_indices)
    if removed <= 0:
        return 0

    backup_path = f"{path}.bak"
    try:
        df.to_csv(backup_path, index=False, encoding="utf-8-sig")
        df.loc[keep_indices].to_csv(path, index=False, encoding="utf-8-sig")
    except Exception as e:
        print(f"[HISTORY_HELPER] CSV 저장 실패 (compact): {e}")
        return 0
        
    return removed

def aggregate_and_pair_trades(trades: List[Dict], active_positions_set: Optional[set] = None) -> List[Dict]:
    """
    1. 동일 주문ID(order_id)의 개별 체결(fill)들을 하나의 주문 단위로 합산.
    2. 동일 종목(symbol)에 대해 시간순으로 진입(Entry)과 청산(Exit)을 LONG/SHORT 방향별로 분리하여 짝지어(Pairing) 반환.
    """
    if not trades:
        return []

    deduped = []
    seen = set()
    for trade in trades:
        key = _trade_dedupe_key(trade)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(trade)
    trades = deduped

    # ── 1. 주문 ID 단위로 체결 합산 ──
    for idx, t in enumerate(trades):
        if not t["order_id"] or t["order_id"] == "nan" or t["order_id"] == "":
            t["order_id"] = f"TEMP_{t['timestamp'].strftime('%Y%m%d%H%M%S')}_{idx}"

    df_fills = pd.DataFrame(trades)
    if "exit_type" not in df_fills.columns:
        df_fills["exit_type"] = ""
    df_fills["cost"] = df_fills["price"] * df_fills["amount"]
    df_fills["weighted_pnl_pct"] = df_fills["pnl_pct"] * df_fills["amount"]

    # [FIX] 방향(direction)을 명시적으로 추출하여 side 차이(long vs buy)로 인한 분리 방지
    df_fills["direction"] = df_fills.apply(lambda row: get_position_direction(row["category"], row["side"]), axis=1)

    # 그룹화 항목: order_id, symbol, category, direction, leverage
    grouped = df_fills.groupby(["order_id", "symbol", "category", "direction", "leverage"], as_index=False).agg({
        "side": "first", # downstream compatibility
        "timestamp": "min",  # 가장 빠른 체결 시각
        "amount": "sum",
        "cost": "sum",
        "pnl": "sum",
        "weighted_pnl_pct": "sum",
        "exit_type": "max"
    })
    
    grouped["price"] = grouped["cost"] / grouped["amount"]
    grouped["pnl_pct"] = grouped["weighted_pnl_pct"] / grouped["amount"]
    grouped = grouped.drop(columns=["weighted_pnl_pct"])
    
    # 다시 딕셔너리 리스트로 변환
    orders = grouped.to_dict("records")
    orders.sort(key=lambda x: x["timestamp"])

    # ── 2. 진입/청산 페어링 (LONG / SHORT 분리 관리, M:N 매칭 지원) ──
    paired_cycles = []
    symbol_groups = {}
    
    for o in orders:
        sym = o["symbol"]
        if sym not in symbol_groups:
            symbol_groups[sym] = []
        symbol_groups[sym].append(o)

    for sym, sym_orders in symbol_groups.items():
        sym_orders.sort(key=lambda x: x["timestamp"])
        
        active_longs = []
        active_shorts = []

        for o in sym_orders:
            cat = o["category"].strip()
            direction = get_position_direction(o["category"], o["side"])
            
            if cat in ("진입", "*진입"):
                # entry 딕셔너리에 amount_remaining 필드를 초깃값 amount로 설정하여 복사본 저장
                entry_copy = dict(o)
                entry_copy["amount_remaining"] = o["amount"]
                if direction == "LONG":
                    active_longs.append(entry_copy)
                else:
                    active_shorts.append(entry_copy)
            elif cat in ("청산", "청산(로테이션)"):
                remaining_exit_amount = o["amount"]
                total_exit_pnl = o["pnl"]
                
                if direction == "LONG":
                    while remaining_exit_amount > 1e-8 and active_longs:
                        # 최근 진입 우선 매칭(LIFO): 거래소 체결 특성상 최신 진입이 최신 청산과 짝지어질 확률이 높음
                        entry = active_longs[-1]
                        match_amount = min(entry["amount_remaining"], remaining_exit_amount)
                        
                        # 분할 청산에 비례하여 PnL 분할
                        match_pnl = total_exit_pnl * (match_amount / o["amount"])
                        
                        paired_cycles.append({
                            "entry_time": entry["timestamp"],
                            "exit_time": o["timestamp"],
                            "symbol": sym,
                            "direction": "🟢 LONG",
                            "entry_price": entry["price"],
                            "exit_price": o["price"],
                            "amount": match_amount,
                            "pnl_usdt": match_pnl,
                            "pnl_pct": o["pnl_pct"],
                            "exit_type": o.get("exit_type", ""),
                            "status": "청산 완료"
                        })
                        
                        entry["amount_remaining"] -= match_amount
                        remaining_exit_amount -= match_amount
                        
                        if entry["amount_remaining"] <= 1e-8:
                            active_longs.pop()
                            
                    if remaining_exit_amount > 1e-8:
                        match_pnl = total_exit_pnl * (remaining_exit_amount / o["amount"])
                        paired_cycles.append({
                            "entry_time": None,
                            "exit_time": o["timestamp"],
                            "symbol": sym,
                            "direction": "🟢 LONG",
                            "entry_price": None,
                            "exit_price": o["price"],
                            "amount": remaining_exit_amount,
                            "pnl_usdt": match_pnl,
                            "pnl_pct": o["pnl_pct"],
                            "exit_type": o.get("exit_type", ""),
                            "status": "청산 완료 (진입유실)"
                        })
                else:  # SHORT
                    while remaining_exit_amount > 1e-8 and active_shorts:
                        entry = active_shorts[-1]
                        match_amount = min(entry["amount_remaining"], remaining_exit_amount)
                        
                        match_pnl = total_exit_pnl * (match_amount / o["amount"])
                        
                        paired_cycles.append({
                            "entry_time": entry["timestamp"],
                            "exit_time": o["timestamp"],
                            "symbol": sym,
                            "direction": "🔴 SHORT",
                            "entry_price": entry["price"],
                            "exit_price": o["price"],
                            "amount": match_amount,
                            "pnl_usdt": match_pnl,
                            "pnl_pct": o["pnl_pct"],
                            "exit_type": o.get("exit_type", ""),
                            "status": "청산 완료"
                        })
                        
                        entry["amount_remaining"] -= match_amount
                        remaining_exit_amount -= match_amount
                        
                        if entry["amount_remaining"] <= 1e-8:
                            active_shorts.pop()
                            
                    if remaining_exit_amount > 1e-8:
                        match_pnl = total_exit_pnl * (remaining_exit_amount / o["amount"])
                        paired_cycles.append({
                            "entry_time": None,
                            "exit_time": o["timestamp"],
                            "symbol": sym,
                            "direction": "🔴 SHORT",
                            "entry_price": None,
                            "exit_price": o["price"],
                            "amount": remaining_exit_amount,
                            "pnl_usdt": match_pnl,
                            "pnl_pct": o["pnl_pct"],
                            "exit_type": o.get("exit_type", ""),
                            "status": "청산 완료 (진입유실)"
                        })
        
        # 스캔 후 남은 진입중인 포지션 표시
        for entry in active_longs:
            if entry["amount_remaining"] <= 1e-8:
                continue
            is_actually_holding = False
            if active_positions_set is not None:
                is_actually_holding = ((sym, "LONG") in active_positions_set)
            else:
                time_diff = pd.Timestamp.now() - entry["timestamp"]
                if time_diff.total_seconds() < 24 * 3600:
                    is_actually_holding = True
                
            status_str = "보유 중" if is_actually_holding else "청산 완료 (미기록)"
            
            paired_cycles.append({
                "entry_time": entry["timestamp"],
                "exit_time": None,
                "symbol": sym,
                "direction": "🟢 LONG",
                "entry_price": entry["price"],
                "exit_price": None,
                "amount": entry["amount_remaining"],
                "pnl_usdt": None,
                "pnl_pct": None,
                "exit_type": "",
                "status": status_str
            })

        for entry in active_shorts:
            if entry["amount_remaining"] <= 1e-8:
                continue
            is_actually_holding = False
            if active_positions_set is not None:
                is_actually_holding = ((sym, "SHORT") in active_positions_set)
            else:
                time_diff = pd.Timestamp.now() - entry["timestamp"]
                if time_diff.total_seconds() < 24 * 3600:
                    is_actually_holding = True
                
            status_str = "보유 중" if is_actually_holding else "청산 완료 (미기록)"
            
            paired_cycles.append({
                "entry_time": entry["timestamp"],
                "exit_time": None,
                "symbol": sym,
                "direction": "🔴 SHORT",
                "entry_price": entry["price"],
                "exit_price": None,
                "amount": entry["amount_remaining"],
                "pnl_usdt": None,
                "pnl_pct": None,
                "exit_type": "",
                "status": status_str
            })

    # 전체 사이클을 최신 종료 시각(exit_time이 없으면 entry_time) 기준으로 내림차순 정렬
    def sort_key(x):
        t = x["exit_time"] if x["exit_time"] is not None else x["entry_time"]
        return t if t is not None else pd.Timestamp.min

    paired_cycles.sort(key=sort_key, reverse=True)
    return paired_cycles
