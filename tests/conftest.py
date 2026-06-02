import asyncio
import pytest
import core.logger as logger_store

@pytest.fixture(autouse=True, scope="session")
def ensure_event_loop():
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    yield loop

@pytest.fixture(autouse=True)
def mock_log_file(tmp_path, monkeypatch):
    test_csv = tmp_path / "test_trade_history.csv"
    monkeypatch.setattr(logger_store, "LOG_FILE", str(test_csv))

