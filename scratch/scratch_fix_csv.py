import os
import pandas as pd
import numpy as np

file_path = "data/trade_history.csv"
if not os.path.exists(file_path):
    print("CSV file does not exist.")
    exit(1)

# Load trade history CSV
df = pd.read_csv(file_path, dtype=str)
df.columns = [c.strip() for c in df.columns]

fixed_shifted = 0
fixed_ondo = 0

for idx, row in df.iterrows():
    # 1. Detect and fix shifted rows
    lev_val = str(row['레버리지']).strip()
    ts_val = str(row['T/S']).strip()
    
    if lev_val.startswith('ID_'):
        # Correctly shift the columns back
        real_leverage = ts_val
        real_order_id = lev_val
        real_trade_id = row['주문ID']
        
        row['T/S'] = ""
        row['레버리지'] = real_leverage
        row['주문ID'] = real_order_id
        row['체결ID'] = real_trade_id
        fixed_shifted += 1

    # 2. Specific fix for ONDO trade at 2026-05-31 12:11:56
    if row['심볼'] == 'ONDO/USDT:USDT' and row['시간'] == '2026-05-31 12:11:56':
        # Correct pnl_pct
        row['수익률(%)'] = '16.77'
        # Add T/S indicator
        row['T/S'] = '✅'
        fixed_ondo += 1

# Save back to CSV
df = df.replace('nan', np.nan)
df.to_csv(file_path, index=False, encoding="utf-8-sig")

print(f"Fixed {fixed_shifted} shifted rows.")
print(f"Fixed {fixed_ondo} ONDO rows.")
