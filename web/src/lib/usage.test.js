import { describe, expect, it } from "vitest";
import { formatRange, formatBreakdown, formatUsage } from "./usage";

describe("formatRange", () => {
  it("shows a dollar range, collapsing an equal one", () => {
    expect(formatRange({ cost_usd: 0.13 }, { cost_usd: 0.81 })).toBe("$0.13–$0.81");
    expect(formatRange({ cost_usd: 0.5 }, { cost_usd: 0.5 })).toBe("כ-$0.50");
    expect(formatRange({ cost_usd: 0.001 }, { cost_usd: 0.004 })).toBe("<$0.01");
  });
  it("falls back to tokens for a model with no known price", () => {
    const low = { cost_usd: null, input_tokens: 4000, output_tokens: 1000 };
    const high = { cost_usd: null, input_tokens: 40000, output_tokens: 10000 };
    expect(formatRange(low, high)).toBe("5K–50K טוקנים");
  });
});

describe("formatUsage", () => {
  it("shows nothing before the first call", () => {
    expect(formatUsage(null)).toBe("");
    expect(formatUsage({ calls: 0, input_tokens: 0, output_tokens: 0 })).toBe("");
  });
  it("shows tokens and an estimated cost", () => {
    expect(formatUsage({ calls: 3, input_tokens: 9000, output_tokens: 3000, cost_usd: 0.0725 })).toBe("12K טוקנים · כ-$0.07 (הערכה)");
  });
  it("shows a tiny cost as under a cent, and no cost for a model without a price", () => {
    expect(formatUsage({ calls: 1, input_tokens: 400, output_tokens: 100, cost_usd: 0.002 })).toContain("פחות מ-$0.01");
    expect(formatUsage({ calls: 1, input_tokens: 400, output_tokens: 100, cost_usd: null })).toBe("500 טוקנים (הערכה)");
  });
});

it("the breakdown names each kind and how much came from the cache", () => {
  const [row] = formatBreakdown({ breakdown: [{ kind: "המורה", calls: 2, input_tokens: 2000, output_tokens: 100, cache_read_tokens: 1000, cost_usd: 0.02 }] });
  expect(row.kind).toBe("המורה");
  expect(row.text).toBe("2.1K טוקנים · כ-$0.02 · 2 קריאות · 50% מהקלט מהמטמון");
});
