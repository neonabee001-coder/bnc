import asyncio
import os
from dotenv import load_dotenv
from core.exchange import BinanceClient

load_dotenv()

async def main():
    client = BinanceClient(api_key=os.getenv("BINANCE_API_KEY"), secret_key=os.getenv("BINANCE_SECRET_KEY"))
    bal = await client.get_balance()
    print("Binance Balance:", bal)

asyncio.run(main())
