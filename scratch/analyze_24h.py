import pandas as pd
from datetime import datetime, timedelta

df = pd.read_csv('data/trade_history.csv', encoding='utf-8-sig')
df.columns = ['time','symbol','status','side','price','amount','pnl_usdt','pnl_pct','leverage','order_id','pos_id']
df['time'] = pd.to_datetime(df['time'])
df = df.sort_values('time')

cutoff = datetime.now() - timedelta(hours=24)
recent = df[df['time'] >= cutoff].copy()

print("=" * 60)
print("24시간 거래 내역 분석")
print("=" * 60)
print(f"총 거래: {len(recent)}건")
print()

# PnL 발생 건 (청산)
closed = recent[recent['pnl_usdt'] != 0].copy()
print(f"PnL 발생 거래: {len(closed)}건")

if len(closed) > 0:
    for _, row in closed.iterrows():
        pnl = row['pnl_usdt']
        sign = "+" if pnl >= 0 else ""
        print(f"  {row['time'].strftime('%H:%M')}  {row['symbol']:<22} {row['status']:<6}  PnL: {sign}{pnl:.4f} USDT  ({sign}{row['pnl_pct']:.2f}%)")
    print()
    total = closed['pnl_usdt'].sum()
    wins = (closed['pnl_usdt'] > 0).sum()
    losses = (closed['pnl_usdt'] < 0).sum()
    sign = "+" if total >= 0 else ""
    print(f"합계 PnL:  {sign}{total:.4f} USDT")
    print(f"승/패:     {wins}승 {losses}패")
else:
    print("청산 PnL 없음 (진입/청산 기록만 있음)")
    print()
    print("--- 최근 거래 10건 ---")
    cols = ['time','symbol','status','side','price','pnl_usdt']
    for _, row in recent[cols].tail(10).iterrows():
        print(f"  {row['time'].strftime('%m-%d %H:%M')}  {row['symbol']:<22} {row['status']:<6}  {row['side']:<4}  PnL:{row['pnl_usdt']:.4f}")
