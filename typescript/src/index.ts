/**
 * Fintech Time Bars — session-anchored bar construction.
 *
 * Companion article (canonical): https://thefintechbuilder.com/market-data-engineering/bar-construction/time-bars/
 * Catalog topic id: D01-F01-A01 (Domain D01 — Market Data Engineering / Family D01-F01 — Bar Construction)
 */

export {
  BarsValidationError,
  constructBars,
  type Trade,
  type Config,
  type Bar,
  type CloseReason,
} from "./bars.ts";
export { StreamingBarBuilder } from "./streaming.ts";
export { loadTrades, fetchYahooDailyBars, type YahooDailyBar } from "./yahoo.ts";
