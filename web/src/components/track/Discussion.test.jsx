import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../../lib/api/track", () => ({ openDiscussion: vi.fn(), sendDiscussionMessage: vi.fn() }));
import { openDiscussion, sendDiscussionMessage } from "../../lib/api/track";
import Discussion from "./Discussion";

const base = { id: "u1", components: [{ kind: "discussion", topic: "אתיקה של AI" }] };
const opened = { ...base, discussion: { student_messages: 0, messages: [{ role: "teacher", name: "המורה", text: "בואו נדבר" }] } };
beforeEach(() => { openDiscussion.mockReset(); sendDiscussionMessage.mockReset(); });

describe("Discussion", () => {
  it("opens with the topic and a button, and reloads after opening", async () => {
    openDiscussion.mockResolvedValue({});
    const onChange = vi.fn();
    render(<Discussion trackId="t" unit={base} onChange={onChange} />);
    expect(screen.getByText(/אתיקה של AI/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "פתח את הדיון" }));
    expect(openDiscussion).toHaveBeenCalledWith("t", "u1");
    expect(onChange).toHaveBeenCalled();
  });

  it("sends a message, clears the box and reloads", async () => {
    sendDiscussionMessage.mockResolvedValue({ accepted: true, notice: null });
    const onChange = vi.fn();
    render(<Discussion trackId="t" unit={opened} onChange={onChange} />);
    const box = screen.getByPlaceholderText(/כתוב כאן/);
    await userEvent.type(box, "למה?");
    await userEvent.click(screen.getByRole("button", { name: "שלח" }));
    expect(sendDiscussionMessage).toHaveBeenCalledWith("t", "u1", "למה?");
    expect(box).toHaveValue("");
    expect(onChange).toHaveBeenCalled();
  });

  it("an off-topic message shows the notice and keeps what the student typed", async () => {
    sendDiscussionMessage.mockResolvedValue({ accepted: false, notice: "הדיון עוסק רק בנושא" });
    render(<Discussion trackId="t" unit={opened} onChange={() => {}} />);
    const box = screen.getByPlaceholderText(/כתוב כאן/);
    await userEvent.type(box, "מתכון לעוגה");
    await userEvent.click(screen.getByRole("button", { name: "שלח" }));
    expect(await screen.findByText("הדיון עוסק רק בנושא")).toBeInTheDocument();
    expect(box).toHaveValue("מתכון לעוגה");
  });

  it("will not send an empty message", () => {
    render(<Discussion trackId="t" unit={opened} onChange={() => {}} />);
    expect(screen.getByRole("button", { name: "שלח" })).toBeDisabled();
  });
});
