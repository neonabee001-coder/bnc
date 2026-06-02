import asyncio
import os
import sys
from dotenv import load_dotenv
import pandas as pd

sys.path.append(os.getcwd())

from core.engine import QuantumEngine
from core.strategy import Signal
from core.config import CFG

async def run_scan_and_check(engine):
    # This function will run inside the engine's background thread loop
    engine.scanner._running = True
    await engine.scanner._run_once()
    
    results = engine.scanner.scan_results
    return results

def main():
    load_dotenv(override=True)
    ak = os.getenv("OKX_API_KEY")
    sk = os.getenv("OKX_SECRET_KEY")
    pw = os.getenv("OKX_PASSPHRASE") or ""
    
    engine = QuantumEngine()
    success, msg = engine.initialize(ak, sk, pw)
    if not success:
        print(f"Failed to initialize engine: {msg}")
        return
        
    print("=" * 70)
    print("SIMULATING LIVE SIGNALS AND FILTERS CHECK (THREAD-SAFE)")
    print("=" * 70)
    
    # Run scanner in the engine's loop
    future = asyncio.run_coroutine_threadsafe(run_scan_and_check(engine), engine._loop)
    results = future.result()
    
    print(f"Total analyzed symbols: {len(results)}")
    print("\n--- Details of Active / Squeeze Fired Signals ---")
    
    found_any = False
    for res in results:
        sym = res["symbol"]
        
        # We can extract cache and indicators from the engine's loop
        def get_indicators():
            df = engine.scanner._ohlcv_cache.get(sym)
            if df is None or df.empty:
                return None, None
            df_ind = engine.scanner.strategy.calculate_indicators(df)
            return df, df_ind
            
        future_ind = asyncio.run_coroutine_threadsafe(asyncio.to_thread(get_indicators), engine._loop)
        df, df_ind = future_ind.result()
        
        if df_ind is None or df_ind.empty or len(df_ind) < 10:
            continue
            
        curr = df_ind.iloc[-1]
        
        # Check if squeeze fired in last 8 candles (our new lookback)
        squeeze_fired = False
        lookback = CFG.SQUEEZE_LOOKBACK
        fired_idx = -1
        for i in range(1, lookback + 1):
            if len(df_ind) >= i + 1:
                if df_ind.iloc[-(i+1)]['squeeze_on'] and not df_ind.iloc[-i]['squeeze_on']:
                    squeeze_fired = True
                    fired_idx = i
                    break
                    
        if squeeze_fired:
            found_any = True
            # Evaluate strategy signal in engine loop
            future_sig = asyncio.run_coroutine_threadsafe(
                asyncio.to_thread(engine.scanner.strategy.generate_signal, df, sym),
                engine._loop
            )
            sig = future_sig.result()
            
            print(f"\nSymbol: {sym} (Squeeze Fired {fired_idx} bars ago)")
            print(f"  Price: {sig.close} | EMA 200: {sig.ema200:.4f}")
            print(f"  RSI: {sig.rsi:.2f} (RSI OK: {sig.rsi_ok})")
            
            # Check volume MA
            vol_val = curr.get('volume', 0.0)
            vol_ma_val = curr.get('vol_ma', 0.0)
            vol_mult = CFG.VOL_SURGE_MULT
            vol_surge_ok = vol_val > (vol_ma_val * vol_mult) if vol_ma_val > 0 else True
            print(f"  Volume: {vol_val:,.1f} | 20-MA: {vol_ma_val:,.1f} | Surge threshold: {vol_ma_val * vol_mult:,.1f}")
            print(f"  Volume Surge OK: {vol_surge_ok}")
            
            # Trend, Momentum, Candle
            candle_color = curr.get('candle_color', '')
            print(f"  Candle Color: {candle_color} (Long cond: blue, Short cond: red)")
            print(f"  MACD Hist: {sig.macd_hist:.6f} (Long cond: >0, Short cond: <0)")
            print(f"  EMA Guard OK: {sig.ema200_ok}")
            print(f"  Final Signal Direction: {sig.direction.upper()}")
            print(f"  Block/Execution Reason: {sig.reason}")
            
    if not found_any:
        print("No squeeze breakouts (Fired) detected in the lookback window for any of the analyzed symbols.")
        
    # Close client
    asyncio.run_coroutine_threadsafe(engine.client.close(), engine._loop).result()

if __name__ == "__main__":
    main()
