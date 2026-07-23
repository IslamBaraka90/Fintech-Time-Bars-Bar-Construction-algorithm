/**
 * Session-anchored, left-closed Time Bars.
 *
 * A faithful, cross-language twin of the Python `fintech_time_bars.core` module
 * and of the reference algorithm published at The Fintech Builder (topic
 * `D01-F01-A01`). Given a finalized, globally ordered trade tape, `constructBars`
 * aggregates it into fixed-duration OHLCV bars anchored to each session's start:
 *
 *     k(t) = floor((t - anchor_s) / interval)
 *     interval I_(s,k) = [anchor_s + k*interval, anchor_s + (k+1)*interval)
 *
 * Bars are left-closed / right-open; empty intervals are omitted (their count is
 * recorded on the next bar's `emptyIntervalsBefore`). Validates strictly and
 * aggregates in O(n).
 */

export class BarsValidationError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "BarsValidationError";
  }
}

export interface Trade {
  tradeId: string;
  timestamp: string;
  session: string;
  symbol: string;
  price: number;
  volume: number;
  currency: string;
  sequence?: number;
}

export interface Config {
  intervalSeconds: number;
  sessionStarts: Record<string, string>;
  closePartial?: boolean;
  emptyBarPolicy?: "omit";
}

export type CloseReason = "interval" | "session_end" | "stream_end";

export interface Bar {
  barIndex: number;
  session: string;
  intervalIndex: number;
  startTime: string;
  endTime: string;
  firstTradeTime: string;
  lastTradeTime: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  dollarValue: number;
  tickCount: number;
  firstTradeId: string;
  lastTradeId: string;
  emptyIntervalsBefore: number;
  closeReason: CloseReason;
}

const UTC_MILLISECOND = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/;

export function milliseconds(value: unknown): number {
  if (typeof value !== "string" || !UTC_MILLISECOND.test(value)) {
    throw new BarsValidationError("timestamp must use YYYY-MM-DDTHH:mm:ss.sssZ");
  }
  const parsed = Date.parse(value);
  if (!Number.isFinite(parsed)) throw new BarsValidationError("timestamp must be a valid UTC instant");
  return parsed;
}

export function positive(value: unknown, name: string): number {
  if (typeof value !== "number" || !Number.isFinite(value) || value <= 0) {
    throw new BarsValidationError(`${name} must be a finite positive number`);
  }
  return value;
}

export function rounded(value: number): number {
  return Number(value.toFixed(8));
}

export function validate(trades: unknown, config: Config): asserts trades is Trade[] {
  if (!Array.isArray(trades)) throw new BarsValidationError("trades must be an array");
  if (!config || typeof config !== "object") throw new BarsValidationError("config must be an object");
  positive(config.intervalSeconds, "intervalSeconds");
  if (
    !config.sessionStarts ||
    typeof config.sessionStarts !== "object" ||
    !Object.keys(config.sessionStarts).length
  ) {
    throw new BarsValidationError("sessionStarts must be a non-empty mapping");
  }
  for (const [session, anchor] of Object.entries(config.sessionStarts)) {
    if (!session || typeof anchor !== "string") throw new BarsValidationError("sessionStarts contains an invalid entry");
    milliseconds(anchor);
  }
  if ((config.emptyBarPolicy ?? "omit") !== "omit") {
    throw new BarsValidationError("this reference implementation supports emptyBarPolicy='omit' only");
  }
  if (config.closePartial !== undefined && typeof config.closePartial !== "boolean") {
    throw new BarsValidationError("closePartial must be boolean");
  }

  const required = ["tradeId", "timestamp", "session", "symbol", "price", "volume", "currency"] as const;
  const ids = new Set<string>();
  const completedSessions = new Set<string>();
  let activeSession: string | null = null;
  let previousTime = -Infinity;
  let previousSequence: number | undefined;
  let symbol: string | undefined;
  let currency: string | undefined;

  for (const raw of trades) {
    if (!raw || typeof raw !== "object") throw new BarsValidationError("trade must be an object");
    const trade = raw as Record<string, unknown>;
    if (required.some((field) => !(field in trade))) throw new BarsValidationError("trade is missing a required field");
    for (const field of ["tradeId", "timestamp", "session", "symbol", "currency"] as const) {
      if (typeof trade[field] !== "string" || !trade[field]) {
        throw new BarsValidationError(`${field} must be a non-empty string`);
      }
    }
    const now = milliseconds(trade.timestamp);
    if (now < previousTime) throw new BarsValidationError("trades must be globally ordered by execution event time");
    if (now === previousTime) {
      if (!Number.isInteger(trade.sequence) || previousSequence === undefined || Number(trade.sequence) <= previousSequence) {
        throw new BarsValidationError("equal timestamps require a strictly increasing integer sequence");
      }
    } else if (trade.sequence !== undefined && !Number.isInteger(trade.sequence)) {
      throw new BarsValidationError("sequence must be an integer when supplied");
    }
    previousTime = now;
    previousSequence = Number.isInteger(trade.sequence) ? Number(trade.sequence) : undefined;

    const id = trade.tradeId as string;
    if (ids.has(id)) throw new BarsValidationError("tradeId must be unique after corrections and cancels are resolved");
    ids.add(id);
    positive(trade.price, "price");
    positive(trade.volume, "volume");

    const nextSession = trade.session as string;
    if (activeSession !== nextSession) {
      if (activeSession !== null) completedSessions.add(activeSession);
      if (completedSessions.has(nextSession)) throw new BarsValidationError("a session cannot reappear after a later session begins");
      activeSession = nextSession;
    }
    if (!(activeSession in config.sessionStarts)) throw new BarsValidationError("sessionStarts must contain every session");
    if (now < milliseconds(config.sessionStarts[activeSession])) throw new BarsValidationError("trade precedes its declared session anchor");

    symbol ??= trade.symbol as string;
    currency ??= trade.currency as string;
    if (trade.symbol !== symbol || trade.currency !== currency) {
      throw new BarsValidationError("one constructBars call must contain one symbol and one currency");
    }
  }
}

export function constructBars(trades: Trade[], config: Config): Bar[] {
  validate(trades, config);
  if (!trades.length) return [];

  const bars: Bar[] = [];
  let current: Trade[] = [];
  let session: string | null = null;
  let bucket: number | null = null;
  let previousEmittedSession: string | null = null;
  let previousEmittedBucket: number | null = null;

  const emit = (reason: CloseReason): void => {
    if (!current.length || session === null || bucket === null) return;
    const intervalMs = config.intervalSeconds * 1000;
    const startMs = milliseconds(config.sessionStarts[session]) + bucket * intervalMs;
    const prices = current.map((trade) => trade.price);
    const volumes = current.map((trade) => trade.volume);
    const emptyIntervalsBefore =
      previousEmittedSession === session && previousEmittedBucket !== null
        ? Math.max(0, bucket - previousEmittedBucket - 1)
        : bucket;
    bars.push({
      barIndex: bars.length,
      session,
      intervalIndex: bucket,
      startTime: new Date(startMs).toISOString(),
      endTime: new Date(startMs + intervalMs).toISOString(),
      firstTradeTime: current[0].timestamp,
      lastTradeTime: current.at(-1)!.timestamp,
      open: rounded(prices[0]),
      high: rounded(Math.max(...prices)),
      low: rounded(Math.min(...prices)),
      close: rounded(prices.at(-1)!),
      volume: rounded(volumes.reduce((sum, value) => sum + value, 0)),
      dollarValue: rounded(current.reduce((sum, trade) => sum + trade.price * trade.volume, 0)),
      tickCount: current.length,
      firstTradeId: current[0].tradeId,
      lastTradeId: current.at(-1)!.tradeId,
      emptyIntervalsBefore,
      closeReason: reason,
    });
    previousEmittedSession = session;
    previousEmittedBucket = bucket;
    current = [];
  };

  for (const trade of trades) {
    if (session !== null && trade.session !== session) {
      if (current.length && config.closePartial !== false) emit("session_end");
      else current = [];
      session = trade.session;
      bucket = null;
    } else if (session === null) {
      session = trade.session;
    }
    const offset = milliseconds(trade.timestamp) - milliseconds(config.sessionStarts[session]);
    const nextBucket = Math.floor(offset / (config.intervalSeconds * 1000));
    if (bucket !== null && nextBucket !== bucket) emit("interval");
    bucket = nextBucket;
    current.push(trade);
  }
  if (current.length && config.closePartial !== false) emit("stream_end");
  return bars;
}
