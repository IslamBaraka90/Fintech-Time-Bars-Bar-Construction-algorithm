import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { test } from "node:test";

import { BarsValidationError, constructBars, type Config, type Trade } from "../src/bars.ts";

const FIXTURE = JSON.parse(
  readFileSync(fileURLToPath(new URL("./fixtures/worked_example.json", import.meta.url)), "utf8"),
);
const CONFIG: Config = FIXTURE.config;
const TRADES: Trade[] = FIXTURE.trades;

test("worked example bars are exact", () => {
  const bars = constructBars(TRADES, CONFIG);
  assert.equal(bars.length, 3);

  const [b0, b1, b2] = bars;
  assert.deepEqual(
    [b0.intervalIndex, b0.open, b0.high, b0.low, b0.close],
    [0, 100, 101, 100, 101],
  );
  assert.equal(b0.volume, 15);
  assert.equal(b0.dollarValue, 1505);
  assert.equal(b0.tickCount, 2);
  assert.equal(b0.closeReason, "interval");
  assert.equal(b0.emptyIntervalsBefore, 0);

  assert.equal(b1.intervalIndex, 1);
  assert.equal(b1.close, 99);
  assert.equal(b1.volume, 8);

  assert.equal(b2.intervalIndex, 3);
  assert.equal(b2.emptyIntervalsBefore, 1);
  assert.equal(b2.closeReason, "stream_end");
});

test("empty trades returns empty", () => {
  assert.deepEqual(constructBars([], CONFIG), []);
});

test("closePartial=false drops the final partial", () => {
  const bars = constructBars(TRADES, { ...CONFIG, closePartial: false });
  assert.deepEqual(
    bars.map((b) => b.intervalIndex),
    [0, 1],
  );
});

test("bars are left-closed / right-open", () => {
  const bars = constructBars(TRADES, CONFIG);
  assert.equal(bars[0].startTime, "2026-01-05T14:30:00.000Z");
  assert.equal(bars[0].endTime, "2026-01-05T14:31:00.000Z");
});

test("rejects unordered trades", () => {
  assert.throws(() => constructBars([...TRADES].reverse(), CONFIG), BarsValidationError);
});

test("rejects duplicate trade id", () => {
  assert.throws(() => constructBars([TRADES[0], { ...TRADES[1], tradeId: "W1" }], CONFIG), BarsValidationError);
});

test("rejects non-positive price", () => {
  assert.throws(() => constructBars([{ ...TRADES[0], price: 0 }], CONFIG), BarsValidationError);
});

test("rejects mixed symbol", () => {
  assert.throws(
    () => constructBars([TRADES[0], { ...TRADES[1], symbol: "OTHER" }], CONFIG),
    BarsValidationError,
  );
});

test("rejects bad timestamp format", () => {
  assert.throws(() => constructBars([{ ...TRADES[0], timestamp: "2026-01-05 14:30:00" }], CONFIG), BarsValidationError);
});
