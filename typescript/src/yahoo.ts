/**
 * Market-data helpers, including Yahoo Finance (network-optional).
 *
 * Time Bars are built from a trade tape, which Yahoo does not provide — Yahoo
 * already serves aggregated bars. So:
 *  - `loadTrades` reads a trade tape from a CSV for the construction path.
 *  - `fetchYahooDailyBars` downloads Yahoo's already-aggregated daily rows and
 *    reshapes them as 1-day bars (the "a Yahoo daily row is a time bar" view).
 */

import { readFileSync } from "node:fs";

import type { Trade } from "./bars.ts";

const TRADE_FIELDS = ["tradeId", "timestamp", "session", "symbol", "currency"] as const;

/** Read a trade tape from a CSV into trades for `constructBars`. */
export function loadTrades(csvPath: string): Trade[] {
  const text = readFileSync(csvPath, "utf8").trim();
  const lines = text.split(/\r?\n/);
  if (lines.length < 2) return [];
  const header = lines[0].split(",");
  return lines.slice(1).map((line) => {
    const cells = line.split(",");
    const row: Record<string, string> = {};
    header.forEach((name, i) => {
      row[name] = cells[i];
    });
    const trade: Record<string, unknown> = {};
    for (const field of TRADE_FIELDS) if (field in row) trade[field] = row[field];
    trade.price = Number(row.price);
    trade.volume = Number(row.volume);
    if (row.sequence !== undefined && row.sequence !== "") trade.sequence = Number(row.sequence);
    return trade as unknown as Trade;
  });
}

export interface YahooDailyBar {
  barIndex: number;
  session: string;
  intervalIndex: number;
  startTime: string;
  endTime: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  closeReason: "interval";
}

/**
 * Download Yahoo daily bars and reshape them as 1-day time bars. Yahoo returns
 * already-aggregated OHLCV rows (no ticks), so each row is exactly a one-day
 * time bar. Uses the optional `yahoo-finance2` dependency (dynamic import).
 */
export async function fetchYahooDailyBars(symbol: string, period1 = "2024-01-01"): Promise<YahooDailyBar[]> {
  const specifier = "yahoo-finance2";
  let yahooFinance: {
    historical: (
      symbol: string,
      query: { period1: string; interval: string },
    ) => Promise<Array<{ date: Date; open: number; high: number; low: number; close: number; volume: number }>>;
  };
  try {
    const mod = (await import(specifier)) as { default: typeof yahooFinance };
    yahooFinance = mod.default;
  } catch {
    throw new Error(
      "fetchYahooDailyBars requires the optional 'yahoo-finance2' dependency. " +
        "Install it with: npm install yahoo-finance2",
    );
  }
  const rows = await yahooFinance.historical(symbol, { period1, interval: "1d" });
  return rows.map((row, index) => {
    const day = row.date.toISOString().slice(0, 10);
    const start = `${day}T00:00:00.000Z`;
    return {
      barIndex: index,
      session: day,
      intervalIndex: index,
      startTime: start,
      endTime: start,
      open: row.open,
      high: row.high,
      low: row.low,
      close: row.close,
      volume: row.volume,
      closeReason: "interval" as const,
    };
  });
}
