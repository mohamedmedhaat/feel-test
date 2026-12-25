"""The analysis alone, on made-up recordings. No browser needed."""

import unittest

from feel_test.findings import judge, smoothness
from feel_test.pictures import PIXELS, find_flashes
from feel_test.recording import Action, Recording


def recording(*actions, **page):
    return Recording("made-up", start=0, actions=[Action(*a) for a in actions], page=page)


def frame(time, gap=17, elements=0):
    return {"time": time, "gap": gap, "moving": True, "elementsMoving": elements}


def jump(time, px=50, after_tap=False, scrolling=False, name="div#box"):
    return {"time": time, "px": px, "name": name, "afterTap": after_tap, "scrolling": scrolling}


def kinds(recording):
    return [(finding.kind, finding.level) for finding in judge(recording)]


class FreezeTest(unittest.TestCase):
    def test_only_a_long_gap_during_movement_counts(self):
        def freeze(gap, time=5_000, elements=0, action="flick down"):
            frames = [frame(0), frame(time, gap, elements)]
            return kinds(recording((4_000, 6_000, action), frames=frames))

        self.assertEqual(freeze(100), [])
        self.assertEqual(freeze(101), [("FREEZE", 2)])
        self.assertEqual(freeze(251), [("FREEZE", 3)])
        self.assertEqual(freeze(251, time=1_400), [])  # still starting up
        self.assertEqual(freeze(251, action="tap a"), [])  # nothing was moving
        self.assertEqual(freeze(251, action="tap a", elements=1), [("FREEZE", 3)])


class JumpTest(unittest.TestCase):
    def test_kind_depends_on_the_moment(self):
        self.assertEqual(kinds(recording(jumps=[jump(9_000)])), [("JERK", 2)])
        self.assertEqual(kinds(recording(jumps=[jump(900)])), [("JUMP WHILE LOADING", 2)])
        self.assertEqual(
            kinds(recording(jumps=[jump(9_000, after_tap=True)])), [("CUT, NOT A MOVE", 1)]
        )
        self.assertEqual(kinds(recording(jumps=[jump(9_000, scrolling=True)])), [])

    def test_parts_of_one_event_are_one_finding_named_after_the_largest(self):
        parts = [jump(9_000, 30, name="p"), jump(9_010, 80, name="main"), jump(9_005, 40)]
        (finding,) = judge(recording(jumps=parts))
        self.assertIn("main jumped 80 px", finding.text)

    def test_layout_shift_is_not_reported_twice(self):
        moved = [{"name": "h1", "from": 10, "to": 130}, {"name": "p", "from": 5, "to": 9}]
        shift = {"time": 9_050, "score": 0.2, "moved": moved}
        (finding,) = judge(recording(shifts=[shift], jumps=[jump(9_000)]))
        self.assertEqual((finding.kind, finding.level), ("JUMP BY ITSELF", 3))
        self.assertIn("h1 moved from 10 to 130 px", finding.text)


class ButtonTest(unittest.TestCase):
    def test_slowest_answer_of_a_button_is_reported_once(self):
        responses = [{"time": 1_000, "ms": ms} for ms in (199, 240, 600, 300)]
        (finding,) = judge(recording((990, 2_000, "tap button"), responses=responses))
        self.assertEqual((finding.kind, finding.level), ("SLOW BUTTON", 3))
        self.assertIn("600 ms", finding.text)

    def test_covered_button_near_the_edge_is_left_to_the_fixed_bars(self):
        seen = recording()
        for name, y in (("a", 400), ("b", 60), ("c", 800)):
            seen.covered[name] = {"time": 1, "by": "div", "y": y, "times": 2}
        self.assertEqual([finding.text for finding in judge(seen)], ["a lies under div"])


class PictureTest(unittest.TestCase):
    WHITE, BLACK = bytes([250]) * PIXELS, bytes([0]) * PIXELS

    def flashes(self, *pictures, action="tap button"):
        times = [100 * i for i in range(len(pictures))]
        return find_flashes(times, list(pictures), recording((0, 9_000, action)))

    def test_flash_goes_away_and_a_new_screen_stays(self):
        white, black = self.WHITE, self.BLACK
        self.assertEqual(len(self.flashes(white, black, black, white, white)), 1)
        self.assertEqual(self.flashes(white, black, black, black, black), [])
        self.assertEqual(self.flashes(white, black, *[black] * 5, white), [])
        self.assertEqual(self.flashes(white, black, white, action="flick down"), [])


class SmoothnessTest(unittest.TestCase):
    def test_one_late_frame_is_never_rounded_away(self):
        frames = [frame(i) for i in range(999)] + [frame(1_000, gap=300)]
        self.assertEqual(smoothness(frames), (99, 300))


if __name__ == "__main__":
    unittest.main()
