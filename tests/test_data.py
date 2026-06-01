import pandas as pd
import pytest
from quant_desk.data import load_prices

@pytest.mark.network
def test_load_prices_returns_series():
    px = load_prices("AAPL", period="1mo")
    assert isinstance(px, pd.Series)
    assert len(px) > 5
    assert px.notna().all()

def test_missing_ticker_raises(monkeypatch):
    import quant_desk.data as data
    monkeypatch.setattr(data.yf, "download",
                        lambda *a, **k: pd.DataFrame())
    with pytest.raises(ValueError):
        data.load_prices("ZZZZNOPE")
