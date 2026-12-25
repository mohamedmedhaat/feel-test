"""Command line: feel-test PAGE [PAGE ...] [options]"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from playwright.async_api import Error as BrowserError
from playwright.async_api import async_playwright

from feel_test import __version__, pictures
from feel_test.findings import judge, smoothness
from feel_test.recording import FEELABLE, Recording
from feel_test.visit import visit

MARKS = {3: "!!!", 2: "!! ", 1: "   "}


def parse_options(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="feel-test",
        description="Use a web page the way a finger does, and report what a person would feel.",
    )
    parser.add_argument("pages", nargs="+", metavar="PAGE", help="an address or a local .html file")
    parser.add_argument("--taps", type=int, default=8, help="most buttons to tap (default 8)")
    parser.add_argument("--flicks", type=int, default=10, help="most flicks down (default 10)")
    parser.add_argument("--fast", action="store_true", help="no slow phone and no mobile network")
    parser.add_argument("--seed", type=int, default=1, help="another number, another finger")
    parser.add_argument(
        "--out", type=Path, default=Path("feel-test-pictures"), help="folder for the film strips"
    )
    parser.add_argument("--json", action="store_true", help="print JSON instead of text")
    parser.add_argument("--version", action="version", version=__version__)
    return parser.parse_args(argv)


def address(page: str) -> str:
    return page if "://" in page else Path(page).resolve().as_uri()


async def visit_all(options: argparse.Namespace) -> list[Recording]:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        recordings = [
            await visit(
                browser, address(page), options.taps, options.flicks, options.fast, options.seed
            )
            for page in options.pages
        ]
        await browser.close()
    return recordings


def finish(recording: Recording, folder: Path) -> None:
    """Judge the recording and add the film strips."""
    if pictures.available():
        recording.findings += pictures.flashes(recording)
    recording.findings = judge(recording)
    if pictures.available():
        pictures.save_strips(recording, recording.findings, folder)


def as_text(recording: Recording) -> str:
    if recording.not_seen:
        return f"{recording.url}\n  NOT TESTED: {recording.not_seen}."
    felt = sum(finding.level >= FEELABLE for finding in recording.findings)
    smooth, longest = smoothness(recording.page.get("frames", []))
    lines = [
        f"{recording.title or recording.url}: {felt} thing(s) a person would feel, "
        f"{len(recording.findings) - felt} small",
        f"  {recording.seconds:.0f} s of use, {recording.taps} taps, {smooth}% of moving frames "
        f"in time, longest gap {longest} ms, {recording.blocked} request(s) blocked",
    ]
    for finding in recording.findings:
        second = (finding.time - recording.start) / 1000
        lines.append(f"  {MARKS[finding.level]} {second:5.1f} s  {finding.kind}: {finding.text}")
        if finding.picture:
            lines.append(f"               {finding.picture}")
    lines += [f"  page error: {error}" for error in recording.errors[:3]]
    return "\n".join(lines)


def as_json(recording: Recording) -> dict:
    smooth, longest = smoothness(recording.page.get("frames", []))
    return {
        "url": recording.url,
        "title": recording.title,
        "not_seen": recording.not_seen or None,
        "seconds": round(recording.seconds, 1),
        "taps": recording.taps,
        "blocked_requests": recording.blocked,
        "frames_in_time_percent": smooth,
        "longest_gap_ms": longest,
        "page_errors": recording.errors,
        "findings": [
            {
                "kind": finding.kind,
                "level": finding.level,
                "second": round((finding.time - recording.start) / 1000, 2),
                "text": finding.text,
                "picture": str(finding.picture) if finding.picture else None,
            }
            for finding in recording.findings
        ],
    }


def main(argv: list[str] | None = None) -> int:
    options = parse_options(argv)
    try:
        recordings = asyncio.run(visit_all(options))
    except BrowserError as error:  # no browser installed, or the page cannot be reached
        print(f"feel-test stopped: {error.message.splitlines()[0]}", file=sys.stderr)
        if "Executable doesn't exist" in error.message:
            print("Run this once: playwright install chromium", file=sys.stderr)
        return 2
    for recording in recordings:
        finish(recording, options.out)
    if options.json:
        print(json.dumps([as_json(r) for r in recordings], indent=2, ensure_ascii=False))
    else:
        print("\n\n".join(as_text(recording) for recording in recordings))
        if not pictures.available():
            print("\nffmpeg is missing: no search for flashes and no film strips this time.")
    return 2 if any(recording.not_seen for recording in recordings) else 0
