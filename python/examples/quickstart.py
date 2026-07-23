"""Quickstart: build Time Bars from a trade tape, batch and streaming.

Run:  python examples/quickstart.py
"""

from fintech_time_bars import StreamingBarBuilder, construct_bars

config = {
    "intervalSeconds": 60,
    "sessionStarts": {"S1": "2026-01-05T14:30:00.000Z"},
    "emptyBarPolicy": "omit",
    "closePartial": True,
}
trades = [
    {"tradeId": "W1", "timestamp": "2026-01-05T14:30:00.000Z", "session": "S1", "symbol": "SYNTH", "price": 100.0, "volume": 10, "currency": "USD"},
    {"tradeId": "W2", "timestamp": "2026-01-05T14:30:59.999Z", "session": "S1", "symbol": "SYNTH", "price": 101.0, "volume": 5, "currency": "USD"},
    {"tradeId": "W3", "timestamp": "2026-01-05T14:31:00.000Z", "session": "S1", "symbol": "SYNTH", "price": 99.0, "volume": 8, "currency": "USD"},
    {"tradeId": "W4", "timestamp": "2026-01-05T14:33:15.000Z", "session": "S1", "symbol": "SYNTH", "price": 102.0, "volume": 2, "currency": "USD"},
]

# 1) Batch: aggregate the whole tape at once.
for bar in construct_bars(trades, config):
    print(f"bar {bar['intervalIndex']}: O{bar['open']} H{bar['high']} L{bar['low']} C{bar['close']} "
          f"vol={bar['volume']} ({bar['closeReason']})")

# 2) Streaming: emit bars as intervals close (for a live tape).
print("--- streaming ---")
builder = StreamingBarBuilder(config)
for trade in trades:
    for bar in builder.push(trade):
        print(f"closed interval {bar['intervalIndex']} on trade {trade['tradeId']}")
for bar in builder.flush():
    print(f"flushed final interval {bar['intervalIndex']} ({bar['closeReason']})")
