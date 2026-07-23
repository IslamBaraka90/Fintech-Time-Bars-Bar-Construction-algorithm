# Fintech Time Bars — Bar Construction Algorithm

> A canonical, well-specified, **cross-language (Python + TypeScript)** reference
> implementation of **Time Bars** — aggregating a finalized trade tape into
> fixed-duration, session-anchored, left-closed OHLCV bars — with a **streaming
> (incremental) builder** for live tapes and strict, auditable validation.

<p>
  <img alt="Python" src="https://img.shields.io/badge/python-3.10%2B-blue">
  <img alt="TypeScript" src="https://img.shields.io/badge/typescript-5.7%2B-3178c6">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-green">
  <img alt="Tests" src="https://img.shields.io/badge/tests-18%20py%20%2F%2017%20ts-brightgreen">
</p>

**📖 Full article (canonical):** **[Time Bars — The Fintech Builder](https://thefintechbuilder.com/market-data-engineering/bar-construction/time-bars/)**

This repository is the runnable, production-oriented companion to that article.
The article teaches the concept; this repo is the code you install and build on.

🧭 **Browse all algorithms:** [Awesome FinTech Algorithms](https://github.com/IslamBaraka90/Fintech-Algorithms-Awesome) — the full index of the library.
🗂️ **This algorithm's domain:** [Market Data Engineering](https://thefintechbuilder.com/domains/market-data-engineering/) › **Bar Construction**

| | |
|---|---|
| **Catalog topic** | `D01-F01-A01` |
| **Domain** | D01 — Market Data Engineering |
| **Family** | D01-F01 — Bar Construction |
| **Difficulty** | 1 / 5 |
| **Languages** | Python, TypeScript |
| **Foundation for** | every price series, indicator, and backtest |

---

## Table of contents

- [What are Time Bars?](#what-are-time-bars)
- [The rules that actually bite](#the-rules-that-actually-bite)
- [Why this implementation](#why-this-implementation)
- [Install](#install)
- [Quickstart](#quickstart)
- [Streaming (live tapes)](#streaming-live-tapes)
- [Market data (and why not Yahoo ticks)](#market-data-and-why-not-yahoo-ticks)
- [Bar & config shapes](#bar--config-shapes)
- [Worked example (exact)](#worked-example-exact)
- [API reference](#api-reference)
- [Edge cases & limitations](#edge-cases--limitations)
- [Testing](#testing)
- [Related algorithms](#related-algorithms)
- [License](#license)

---

## What are Time Bars?

A **time bar** summarizes every trade in a fixed clock interval — a 1-minute or
1-day OHLCV candle. This package builds them the careful way: **anchored to each
session's start** and **left-closed / right-open**, so a trade at exactly a
boundary opens the *next* bar. Empty intervals are omitted, and their count is
recorded on the following bar.

```
k(t) = floor((t − anchor_s) / interval)
bar interval = [anchor_s + k·interval,  anchor_s + (k+1)·interval)
```

Bars are the foundation of the entire library — every moving average, oscillator,
and backtest starts from bars. (The [Missing-Bar Gap Classifier](https://github.com/IslamBaraka90/Fintech-Missing-Bar-Gap-Classifier-algorithm)
diagnoses gaps in exactly this kind of series.)

## The rules that actually bite

Most "resample to 1-minute" one-liners get these wrong:

- **Session anchoring** — buckets are measured from each session's declared
  start, not from the Unix epoch, so partial first intervals line up correctly.
- **Left-closed boundaries** — a trade at `t = boundary` belongs to the *new*
  interval, never the old one.
- **Empty-interval accounting** — quiet intervals produce no bar, but the next
  bar records how many were skipped (`emptyIntervalsBefore`).
- **Strict, finalized input** — trades must be globally ordered, uniquely
  identified, one symbol / one currency, with prices and volumes positive. The
  builder validates rather than silently repairing.

## Why this implementation

- **Faithful O(n) construction** with a full audit trail per bar (first/last
  trade id and time, tick count, dollar value, close reason).
- **A streaming builder** (`StreamingBarBuilder`) that emits a bar the instant an
  interval closes — byte-identical to the batch kernel, validated incrementally.
- **Strict validation** surfaced through one `BarsValidationError`.
- **Cross-language parity** — the worked-example tape yields the same three bars
  (interval 0/1/3, interval 2 omitted) in both languages.

## Install

**Python**

```bash
pip install fintech-time-bars                # core, zero dependencies
pip install "fintech-time-bars[yahoo]"       # + Yahoo daily-bar view (yfinance)
```

**TypeScript / JavaScript (Node ≥ 20)**

```bash
npm install fintech-time-bars
npm install yahoo-finance2                   # optional, for the Yahoo daily-bar view
```

## Quickstart

**Python**

```python
from fintech_time_bars import construct_bars

config = {"intervalSeconds": 60, "sessionStarts": {"S1": "2026-01-05T14:30:00.000Z"}}
bars = construct_bars(trades, config)        # list of OHLCV bar dicts
```

**TypeScript**

```ts
import { constructBars } from "fintech-time-bars";

const bars = constructBars(trades, { intervalSeconds: 60, sessionStarts: { S1: "2026-01-05T14:30:00.000Z" } });
```

## Streaming (live tapes)

For a live tape, `StreamingBarBuilder` emits bars as intervals close — no
re-scanning history. `push` returns the bars closed by that trade (usually 0 or
1); `flush` closes the final partial bar.

```python
from fintech_time_bars import StreamingBarBuilder

builder = StreamingBarBuilder(config)
for trade in tape:                    # your live source
    for bar in builder.push(trade):
        publish(bar)
for bar in builder.flush():
    publish(bar)
```

```ts
const builder = new StreamingBarBuilder(config);
for (const trade of tape) for (const bar of builder.push(trade)) publish(bar);
for (const bar of builder.flush()) publish(bar);
```

## Market data (and why not Yahoo ticks)

Time Bars are built from **individual trades**, and Yahoo Finance does **not**
expose tick data — it serves *already-aggregated* bars. So this package offers
two honest paths:

- `load_trades(csv)` / `loadTrades(path)` — read a trade tape from CSV for the
  construction path (the offline tests use a committed synthetic tape).
- `fetch_yahoo_daily_bars(symbol)` / `fetchYahooDailyBars(symbol)` — download
  Yahoo daily rows and reshape them as **1-day time bars**. This is the teaching
  view *"a Yahoo daily row already is a time bar"*, not construction from ticks.

> **Data note:** the committed fixtures are synthetic and exist only to exercise
> the load → construct path. They are not real market observations.

## Bar & config shapes

**Config**

| Field | Meaning |
|---|---|
| `intervalSeconds` | bar duration in seconds (positive) |
| `sessionStarts` | map of session id → UTC anchor `YYYY-MM-DDTHH:mm:ss.sssZ` |
| `closePartial` | emit the final partial bar at stream end (default `true`) |
| `emptyBarPolicy` | `"omit"` (the only supported policy) |

**Bar** (per emitted interval): `barIndex, session, intervalIndex, startTime,
endTime, firstTradeTime, lastTradeTime, open, high, low, close, volume,
dollarValue, tickCount, firstTradeId, lastTradeId, emptyIntervalsBefore,
closeReason` (`"interval" | "session_end" | "stream_end"`).

## Worked example (exact)

`intervalSeconds = 60`, session `S1` anchored at `14:30:00.000Z`, four trades:

| trade | time | price | volume | lands in |
|---|---|--:|--:|---|
| W1 | 14:30:00.000 | 100 | 10 | interval 0 |
| W2 | 14:30:59.999 | 101 | 5 | interval 0 |
| W3 | 14:31:00.000 | 99 | 8 | interval 1 (on the boundary → next bar) |
| W4 | 14:33:15.000 | 102 | 2 | interval 3 (interval 2 is empty) |

produces **three bars**:

| bar | interval | O/H/L/C | volume | $ value | emptyBefore | closeReason |
|---|--:|---|--:|--:|--:|---|
| 0 | 0 | 100/101/100/101 | 15 | 1505 | 0 | interval |
| 1 | 1 | 99/99/99/99 | 8 | 792 | 0 | interval |
| 2 | 3 | 102/102/102/102 | 2 | 204 | 1 | stream_end |

These exact bars are the shared acceptance values asserted by **both** language
test suites.

## API reference

| Purpose | Python | TypeScript |
|---|---|---|
| Batch construction | `construct_bars(trades, config)` | `constructBars(trades, config)` |
| Streaming builder | `StreamingBarBuilder(config)` | `new StreamingBarBuilder(config)` |
| Load a trade tape | `load_trades(csv)` | `loadTrades(path)` |
| Yahoo daily-bar view | `fetch_yahoo_daily_bars(symbol)` | `fetchYahooDailyBars(symbol)` |
| Errors | `BarsValidationError` | `BarsValidationError` |

## Edge cases & limitations

- **Finalized input only:** corrections and cancels must be resolved upstream;
  the builder rejects duplicate ids and out-of-order trades.
- **One symbol / one currency per call** — mixed instruments are an error.
- **Boundary trades open the next bar** (left-closed) — do not double-count them.
- **`emptyBarPolicy` is `"omit"`** in this reference; empty intervals are counted,
  not materialized.
- **`closePartial`** controls whether the trailing partial bar is emitted.

## Testing

**Python** (18 tests; live Yahoo test deselected by default)

```bash
cd python && pip install -e ".[dev]" && pytest
```

**TypeScript** (17 tests, zero runtime dependencies)

```bash
cd typescript && npm install && npm test && npm run build
```

## Related algorithms

- `D01-F01-A02…A07` — Tick / Volume / Dollar / Imbalance / Run bars (other bar types)
- `D01-F04-A01` — [Missing-Bar Gap Classifier](https://github.com/IslamBaraka90/Fintech-Missing-Bar-Gap-Classifier-algorithm) (diagnoses gaps in bar series)
- `D07-F01` — Moving averages, which consume the bars this produces

Full index: **[Awesome FinTech Algorithms](https://github.com/IslamBaraka90/Fintech-Algorithms-Awesome)**.

## License

[MIT](./LICENSE) © The Fintech Builder. Part of the
[100 FinTech Algorithms](https://thefintechbuilder.com) library.
