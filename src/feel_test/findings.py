"""Turn the raw recording of a visit into things a person would feel. No browser needed here."""

from collections import defaultdict

from feel_test.recording import Finding, Recording

SMALLEST_SHIFT = 0.01  # Chrome's layout-shift score; 0.1 for a whole visit is Google's limit
BIG_SHIFT = 0.05
SAME_EVENT_MS = 60  # jumps this close together are parts of one event
LOADING_MS = 3_000
FREEZE_MS = 100
LONG_FREEZE_MS = 250
START_UP_MS = 1_500  # a page may be busy while it starts
SLOW_MS = 200  # Google's limit for a good answer to a tap
VERY_SLOW_MS = 500
SCREEN_HEIGHT = 844
EDGE = 90  # px; fixed bars at the top and bottom always cover something there


def judge(recording: Recording) -> list[Finding]:
    """All findings, the worst first."""
    page = recording.page
    found = [
        *recording.findings,
        *shifts(page.get("shifts", [])),
        *jumps(page.get("jumps", []), page.get("shifts", []), recording.start),
        *freezes(page.get("frames", []), recording),
        *slow_buttons(page.get("responses", []), recording),
        *covered_buttons(recording),
        *tiny_buttons(recording),
    ]
    once = {(finding.kind, finding.text): finding for finding in reversed(found)}
    return sorted(once.values(), key=lambda finding: (-finding.level, finding.time))


def shifts(entries: list[dict]) -> list[Finding]:
    found = []
    for entry in entries:
        if entry["score"] < SMALLEST_SHIFT or not entry["moved"]:
            continue
        most = max(entry["moved"], key=lambda moved: abs(moved["from"] - moved["to"]))
        text = (
            f"{most['name']} moved from {most['from']} to {most['to']} px by itself "
            f"(score {entry['score']:.3f})"
        )
        level = 3 if entry["score"] > BIG_SHIFT else 2
        found.append(Finding("JUMP BY ITSELF", entry["time"], level, text))
    return found


def jumps(entries: list[dict], shifted: list[dict], start: float) -> list[Finding]:
    """Moves within one frame that the layout-shift score did not already report."""
    events = defaultdict(list)
    for jump in entries:
        events[round(jump["time"] / SAME_EVENT_MS)].append(jump)
    found = []
    for parts in events.values():
        jump = max(parts, key=lambda part: part["px"])
        moment, what = jump["time"], f"{jump['name']} jumped {jump['px']} px in one frame"
        if any(abs(moment - shift["time"]) < 2 * SAME_EVENT_MS for shift in shifted):
            continue
        if jump["afterTap"]:
            found.append(Finding("CUT, NOT A MOVE", moment, 1, f"{what} after a tap"))
        elif moment - start < LOADING_MS:
            found.append(Finding("JUMP WHILE LOADING", moment, 2, f"{what} when the rest arrived"))
        elif not jump["scrolling"]:
            found.append(Finding("JERK", moment, 2, f"{what} while it was moving"))
    return found


def freezes(frames: list[dict], recording: Recording) -> list[Finding]:
    found = []
    for frame in frames:
        gap, moment = frame["gap"], frame["time"]
        if gap <= FREEZE_MS or moment <= frames[0]["time"] + START_UP_MS:
            continue
        action = recording.action_at(moment - gap / 2)
        if action.startswith("flick") or frame["elementsMoving"]:
            level = 3 if gap > LONG_FREEZE_MS else 2
            text = f"the picture stood still for {gap:.0f} ms during: {action}"
            found.append(Finding("FREEZE", moment, level, text))
    return found


def slow_buttons(responses: list[dict], recording: Recording) -> list[Finding]:
    slowest: dict[str, dict] = {}
    for response in responses:
        action = recording.action_at(response["time"] + 5)
        if response["ms"] >= SLOW_MS and action.startswith("tap"):
            slowest[action] = max(slowest.get(action, response), response, key=lambda r: r["ms"])
    return [
        Finding(
            "SLOW BUTTON",
            response["time"],
            3 if response["ms"] > VERY_SLOW_MS else 2,
            f"{response['ms']:.0f} ms from finger to picture: {action} (good is under {SLOW_MS})",
        )
        for action, response in slowest.items()
    ]


def covered_buttons(recording: Recording) -> list[Finding]:
    tapped = {action.name.removeprefix("tap ") for action in recording.actions}
    return [
        Finding("COVERED", seen["time"], 1, f"{name} lies under {seen['by']}")
        for name, seen in recording.covered.items()
        if (seen["times"] > 1 or name not in tapped) and EDGE < seen["y"] < SCREEN_HEIGHT - EDGE
    ]


def tiny_buttons(recording: Recording) -> list[Finding]:
    return [
        Finding(
            "TINY",
            size["time"],
            1,
            f"{name} is {size['width']:.0f} x {size['height']:.0f} px "
            "(a finger needs 24 at least, 44 is good)",
        )
        for name, size in recording.tiny.items()
    ]


def smoothness(frames: list[dict]) -> tuple[int, int]:
    """Percent of moving frames shown in time (two screen refreshes), and the longest gap in ms."""
    gaps = [frame["gap"] for frame in frames if frame["moving"] and frame["gap"]]
    if not gaps:
        return 100, 0
    in_time = sum(gap < 34 for gap in gaps)
    return 100 * in_time // len(gaps), round(max(gaps))  # rounded down: 100 means every frame
