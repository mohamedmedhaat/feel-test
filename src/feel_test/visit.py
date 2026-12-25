"""One visit to a page on an imitated phone: look, tap, flick down, flick up."""

import asyncio
import base64
import contextlib
import random
import re
from importlib.resources import files

from playwright.async_api import Browser, CDPSession, Page

from feel_test.recording import Action, Finding, Recording, now

WIDTH, HEIGHT = 390, 844  # iPhone 15
IPHONE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/18.5 Mobile/15E148 Safari/604.1"
)
SLOW_PHONE = {"rate": 4}  # the processor is made four times slower
MOBILE_NETWORK = {
    "offline": False,
    "latency": 70,
    "downloadThroughput": 1.1e6,  # bytes a second
    "uploadThroughput": 4e5,
}
SCREENCAST = {
    "format": "jpeg",
    "quality": 45,
    "maxWidth": 260,
    "maxHeight": 564,
    "everyNthFrame": 1,
}
ROBOT_WALL = re.compile(r"just a moment|verifying your connection|access denied|captcha", re.I)
TAP_WAIT = 1.1  # seconds until a button must have done something
FINGER_MIN = 24  # px

WATCH = files("feel_test").joinpath("browser/watch.js").read_text("utf-8")
TARGETS = files("feel_test").joinpath("browser/targets.js").read_text("utf-8")
EMPTY_PICTURES = """() => [...document.images].filter(image => {
  const box = image.getBoundingClientRect();
  const onScreen = box.top < innerHeight - 40 && box.bottom > 40 && box.right > 0 && box.left < innerWidth;
  const loaded = image.complete && image.naturalWidth;
  return onScreen && box.width > 60 && box.height > 60 && !loaded && (image.currentSrc || image.src);
}).map(image => __feel.name(image))"""


HAS_CONTENT = """[...document.body.querySelectorAll("*")].some(
    e => e.getClientRects().length && (e.innerText?.trim() || e.matches("img, svg, video, canvas")))"""


async def visit(browser: Browser, url: str, taps: int, flicks: int, fast: bool, seed: int):
    """Use the page like a person and return the recording."""
    recording = Recording(url)
    context = await browser.new_context(
        viewport={"width": WIDTH, "height": HEIGHT},
        device_scale_factor=2,
        is_mobile=True,
        has_touch=True,
        user_agent=IPHONE,
        service_workers="block",  # their requests would pass the gate below unseen
    )
    try:
        await context.route("**/*", lambda route: _only_reading(route, recording))
        await context.add_init_script(WATCH)
        page = await context.new_page()
        page.on("pageerror", lambda error: recording.errors.append(str(error)[:120]))
        page.on("dialog", lambda dialog: asyncio.ensure_future(dialog.dismiss()))
        devtools = await context.new_cdp_session(page)
        await _start_camera(devtools, recording)
        if not fast:
            await devtools.send("Emulation.setCPUThrottlingRate", SLOW_PHONE)
            await devtools.send("Network.enable")
            await devtools.send("Network.emulateNetworkConditions", MOBILE_NETWORK)

        recording.start = now()
        answer = await page.goto(url, wait_until="domcontentloaded", timeout=45_000)
        await asyncio.sleep(3)
        recording.title = (await page.title())[:60]
        opening = await page.evaluate("document.body.innerText.slice(0, 300)")
        if ROBOT_WALL.search(recording.title + opening):
            recording.not_seen = "the site shows a robot check"
        elif answer and answer.status >= 400:
            recording.not_seen = f"the site answered with error {answer.status}"
        elif not await page.evaluate(HAS_CONTENT):
            recording.not_seen = "the page is empty"
        if recording.not_seen:
            return recording

        await Finger(page, devtools, recording, taps, random.Random(seed)).use_page(flicks)
        with contextlib.suppress(Exception):  # the page may have gone away; keep the rest
            recording.page = await page.evaluate(
                "() => { const { frames, shifts, jumps, responses } = __feel;"
                " return { frames, shifts, jumps, responses }; }"
            )
        await devtools.send("Page.stopScreencast")
        recording.seconds = (now() - recording.start) / 1000
        return recording
    finally:
        await context.close()


async def _only_reading(route, recording: Recording) -> None:
    """Let the page load, but stop every request that could change something."""
    if route.request.method in ("GET", "HEAD", "OPTIONS"):
        await route.continue_()
    else:
        recording.blocked += 1
        await route.abort()


async def _start_camera(devtools: CDPSession, recording: Recording) -> None:
    async def confirm(session_id: int) -> None:
        with contextlib.suppress(Exception):  # the page was closed in between
            await devtools.send("Page.screencastFrameAck", {"sessionId": session_id})

    def keep(event: dict) -> None:
        moment = event["metadata"].get("timestamp", now() / 1000) * 1000
        recording.pictures.append((moment, base64.b64decode(event["data"])))
        asyncio.ensure_future(confirm(event["sessionId"]))

    devtools.on("Page.screencastFrame", keep)
    await devtools.send("Page.enable")
    await devtools.send("Page.startScreencast", SCREENCAST)


class Finger:
    def __init__(
        self,
        page: Page,
        devtools: CDPSession,
        recording: Recording,
        taps: int,
        chance: random.Random,
    ):
        self.page, self.devtools, self.recording = page, devtools, recording
        self.max_taps, self.chance = taps, chance
        self.tapped: set[str] = set()

    async def use_page(self, flicks: int) -> None:
        await self.tap_some(max(3, self.max_taps * 6 // 10))
        moved, stuck = False, 0
        for _ in range(flicks):
            before = await self.scroll_position()
            await self.flick()
            await self.tap_some(1)
            still = abs(await self.scroll_position() - before) < 3
            moved, stuck = moved or not still, stuck + still
            if stuck > 1:  # the end of the page
                break
        below = await self.page.evaluate("document.documentElement.scrollHeight - innerHeight")
        if flicks and not moved and below > 50:
            text = f"{below} px lie below the screen, but nothing moved: only the top was tested"
            self.recording.findings.append(Finding("DID NOT SCROLL", now(), 3, text))
        for _ in range(flicks + 2):
            await self.flick(up=True)
            await self.tap_some(2)
            if await self.scroll_position() < 5:
                break
        await self.tap_some(self.max_taps)

    async def scroll_position(self) -> float:
        return await self.page.evaluate("scrollY")

    async def look(self) -> list[dict]:
        """See what can be tapped, and remember buttons that are covered or tiny."""
        targets = await self.page.evaluate(TARGETS)
        for target in targets:
            name = target["name"]
            if target["cover"]:
                first = {"time": now(), "by": target["cover"], "y": target["y"], "times": 0}
                self.recording.covered.setdefault(name, first)["times"] += 1
            if min(target["width"], target["height"]) < FINGER_MIN:
                size = {"time": now(), "width": target["width"], "height": target["height"]}
                self.recording.tiny.setdefault(name, size)
        return targets

    async def tap_some(self, count: int) -> None:
        """Tap up to so many new buttons, and close whatever they open."""
        targets = await self.look()
        fresh = [
            target["name"]
            for target in targets
            if not (target["risky"] or target["cover"] or target["closes"])
            and target["name"] not in self.tapped
        ]
        for name in fresh[:count]:
            if len(self.tapped) >= self.max_taps:
                return
            target = next((t for t in await self.look() if t["name"] == name), None)
            if not target or target["cover"]:
                continue  # an earlier tap moved or hid it
            self.tapped.add(name)
            await self.tap(target)
            closers = [t for t in await self.look() if t["closes"] and not t["cover"]]
            if closers:
                await self.tap(closers[0])

    async def tap(self, target: dict) -> None:
        x = target["x"] + self.chance.uniform(-1, 1) * min(7, target["width"] / 4)
        y = target["y"] + self.chance.uniform(-1, 1) * min(7, target["height"] / 4)
        picture_before = await self._picture()
        state_before = await self.page.evaluate(
            "() => { __feel.tapTime = performance.timeOrigin + performance.now();"
            " return [__feel.changes, scrollY]; }"
        )
        address, start = self.page.url, now()
        await self._touch("touchStart", [{"x": x, "y": y}])
        await asyncio.sleep(self.chance.uniform(0.05, 0.11))
        await self._touch("touchEnd", [])
        await asyncio.sleep(TAP_WAIT)
        self.recording.taps += 1

        if self.page.url.split("#")[0] != address.split("#")[0]:
            self._log(start, f"tap {target['name']} (left the page, went back)")
            await self.page.go_back(wait_until="domcontentloaded")
            await asyncio.sleep(1.2)
            return
        state_after = await self.page.evaluate("() => [__feel.changes, scrollY]")
        same_picture = await self._picture() == picture_before
        self._log(start, f"tap {target['name']}")
        if state_after == state_before and same_picture:
            text = f"nothing happened in {TAP_WAIT} s after tapping {target['name']}"
            self.recording.findings.append(Finding("DEAD BUTTON", start, 3, text))

    async def flick(self, up: bool = False) -> None:
        start = now()
        way = self.chance.uniform(380, 540) * (1 if up else -1)
        duration = abs(way) / self.chance.uniform(1.5, 2.6)  # ms, at that many px per ms
        x = WIDTH * 0.6 + self.chance.uniform(-30, 30)
        y = HEIGHT * (0.33 if up else 0.7)
        # Single finger events: Chrome's ready-made touch scroll moves nothing on Linux.
        await self._touch("touchStart", [{"x": x, "y": y}])
        moves = max(4, round(duration / 16))
        for move in range(1, moves + 1):
            await asyncio.sleep(max(0, start + duration * move / moves - now()) / 1000)
            await self._touch("touchMove", [{"x": x, "y": y + way * move / moves}])
        await self._touch("touchEnd", [])
        await asyncio.sleep(self.chance.uniform(0.5, 0.9))
        self._log(start, "flick up" if up else "flick down")
        empty = await self.page.evaluate(EMPTY_PICTURES)
        if empty:
            text = f"{len(empty)} picture(s) still empty after the finger stopped: {empty[0]}"
            self.recording.findings.append(Finding("EMPTY PICTURE", now(), 2, text))

    def _log(self, start: float, name: str) -> None:
        self.recording.actions.append(Action(start, now(), name))

    async def _picture(self) -> bytes:
        return await self.page.screenshot(type="jpeg", quality=60, animations="allow")

    async def _touch(self, kind: str, points: list[dict]) -> None:
        await self.devtools.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})
