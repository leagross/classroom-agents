import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../lib/api/lessonPlan", () => ({ continueLessonStream: vi.fn(() => "stream-fn") }));
import useLessonAutoplay from "./useLessonAutoplay";

const STEP = 1500;
beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

const setup = (runStream, over = {}) =>
  renderHook((p) => useLessonAutoplay(p), {
    initialProps: { sessionId: "s1", plan: { a: 1 }, initialActivityIndex: 0, initialAwaitingUser: false, runStream, ...over },
  });

const tick = (ms = STEP) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });

describe("useLessonAutoplay", () => {
  it("keeps going while the backend says continue, tracking the activity", async () => {
    const run = vi.fn()
      .mockResolvedValueOnce({ activity_index: 1, continue: true })
      .mockResolvedValueOnce({ activity_index: 2, continue: false });
    const { result } = setup(run);
    expect(run).not.toHaveBeenCalled(); // paced, not immediate
    await tick(); expect(run).toHaveBeenCalledTimes(1); expect(result.current.activityIndex).toBe(1);
    await tick(); expect(run).toHaveBeenCalledTimes(2); expect(result.current.activityIndex).toBe(2);
    await tick(STEP * 5); expect(run).toHaveBeenCalledTimes(2); // paused: waiting for the student
  });

  it("does nothing when the lesson is waiting on the student, or has no plan", async () => {
    const run = vi.fn().mockResolvedValue({ continue: true });
    setup(run, { initialAwaitingUser: true });
    setup(run, { plan: null });
    await tick(STEP * 3);
    expect(run).not.toHaveBeenCalled();
  });

  it("stops a runaway loop at eight beats", async () => {
    const run = vi.fn().mockResolvedValue({ continue: true });
    setup(run);
    for (let i = 0; i < 12; i++) await tick();
    expect(run).toHaveBeenCalledTimes(8);
  });

  it("the student speaking cancels a scheduled beat", async () => {
    const run = vi.fn().mockResolvedValue({ continue: true });
    const { result } = setup(run);
    act(() => { result.current.preempt(); });
    await tick(STEP * 3);
    expect(run).not.toHaveBeenCalled();
  });

  it("after the student's turn, a done event with continue restarts the pacing", async () => {
    const run = vi.fn().mockResolvedValue({ continue: false });
    const { result } = setup(run, { initialAwaitingUser: true });
    let token;
    act(() => { token = result.current.preempt(); });
    act(() => result.current.handleDone({ activity_index: 3, continue: true }, token));
    expect(result.current.activityIndex).toBe(3);
    await tick(); expect(run).toHaveBeenCalledTimes(1);
  });

  it("leaving the lesson cancels what was scheduled", async () => {
    const run = vi.fn().mockResolvedValue({ continue: true });
    const { unmount } = setup(run);
    unmount();
    await tick(STEP * 3);
    expect(run).not.toHaveBeenCalled();
  });
});
