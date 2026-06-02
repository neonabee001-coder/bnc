# 8401_okx Project Analysis Report

## Project Overview

**Project Name**: AI QUANTUM — OKX Auto-Trading System  
**Type**: Cryptocurrency Futures Trading Bot  
**Exchange**: OKX (Spot & Futures)  
**Language**: Python 3.9+  
**UI Framework**: Streamlit  
**Current Version**: v2.9.0  
**Status**: Active Development

---

## Core Purpose

This is a **fully automated cryptocurrency trading bot** designed to:
- Execute swing/breakout trading strategies on OKX futures market
- Manage positions with dynamic risk controls
- Monitor 25+ cryptocurrency pairs simultaneously
- Provide real-time dashboard for monitoring and manual control
- Target consistent daily returns (1% goal)

---

## Architecture Overview

### Main Components

| Component | File | Purpose |
|-----------|------|---------|
| **Dashboard** | `app.py` | Streamlit UI for monitoring, control, settings |
| **Config** | `core/config.py` | Centralized parameter management (settings.json sync) |
| **Exchange API** | `core/exchange.py` | OKX API v5 client wrapper (CCXT-based) |
| **Strategy Engine** | `core/strategy.py` | Triple-indicator signal generation (TTM Squeeze, AKMCD, SSL) |
| **Trading Engine** | `core/trader.py` | Position entry/exit logic, risk management |
| **Orchestration** | `core/engine.py` | QuantumEngine FSM (7 states, health checks, auto-recovery) |
| **Scanner** | `core/scanner.py` | Real-time market scanning (OHLCV cache, 300+ candles) |
| **History** | `core/history_helper.py` | Trade history aggregation, pairing logic |
| **Alerts** | `core/alert.py` | Telegram notifications (entry, exit, errors) |
| **WebSocket** | `core/websocket_client.py` | Real-time price feeds |
| **Logging** | `core/logger.py` | Structured logging with KST timezone |
| **Stats** | `core/stats.py` | Win rate, ROI, daily metrics tracking |

### Testing & Utilities

| File | Purpose |
|------|---------|
| `harness.py` | Test runner with mock exchange support |
| `core/mock_exchange.py` | MockOKXClient for testing (8 scenarios) |
| `tests/` | 30+ unit/integration tests (FSM, risk, strategy, E2E) |
| `scratch/` | Analysis scripts, optimization tools |

---

## Trading Strategy

### Entry Conditions (4-part signal)

1. **TTM Squeeze Release** — Bollinger Bands break out of Keltner Channel
2. **Momentum (AKMCD)** — MACD histogram direction confirms trend
3. **Trend (SSL)** — SSL channel direction matches momentum
4. **Candle Color** — Green candle for LONG, Red for SHORT

### Optional Filters

- **EMA200** — Price above/below 200-day MA (trend filter)
- **RSI** — Avoid overbought (>75) / oversold (<25)
- **Volume Surge** — 20-day MA × 1.5x multiplier

### Exit Strategy

- **Dynamic SL/TP** — ATR-based (1.5x SL, 2.0x TP multipliers)
- **Trailing Stop** — Lock-in profits at 1.5% gain, callback 0.45%
- **Daily Loss Limit** — Stop all trading if daily loss > $7 USDT
- **Max Holding** — Force close after 4 hours if no direction

---

## Current Configuration (settings.json)

| Parameter | Value | Purpose |
|-----------|-------|---------|
| LEVERAGE | 10x | Position sizing multiplier |
| MARGIN_USDT | 5.0 | Per-position capital |
| MAX_POSITIONS | 5 | Concurrent positions limit |
| SCAN_INTERVAL_SEC | 10 | Market scan frequency |
| STOP_LOSS_PCT | 0.5% | Fixed SL (when dynamic off) |
| TAKE_PROFIT_PCT | 2.0% | Fixed TP (when dynamic off) |
| USE_DYNAMIC_SLTP | True | ATR-based SL/TP active |
| USE_TRAILING_STOP | True | Trailing stop active |
| TRAILING_ACTIVATE_PCT | 1.5% | Profit threshold to activate trailing |
| TRAILING_CALLBACK_PCT | 0.45% | Drawdown to trigger exit |
| DAILY_LOSS_LIMIT_USDT | 7.0 | Daily loss cutoff |
| USE_EMA200_FILTER | True | Trend filter active |
| USE_RSI_FILTER | True | Overbought/oversold filter |
| USE_VOL_FILTER | True | Volume surge filter |
| TIMEFRAME | 15m | Candle period |

---

## Performance Metrics (from stats.json)

| Metric | Value |
|--------|-------|
| Total Trades | 102 |
| Total Wins | 202 |
| Total Losses | 158 |
| Total PnL | $16.80 USDT |
| Daily PnL (2026-05-30) | $2.26 USDT |
| Win Rate | ~56% |
| Seed Capital | $50.00 USDT |
| ROI | 33.6% |

---

## Data & History

### Trade History
- **File**: `data/trade_history.csv`
- **Records**: 1,561 entries (782 exits, 779 entries)
- **Date Range**: 2026-04-22 to 2026-05-30
- **Format**: Timestamp, Symbol, Type (entry/exit), Direction, Price, Quantity, PnL (USDT), PnL (%), Leverage, Order ID

### Issues Detected

1. **Data Inconsistency**: Some trades show in UI but not in CSV (e.g., TRX/USDT entry 2026-05-27 07:15:05, exit 2026-05-30 08:15:19 with PnL +0.14 USDT not found in history)
2. **Mock Data Presence**: "MOCK" order IDs exist in history (test data contamination)
3. **Duplicate Entries**: Some symbols have multiple entry records with same timestamp

---

## Known Issues & Risks

### Critical
- **Data Integrity**: Trade history may contain mock/test data mixed with real trades
- **UI/Backend Sync**: Displayed positions sometimes don't match actual exchange state
- **Ghost Positions**: Positions marked as held but not actually on exchange

### High
- **Leverage Risk**: 10x leverage means 10% adverse move = total loss
- **API Failures**: No graceful degradation if OKX API becomes unavailable
- **Network Interruption**: Bot can't manage positions if internet drops

### Medium
- **Slippage**: Fixed SL/TP may not execute in volatile markets
- **Funding Rates**: Perpetual futures funding costs not accounted for
- **Liquidation Risk**: Rapid market moves can trigger liquidation before SL

---

## Development Status

### Completed Features
- ✅ Core trading engine (FSM-based)
- ✅ Real-time dashboard (Streamlit)
- ✅ Dynamic SL/TP (ATR-based)
- ✅ Trailing stop logic
- ✅ Multi-filter entry conditions
- ✅ Risk management gates
- ✅ Trade history tracking
- ✅ Telegram alerts
- ✅ Mock exchange for testing
- ✅ 30+ unit/integration tests

### In Progress / Needs Work
- ⚠️ Data integrity validation
- ⚠️ Mock data cleanup
- ⚠️ UI/backend sync verification
- ⚠️ Performance optimization (scanner speed)
- ⚠️ Error recovery mechanisms

---

## File Statistics

- **Total Python Files**: ~40
- **Core Modules**: 12
- **Test Files**: 9
- **Lines of Code**: ~8,000+ (core + tests)
- **Documentation**: 10+ markdown files

---

## Deployment

### Local Development
```bash
streamlit run app.py --server.port 8401
```

### Production (VPS)
```bash
nohup streamlit run app.py --server.port 8401 &
# or systemd service
```

### Requirements
- Python 3.9+
- OKX API v5 credentials
- Internet connection (24/7 for auto-trading)
- ~500MB disk space (for history, cache)

---

## Key Observations

1. **Mature Codebase**: Well-structured with clear separation of concerns
2. **Safety-First Design**: Multiple risk gates, position limits, daily loss cutoffs
3. **Test Coverage**: Comprehensive test suite with mock exchange
4. **Active Development**: Recent commits show ongoing refinement (v2.9.0)
5. **Data Quality Issues**: Trade history contains inconsistencies that need investigation
6. **Mock Data Contamination**: Test data mixed with production data

---

## Recommendations

1. **Immediate**: Audit trade history for mock/test data contamination
2. **Short-term**: Implement data validation layer to prevent UI/backend sync issues
3. **Medium-term**: Add performance monitoring and optimization
4. **Long-term**: Consider multi-exchange support, advanced risk analytics

