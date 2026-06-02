import asyncio
from core.engine import QuantumEngine

engine = QuantumEngine.get_instance()
ak = "fd67e23d-8857-4ef4-9761-39b0b0cd13bd"
sk = "57172B2A5F19E6FBF808161AE40BFB00"
pw = "COco@@5454"

success, msg = engine.initialize(ak, sk, pw)
print("Success:", success)
print("Msg:", msg)
