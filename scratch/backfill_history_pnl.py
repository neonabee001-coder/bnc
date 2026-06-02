import os
import sys
import pandas as pd
import ccxt
from datetime import datetime, timedelta
import warnings

warnings.filterwarnings("ignore")

# API Keys
api_key = 'fd67e23d-8857-4ef4-9761-39b0b0cd13bd'
secret_key = '57172B2A5F19E6FBF808161AE40BFB00'
passphrase = 'COco@@5454'

exchange = ccxt.okx({
    'apiKey': api_key,
    'secret': secret_key,
    'password': passphrase,
    'options': {'defaultType': 'swap'},
    'enableRateLimit': True,
})

def main():
    csv_path = "data/trade_history.csv"
    if not os.path.exists(csv_path):
        print("CSV file not found.")
        return

    df = pd.read_csv(csv_path, encoding='utf-8-sig')
    df.columns = [c.strip() for c in df.columns]

    # Find unique symbols for exit trades that have 0.0 PnL
    zero_pnl_exits = df[(df['유형'].astype(str).str.contains('청산')) & (df['수익(USDT)'].fillna(0.0) == 0.0)]
    print(f"Total zero PnL exits to potentially backfill: {len(zero_pnl_exits)}")
    if len(zero_pnl_exits) == 0:
        return

    symbols = zero_pnl_exits['심볼'].unique()
    print(f"Unique symbols to fetch: {list(symbols)}")

    # Fetch trades for each symbol and create a mapping of trade_id -> pnl
    trade_map = {}
    for sym in symbols:
        print(f"Fetching trades for {sym}...")
        try:
            trades = exchange.fetch_my_trades(symbol=sym, limit=100)
            for t in trades:
                tid = str(t.get('id', ''))
                info = t.get('info', {})
                pnl = float(info.get('fillPnl', info.get('realizedPnl', info.get('realizedProfit', 0.0))) or 0.0)
                cost = float(t.get("cost", 0) or 0)
                leverage = 10  # default leverage
                pnl_pct = 0.0
                if pnl != 0 and cost > 0:
                    margin_est = cost / leverage
                    if margin_est > 0:
                        pnl_pct = (pnl / margin_est) * 100
                
                trade_map[tid] = (pnl, pnl_pct)
        except Exception as e:
            print(f"Error fetching trades for {sym}: {e}")

    # Backfill the dataframe
    backfilled_count = 0
    for idx, row in df.iterrows():
        cat = str(row['유형'])
        if '청산' in cat:
            tid_val = row['체결ID']
            if pd.isna(tid_val):
                continue
            # Handle float representation in pandas e.g. 2.763736e+08 or float
            try:
                if isinstance(tid_val, float):
                    tid = str(int(tid_val))
                else:
                    tid = str(tid_val).strip().split('.')[0]
            except Exception:
                tid = str(tid_val).strip()

            current_pnl = float(row['수익(USDT)'])
            if current_pnl == 0.0 and tid in trade_map:
                real_pnl, real_pnl_pct = trade_map[tid]
                if real_pnl != 0.0:
                    df.at[idx, '수익(USDT)'] = round(real_pnl, 4)
                    df.at[idx, '수익률(%)'] = round(real_pnl_pct, 2)
                    backfilled_count += 1
                    print(f"Updated index {idx} ({row['심볼']}) trade_id {tid}: pnl={real_pnl}, pnl_pct={real_pnl_pct:.2f}%")

    print(f"Backfilled {backfilled_count} rows.")
    if backfilled_count > 0:
        df.to_csv(csv_path, index=False, encoding='utf-8-sig')
        print("CSV file updated successfully.")

if __name__ == "__main__":
    main()
