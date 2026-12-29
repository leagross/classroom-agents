import { API_BASE, authHeaders } from "./client";

async function call(path, options) {
  const res = await fetch(API_BASE + path, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : `משהו השתבש. נסה שוב. (קוד ${res.status})`);
  return data.after; // null until the stages are opened
}

export const getAfter = (id) => call(`/api/session/${id}/after`);

/** One step of stages 4-7; resolves with the new state. */
export const afterStep = (id, step, body) =>
  call(`/api/session/${id}/after/${step}`, {
    method: "POST",
    headers: authHeaders(),
    body: body ? JSON.stringify(body) : undefined,
  });
