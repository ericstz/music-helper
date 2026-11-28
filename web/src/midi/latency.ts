// Key-to-display latency (story E3). Events carry `t`, the PC time they arrived (ms since epoch).
// The tablet's clock differs from the PC's: pings over the same WebSocket estimate the offset; the
// sample with the shortest round trip is the most accurate (error at most RTT / 2).

export interface ClockSample {
  offset: number // server time - client time, ms
  rtt: number
}

/** One ping: sent at t0 (client), server answered `server`, received at t1 (client). */
export function clockSample(t0: number, server: number, t1: number): ClockSample {
  const rtt = t1 - t0
  return { offset: server - (t0 + rtt / 2), rtt }
}

/** The best estimate from recent samples: the one with the smallest round trip. */
export function bestOffset(samples: ClockSample[]): ClockSample | null {
  return samples.reduce<ClockSample | null>((best, s) => (best === null || s.rtt < best.rtt ? s : best), null)
}

export interface LatencyStats {
  count: number
  median: number
  p95: number
  max: number
}

export function latencyStats(values: number[]): LatencyStats | null {
  if (values.length === 0) return null
  const sorted = [...values].sort((a, b) => a - b)
  const at = (q: number) => sorted[Math.min(sorted.length - 1, Math.ceil(q * sorted.length) - 1)]
  return { count: sorted.length, median: at(0.5), p95: at(0.95), max: sorted[sorted.length - 1] }
}
