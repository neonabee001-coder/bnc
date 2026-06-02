import asyncio
from dotenv import load_dotenv
import os
from core.exchange import MexcClient

async def main():
    load_dotenv(override=True)
    ak = os.getenv("MEXC_API_KEY", "")
    sk = os.getenv("MEXC_SECRET_KEY", "")
    client = MexcClient(ak, sk)
    res = await client.load_markets()
    print("load_markets result:", res)
    await client.close()

asyncio.run(main())
