# feel-test

Use a web page the way a finger does, and report what a person would feel.

For web developers who have a good speed score and still hear "the page feels broken". `feel-test`
opens a page on an imitated phone, looks, taps, and flicks down and up with a finger, and watches
every drawn frame. It reports buttons that do nothing or answer late, things that jump, freezes
while scrolling, flashes, covered or tiny buttons and pictures that stay empty.

Its output on the example page with eight planted faults (`feel-test examples/faults.html`):

```
Page with eight faults: 5 thing(s) a person would feel, 4 small
  24 s of use, 6 taps, 99% of moving frames in time, longest gap 350 ms, 0 request(s) blocked
  !!!   1.5 s  JUMP BY ITSELF: body "Late banner Tea shop Show details Detail" moved from 23 to 0 px by itself (score 0.142)
  !!!   5.6 s  DEAD BUTTON: nothing happened in 1.1 s after tapping button#dead "Size guide"
  !!!   9.7 s  FREEZE: the picture stood still for 350 ms during: flick down
  !!!  20.2 s  FLASH: the whole screen flashed for 167 ms during: tap button#flash "Dark look"
  !!    7.0 s  SLOW BUTTON: 464 ms from finger to picture: tap button#slow "Filters" (good is under 200)
        3.0 s  COVERED: button#under "Colours" lies under div#veil
        ...
```

Each serious finding comes with a film strip, here the flash:

![Five frames: the page, the page, black, black, the page](docs/flash.jpg)

## Install

Python 3.10 or newer. [ffmpeg](https://ffmpeg.org) is needed for flashes and film strips; the rest
works without it.

```
pip install git+https://github.com/mohamedmedhaat/feel-test
playwright install chromium
```

## Use

```
feel-test https://example.com              # about 25 seconds a page
feel-test page.html other.html             # local files
feel-test https://example.com --json       # for scripts
feel-test https://example.com --seed 2     # another finger: other places, other speeds
```

`--taps` and `--flicks` set how much is tried, `--out` where the film strips go, and `--fast`
switches off the slow processor and the mobile network.

## Is it safe on a live site?

Every request that is not a plain read (POST, PUT, DELETE and so on) is blocked, and buttons whose
name speaks of buying, sending, deleting or signing out are never tapped (English and Arabic
words). Two gaps remain: a site that changes data on a GET request, and messages over WebSockets.
Test on a copy if yours does that.

## How it works

1. `browser/watch.js` runs in the page before its own code. On each frame it notes the time since
   the last one and where up to 70 elements are. A smooth move takes many frames; one large step
   between calm frames is a jump. Movement caused by the scroll itself is subtracted.
2. `visit.py` is the finger. It sends real touch events, chooses among the buttons on the screen and
   closes what opens. A button is dead when neither the page's structure, nor its position, nor its
   picture changed after 1.1 s.
3. `findings.py` turns the recording into findings. All limits are named at the top of the file:
   for example a freeze is over 100 ms without a new frame, a slow button over 200 ms.
4. `pictures.py` looks for flashes in the filmed frames and cuts the strips.

## Limits

- The phone is imitated in Chromium: iPhone size, a processor four times slower, mobile speed. How
  Safari itself draws the page is not tested.
- A finding is a place to look at, not proof of a fault. A button that only plays a sound is
  reported as dead.
- After a tap that leaves the page, the frames before it are lost.
- Freezes depend on the computer that runs the test. A busy machine can cause false ones.
- A robot check, an error answer or an empty page is reported as NOT TESTED, never as clean. The exit
  code is then 2.

## Tests

`pip install . && python -m unittest` in a copy of this repository. The analysis is tested on made-up recordings. A real browser
then has to find all eight planted faults in `examples/faults.html` and stay silent on
`examples/clean.html`.

## Licence

MIT, see [LICENSE](LICENSE).
