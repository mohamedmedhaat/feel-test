"""What one visit saw, and what is reported about it."""

import time
from dataclasses import dataclass, field
from pathlib import Path

FEELABLE = 2  # from this level on a person would feel it


def now() -> float:
    """Milliseconds since 1970, the clock that the page uses too."""
    return time.time() * 1000


@dataclass
class Finding:
    kind: str
    time: float
    level: int  # 3 = bad, 2 = a person feels it, 1 = small
    text: str
    picture: Path | None = None


@dataclass
class Action:
    start: float
    end: float
    name: str


@dataclass
class Recording:
    url: str
    start: float = field(default_factory=now)
    title: str = ""
    seconds: float = 0
    not_seen: str = ""  # why the page could not be tested; never report such a page as clean
    actions: list[Action] = field(default_factory=list)
    taps: int = 0
    blocked: int = 0  # requests that could have changed something
    errors: list[str] = field(default_factory=list)
    pictures: list[tuple[float, bytes]] = field(default_factory=list)  # time and JPEG
    page: dict = field(default_factory=dict)  # what browser/watch.js kept
    covered: dict[str, dict] = field(default_factory=dict)  # by button name
    tiny: dict[str, dict] = field(default_factory=dict)
    findings: list[Finding] = field(default_factory=list)

    def action_at(self, moment: float) -> str:
        for action in self.actions:
            if action.start - 20 <= moment <= action.end + 50:
                return action.name
        return "looking, first seconds"
