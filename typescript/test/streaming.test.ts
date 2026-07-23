import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { test } from "node:test";

import { BarsValidationError, constructBars, type Config, type Trade } from "../src/bars.ts";
import { StreamingBarBuilder } from "../src/streaming.ts";

const FIXTURE = JSON.parse(
  readFileSync(fileURLToPath(new URL("./fixtures/worked_example.json", import.meta.url)), "utf8"),
);
const CONFIG: Config = FIXTURE.config;
const TRADES: Trade[] = FIXTURE.trades;

function stream(trades: Trade[], config: Config) {
  const builder = new StreamingBarBuilder(config);
  const emitted = builder.pushMany(trades);
  emitted.push(...builder.flush());
  return emitted;
}

test("streaming matches batch", () => {
  assert.deepEqual(stream(TRADES, CONFIG), constructBars(TRADES, CONFIG));
});

test("streaming matches batch (closePartial=false)", () => {
  const config = { ...CONFIG, closePartial: false };
  assert.deepEqual(stream(TRADES, config), constructBars(TRADES, config));
});

test("push emits a bar on an interval boundary", () => {
  const builder = new StreamingBarBuilder(CONFIG);
  assert.deepEqual(builder.push(TRADES[0]), []);
  assert.deepEqual(builder.push(TRADES[1]), []);
  const closed = builder.push(TRADES[2]); // W3 opens interval 1 -> closes interval 0
  assert.equal(closed.length, 1);
  assert.equal(closed[0].intervalIndex, 0);
});

test("flush closes the final partial", () => {
  const builder = new StreamingBarBuilder(CONFIG);
  builder.pushMany(TRADES);
  const final = builder.flush();
  assert.equal(final.length, 1);
  assert.equal(final[0].closeReason, "stream_end");
});

test("cannot push after flush", () => {
  const builder = new StreamingBarBuilder(CONFIG);
  builder.pushMany(TRADES);
  builder.flush();
  assert.throws(() => builder.push(TRADES[0]), BarsValidationError);
});

test("streaming validates incrementally", () => {
  const builder = new StreamingBarBuilder(CONFIG);
  builder.push(TRADES[0]);
  assert.throws(() => builder.push({ ...TRADES[1], tradeId: "W1" }), BarsValidationError);
});
