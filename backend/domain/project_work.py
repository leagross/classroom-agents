"""Doing the course project: the student works through its stages in order.

Each stage is OPEN (the one being worked on), LOCKED (not reached yet) or
ACCEPTED. A submission is reviewed and either accepted, which opens the next
stage, or sent back with what is missing, which leaves the stage open. Only
the current stage can be submitted, so the project can't be finished out of
order. The record of attempts is kept: it is what the student's progress, and
later the feedback stage, is made from.
"""

from dataclasses import dataclass, field
from enum import Enum

MAX_SUBMISSION_CHARS = 20_000


class ProjectWorkError(Exception):
    pass


class StageState(Enum):
    LOCKED = "locked"
    OPEN = "open"
    ACCEPTED = "accepted"


@dataclass
class Attempt:
    text: str
    verdict: str  # "accepted" | "needs_revision"
    feedback: str = ""
    met: list = field(default_factory=list)
    missing: list = field(default_factory=list)


@dataclass
class StageWork:
    unit_id: str
    task: str
    output: str
    state: StageState = StageState.LOCKED
    attempts: list = field(default_factory=list)


@dataclass
class ProjectWork:
    stages: list = field(default_factory=list)

    @classmethod
    def from_project(cls, project: dict) -> "ProjectWork":
        stages = [StageWork(s["unit_id"], s["task"], s["output"]) for s in project.get("stages", [])]
        if not stages:
            raise ProjectWorkError("the project has no stages")
        stages[0].state = StageState.OPEN
        return cls(stages)

    @property
    def current_index(self) -> int | None:
        for i, s in enumerate(self.stages):
            if s.state is StageState.OPEN:
                return i
        return None

    def is_done(self) -> bool:
        return all(s.state is StageState.ACCEPTED for s in self.stages)

    def check_can_submit(self, index: int, text: str) -> StageWork:
        """Raises before anything changes, so a rejected call leaves no trace."""
        if self.current_index != index:
            raise ProjectWorkError("אפשר להגיש רק את השלב הפעיל")
        if not text.strip():
            raise ProjectWorkError("ההגשה ריקה")
        if len(text) > MAX_SUBMISSION_CHARS:
            raise ProjectWorkError(f"ההגשה ארוכה מדי (עד {MAX_SUBMISSION_CHARS} תווים)")
        return self.stages[index]

    def record_review(self, index: int, text: str, verdict: str, feedback: str, met: list, missing: list) -> None:
        stage = self.check_can_submit(index, text)
        if verdict not in ("accepted", "needs_revision"):
            raise ProjectWorkError(f"unknown verdict {verdict!r}")
        if verdict == "accepted" and missing:
            raise ProjectWorkError("a stage can't be accepted while something is missing")
        stage.attempts.append(Attempt(text, verdict, feedback, list(met), list(missing)))
        if verdict == "accepted":
            stage.state = StageState.ACCEPTED
            if index + 1 < len(self.stages):
                self.stages[index + 1].state = StageState.OPEN

    # --- storage ---
    def to_dict(self) -> dict:
        return {"stages": [{
            "unit_id": s.unit_id, "task": s.task, "output": s.output, "state": s.state.value,
            "attempts": [vars(a) for a in s.attempts],
        } for s in self.stages]}

    @classmethod
    def from_dict(cls, d: dict) -> "ProjectWork":
        return cls([StageWork(
            s["unit_id"], s["task"], s["output"], StageState(s["state"]),
            [Attempt(**a) for a in s.get("attempts", [])]) for s in d["stages"]])
