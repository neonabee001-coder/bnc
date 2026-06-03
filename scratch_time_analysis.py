import asyncio
import pandas as pd
from datetime import datetime, timedelta, timezone
from core.strategy import StrategyEngine
from core.exchange import BinanceClient
from core.config import CFG

async def run_backtest():
    client = BinanceClient("", "", "")
    await client.load_markets()
    strategy = StrategyEngine()

    symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT", "BNBUSDT", "PEPEUSDT", "WIFUSDT", "ZECUSDT", "IRYSUSDT"]
    
    days = 7
    print(f"=== [AI QUANTUM] 최근 {days}일간 시간대별(KST) 시그널 빈도 분석 ===")
    
    limit = int((days * 24 * 60) / 15)
    fetch_limit = limit + 250
    
    hour_counts = {h: 0 for h in range(24)}
    total_signals = 0
    
    for sym in symbols:
        try:
            ohlcv = await client.get_ohlcv(sym, timeframe=CFG.TIMEFRAME, limit=fetch_limit)
            if ohlcv is None or len(ohlcv) == 0:
                continue
                
            if isinstance(ohlcv, pd.DataFrame):
                df = ohlcv
            else:
                df = pd.DataFrame(ohlcv, columns=["timestamp", "open", "high", "low", "close", "volume"])
            
            for i in range(250, len(df)):
                sub_df = df.iloc[:i+1].copy()
                sig = strategy.generate_signal(sub_df, sym)
                required_strength = 90 if getattr(sig, "strategy_type", "") == "Mean Reversion" else 85
                
                if getattr(sig, "direction", "neutral") in ["long", "short"] and getattr(sig, "strength", 0) >= required_strength:
                    # timestamp 추출
                    ts = sub_df.index[-1]
                    # KST 변환 (UTC + 9)
                    # exchange.py에서 이미 datetime 객체로 변환되었음
                    dt_kst = ts + timedelta(hours=9)
                    hour_counts[dt_kst.hour] += 1
                    total_signals += 1
        except Exception as e:
            print(f"Error on {sym}: {e}")
            pass
            
    print(f"\n[최근 {days}일간 총 발생 시그널: {total_signals}회]")
    print("시간대(KST) | 발생 횟수 | 비율")
    print("-" * 35)
    
    for h in range(24):
        count = hour_counts[h]
        ratio = (count / total_signals * 100) if total_signals > 0 else 0
        bar = "█" * int(ratio)
        print(f"{h:02d}시       | {count:4d}회 | {ratio:5.1f}% {bar}")
        
    sorted_hours = sorted(hour_counts.items(), key=lambda x: x[1], reverse=True)
    print("\n[진입이 가장 활발한 시간대 Top 3 (KST)]")
    for i, (h, c) in enumerate(sorted_hours[:3]):
        print(f"{i+1}. {h:02d}시 ({c}회)")

if __name__ == "__main__":
    asyncio.run(run_backtest())
