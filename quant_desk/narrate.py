from .spec import StrategySpec
from .gate import GateResult

def explain_spec(spec: StrategySpec) -> str:
    p = spec.params
    if spec.kind == "sma_crossover":
        return (f"Plan: buy {spec.ticker} when its {int(p['fast'])}-day average "
                f"price rises above its {int(p['slow'])}-day average, and move back "
                f"to cash when it falls below. In plain terms: ride upswings, step "
                f"aside in downswings.")
    if spec.kind == "rsi_threshold":
        return (f"Plan: buy {spec.ticker} when it looks 'oversold' (RSI below "
                f"{p['buy_below']:.0f} — a momentum gauge from 0-100) and sell when "
                f"'overbought' (RSI above {p['sell_above']:.0f}).")
    if spec.kind == "momentum":
        return (f"Plan: hold {spec.ticker} only while its price is higher than it "
                f"was {int(p['lookback'])} days ago - stay in while it's trending up.")
    return f"Plan: {spec.kind} on {spec.ticker}."

def explain_gate(res: GateResult) -> str:
    s, b = res.strat_stats, res.bench_stats
    lines = [
        f"Safety gate - tested on real prices {res.window_start} to {res.window_end}:",
        f"  The strategy returned {s['total_return']:.0%}. "
        f"Just holding the S&P 500 returned {b['total_return']:.0%}.",
        f"  Checks  ->  beat the market: {'yes' if res.beat_spy else 'no'} | "
        f"steady enough (positive Sharpe): {'yes' if res.positive_sharpe else 'no'} | "
        f"calmer than just holding the stock (drawdown): {'yes' if res.dd_ok else 'no'}",
    ]
    if res.passed:
        lines.append("  Verdict: PASS - the strategy cleared every check. "
                     "Paper trading is unlocked.")
    else:
        lines.append("  Verdict: BLOCKED - it failed at least one check. "
                     "A strategy that doesn't clearly beat 'just buy the index' "
                     "isn't worth your money, so no trade.")
    return "\n".join(lines)
