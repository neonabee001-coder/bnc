import sys
import os
from dotenv import load_dotenv

# load_dotenv MUST be before importing core.engine if any module requires it
load_dotenv(override=True)

from core.engine import QuantumEngine

def main():
    engine = QuantumEngine.get_instance()
    ak = os.getenv("MEXC_API_KEY", "")
    sk = os.getenv("MEXC_SECRET_KEY", "")
    
    print(f"API Key present: {bool(ak)}")
    print(f"Secret Key present: {bool(sk)}")
    
    success, msg = engine.initialize(ak, sk, "")
    print(f"Initialize result: {success}, {msg}")
    print(f"Engine is_ready: {engine.is_ready}")
    print(f"Engine state: {engine.state}")

main()
