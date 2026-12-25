import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import SimpleText from "./SimpleText";

describe("SimpleText", () => {
  it("renders headings, bold, lists and code blocks", () => {
    const { container } = render(<SimpleText text={"## כותרת\nפסקה עם **חשוב** כאן\n- א\n- ב\n1. ראשון\n```py\nprint(1)\n```"} />);
    expect(container.querySelector("h4")).toHaveTextContent("כותרת");
    expect(container.querySelector("b")).toHaveTextContent("חשוב");
    expect(container.querySelectorAll("ul li")).toHaveLength(2);
    expect(container.querySelectorAll("ol li")).toHaveLength(1);
    expect(container.querySelector("pre code")).toHaveTextContent("print(1)");
  });

  it("shows markup in the material as plain text and never creates elements from it", () => {
    const { container } = render(<SimpleText text={'<img src=x onerror="alert(1)"> <script>alert(2)</script>'} />);
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("script")).toBeNull();
    expect(screen.getByText(/<script>/)).toBeInTheDocument();
  });

  it("copes with empty text and an unclosed code fence", () => {
    expect(render(<SimpleText text="" />).container.querySelector(".st")).toBeEmptyDOMElement();
    expect(render(<SimpleText text={"```\nקוד שלא נסגר"} />).container.querySelector("pre")).toHaveTextContent("קוד שלא נסגר");
  });
});

describe("SimpleText task lists", () => {
  it("draws a checkbox instead of printing the brackets", () => {
    const { container } = render(<SimpleText text={"* [ ] יש הסבר\n* [x] כבר עשיתי\n* רגיל"} />);
    const boxes = container.querySelectorAll('input[type="checkbox"]');
    expect(boxes).toHaveLength(2);
    expect(boxes[0].checked).toBe(false);
    expect(boxes[1].checked).toBe(true);
    expect(container.textContent).not.toContain("[");
    expect(container.querySelectorAll("li")).toHaveLength(3);
  });
});
