import numpy as np
import pandas as pd

TRADING_DAYS = 252

def stats(equity: pd.Series, daily_ret: pd.Series) -> dict:
    """Summary stats for an equity curve and its daily returns."""
    total_ret = float(equity.iloc[-1] / equity.iloc[0] - 1.0)
    sharpe = 0.0
    sd = float(daily_ret.std())
    if sd > 0:
        sharpe = float(np.sqrt(TRADING_DAYS) * daily_ret.mean() / sd)
    roll_max = equity.cummax()
    max_dd = float(((equity - roll_max) / roll_max).min())
    return {"total_return": total_ret, "sharpe": sharpe, "max_drawdown": max_dd}
