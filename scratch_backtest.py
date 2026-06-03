import asyncio
import pandas as pd
from datetime import datetime, timedelta, timezone
from core.strategy import StrategyEngine
from core.exchange import BinanceClient
from core.config import CFG

async def run_backtest():
    # BinanceClient 초기화 (키 없어도 OHLCV 등 public API는 됨)
    client = BinanceClient("", "", "")
    await client.load_markets()
    strategy = StrategyEngine()

    # 테스트할 주요 페어
    symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT"]
    
    # 과거 시간 (1일, 2일, 3일, 7일)
    periods = {
        "24H": 1,
        "48H": 2,
        "72H": 3,
        "1Week": 7
    }

    print("=== [AI QUANTUM] 과거 기간별 시그널 백테스트 (현재 설정 기준) ===")
    print(f"기준봉: {CFG.TIMEFRAME}, ADX: {CFG.REGIME_ADX_THRESHOLD}, KC: {CFG.TTM_KC_MULT}, 롱거래량: {CFG.VOL_SURGE_MULT}")
    print("-" * 60)

    for period_name, days in periods.items():
        print(f"\n▶ 기간: 최근 {period_name}")
        total_signals = 0
        
        for sym in symbols:
            # 바이낸스의 15m 봉 개수 산출
            limit = int((days * 24 * 60) / 15)
            # 여유분 추가 (이동평균선 EMA200 등 계산을 위해 +250개)
            fetch_limit = limit + 250
            
            try:
                ohlcv = await client.get_ohlcv(sym, timeframe=CFG.TIMEFRAME, limit=fetch_limit)
                if ohlcv is None or len(ohlcv) == 0:
                    continue
                    
                if isinstance(ohlcv, pd.DataFrame):
                    df = ohlcv
                else:
                    df = pd.DataFrame(ohlcv, columns=["timestamp", "open", "high", "low", "close", "volume"])
                
                # 순차적으로 백테스팅 (과거 시점부터 현재까지 윈도우 슬라이딩)
                sym_signals = 0
                
                # 최소 250번째 인덱스부터 시작해야 지표(EMA200 등)가 계산됨
                for i in range(250, len(df)):
                    # 현재 시점까지의 데이터만 슬라이싱해서 Strategy에 주입
                    sub_df = df.iloc[:i+1].copy()
                    
                    sig = strategy.generate_signal(sub_df, sym)
                    # 강도 조건 (Trader.py에서 Mean Reversion 90, Breakout 85)
                    required_strength = 90 if getattr(sig, "strategy_type", "") == "Mean Reversion" else 85
                    
                    if sig.direction in ["long", "short"] and getattr(sig, "strength", 0) >= required_strength:
                        sym_signals += 1
                        # print(f"  [발생] {sym} | {pd.to_datetime(sub_df.iloc[-1]['timestamp'], unit='ms')} | {sig.direction.upper()} | 강도:{sig.strength}")
                        
                print(f"  - {sym}: 시그널 {sym_signals}회 발생")
                total_signals += sym_signals
            except Exception as e:
                import traceback
                print(f"  - {sym}: 오류 발생 ({e})")
                traceback.print_exc()
                
        print(f"  => {period_name} 동안 위 {len(symbols)}개 종목에서 총 {total_signals}회의 유효 진입 신호(커트라인 통과) 발생")

if __name__ == "__main__":
    asyncio.run(run_backtest())
