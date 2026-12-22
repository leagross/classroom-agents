import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import Quiz from "./Quiz";

// Real API client, stubbed network: the server's message must reach the student.
afterEach(() => vi.unstubAllGlobals());

describe("Quiz when the server refuses", () => {
  it("shows the server's message and leaves the quiz usable", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => ({
      ok: false, status: 422, json: async () => ({ detail: "מספר התשובות לא תואם" }),
    })));
    render(<Quiz trackId="t" unit={{ id: "u", quiz_grounded: true, quiz: [{ question: "ש?", options: ["א", "ב"] }] }} onGraded={() => {}} />);
    await userEvent.click(screen.getByRole("button", { name: /בדוק תשובות/ }));
    expect(await screen.findByText("מספר התשובות לא תואם")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /בדוק תשובות/ })).toBeEnabled();
  });
});
