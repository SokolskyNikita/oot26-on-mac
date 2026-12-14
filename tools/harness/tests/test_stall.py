#!/usr/bin/env python3
"""Offline tests of the held game's frame-stall check (engine.Stall).

    python3 -m unittest discover -s tools/harness/tests -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import engine  # noqa: E402


class Clock:
    t = 0.0

    def __call__(self):
        return self.t


def stall(limit, frames, paused=False):
    clock = Clock()
    it = iter(frames)
    return engine.Stall(limit, count=lambda: next(it), paused=lambda: paused, now=clock), clock


def run(s, clock, steps):
    out = []
    for _ in range(steps):
        clock.t += 1
        out.append(s.hung())
    return out


class StallTest(unittest.TestCase):
    def test_frames_that_advance_are_never_hung(self):
        s, clock = stall(5, range(100))
        self.assertFalse(any(run(s, clock, 50)))

    def test_flat_count_is_hung_after_the_limit(self):
        s, clock = stall(5, [10, 11] + [11] * 20)
        self.assertEqual(run(s, clock, 8), [False] * 6 + [True, True])

    def test_a_new_frame_resets_the_wait(self):
        s, clock = stall(5, [1, 1, 1, 1, 2, 2, 2, 2, 2, 2, 2])
        self.assertEqual(run(s, clock, 10), [False] * 9 + [True])

    def test_hook_silence_counts_as_no_frame(self):
        s, clock = stall(3, [7] + [-1] * 10)
        self.assertEqual(run(s, clock, 5), [False, False, False, True, True])

    def test_paused_emulator_is_not_hung(self):
        s, clock = stall(3, [7] * 30, paused=True)
        self.assertFalse(any(run(s, clock, 20)))

    def test_zero_turns_it_off(self):
        s, clock = stall(0, [7] * 30)
        self.assertFalse(any(run(s, clock, 20)))


if __name__ == "__main__":
    unittest.main()
