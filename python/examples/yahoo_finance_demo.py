"""Market-data demo: build Time Bars from a tape, and view Yahoo daily bars.

    python examples/yahoo_finance_demo.py            # offline: construct bars from the tape
    python examples/yahoo_finance_demo.py AAPL       # live: Yahoo daily rows as 1-day time bars

Note: Yahoo Finance does not expose tick data, so bar *construction* runs on the
committed synthetic tape; the live path shows Yahoo's already-aggregated bars.
"""

import sys
from pathlib import Path

from fintech_time_bars import construct_bars, load_trades

TAPE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "trade_tape.csv"
CONFIG = {
    "intervalSeconds": 60,
    "sessionStarts": {"S1": "2026-01-05T14:30:00.000Z"},
    "emptyBarPolicy": "omit",
    "closePartial": True,
}


def main() -> None:
    if len(sys.argv) > 1:
        symbol = sys.argv[1]
        from fintech_time_bars import fetch_yahoo_daily_bars

        print(f"Yahoo daily bars for {symbol} (each row is a 1-day time bar):")
        for bar in fetch_yahoo_daily_bars(symbol, period="1mo")[-5:]:
            print(f"  {bar['session']}: O{bar['open']:.2f} H{bar['high']:.2f} L{bar['low']:.2f} C{bar['close']:.2f}")
    else:
        bars = construct_bars(load_trades(TAPE), CONFIG)
        print(f"Constructed {len(bars)} time bars from the synthetic tape:")
        for bar in bars:
            print(f"  interval {bar['intervalIndex']}: C{bar['close']} vol={bar['volume']} ({bar['closeReason']})")


if __name__ == "__main__":
    main()
