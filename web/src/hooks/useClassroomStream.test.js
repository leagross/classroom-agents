import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import useClassroomStream from "./useClassroomStream";

const streamOf = (...events) => async (onEvent) => events.forEach(onEvent);

describe("useClassroomStream: the SSE event contract", () => {
  it("builds a message from start / token / end and reports what was spoken", async () => {
    const onSpoken = vi.fn();
    const { result } = renderHook(() => useClassroomStream({ onSpoken }));
    await act(() => result.current.run(streamOf(
      { type: "start", name: "המורה", color: "#123" },
      { type: "token", text: "שלום " },
      { type: "token", text: "כיתה" },
      { type: "end" },
    )));
    expect(result.current.streaming).toBeNull();
    expect(result.current.messages).toEqual([
      { agent: "המורה", key: "assistant", color: "#123", text: "שלום כיתה", isUser: false },
    ]);
    expect(onSpoken).toHaveBeenCalledWith("שלום כיתה");
  });

  it("returns the done event and keeps the teacher mode it carries", async () => {
    const { result } = renderHook(() => useClassroomStream());
    let done;
    await act(async () => {
      done = await result.current.run(streamOf({ type: "done", teacher_mode: "explaining", continue: true }));
    });
    expect(done).toMatchObject({ type: "done", continue: true });
    expect(result.current.teacherMode).toBe("explaining");
    await act(() => result.current.run(streamOf({ type: "done" })));
    expect(result.current.teacherMode).toBe("explaining"); // a done without a mode does not erase it
  });

  it("sends board notes to the board and never into the chat", async () => {
    const onBoardNotes = vi.fn();
    const { result } = renderHook(() => useClassroomStream({ onBoardNotes }));
    await act(() => result.current.run(streamOf({ type: "board", text: "• נקודה" })));
    expect(onBoardNotes).toHaveBeenCalledWith("• נקודה");
    expect(result.current.messages).toEqual([]);
  });

  it("an error drops the half-written reply and does not leak into the next turn", async () => {
    vi.spyOn(window, "alert").mockImplementation(() => {});
    const { result } = renderHook(() => useClassroomStream());
    await act(() => result.current.run(streamOf(
      { type: "start", name: "המורה", color: "#1" }, { type: "token", text: "חצי" }, { type: "error", detail: "נפל" })));
    expect(result.current.streaming).toBeNull();
    expect(result.current.waiting).toBe(false);
    await act(() => result.current.run(streamOf({ type: "start", name: "המורה", color: "#1" }, { type: "token", text: "חדש" }, { type: "end" })));
    expect(result.current.messages.map((m) => m.text)).toEqual(["חדש"]);
  });

  it("a key problem goes to the settings handler, any other error to an alert", async () => {
    const alert = vi.spyOn(window, "alert").mockImplementation(() => {});
    const onApiKeyError = vi.fn();
    const { result } = renderHook(() => useClassroomStream({ onApiKeyError }));
    let done;
    await act(async () => { done = await result.current.run(streamOf({ type: "error", detail: "מפתח ה-API לא תקין" })); });
    expect(onApiKeyError).toHaveBeenCalledWith("מפתח ה-API לא תקין");
    expect(alert).not.toHaveBeenCalled();
    expect(done).toEqual({ type: "error" });
    await act(() => result.current.run(streamOf({ type: "error", detail: "משהו אחר" })));
    expect(alert).toHaveBeenCalledWith("משהו אחר");
  });

  it("tokens before any start are ignored, and sent() shows the user's message while waiting", async () => {
    const { result } = renderHook(() => useClassroomStream());
    await act(() => result.current.run(streamOf({ type: "token", text: "יתום" })));
    expect(result.current.streaming).toBeNull();
    act(() => result.current.sent({ agent: "אתה", text: "שאלה", isUser: true }));
    expect(result.current.waiting).toBe(true);
    expect(result.current.messages).toHaveLength(1);
  });

  it("run keeps one identity across renders, so autoplay is not restarted", () => {
    const { result, rerender } = renderHook(() => useClassroomStream({ onSpoken: () => {} }));
    const first = result.current.run;
    rerender();
    expect(result.current.run).toBe(first);
  });
});
