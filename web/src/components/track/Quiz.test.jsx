import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../../lib/api/track", () => ({ gradeUnitQuiz: vi.fn() }));
import { gradeUnitQuiz } from "../../lib/api/track";
import Quiz from "./Quiz";

const unit = {
  id: "u1", quiz_grounded: true,
  quiz: [{ question: "ש1?", options: ["א", "ב"] }, { question: "ש2?", options: ["ג", "ד"] }],
};
beforeEach(() => gradeUnitQuiz.mockReset());

describe("Quiz", () => {
  it("sends the chosen answers, with null for an unanswered question", async () => {
    gradeUnitQuiz.mockResolvedValue({ score: 0, total: 2, results: [
      { correct: false, correct_index: 1, explanation: "הסבר 1" }, { correct: false, correct_index: 0, explanation: "הסבר 2" }] });
    const onGraded = vi.fn();
    render(<Quiz trackId="t" unit={unit} onGraded={onGraded} />);
    await userEvent.click(screen.getByLabelText("א"));
    await userEvent.click(screen.getByRole("button", { name: /בדוק תשובות/ }));
    expect(gradeUnitQuiz).toHaveBeenCalledWith("t", "u1", [0, null]);
    expect(onGraded).toHaveBeenCalled();
  });

  it("keeps the result on screen after grading and lets the student try again", async () => {
    gradeUnitQuiz.mockResolvedValue({ score: 1, total: 2, results: [
      { correct: true, correct_index: 0, explanation: "כי כך" }, { correct: false, correct_index: 1, explanation: "אחרת" }] });
    render(<Quiz trackId="t" unit={unit} onGraded={() => {}} />);
    await userEvent.click(screen.getByRole("button", { name: /בדוק תשובות/ }));
    expect(await screen.findByText(/ציון: 1 מתוך 2/)).toBeInTheDocument();
    expect(screen.getByText(/כי כך/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "נסה שוב" }));
    expect(screen.queryByText(/ציון:/)).toBeNull();
    expect(screen.getByLabelText("א")).not.toBeChecked();
  });

  it("warns when the quiz was not written from material the student read", () => {
    render(<Quiz trackId="t" unit={{ ...unit, quiz_grounded: false }} onGraded={() => {}} />);
    expect(screen.getByText(/נכתב מנושא היחידה בלבד/)).toBeInTheDocument();
  });
});

describe("Quiz score line", () => {
  const result = (score) => ({ score, total: 4, results: unit.quiz.map(() => ({ correct: true, correct_index: 0, explanation: "" })) });

  it.each([[3, "עברת את הבוחן."], [4, "עברת את הבוחן."], [2, "צריך לפחות 75%"]])("says whether %i out of 4 passes", async (score, text) => {
    gradeUnitQuiz.mockResolvedValue(result(score));
    render(<Quiz trackId="t" unit={unit} onGraded={() => {}} />);
    await userEvent.click(screen.getByRole("button", { name: /בדוק תשובות/ }));
    expect(await screen.findByRole("status")).toHaveTextContent(text);
  });
});
