import os
import asyncio
from dotenv import load_dotenv
from core.exchange import MexcClient

load_dotenv(override=True)

async def test():
    ak = os.getenv("MEXC_API_KEY")
    sk = os.getenv("MEXC_SECRET_KEY")
    pw = os.getenv("MEXC_PASSPHRASE", "")
    print(f"AK: {ak[:5]}... SK: {sk[:5]}... PW: {pw}")
    
    client = MexcClient(ak, sk, pw)
    res = await client.load_markets()
    print("Markets loaded:", res)

    balance = await client.fetch_balance()
    print("Balance USDT:", balance.get("USDT", {}).get("total"))

if __name__ == "__main__":
    asyncio.run(test())
