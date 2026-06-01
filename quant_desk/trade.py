from typing import Optional, Dict
from .gate import GateResult

class TradeBlocked(Exception):
    """Raised when a trade is attempted without a passing gate."""

def _make_client(keys: Dict[str, str]):
    # Imported lazily so the package runs with no alpaca-py installed.
    from alpaca.trading.client import TradingClient
    return TradingClient(keys["key"], keys["secret"], paper=True)

def _market_order(ticker: str, qty: int):
    from alpaca.trading.requests import MarketOrderRequest
    from alpaca.trading.enums import OrderSide, TimeInForce
    return MarketOrderRequest(symbol=ticker, qty=qty,
                              side=OrderSide.BUY, time_in_force=TimeInForce.DAY)

def place_paper_order(res: GateResult, qty: int,
                      keys: Optional[Dict[str, str]]) -> str:
    """Place a PAPER buy order - only if the gate passed.

    No keys -> dry run (explains what would happen). Real money is never used:
    Alpaca 'paper' is a simulated account.
    """
    if not res.passed:
        raise TradeBlocked(
            f"{res.spec.ticker}: backtest gate did not pass - no order placed.")

    ticker = res.spec.ticker
    if not keys:
        return (f"DRY RUN: would place a PAPER buy for {qty} share(s) of {ticker}. "
                f"Add free Alpaca paper keys to place it for real (simulated money).")

    client = _make_client(keys)
    order = client.submit_order(order_data=_market_order(ticker, qty))
    return f"Paper order submitted for {qty} {ticker} (order id {order.id})."
