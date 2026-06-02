import asyncio
from core.engine import QuantumEngine
import os
from dotenv import load_dotenv

load_dotenv(override=True)

engine = QuantumEngine.get_instance()
ak = os.getenv("MEXC_API_KEY")
sk = os.getenv("MEXC_SECRET_KEY")
pw = os.getenv("MEXC_PASSPHRASE", "")

success, msg = engine.initialize(ak, sk, pw)
print("Success:", success)
print("Msg:", msg)

