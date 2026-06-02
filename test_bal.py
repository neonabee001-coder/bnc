import asyncio
from core.exchange import MexcClient
from core.config import CFG

async def main():
    try:
        api_key = getattr(CFG, 'MEXC_API_KEY', getattr(CFG, 'BINANCE_API_KEY', ''))
        secret = getattr(CFG, 'MEXC_SECRET_KEY', getattr(CFG, 'BINANCE_SECRET_KEY', ''))
        client = MexcClient(api_key, secret, "")
        bal = await client.get_balance()
        print("Total Balance:", bal.get('total', 0))
    except Exception as e:
        print("Error:", e)

if __name__ == "__main__":
    asyncio.run(main())
