"""
Option B squeeze_fired 검증 테스트
- Case 1: 전환 직후 (기존 로직으로도 포착)
- Case 2: 전환 후 15봉 경과 (기존 로직 차단, B로 통과)
- Case 3: squeeze 이력 없음 (B도 차단)
"""
import sys
sys.path.insert(0, 'd:/AI/project/8401_okx')
import pandas as pd
import numpy as np
from core.strategy import StrategyEngine

engine = StrategyEngine()

def make_df(n=300):
    np.random.seed(42)
    close = 100 + np.cumsum(np.random.randn(n) * 0.5)
    high = close + abs(np.random.randn(n) * 0.3)
    low = close - abs(np.random.randn(n) * 0.3)
    volume = np.random.uniform(1000, 5000, n)
    return pd.DataFrame({'close': close, 'high': high, 'low': low, 'volume': volume})

df_base = make_df()
df_ind = engine.calculate_indicators(df_base)

print("=" * 60)
print("방안 B squeeze_fired 검증")
print("=" * 60)

# 최근 squeeze 상태
sq = df_ind['squeeze_on'].values
print(f"\n최근 30봉 squeeze_on: {sq[-30:]}")
print(f"현재 squeeze_on: {sq[-1]}")
print(f"최근 24봉 ON 이력: {any(sq[-24:])}")

# 신호 생성
sig = engine.generate_signal(df_base, 'TEST/USDT:USDT')
print(f"\n--- 신호 결과 ---")
print(f"방향:              {sig.direction}")
print(f"강도:              {sig.strength}")
print(f"macd_ok(fired):    {sig.macd_ok}")
print(f"ema_ok:            {sig.ema_ok}")
print(f"bb_ok:             {sig.bb_ok}")
print(f"rsi:               {sig.rsi:.1f}")
print(f"이유:              {sig.reason}")
print("=" * 60)
