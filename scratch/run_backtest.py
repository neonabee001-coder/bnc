import ccxt
import pandas as pd
import numpy as np
from datetime import datetime, timedelta, timezone

def fetch_data(symbol, timeframe, days=5):
    exchange = ccxt.okx()
    since = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp() * 1000)
    ohlcvs = []
    while True:
        try:
            batch = exchange.fetch_ohlcv(symbol, timeframe, since=since, limit=100)
            if not batch:
                break
            ohlcvs.extend(batch)
            since = batch[-1][0] + 1
            if since >= int(datetime.now(timezone.utc).timestamp() * 1000):
                break
        except Exception as e:
            print("Fetch error:", e)
            break
    df = pd.DataFrame(ohlcvs, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
    df.set_index('timestamp', inplace=True)
    return df

def run():
    import sys
    sys.path.append('.')
    from core.strategy import StrategyEngine
    
    print("Fetching data...")
    df = fetch_data('BTC/USDT:USDT', '15m', days=7)
    print(f"Fetched {len(df)} candles.")
    
    engine = StrategyEngine()
    df_ind = engine.calculate_indicators(df)
    
    def simulate(use_atr):
        trades = []
        position = None
        for i in range(5, len(df_ind)):
            curr = df_ind.iloc[i]
            prev_df = df_ind.iloc[:i]
            
            if position:
                entry_price = position['entry_price']
                side = position['side']
                sl = position['sl']
                tp = position['tp']
                
                high = curr['high']
                low = curr['low']
                closed = False
                exit_price = 0
                
                if side == 'long':
                    if low <= sl:
                        exit_price = sl
                        closed = True
                    elif high >= tp:
                        exit_price = tp
                        closed = True
                else:
                    if high >= sl:
                        exit_price = sl
                        closed = True
                    elif low <= tp:
                        exit_price = tp
                        closed = True
                        
                if closed:
                    pnl = (exit_price - entry_price) / entry_price if side == 'long' else (entry_price - exit_price) / entry_price
                    trades.append({
                        'exit_time': df_ind.index[i],
                        'pnl_pct': pnl
                    })
                    position = None
                continue
                
            sig = engine.generate_signal(prev_df, 'BTC/USDT:USDT')
            if sig.direction in ['long', 'short']:
                entry_price = sig.close
                if use_atr and sig.atr > 0:
                    atr_pct = sig.atr / entry_price
                    sl_pct = atr_pct * 1.5
                    tp_pct = atr_pct * 2.0
                else:
                    sl_pct = 0.01
                    tp_pct = 0.015
                
                if sig.direction == 'long':
                    position = {'side': 'long', 'entry_price': entry_price, 'sl': entry_price*(1-sl_pct), 'tp': entry_price*(1+tp_pct)}
                else:
                    position = {'side': 'short', 'entry_price': entry_price, 'sl': entry_price*(1+sl_pct), 'tp': entry_price*(1-tp_pct)}
        return trades

    print("Simulating fixed...")
    trades_fixed = simulate(False)
    print("Simulating ATR...")
    trades_atr = simulate(True)
    
    now = df.index[-1]
    time_24h_ago = now - timedelta(hours=24)
    time_48h_ago = now - timedelta(hours=48)
    
    def analyze(trades, start_time):
        t_filtered = [t for t in trades if t['exit_time'] >= start_time]
        wins = [t for t in t_filtered if t['pnl_pct'] > 0]
        losses = [t for t in t_filtered if t['pnl_pct'] <= 0]
        win_rate = len(wins) / len(t_filtered) * 100 if t_filtered else 0
        total_pnl = sum(t['pnl_pct'] for t in t_filtered) * 100
        amount_usd = sum(10 * 5 * t['pnl_pct'] for t in t_filtered)
        return len(t_filtered), len(wins), len(losses), win_rate, total_pnl, amount_usd

    for period, t_start in [("48시간", time_48h_ago), ("24시간", time_24h_ago)]:
        rf = analyze(trades_fixed, t_start)
        ra = analyze(trades_atr, t_start)
        print(f"\n[ {period} 기준 ]")
        print(f"▶ 고정 SL/TP (1.0% / 1.5%)")
        print(f"  - 총 {rf[0]}매매 (승 {rf[1]}/패 {rf[2]}), 승률: {rf[3]:.1f}%, 누적수익률: {rf[4]:.2f}%, 추정수익: ${rf[5]:.2f}")
        print(f"▶ ATR 다이내믹 (SL 1.5배 / TP 2.0배)")
        print(f"  - 총 {ra[0]}매매 (승 {ra[1]}/패 {ra[2]}), 승률: {ra[3]:.1f}%, 누적수익률: {ra[4]:.2f}%, 추정수익: ${ra[5]:.2f}")

if __name__ == "__main__":
    run()
