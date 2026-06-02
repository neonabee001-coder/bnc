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
    
    print("=" * 60)
    print("OKX LIVE DIAGNOSTICS: POSITIONS & ALGO ORDERS")
    print("=" * 60)
    
    client = MexcClient(api_key, secret_key, passphrase)
    await client.load_markets()
    
    # 1. Fetch positions
    positions = await client.get_positions()
    print("\n--- Positions ---")
    if not positions:
        print("No active positions.")
    for p in positions:
        print(f"Symbol: {p['symbol']} | Side: {p['side'].upper()} | Size: {p['size']} ({p['coins']} coins)")
        print(f"  Entry: {p['entry_price']} | Mark: {p['mark_price']} | PnL: ${p['pnl_usdt']:.4f}")
        
    # 2. Fetch Open/Pending orders (Standard orders)
    print("\n--- Open Standard Orders ---")
    try:
        open_orders = await client.exchange.fetch_open_orders()
        if not open_orders:
            print("No open standard orders.")
        for o in open_orders:
            print(f"ID: {o['id']} | Symbol: {o['symbol']} | Type: {o['type']} | Side: {o['side']} | Price: {o['price']} | Amount: {o['amount']}")
    except Exception as e:
        print(f"Error fetching open orders: {e}")
        
    # 3. Fetch Algo orders (TP/SL/Trigger orders)
    print("\n--- Open Algo/Trigger Orders (TP/SL) ---")
    for ord_type in ["conditional", "oco", "trigger"]:
        try:
            params = {
                "instType": "SWAP",
                "ordType": ord_type
            }
            res = await client.exchange.privateGetTradeOrdersAlgoPending(params)
            algo_list = res.get("data", [])
            print(f"\nOrder Type: {ord_type} (Count: {len(algo_list)})")
            for algo in algo_list:
                print(f"  Algo ID: {algo.get('algoId')} | Symbol: {algo.get('instId')} | State: {algo.get('state')} | Trigger Price: {algo.get('triggerPx')} | Ord Type: {algo.get('ordType')}")
                print(f"    TP Trigger: {algo.get('tpTriggerPx')} | SL Trigger: {algo.get('slTriggerPx')} | Side: {algo.get('side')} | Size: {algo.get('sz')}")
        except Exception as e:
            print(f"  Error fetching {ord_type} algo orders: {e}")
        
    await client.close()

if __name__ == "__main__":
    asyncio.run(main())
