/** What the model calls cost, as a short line. The figure is an estimate (tokens x list price). */
export function formatUsage(usage) {
  if (!usage || !usage.calls) return "";
  const tokens = usage.input_tokens + usage.output_tokens;
  const k = tokens >= 1000 ? `${(tokens / 1000).toFixed(tokens >= 10000 ? 0 : 1)}K` : String(tokens);
  const cost = usage.cost_usd == null ? "" : ` · כ-$${usage.cost_usd < 0.01 ? "<0.01" : usage.cost_usd.toFixed(2)}`;
  return `${k} טוקנים${cost} (הערכה)`;
}
