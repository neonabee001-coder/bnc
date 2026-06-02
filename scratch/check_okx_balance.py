import asyncio
import os
from dotenv import load_dotenv
from core.exchange import MexcClient

async def main():
    load_dotenv(override=True)
    api_key = os.getenv("OKX_API_KEY")
    secret_key = os.getenv("OKX_SECRET_KEY")
    passphrase = os.getenv("OKX_PASSPHRASE") or ""
    
    client = MexcClient(api_key, secret_key, passphrase)
    await client.load_markets()
    bal = await client.get_balance()
    print(f"BALANCE_TOTAL: {bal.get('total')}")

if __name__ == "__main__":
    asyncio.run(main())
