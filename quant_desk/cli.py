import argparse
import json
import os
import sys
from .spec import StrategySpec, SpecError
from .gate import run_gate
from .narrate import explain_spec, explain_gate, honest_warnings
from .trade import place_paper_order, TradeBlocked

# Default strategy when the user (or skill) doesn't supply a spec.
DEFAULT_SPEC = {"kind": "sma_crossover", "params": {"fast": 20, "slow": 50}}

def _resolve_spec(ticker: str, spec_json):
    if spec_json:
        return StrategySpec.from_json(spec_json)
    return StrategySpec(ticker=ticker, kind=DEFAULT_SPEC["kind"],
                        params=dict(DEFAULT_SPEC["params"]))

def _alpaca_keys():
    k, s = os.environ.get("ALPACA_KEY"), os.environ.get("ALPACA_SECRET")
    return {"key": k, "secret": s} if k and s else None

def _cmd_backtest(args) -> int:
    spec = _resolve_spec(args.ticker, args.spec)
    print(explain_spec(spec))
    res = run_gate(spec, window=args.window, cost_bps=args.cost_bps)
    print(explain_gate(res))
    print(f"\n{honest_warnings()}")
    return 0

def _cmd_trade(args) -> int:
    spec = _resolve_spec(args.ticker, args.spec)
    print(explain_spec(spec))
    res = run_gate(spec, window=args.window, cost_bps=args.cost_bps)
    print(explain_gate(res))
    print(f"\n{honest_warnings()}")
    try:
        msg = place_paper_order(res, qty=args.qty, keys=_alpaca_keys())
    except TradeBlocked as e:
        print(f"\n{e}")
        return 1
    print(f"\n{msg}")
    return 0

def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    p = argparse.ArgumentParser(prog="quant-desk")
    sub = p.add_subparsers(dest="cmd", required=True)

    for name in ("run", "backtest"):
        sp = sub.add_parser(name, help="analyze + gate a ticker")
        sp.add_argument("ticker")
        sp.add_argument("--spec", default=None, help="StrategySpec JSON")
        sp.add_argument("--window", default="2y")
        sp.add_argument("--cost-bps", dest="cost_bps", type=float, default=10.0,
                        help="trading cost per position change, in basis points")

    tp = sub.add_parser("trade", help="place a gated paper order")
    tp.add_argument("ticker")
    tp.add_argument("--paper", action="store_true", required=True)
    tp.add_argument("--spec", default=None)
    tp.add_argument("--window", default="2y")
    tp.add_argument("--cost-bps", dest="cost_bps", type=float, default=10.0,
                    help="trading cost per position change, in basis points")
    tp.add_argument("--qty", type=int, default=1)

    args = p.parse_args(argv)
    try:
        if args.cmd in ("run", "backtest"):
            return _cmd_backtest(args)
        if args.cmd == "trade":
            return _cmd_trade(args)
    except SpecError as e:
        print(f"bad strategy spec: {e}")
        return 2
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
