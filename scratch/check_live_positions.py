import asyncio
import os
import sys
from dotenv import load_dotenv

sys.path.append(os.getcwd())

from core.exchange import MexcClient

async def main():
    load_dotenv(override=True)
    api_key = os.getenv("OKX_API_KEY")
    secret_key = os.getenv("OKX_SECRET_KEY")
    passphrase = os.getenv("OKX_PASSPHRASE") or ""
    
    client = MexcClient(api_key, secret_key, passphrase)
    await client.load_markets()
    positions = await client.get_positions()
    
    print("=" * 60)
    print("CURRENT LIVE POSITIONS")
    print("=" * 60)
    if not positions:
        print("No active positions.")
    for p in positions:
        print(f"Symbol: {p['symbol']}")
        print(f"  Side: {p['side'].upper()} | Size: {p['size']} ({p['coins']} coins)")
        print(f"  Entry Price: {p['entry_price']} | Mark Price: {p['mark_price']}")
        print(f"  PnL: ${p['pnl_usdt']:.4f} ({p['pnl_pct']:.2f}%)")
        print(f"  Margin: ${p['margin']:.4f}")
        
    await client.close()

if __name__ == "__main__":
    asyncio.run(main())
