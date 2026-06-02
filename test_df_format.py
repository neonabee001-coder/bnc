import sys
import pandas as pd
import datetime
sys.path.append("/Users/l/Documents/project/8501_bnc")
from core.history_helper import load_local_trade_history, aggregate_and_pair_trades

trades = load_local_trade_history()
paired = aggregate_and_pair_trades(trades)

since_cutoff = datetime.datetime(2026, 5, 27, 22, 6, 0)
paired_history = [
    x for x in paired
    if (
        (x.get("entry_time") is not None and x.get("entry_time") >= since_cutoff)
        or (x.get("exit_time") is not None and x.get("exit_time") >= since_cutoff)
    )
]

from collections import defaultdict
closed_groups = defaultdict(list)
kept_rows = []
for row in paired_history:
    if row.get("status") == "청산 완료" and row.get("entry_time") is not None:
        closed_key = (
            row.get("symbol"),
            row.get("direction"),
            row.get("entry_time"),
            float(row.get("entry_price") or 0.0),
        )
        closed_groups[closed_key].append(row)
    else:
        kept_rows.append(row)

merged_closed = []
for (sym, direction, entry_time, entry_price), rows in closed_groups.items():
    total_amount = sum(float(r.get("amount") or 0.0) for r in rows)
    total_pnl = sum(float(r.get("pnl_usdt") or 0.0) for r in rows)
    weighted_exit = sum(float(r.get("exit_price") or 0.0) * float(r.get("amount") or 0.0) for r in rows)
    weighted_pct = sum(float(r.get("pnl_pct") or 0.0) * float(r.get("amount") or 0.0) for r in rows)
    merged_closed.append({
        "entry_time": entry_time,
        "exit_time": max((r.get("exit_time") for r in rows if r.get("exit_time") is not None), default=None),
        "symbol": sym,
        "direction": direction,
        "entry_price": entry_price if entry_price > 0 else None,
        "exit_price": (weighted_exit / total_amount) if total_amount > 0 else None,
        "amount": total_amount,
        "pnl_usdt": total_pnl,
        "pnl_pct": (weighted_pct / total_amount) if total_amount > 0 else None,
        "exit_type": (
            "T/S" if any(str(r.get("exit_type", "")).strip() == "T/S" for r in rows)
            else ("ATR" if any(str(r.get("exit_type", "")).strip() == "ATR" for r in rows) else "SL/TP")
        ),
        "status": "청산 완료",
    })

paired_history = kept_rows + merged_closed

df_hist = pd.DataFrame(paired_history)

df_hist["entry_time"] = df_hist["entry_time"].apply(lambda x: x.strftime("%Y-%m-%d %H:%M:%S") if pd.notnull(x) else "-")
df_hist["exit_time"] = df_hist["exit_time"].apply(lambda x: x.strftime("%Y-%m-%d %H:%M:%S") if pd.notnull(x) else "-")

df_hist = df_hist[[
    "entry_time", "exit_time", "symbol", "direction", 
    "entry_price", "exit_price", "amount", "pnl_usdt", "pnl_pct", "exit_type", "status"
]]
df_hist.columns = [
    "진입시각", "청산시각", "종목", "포지션", 
    "진입가", "청산가", "수량", "손익 (USDT)", "수익률 (%)", "청산유형", "상태"
]

def style_history(row):
    styles = [''] * len(row)
    status = row["상태"]
    pnl_val = row["손익 (USDT)"]
    
    if status == "보유 중":
        for i in range(len(styles)):
            styles[i] = 'color: #ffcc00; font-weight: bold;'
    else:
        if pd.notnull(pnl_val):
            color = '#ef4444' if pnl_val >= 0 else '#3b82f6'
            styles[7] = f'color: {color}; font-weight: bold;'
            styles[8] = f'color: {color}; font-weight: bold;'
    return styles

styled = df_hist.style.apply(style_history, axis=1).format({
    "진입가": lambda x: f"{x:,.4f}" if pd.notnull(x) and isinstance(x, (int, float)) else "-",
    "청산가": lambda x: f"{x:,.4f}" if pd.notnull(x) and isinstance(x, (int, float)) else "-",
    "수량": "{:,.4f}",
    "손익 (USDT)": lambda x: f"{x:+,.4f}" if pd.notnull(x) and isinstance(x, (int, float)) else "-",
    "수익률 (%)": lambda x: f"{x:+,.2f}%" if pd.notnull(x) and isinstance(x, (int, float)) else "-",
    "청산유형": lambda x: str(x) if pd.notnull(x) else ""
})

print(df_hist)
