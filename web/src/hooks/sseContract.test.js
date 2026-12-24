// The client side of the SSE contract (contracts/sse_events.json). The server
// side is tested against the same file in backend/tests/test_sse_contract.py.
import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import contract from "../../../contracts/sse_events.json";
import clientSource from "./useClassroomStream.js?raw";
import autoplaySource from "./useLessonAutoplay.js?raw";
import useClassroomStream from "./useClassroomStream";

const EVENTS = contract.events;
const fieldsOf = (type) => ({ ...EVENTS[type].required, ...(EVENTS[type].optional || {}) });
const SAMPLE = { string: "דוגמה", boolean: true, integer: 2, object: { input_tokens: 10, output_tokens: 5, calls: 1, cost_usd: 0.001, estimate: true } };
const sample = (type) => ({ type, ...Object.fromEntries(Object.entries(fieldsOf(type)).map(([k, t]) => [k, SAMPLE[t]])) });

// What the client reads from each event. Kept here, next to the checks, so
// reading a new field forces a conscious update (and a contract check).
const READS = {
  start: ["name", "color"],
  token: ["text"],
  board: ["text"],
  done: ["teacher_mode", "activity_index", "continue", "usage"],
  error: ["detail"],
};

describe("the client against the SSE contract", () => {
  it("handles every event type the server may send", () => {
    for (const type of Object.keys(EVENTS)) {
      expect(clientSource, `no case for "${type}" in useClassroomStream`).toMatch(new RegExp(`case "${type}"`));
    }
  });

  it("reads only fields the contract defines for that event", () => {
    for (const [type, fields] of Object.entries(READS)) {
      for (const f of fields) expect(fieldsOf(type), `${type}.${f} is not in the contract`).toHaveProperty(f);
    }
  });

  it("does not read a field this test does not know about", () => {
    const used = new Set([...clientSource.matchAll(/\bevt\.(\w+)/g)].map((m) => m[1]));
    used.delete("type");
    for (const f of used) {
      const known = Object.values(READS).some((fields) => fields.includes(f));
      expect(known, `useClassroomStream reads evt.${f}: add it to READS (and the contract)`).toBe(true);
    }
    const doneReads = new Set([...autoplaySource.matchAll(/\bdoneEvent\.(\w+)/g)].map((m) => m[1]));
    for (const f of doneReads) expect(fieldsOf("done"), `autoplay reads done.${f}`).toHaveProperty(f);
  });

  it("a stream built from the contract's own samples plays through cleanly", async () => {
    vi.spyOn(window, "alert").mockImplementation(() => {});
    const onSpoken = vi.fn(), onBoardNotes = vi.fn();
    const { result } = renderHook(() => useClassroomStream({ onSpoken, onBoardNotes }));
    let done;
    await act(async () => {
      done = await result.current.run(async (onEvent) => {
        ["start", "token", "board", "end", "done"].forEach((t) => onEvent(sample(t)));
      });
    });
    expect(result.current.messages).toHaveLength(1);
    expect(onBoardNotes).toHaveBeenCalledWith("דוגמה");
    expect(done).toMatchObject({ type: "done", continue: true, activity_index: 2 });
    expect(result.current.teacherMode).toBe("דוגמה");
  });

  it("an event type it has never heard of is ignored, not fatal", async () => {
    const { result } = renderHook(() => useClassroomStream());
    await act(() => result.current.run(async (onEvent) => onEvent({ type: "from_the_future", x: 1 })));
    expect(result.current.messages).toEqual([]);
  });
});
