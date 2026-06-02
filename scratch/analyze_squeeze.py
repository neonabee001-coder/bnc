import sys
import os
import asyncio
import pandas as pd
import numpy as np
from dotenv import load_dotenv

sys.path.append(os.getcwd())

from core.exchange import MexcClient
from core.strategy import StrategyEngine
from core.config import CFG

def calculate_squeeze_stats(df, bb_period, bb_std, kc_mult):
    if len(df) < max(bb_period, 200) + 10:
        return 0, 0, 0
    
    close = df['close']
    high = df['high']
    low = df['low']
    
    # BB
    bb_mid = close.rolling(bb_period).mean()
    bb_std_val = close.rolling(bb_period).std()
    bb_upper = bb_mid + (bb_std * bb_std_val)
    bb_lower = bb_mid - (bb_std * bb_std_val)
    
    # KC
    kc_basis = close.ewm(span=bb_period, adjust=False).mean()
    tr_hl = high - low
    tr_hc = (high - close.shift(1)).abs()
    tr_lc = (low - close.shift(1)).abs()
    tr = pd.concat([tr_hl, tr_hc, tr_lc], axis=1).max(axis=1)
    atr = tr.ewm(span=bb_period, adjust=False).mean()
    
    kc_upper = kc_basis + (kc_mult * atr)
    kc_lower = kc_basis - (kc_mult * atr)
    
    # Squeeze
    squeeze_on = (bb_upper < kc_upper) & (bb_lower > kc_lower)
    
    # Fired (lookback 5)
    squeeze_fired_count = 0
    squeeze_on_list = squeeze_on.tolist()
    for idx in range(bb_period + 10, len(squeeze_on_list)):
        # Check if fired at this index (i.e. transitioned from ON to OFF in the last 5 bars)
        fired = False
        for i in range(1, 6):
            if idx - i - 1 >= 0:
                if squeeze_on_list[idx - i - 1] and not squeeze_on_list[idx - i]:
                    fired = True
                    break
        if fired:
            squeeze_fired_count += 1
            
    total_candles = len(df) - (bb_period + 10)
    squeeze_on_count = sum(squeeze_on_list[bb_period+10:])
    
    squeeze_on_pct = (squeeze_on_count / total_candles) * 100 if total_candles > 0 else 0
    squeeze_fired_pct = (squeeze_fired_count / total_candles) * 100 if total_candles > 0 else 0
    
    return squeeze_on_pct, squeeze_fired_count, squeeze_fired_pct

async def main():
    load_dotenv(override=True)
    ak = os.getenv("OKX_API_KEY")
    sk = os.getenv("OKX_SECRET_KEY")
    pw = os.getenv("OKX_PASSPHRASE")
    
    client = MexcClient(ak, sk, pw)
    await client.load_markets()
    
    symbols = ["BTC/USDT:USDT", "ETH/USDT:USDT", "SOL/USDT:USDT", "XRP/USDT:USDT", "ADA/USDT:USDT"]
    timeframes = ["15m", "1h"]
    
    parameter_sets = [
        {"name": "Current Config (BB 31, std 1.57, KC 1.5)", "bb_period": 31, "bb_std": 1.57, "kc_mult": 1.5},
        {"name": "Standard TTM (BB 20, std 2.0, KC 1.5)", "bb_period": 20, "bb_std": 2.0, "kc_mult": 1.5},
        {"name": "Optimized TTM (BB 20, std 1.5, KC 1.5)", "bb_period": 20, "bb_std": 1.5, "kc_mult": 1.5},
        {"name": "Narrower KC (BB 20, std 2.0, KC 1.2)", "bb_period": 20, "bb_std": 2.0, "kc_mult": 1.2},
    ]
    
    print("=" * 80)
    print("SQUEEZE PARAMETERS ANALYSIS ON HISTORICAL DATA (500 candles)")
    print("=" * 80)
    
    for tf in timeframes:
        print(f"\n--- TIMEFRAME: {tf} ---")
        for sym in symbols:
            df = await client.get_ohlcv(sym, timeframe=tf, limit=500)
            if df.empty:
                print(f"Failed to fetch data for {sym}")
                continue
            
            print(f"\nSymbol: {sym} (Total candles: {len(df)})")
            print(f"{'Parameter Set':<45} | {'Squeeze ON %':<12} | {'Fired Count':<12} | {'Fired %':<10}")
            print("-" * 88)
            for p_set in parameter_sets:
                on_pct, fired_cnt, fired_pct = calculate_squeeze_stats(
                    df, p_set["bb_period"], p_set["bb_std"], p_set["kc_mult"]
                )
                print(f"{p_set['name']:<45} | {on_pct:10.1f}% | {fired_cnt:12d} | {fired_pct:8.1f}%")
                
    await client.close()

if __name__ == "__main__":
    asyncio.run(main())
