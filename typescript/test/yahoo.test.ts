import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import { test } from "node:test";

import { constructBars, type Config } from "../src/bars.ts";
import { loadTrades } from "../src/yahoo.ts";

const TAPE = fileURLToPath(new URL("./fixtures/trade_tape.csv", import.meta.url));
const CONFIG: Config = {
  intervalSeconds: 60,
  sessionStarts: { S1: "2026-01-05T14:30:00.000Z" },
  emptyBarPolicy: "omit",
  closePartial: true,
};

test("loadTrades parses the tape", () => {
  const trades = loadTrades(TAPE);
  assert.equal(trades.length, 4);
  assert.equal(trades[0].tradeId, "W1");
  assert.equal(trades[0].price, 100);
  assert.equal(typeof trades[0].price, "number");
});

test("constructBars over the loaded tape", () => {
  const bars = constructBars(loadTrades(TAPE), CONFIG);
  assert.deepEqual(
    bars.map((b) => b.intervalIndex),
    [0, 1, 3],
  );
  assert.equal(bars[0].dollarValue, 1505);
});
