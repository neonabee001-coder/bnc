import pandas as pd
import numpy as np

file_path = "data/trade_history.csv"
df = pd.read_csv(file_path, dtype=str)

fixed_count = 0
deleted_count = 0

new_rows = []

for idx, row in df.iterrows():
    # Check if '레버리지' column contains an ID_ string, meaning it shifted
    lev_val = str(row['레버리지'])
    ts_val = str(row['T/S'])
    
    if lev_val.startswith('ID_'):
        # It's shifted!
        # The values currently are:
        # T/S -> this is the real leverage
        # 레버리지 -> this is the real order_id
        # 주문ID -> this is the real trade_id (might be NaN)
        # 체결ID -> this is NaN
        
        real_leverage = ts_val
        real_order_id = lev_val
        real_trade_id = row['주문ID']
        
        # We need to shift them back to correct positions
        # T/S should be ""
        # 레버리지 should be real_leverage
        # 주문ID should be real_order_id
        # 체결ID should be real_trade_id
        
        row['T/S'] = ""
        row['레버리지'] = real_leverage
        row['주문ID'] = real_order_id
        row['체결ID'] = real_trade_id
        
        fixed_count += 1
    
    new_rows.append(row)

new_df = pd.DataFrame(new_rows)
# Clean up 'nan' strings that pd.read_csv might have created for empty cells
new_df = new_df.replace('nan', np.nan)
new_df.to_csv(file_path, index=False, encoding="utf-8-sig")

print(f"Fixed {fixed_count} shifted rows.")
