"""Work on the filmed frames with ffmpeg: find flashes and cut film strips."""

import re
import shutil
import subprocess
from pathlib import Path

from feel_test.recording import FEELABLE, Finding, Recording

SMALL_WIDTH, SMALL_HEIGHT = 16, 32  # enough to see the whole screen change
PIXELS = SMALL_WIDTH * SMALL_HEIGHT
FLASH_MS = 420  # longer than this is a new screen, not a flash
BIG_CHANGE = 55  # mean difference in brightness, 0-255
SAME_AGAIN = 9
ONE_COLOUR = 60  # brightest minus darkest pixel
FRAMES_AHEAD = 25
MOST_STRIPS = 12


def available() -> bool:
    return shutil.which("ffmpeg") is not None


def _ffmpeg(jpegs: list[bytes], *arguments: str) -> bytes:
    command = ["ffmpeg", "-v", "error", "-y", "-f", "mjpeg", "-i", "-", *arguments]
    return subprocess.run(command, input=b"".join(jpegs), capture_output=True).stdout


def _difference(one: bytes, other: bytes) -> float:
    return sum(abs(a - b) for a, b in zip(one, other)) / PIXELS


def flashes(recording: Recording) -> list[Finding]:
    """The whole screen turns into one colour and comes back at once."""
    if len(recording.pictures) <= 3:
        return []
    raw = _ffmpeg(
        [jpeg for _, jpeg in recording.pictures],
        "-vf",
        f"scale={SMALL_WIDTH}:{SMALL_HEIGHT},format=gray",
        "-fps_mode",
        "passthrough",
        "-f",
        "rawvideo",
        "-",
    )
    small = [raw[i : i + PIXELS] for i in range(0, len(raw) - PIXELS + 1, PIXELS)]
    return find_flashes([moment for moment, _ in recording.pictures], small, recording)


def find_flashes(times: list[float], small: list[bytes], recording: Recording) -> list[Finding]:
    found = []
    for i in range(1, len(small) - 1):
        before, frame = small[i - 1], small[i]
        if _difference(frame, before) <= BIG_CHANGE or max(frame) - min(frame) >= ONE_COLOUR:
            continue
        action = recording.action_at(times[i])
        if action.startswith("flick"):
            continue  # scrolling past a dark block looks the same
        for j in range(i + 1, min(i + FRAMES_AHEAD, len(small))):
            length = times[j] - times[i]
            if length < FLASH_MS and _difference(small[j], before) < SAME_AGAIN:
                text = f"the whole screen flashed for {length:.0f} ms during: {action}"
                found.append(Finding("FLASH", times[i], 3, text))
                break
    return found


def save_strips(recording: Recording, findings: list[Finding], folder: Path) -> None:
    """Next to each serious finding: the two frames before it, the moment, and two after."""
    if not recording.pictures:
        return
    folder.mkdir(parents=True, exist_ok=True)
    place = recording.url.rsplit("/", 1)[-1] if recording.url.startswith("file:") else recording.url
    page = re.sub(r"\W+", "_", place.split("://")[-1])[:40].strip("_")
    for number, finding in enumerate(findings[:MOST_STRIPS], 1):
        if finding.level < FEELABLE:
            continue
        times = [moment for moment, _ in recording.pictures]
        middle = min(range(len(times)), key=lambda i: abs(times[i] - finding.time))
        around = [min(max(i, 0), len(times) - 1) for i in range(middle - 2, middle + 3)]
        path = folder / f"{page}_{number}_{finding.kind.split()[0].lower()}.jpg"
        _ffmpeg(
            [recording.pictures[i][1] for i in around],
            "-vf",
            "scale=260:564:force_original_aspect_ratio=decrease,pad=264:564,tile=5x1",
            "-frames:v",
            "1",
            str(path),
        )
        if path.exists():
            finding.picture = path
