import { describe, expect, it } from "vitest";
import { formatUsage } from "./usage";

describe("formatUsage", () => {
  it("shows nothing before the first call", () => {
    expect(formatUsage(null)).toBe("");
    expect(formatUsage({ calls: 0, input_tokens: 0, output_tokens: 0 })).toBe("");
  });
  it("shows tokens and an estimated cost", () => {
    expect(formatUsage({ calls: 3, input_tokens: 9000, output_tokens: 3000, cost_usd: 0.0725 })).toBe("12K טוקנים · כ-$0.07 (הערכה)");
  });
  it("shows a tiny cost as under a cent, and no cost for a model without a price", () => {
    expect(formatUsage({ calls: 1, input_tokens: 400, output_tokens: 100, cost_usd: 0.002 })).toContain("<0.01");
    expect(formatUsage({ calls: 1, input_tokens: 400, output_tokens: 100, cost_usd: null })).toBe("500 טוקנים (הערכה)");
  });
});
