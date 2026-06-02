import sys
sys.path.append("/Users/l/Documents/project/8501_bnc")
from core.history_helper import load_local_trade_history, aggregate_and_pair_trades

trades = load_local_trade_history()
paired = aggregate_and_pair_trades(trades)
for p in paired:
    print(p)
