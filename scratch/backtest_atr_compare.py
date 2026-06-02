import asyncio
import pandas as pd
import numpy as np
from datetime import datetime, timedelta, timezone
import ccxt.async_support as ccxt
from core.strategy import StrategyEngine
from core.config import CFG
from core.config import CFG

async def fetch_data(client, symbol, timeframe, days=5):
    # Fetch enough data for 200 EMA
    since = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp() * 1000)
    ohlcvs = []
    
    while True:
        try:
            batch = await client.fetch_ohlcv(symbol, timeframe, since=since, limit=100)
            if not batch:
                break
            ohlcvs.extend(batch)
            since = batch[-1][0] + 1
            if since >= int(datetime.now(timezone.utc).timestamp() * 1000):
                break
        except Exception as e:
            print(f"Error fetching data: {e}")
            break
            
    df = pd.DataFrame(ohlcvs, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
    df.set_index('timestamp', inplace=True)
    return df

def simulate(df, use_atr=False):
    engine = StrategyEngine()
    df_ind = engine.calculate_indicators(df)
    
    trades = []
    position = None
    
    for i in range(5, len(df_ind)):
        curr = df_ind.iloc[i]
        prev_df = df_ind.iloc[:i]
        
        # Check exit if in position
        if position:
            entry_price = position['entry_price']
            side = position['side']
            sl = position['sl']
            tp = position['tp']
            
            high = curr['high']
            low = curr['low']
            
            closed = False
            exit_price = 0
            exit_reason = ""
            
            if side == 'long':
                if low <= sl:
                    exit_price = sl
                    exit_reason = "SL"
                    closed = True
                elif high >= tp:
                    exit_price = tp
                    exit_reason = "TP"
                    closed = True
            else: # short
                if high >= sl:
                    exit_price = sl
                    exit_reason = "SL"
                    closed = True
                elif low <= tp:
                    exit_price = tp
                    exit_reason = "TP"
                    closed = True
                    
            if closed:
                pnl = (exit_price - entry_price) / entry_price if side == 'long' else (entry_price - exit_price) / entry_price
                trades.append({
                    'entry_time': position['entry_time'],
                    'exit_time': df_ind.index[i],
                    'side': side,
                    'entry_price': entry_price,
                    'exit_price': exit_price,
                    'pnl_pct': pnl,
                    'reason': exit_reason
                })
                position = None
            continue
            
        # Check entry
        sig = engine.generate_signal(prev_df, 'BTC/USDT:USDT')
        if sig.direction in ['long', 'short']:
            close = curr['close'] # enter at open of current or close of prev. We'll use close of prev for simplicity.
            entry_price = sig.close
            
            if use_atr and sig.atr > 0:
                atr_pct = sig.atr / entry_price
                sl_pct = atr_pct * 1.5
                tp_pct = atr_pct * 2.0
            else:
                sl_pct = 0.01
                tp_pct = 0.015
                
            if sig.direction == 'long':
                sl = entry_price * (1 - sl_pct)
                tp = entry_price * (1 + tp_pct)
            else:
                sl = entry_price * (1 + sl_pct)
                tp = entry_price * (1 - tp_pct)
                
            position = {
                'entry_time': df_ind.index[i],
                'side': sig.direction,
                'entry_price': entry_price,
                'sl': sl,
                'tp': tp
            }
            
    return trades

async def main():
    client = ccxt.okx({'enableRateLimit': True})
    
    print("Fetching data...")
    df = await fetch_data(client, 'BTC/USDT:USDT', '15m', days=10)
    await client.close()
    
    now = df.index[-1]
    time_24h_ago = now - timedelta(hours=24)
    time_48h_ago = now - timedelta(hours=48)
    
    print("Running simulations...")
    trades_fixed = simulate(df, use_atr=False)
    trades_atr = simulate(df, use_atr=True)
    
    def analyze(trades, start_time):
        t_filtered = [t for t in trades if t['exit_time'] >= start_time]
        wins = [t for t in t_filtered if t['pnl_pct'] > 0]
        losses = [t for t in t_filtered if t['pnl_pct'] <= 0]
        
        win_rate = len(wins) / len(t_filtered) * 100 if t_filtered else 0
        total_pnl = sum(t['pnl_pct'] for t in t_filtered) * 100
        # Assuming $10 margin and 5x leverage per trade for amount estimation (just illustrative)
        # PnL $ = margin * leverage * pnl_pct
        amount_usd = sum(10 * 5 * t['pnl_pct'] for t in t_filtered)
        
        return len(t_filtered), len(wins), len(losses), win_rate, total_pnl, amount_usd

    res_fixed_48 = analyze(trades_fixed, time_48h_ago)
    res_atr_48 = analyze(trades_atr, time_48h_ago)
    
    res_fixed_24 = analyze(trades_fixed, time_24h_ago)
    res_atr_24 = analyze(trades_atr, time_24h_ago)
    
    print("\n" + "="*50)
    print(" 📊 백테스트 결과 비교 (BTC/USDT 15m)")
    print("="*50)
    
    print("\n[ 지난 48시간 기준 ]")
    print(f"▶ 고정 SL/TP (1.0% / 1.5%)")
    print(f"  - 총 매매: {res_fixed_48[0]}회 (승 {res_fixed_48[1]} / 패 {res_fixed_48[2]})")
    print(f"  - 승률: {res_fixed_48[3]:.1f}%")
    print(f"  - 순수익률: {res_fixed_48[4]:.2f}% (레버리지 1x 기준 누적)")
    print(f"  - 추정수익금: ${res_fixed_48[5]:.2f} (진입금 $10, 5x 기준)")
    
    print(f"\n▶ ATR 다이내믹 (SL 1.5배 / TP 2.0배)")
    print(f"  - 총 매매: {res_atr_48[0]}회 (승 {res_atr_48[1]} / 패 {res_atr_48[2]})")
    print(f"  - 승률: {res_atr_48[3]:.1f}%")
    print(f"  - 순수익률: {res_atr_48[4]:.2f}% (레버리지 1x 기준 누적)")
    print(f"  - 추정수익금: ${res_atr_48[5]:.2f} (진입금 $10, 5x 기준)")

    print("\n" + "-"*50)
    print("[ 지난 24시간 기준 ]")
    print(f"▶ 고정 SL/TP (1.0% / 1.5%)")
    print(f"  - 총 매매: {res_fixed_24[0]}회 (승 {res_fixed_24[1]} / 패 {res_fixed_24[2]})")
    print(f"  - 승률: {res_fixed_24[3]:.1f}%")
    print(f"  - 순수익률: {res_fixed_24[4]:.2f}%")
    
    print(f"\n▶ ATR 다이내믹 (SL 1.5배 / TP 2.0배)")
    print(f"  - 총 매매: {res_atr_24[0]}회 (승 {res_atr_24[1]} / 패 {res_atr_24[2]})")
    print(f"  - 승률: {res_atr_24[3]:.1f}%")
    print(f"  - 순수익률: {res_atr_24[4]:.2f}%")

if __name__ == "__main__":
    asyncio.run(main())
