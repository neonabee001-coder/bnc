import asyncio
import ccxt.async_support as ccxt_async
import os
from dotenv import load_dotenv

load_dotenv(override=True)

async def main():
    ak = os.getenv("MEXC_API_KEY", "")
    sk = os.getenv("MEXC_SECRET_KEY", "")
    print(f"AK: {ak}")
    
    exchange = ccxt_async.mexc({
        "apiKey": ak,
        "secret": sk,
        "options": {
            "defaultType": "swap",
        }
    })
    try:
        await exchange.load_markets()
        print("load_markets SUCCESS")
        bal = await exchange.fetch_balance()
        print("fetch_balance SUCCESS")
    except Exception as e:
        print(f"ERROR: {e}")
    finally:
        await exchange.close()

asyncio.run(main())
