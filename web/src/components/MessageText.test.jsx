import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import MessageText from "./MessageText";

const TEACHER = "**שלב 1: מה אנחנו יודעים?**\nיש שתי קניות:\n- קנייה א: 2 קפה ועוגה עולים 25.\n- קנייה ב: קפה ועוגה עולים 17.\n\n**שלב 2: משווים**\nההפרש הוא $25-17=8$ ש״ח.";

describe("MessageText", () => {
  it("shows the teacher's steps and lists as steps and lists, not as asterisks in one line", () => {
    const { container } = render(<MessageText text={TEACHER} isUser={false} />);
    expect([...container.querySelectorAll("b")].map((b) => b.textContent)).toEqual(["שלב 1: מה אנחנו יודעים?", "שלב 2: משווים"]);
    expect(container.querySelectorAll("li")).toHaveLength(2);
    expect(container.textContent).not.toContain("**");
  });

  it("leaves a formula for the math renderer exactly as the teacher wrote it", () => {
    const { container } = render(<MessageText text={TEACHER} isUser={false} />);
    expect(container.textContent).toContain("$25-17=8$");
  });

  it("shows the student's own message as typed, with no formatting and its line breaks kept", () => {
    const { container } = render(<MessageText text={"**לא מודגש**\nשורה שנייה"} isUser />);
    expect(container.querySelector("b")).toBeNull();
    expect(container.textContent).toBe("**לא מודגש**\nשורה שנייה");
    expect(container.firstChild).toHaveClass("user-text");
  });
});
