import re

with open("core/exchange.py", "r", encoding="utf-8") as f:
    content = f.read()

# Add cancel_algo_orders alias
if "def cancel_algo_orders" not in content:
    old_method = "    async def cancel_all_orders(self, symbol: str) -> bool:"
    new_method = """    async def cancel_all_orders(self, symbol: str) -> bool:
        pass

    async def cancel_algo_orders(self, symbol: str) -> bool:
        '''Alias for cancel_all_orders for Binance'''
        return await self.cancel_all_orders(symbol)"""
    
    # We will just insert it safely
    content = content.replace(
        "    async def cancel_all_orders(self, symbol: str) -> bool:\n",
        "    async def cancel_algo_orders(self, symbol: str) -> bool:\n        return await self.cancel_all_orders(symbol)\n\n    async def cancel_all_orders(self, symbol: str) -> bool:\n"
    )

with open("core/exchange.py", "w", encoding="utf-8") as f:
    f.write(content)
