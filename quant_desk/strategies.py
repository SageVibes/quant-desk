import pandas as pd
from .spec import StrategySpec

def _rsi(px: pd.Series, period: int) -> pd.Series:
    """Wilder's RSI."""
    delta = px.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0.0, pd.NA)
    return 100 - (100 / (1 + rs))

def _sma_crossover(px, fast, slow):
    fast_ma = px.rolling(int(fast)).mean()
    slow_ma = px.rolling(int(slow)).mean()
    return (fast_ma > slow_ma).astype(float)

def _rsi_threshold(px, period, buy_below, sell_above):
    rsi = _rsi(px, int(period))
    raw = pd.Series(index=px.index, dtype="float64")
    raw[rsi < buy_below] = 1.0
    raw[rsi > sell_above] = 0.0
    return raw.ffill().fillna(0.0)

def _momentum(px, lookback):
    return (px > px.shift(int(lookback))).astype(float)

def build_signal(spec: StrategySpec, px: pd.Series) -> pd.Series:
    """Return a position series (1.0 long, 0.0 flat), shifted to avoid look-ahead."""
    p = spec.params
    if spec.kind == "sma_crossover":
        raw = _sma_crossover(px, p["fast"], p["slow"])
    elif spec.kind == "rsi_threshold":
        raw = _rsi_threshold(px, p["period"], p["buy_below"], p["sell_above"])
    elif spec.kind == "momentum":
        raw = _momentum(px, p["lookback"])
    else:
        raise ValueError(f"unknown strategy kind: {spec.kind!r}")
    return raw.shift(1).fillna(0.0)
