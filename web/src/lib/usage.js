/** What the model calls cost, as a short line. The figure is an estimate (tokens x list price). */
export function formatUsage(usage) {
  if (!usage || !usage.calls) return "";
  const tokens = usage.input_tokens + usage.output_tokens;
  const k = tokens >= 1000 ? `${(tokens / 1000).toFixed(tokens >= 10000 ? 0 : 1)}K` : String(tokens);
  const cost = usage.cost_usd == null ? "" : usage.cost_usd < 0.01 ? " · פחות מ-$0.01" : ` · כ-$${usage.cost_usd.toFixed(2)}`;
  return `${k} טוקנים${cost} (הערכה)`;
}

/** One line per kind of call, for "where did it go". */
export function formatBreakdown(usage) {
  return (usage?.breakdown || []).map((row) => ({
    kind: row.kind,
    text: formatUsage(row).replace(" (הערכה)", "") +
      ` · ${row.calls} קריאות` +
      (row.cache_read_tokens ? ` · ${Math.round((100 * row.cache_read_tokens) / row.input_tokens)}% מהקלט מהמטמון` : ""),
  }));
}

const money = (v) => (v == null ? null : v < 0.01 ? "<$0.01" : `$${v.toFixed(2)}`);

/** "$0.13–$0.81", or tokens when a model has no known price. */
export function formatRange(low, high) {
  const a = money(low.cost_usd), b = money(high.cost_usd);
  if (a && b) return a === b ? (a.startsWith("<") ? a : `כ-${a}`) : `${a}–${b}`;
  const k = (n) => (n >= 1000 ? `${Math.round(n / 1000)}K` : String(n));
  return `${k(low.input_tokens + low.output_tokens)}–${k(high.input_tokens + high.output_tokens)} טוקנים`;
}
