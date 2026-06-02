import sys
import pandas as pd
sys.path.append("/Users/l/Documents/project/8501_bnc")
from core.history_helper import load_local_trade_history, aggregate_and_pair_trades
from datetime import datetime
from collections import defaultdict

raw_trades = load_local_trade_history()
paired_history = aggregate_and_pair_trades(raw_trades, active_positions_set=None)

since_cutoff = datetime(2026, 5, 27, 22, 6, 0)
paired_history = [
    x for x in paired_history
    if (
        (x.get("entry_time") is not None and x.get("entry_time") >= since_cutoff)
        or (x.get("exit_time") is not None and x.get("exit_time") >= since_cutoff)
    )
]

hist_statuses = ["보유 중", "청산 완료"]
paired_history = [x for x in paired_history if x.get("status", "") in hist_statuses]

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
    merged_closed.append({
        "entry_time": entry_time,
        "exit_time": max((r.get("exit_time") for r in rows if r.get("exit_time") is not None), default=None),
        "symbol": sym,
        "status": "청산 완료"
    })
paired_history = kept_rows + merged_closed

df_hist = pd.DataFrame(paired_history)
try:
    df_hist["entry_time"] = df_hist["entry_time"].apply(lambda x: x.strftime("%Y-%m-%d %H:%M:%S") if pd.notnull(x) else "-")
    print("SUCCESS")
    print(df_hist)
except Exception as e:
    print("ERROR", e)
