// Runs inside the page before its own code. Looks at the page on every drawn frame and keeps
// what happened in window.__feel. All times are milliseconds since 1970, like Python's clock.
(() => {
  if (window.__feel || window.top !== window) return;

  const JUMP_PX = 24;          // a move this large within one frame, with calm frames around it
  const TRACKED = 70;          // elements followed at the same time
  const PICK_EVERY = 20;       // frames until the followed elements are chosen again
  const AFTER_TAP_MS = 900;
  const WATCHABLE = 'header,nav,main,section,img,video,button,a,h1,h2,h3,p,div,dialog,aside';

  const feel = window.__feel = { frames: [], shifts: [], jumps: [], responses: [], changes: 0, tapTime: -1e9 };
  const origin = performance.timeOrigin;

  feel.name = element => {
    if (!element || !element.tagName) return '?';
    const text = (element.getAttribute('aria-label') || element.innerText || element.alt || '')
      .trim().replace(/\s+/g, ' ').slice(0, 40);
    const firstClass = typeof element.className === 'string' && element.className.trim().split(/\s+/)[0];
    const mark = element.id ? '#' + element.id : firstClass ? '.' + firstClass : '';
    return element.tagName.toLowerCase() + mark + (text ? ` "${text}"` : '');
  };

  const observe = (options, handle) => {
    try {
      new PerformanceObserver(list => list.getEntries().forEach(handle)).observe({ buffered: true, ...options });
    } catch { /* this browser does not report that kind of entry */ }
  };
  observe({ type: 'layout-shift' }, shift => {
    if (shift.hadRecentInput) return;
    const moved = (shift.sources || []).map(source => ({
      name: feel.name(source.node),
      from: Math.round(source.previousRect.y),
      to: Math.round(source.currentRect.y),
    })).filter(source => Math.abs(source.from - source.to) > 3 || !source.from);
    feel.shifts.push({ time: origin + shift.startTime, score: shift.value, moved: moved.slice(0, 3) });
  });
  observe({ type: 'event', durationThreshold: 40 }, event => {
    if (/pointerup|click|touchend/.test(event.name)) {
      feel.responses.push({ time: origin + event.startTime, ms: event.duration });
    }
  });
  document.addEventListener('DOMContentLoaded', () => {
    new MutationObserver(changes => { feel.changes += changes.length; })
      .observe(document, { subtree: true, childList: true, attributes: true, characterData: true });
  });

  let tracked = [];
  const pickTracked = () => {
    const visible = [];
    for (const element of document.querySelectorAll(WATCHABLE)) {
      const box = element.getBoundingClientRect();
      const onScreen = box.bottom > 0 && box.top < innerHeight && box.width <= innerWidth * 1.6;
      if (onScreen && box.width * box.height > 2500) visible.push(element);
      if (visible.length > 700) break;
    }
    const every = Math.max(1, Math.ceil(visible.length / TRACKED));
    const known = new Map(tracked.map(item => [item.element, item]));
    tracked = visible.filter((_, i) => i % every === 0)
      .map(element => known.get(element) || { element, path: [] });
  };

  // How far the element moved since the last frame, not counting the scroll of the page.
  const step = (item, now, scrolled) => {
    const box = item.element.getBoundingClientRect();
    const last = item.path.at(-1);
    const point = { x: box.x, y: box.y, width: box.width, time: now, moved: 0 };
    if (last) {
      const down = point.y - last.y;
      const isFixed = Math.abs(down) < 1;
      point.moved = Math.hypot(point.x - last.x, isFixed ? 0 : down + scrolled);
    }
    item.path.push(point);
    if (item.path.length > 5) item.path.shift();
    return point;
  };

  // A real animation moves over several frames. One big step between calm ones is a jump.
  const noteJump = (item, scrolled) => {
    if (item.path.length < 5) return;
    const [, before, middle, after, latest] = item.path;
    const calm = middle.moved / 4;
    const visible = before.width && middle.width && latest.width;
    if (visible && middle.moved > JUMP_PX && before.moved < calm && after.moved < calm) {
      feel.jumps.push({
        time: middle.time,
        px: Math.round(middle.moved),
        name: feel.name(item.element),
        afterTap: middle.time - feel.tapTime < AFTER_TAP_MS,
        scrolling: Math.abs(scrolled) > 1,
      });
    }
  };

  let frameNumber = 0, lastTime = 0, lastScroll = 0;
  const onFrame = sinceStart => {
    const now = origin + sinceStart;
    const scrolled = scrollY - lastScroll;
    lastScroll = scrollY;
    if (frameNumber++ % PICK_EVERY === 0) pickTracked();
    let moving = 0;
    for (const item of tracked) {
      if (step(item, now, scrolled).moved > 0.5) moving++;
      noteJump(item, scrolled);
    }
    feel.frames.push({
      time: now,
      gap: lastTime ? now - lastTime : 0,
      moving: moving > 0 || Math.abs(scrolled) > 0.5,
      elementsMoving: moving,
    });
    lastTime = now;
    requestAnimationFrame(onFrame);
  };
  requestAnimationFrame(onFrame);
})();
