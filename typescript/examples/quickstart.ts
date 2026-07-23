/**
 * Quickstart: build Time Bars from a trade tape, batch and streaming.
 *
 * Run:  node --experimental-strip-types examples/quickstart.ts
 */

import { constructBars, type Config, type Trade } from "../src/bars.ts";
import { StreamingBarBuilder } from "../src/streaming.ts";

const config: Config = {
  intervalSeconds: 60,
  sessionStarts: { S1: "2026-01-05T14:30:00.000Z" },
  emptyBarPolicy: "omit",
  closePartial: true,
};
const trades: Trade[] = [
  { tradeId: "W1", timestamp: "2026-01-05T14:30:00.000Z", session: "S1", symbol: "SYNTH", price: 100, volume: 10, currency: "USD" },
  { tradeId: "W2", timestamp: "2026-01-05T14:30:59.999Z", session: "S1", symbol: "SYNTH", price: 101, volume: 5, currency: "USD" },
  { tradeId: "W3", timestamp: "2026-01-05T14:31:00.000Z", session: "S1", symbol: "SYNTH", price: 99, volume: 8, currency: "USD" },
  { tradeId: "W4", timestamp: "2026-01-05T14:33:15.000Z", session: "S1", symbol: "SYNTH", price: 102, volume: 2, currency: "USD" },
];

// 1) Batch: aggregate the whole tape at once.
for (const bar of constructBars(trades, config)) {
  console.log(`bar ${bar.intervalIndex}: O${bar.open} H${bar.high} L${bar.low} C${bar.close} vol=${bar.volume} (${bar.closeReason})`);
}

// 2) Streaming: emit bars as intervals close (for a live tape).
console.log("--- streaming ---");
const builder = new StreamingBarBuilder(config);
for (const trade of trades) {
  for (const bar of builder.push(trade)) {
    console.log(`closed interval ${bar.intervalIndex} on trade ${trade.tradeId}`);
  }
}
for (const bar of builder.flush()) {
  console.log(`flushed final interval ${bar.intervalIndex} (${bar.closeReason})`);
}
