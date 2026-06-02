import asyncio
import os
import sys
from dotenv import load_dotenv

sys.path.append(os.getcwd())

from core.engine import QuantumEngine
from core.strategy import Signal
from core.config import CFG

async def main():
    load_dotenv(override=True)
    api_key = os.getenv("OKX_API_KEY")
    secret_key = os.getenv("OKX_SECRET_KEY")
    passphrase = os.getenv("OKX_PASSPHRASE") or ""
    
    engine = QuantumEngine()
    success, msg = engine.initialize(api_key, secret_key, passphrase)
    if not success:
        print(f"Failed to initialize engine: {msg}")
        return
        
    print("=" * 60)
    print("QUANTUM ENGINE TRADER DIAGNOSTICS (THREAD-SAFE)")
    print("=" * 60)
    
    # 1. Check dashboard metrics
    data = engine.get_dashboard_data()
    print(f"Exchange ID: {CFG.EXCHANGE_ID}")
    print(f"Total Balance: ${data.get('total_balance', 0.0):.4f}")
    print(f"Free Margin:   ${data.get('free_margin', 0.0):.4f}")
    print(f"Used Margin:   ${data.get('used_margin', 0.0):.4f}")
    print(f"Positions:     {data.get('positions', [])}")
    print(f"Engine State:  {engine.state.name}")
    print(f"Trader Enabled: {engine.trader.enabled if engine.trader else False}")
    
    if not engine.trader:
        print("Trader not initialized!")
        await asyncio.run_coroutine_threadsafe(engine.client.close(), engine._loop)
        return
        
    # 2. Check trader state
    trader = engine.trader
    print("\n--- Trader State ---")
    print(f"allow_long:  {trader.allow_long}")
    print(f"allow_short: {trader.allow_short}")
    print(f"orders_today: {trader.orders_today}")
    print(f"daily_pnl_usdt: {trader.daily_pnl_usdt}")
    print(f"global_cooldown: {trader.global_cooldown_until}")
    
    # 3. Evaluate Risk Check for a Mock Signal in engine loop
    print("\n--- Evaluating Risk Check for Mock LONG Signal ---")
    mock_sig = Signal(
        symbol="BTC/USDT:USDT",
        direction="long",
        strength=100,
        ema_ok=True,
        bb_ok=True,
        macd_ok=True,
        close=70000.0,
        ema200=69000.0,
        bb_upper=72000.0,
        bb_lower=68000.0,
        macd_hist=10.0,
        reason="Test",
        rsi=50.0,
        rsi_ok=True,
        ema200_ok=True,
        atr=1000.0
    )
    
    future = asyncio.run_coroutine_threadsafe(trader._risk_check(mock_sig), engine._loop)
    passed, reason = future.result()
    print(f"Risk Check Result: {'PASSED' if passed else 'BLOCKED'}")
    print(f"Reason: {reason}")
    
    # 4. Check Config Parameters
    print("\n--- Config Parameters ---")
    print(f"MARGIN_USDT: {CFG.MARGIN_USDT}")
    print(f"MAX_POSITIONS: {CFG.MAX_POSITIONS}")
    print(f"MIN_REQUIRED_BALANCE_USDT: {CFG.MIN_REQUIRED_BALANCE_USDT}")
    print(f"DAILY_LOSS_LIMIT_USDT: {CFG.DAILY_LOSS_LIMIT_USDT}")
    print(f"MAX_DRAWDOWN_PCT: {CFG.MAX_DRAWDOWN_PCT}")
    
    # Close exchange client session in engine loop
    asyncio.run_coroutine_threadsafe(engine.client.close(), engine._loop).result()

if __name__ == "__main__":
    asyncio.run(main())
