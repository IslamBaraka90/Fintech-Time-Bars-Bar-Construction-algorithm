/**
 * Stateful, streaming Time-Bar builder.
 *
 * `./bars`'s `constructBars` aggregates a whole tape at once. A live tape needs a
 * builder that accepts one trade at a time and emits a bar the moment an interval
 * closes. `StreamingBarBuilder` does that: `push` returns any bars closed by that
 * trade (usually 0 or 1); `flush` closes the final partial bar. It validates each
 * trade incrementally with the same contract as the batch kernel and produces
 * byte-identical bars.
 */

import { BarsValidationError, milliseconds, positive, rounded, type Bar, type CloseReason, type Config, type Trade } from "./bars.ts";

const REQUIRED = ["tradeId", "timestamp", "session", "symbol", "price", "volume", "currency"] as const;

export class StreamingBarBuilder {
  private readonly intervalMs: number;
  private readonly starts: Record<string, string>;
  private readonly closePartial: boolean;

  // validation state
  private prevTime = -Infinity;
  private prevSequence: number | undefined;
  private ids = new Set<string>();
  private completedSessions = new Set<string>();
  private activeSession: string | null = null;
  private symbol: string | undefined;
  private currency: string | undefined;

  // aggregation state
  private current: Trade[] = [];
  private session: string | null = null;
  private bucket: number | null = null;
  private barCount = 0;
  private prevEmittedSession: string | null = null;
  private prevEmittedBucket: number | null = null;
  private flushed = false;

  constructor(config: Config) {
    if (!config || typeof config !== "object") throw new BarsValidationError("config must be an object");
    positive(config.intervalSeconds, "intervalSeconds");
    if (!config.sessionStarts || typeof config.sessionStarts !== "object" || !Object.keys(config.sessionStarts).length) {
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
    this.intervalMs = config.intervalSeconds * 1000;
    this.starts = config.sessionStarts;
    this.closePartial = config.closePartial !== false;
  }

  private validateTrade(raw: unknown): Trade {
    if (!raw || typeof raw !== "object") throw new BarsValidationError("trade must be an object");
    const trade = raw as Record<string, unknown>;
    if (REQUIRED.some((field) => !(field in trade))) throw new BarsValidationError("trade is missing a required field");
    for (const field of ["tradeId", "timestamp", "session", "symbol", "currency"] as const) {
      if (typeof trade[field] !== "string" || !trade[field]) throw new BarsValidationError(`${field} must be a non-empty string`);
    }
    const now = milliseconds(trade.timestamp);
    if (now < this.prevTime) throw new BarsValidationError("trades must be globally ordered by execution event time");
    if (now === this.prevTime) {
      if (!Number.isInteger(trade.sequence) || this.prevSequence === undefined || Number(trade.sequence) <= this.prevSequence) {
        throw new BarsValidationError("equal timestamps require a strictly increasing integer sequence");
      }
    } else if (trade.sequence !== undefined && !Number.isInteger(trade.sequence)) {
      throw new BarsValidationError("sequence must be an integer when supplied");
    }
    this.prevTime = now;
    this.prevSequence = Number.isInteger(trade.sequence) ? Number(trade.sequence) : undefined;

    const id = trade.tradeId as string;
    if (this.ids.has(id)) throw new BarsValidationError("tradeId must be unique after corrections and cancels are resolved");
    this.ids.add(id);
    positive(trade.price, "price");
    positive(trade.volume, "volume");

    const nextSession = trade.session as string;
    if (this.activeSession !== nextSession) {
      if (this.activeSession !== null) this.completedSessions.add(this.activeSession);
      if (this.completedSessions.has(nextSession)) throw new BarsValidationError("a session cannot reappear after a later session begins");
      this.activeSession = nextSession;
    }
    if (!(this.activeSession in this.starts)) throw new BarsValidationError("sessionStarts must contain every session");
    if (now < milliseconds(this.starts[this.activeSession])) throw new BarsValidationError("trade precedes its declared session anchor");

    this.symbol ??= trade.symbol as string;
    this.currency ??= trade.currency as string;
    if (trade.symbol !== this.symbol || trade.currency !== this.currency) {
      throw new BarsValidationError("one builder must contain one symbol and one currency");
    }
    return trade as unknown as Trade;
  }

  private emit(reason: CloseReason): Bar | null {
    if (!this.current.length || this.session === null || this.bucket === null) return null;
    const startMs = milliseconds(this.starts[this.session]) + this.bucket * this.intervalMs;
    const prices = this.current.map((t) => t.price);
    const volumes = this.current.map((t) => t.volume);
    const emptyIntervalsBefore =
      this.prevEmittedSession === this.session && this.prevEmittedBucket !== null
        ? Math.max(0, this.bucket - this.prevEmittedBucket - 1)
        : this.bucket;
    const bar: Bar = {
      barIndex: this.barCount,
      session: this.session,
      intervalIndex: this.bucket,
      startTime: new Date(startMs).toISOString(),
      endTime: new Date(startMs + this.intervalMs).toISOString(),
      firstTradeTime: this.current[0].timestamp,
      lastTradeTime: this.current.at(-1)!.timestamp,
      open: rounded(prices[0]),
      high: rounded(Math.max(...prices)),
      low: rounded(Math.min(...prices)),
      close: rounded(prices.at(-1)!),
      volume: rounded(volumes.reduce((s, v) => s + v, 0)),
      dollarValue: rounded(this.current.reduce((s, t) => s + t.price * t.volume, 0)),
      tickCount: this.current.length,
      firstTradeId: this.current[0].tradeId,
      lastTradeId: this.current.at(-1)!.tradeId,
      emptyIntervalsBefore,
      closeReason: reason,
    };
    this.barCount += 1;
    this.prevEmittedSession = this.session;
    this.prevEmittedBucket = this.bucket;
    this.current = [];
    return bar;
  }

  /** Accept one trade and return any bars it closes (usually 0 or 1). */
  push(rawTrade: Trade): Bar[] {
    if (this.flushed) throw new BarsValidationError("cannot push after flush()");
    const trade = this.validateTrade(rawTrade);
    const emitted: Bar[] = [];

    if (this.session !== null && trade.session !== this.session) {
      if (this.current.length && this.closePartial) {
        const bar = this.emit("session_end");
        if (bar) emitted.push(bar);
      } else {
        this.current = [];
      }
      this.session = trade.session;
      this.bucket = null;
    } else if (this.session === null) {
      this.session = trade.session;
    }

    const offset = milliseconds(trade.timestamp) - milliseconds(this.starts[this.session]);
    const nextBucket = Math.floor(offset / this.intervalMs);
    if (this.bucket !== null && nextBucket !== this.bucket) {
      const bar = this.emit("interval");
      if (bar) emitted.push(bar);
    }
    this.bucket = nextBucket;
    this.current.push(trade);
    return emitted;
  }

  /** Feed an array of trades, returning every bar closed along the way. */
  pushMany(trades: readonly Trade[]): Bar[] {
    const emitted: Bar[] = [];
    for (const trade of trades) emitted.push(...this.push(trade));
    return emitted;
  }

  /** Close the final partial bar (if `closePartial`) and end the stream. */
  flush(): Bar[] {
    this.flushed = true;
    if (this.current.length && this.closePartial) {
      const bar = this.emit("stream_end");
      return bar ? [bar] : [];
    }
    return [];
  }
}
