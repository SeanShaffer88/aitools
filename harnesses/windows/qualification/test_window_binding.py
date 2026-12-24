"""Pure, cross-platform native qualification policy fixtures; no native calls."""
from dataclasses import replace
import unittest

from window_binding import (
    BoundWindow, Geometry, ProcessProof, ReferenceFit, StartupBinder,
    WindowRefused, WindowSample, reference_fit, verify_reference,
)

OWNER = ProcessProof(101, 500, 1, "fixture-owner", "vol:fixture-image", "a" * 64)
# Entirely invented geometry, identity and timings (not a captured test log).
READY = Geometry(120, 800, 600, 820, 640, 40, 40, 0, 0, 1800, 1300)
SPLASH = replace(READY, client_width=0, client_height=0, outer_width=20, outer_height=20)


def sample(ms, handle=22, *, proof=OWNER, owner_pid=101, geometry=READY, visible=True):
    return WindowSample(ms, proof, handle, owner_pid, visible, geometry)


def absent(ms):
    return WindowSample(ms, OWNER, 0, None, False, None)


def bind():
    tracker = StartupBinder(OWNER, 120)
    assert tracker.observe(sample(0)) is None
    assert tracker.observe(sample(1000)) is None
    result = tracker.observe(sample(2000))
    assert result is not None
    return tracker, result


class StartupPolicyTests(unittest.TestCase):
    def test_splash_replaced_before_binding(self):
        state = StartupBinder(OWNER, 120)
        for observation in (sample(0, 7, geometry=SPLASH), absent(500),
                            sample(1000, 7, geometry=SPLASH), sample(1500), sample(2500)):
            self.assertIsNone(state.observe(observation))
        bound = state.observe(sample(3500))
        self.assertEqual((bound.handle, bound.bound_ms), (22, 3500))
        self.assertEqual(bound.startup_geometry, READY)

    def test_nonzero_splash_replacement_also_resets_dwell(self):
        state = StartupBinder(OWNER, 120)
        self.assertIsNone(state.observe(sample(0, 7)))
        self.assertIsNone(state.observe(sample(1000, 7)))
        self.assertIsNone(state.observe(sample(1500, 22)))
        self.assertIsNone(state.observe(sample(2500, 22)))
        self.assertEqual(state.observe(sample(3500, 22)).handle, 22)

    def test_foreign_same_title_cannot_supply_identity(self):
        # Both fixture windows could have the same display title. Titles are
        # intentionally not input to this policy; only verified owner matters.
        state = StartupBinder(OWNER, 120)
        state.observe(sample(0))
        with self.assertRaisesRegex(WindowRefused, "foreign window owner"):
            state.observe(sample(1000, owner_pid=202))
        with self.assertRaisesRegex(WindowRefused, "already refused"):
            state.observe(sample(2000))

    def test_reused_pid_or_changed_owner_image_or_session_refused(self):
        for changed in (replace(OWNER, start_tick=501), replace(OWNER, session=2),
                        replace(OWNER, owner="another-owner"),
                        replace(OWNER, image_id="vol:other-image"),
                        replace(OWNER, image_sha256="b" * 64)):
            with self.subTest(changed=changed):
                state = StartupBinder(OWNER, 120)
                with self.assertRaisesRegex(WindowRefused, "process identity"):
                    state.observe(sample(0, proof=changed))

    def test_dwell_and_sample_count_both_needed(self):
        state = StartupBinder(OWNER, 120, max_gap_ms=3000)
        self.assertIsNone(state.observe(sample(0)))
        self.assertIsNone(state.observe(sample(2000)))
        self.assertIsNotNone(state.observe(sample(2100)))
        state = StartupBinder(OWNER, 120)
        for t in (0, 100, 200, 1100):
            self.assertIsNone(state.observe(sample(t)))
        self.assertIsNotNone(state.observe(sample(2000)))

    def test_large_observation_gap_resets_dwell(self):
        state = StartupBinder(OWNER, 120)
        for t in (0, 100, 1900, 2900):
            self.assertIsNone(state.observe(sample(t)))
        self.assertIsNotNone(state.observe(sample(3900)))

    def test_geometry_visibility_or_dpi_change_resets_dwell(self):
        cases = (None, SPLASH, replace(READY, dpi=144), replace(READY, x=41),
                 replace(READY, work_height=1200))
        for geometry in cases:
            with self.subTest(geometry=geometry):
                state = StartupBinder(OWNER, 120)
                state.observe(sample(0))
                state.observe(sample(1000))
                self.assertIsNone(state.observe(sample(2000, geometry=geometry)))
                self.assertIsNone(state.observe(sample(3000)))
                self.assertIsNone(state.observe(sample(4000)))
                self.assertIsNotNone(state.observe(sample(5000)))
        state = StartupBinder(OWNER, 120)
        state.observe(sample(0))
        state.observe(sample(1000))
        self.assertIsNone(state.observe(sample(2000, visible=False)))
        self.assertIsNone(state.observe(sample(3000)))

    def test_strict_replacement_after_bind(self):
        for bad in (sample(3000, 23), absent(3000), sample(3000, visible=False),
                    sample(3000, owner_pid=202), sample(3000, geometry=SPLASH),
                    sample(3000, geometry=replace(READY, dpi=144))):
            with self.subTest(bad=bad):
                state, bound = bind()
                with self.assertRaises(WindowRefused):
                    bound.check(bad)
                with self.assertRaises(WindowRefused):
                    state.observe(bad)
                with self.assertRaisesRegex(WindowRefused, "already refused"):
                    state.observe(sample(4000))

    def test_permitted_same_handle_geometry_change_after_bind(self):
        state, bound = bind()
        resized = replace(READY, x=80, y=120)
        self.assertEqual(bound.check(sample(3000, geometry=resized)), resized)
        self.assertIs(state.observe(sample(3000, geometry=resized)), bound)

    def test_no_time_travel_and_limits(self):
        for next_time in (100, 99):
            state = StartupBinder(OWNER, 120)
            state.observe(sample(100))
            with self.assertRaisesRegex(WindowRefused, "non-increasing"):
                state.observe(sample(next_time))
        state = StartupBinder(OWNER, 120, timeout_ms=3000)
        state.observe(absent(0))
        with self.assertRaisesRegex(WindowRefused, "limit"):
            state.observe(absent(3001))
        state = StartupBinder(OWNER, 120, max_samples=3)
        for t in (0, 1, 2):
            state.observe(absent(t))
        with self.assertRaisesRegex(WindowRefused, "limit"):
            state.observe(absent(3))
        _, bound = bind()
        with self.assertRaisesRegex(WindowRefused, "stale"):
            bound.check(sample(1999))

    def test_malformed_proofs_and_bounds_fail_closed(self):
        for case in (lambda: replace(OWNER, pid=True), lambda: replace(OWNER, image_sha256="redacted"),
                     lambda: sample(0, owner_pid=None), lambda: sample(0, handle=0),
                     lambda: replace(READY, work_height=0), lambda: sample(-1),
                     lambda: StartupBinder(OWNER, 120, dwell_ms=0),
                     lambda: StartupBinder(OWNER, 120, max_samples=2),
                     lambda: BoundWindow(OWNER, 0, 120, READY, 0),
                     lambda: ReferenceFit(120, 800, 600, 820, 640, -1)):
            with self.subTest(case=case):
                with self.assertRaises(WindowRefused):
                    case()


class ReferenceFitTests(unittest.TestCase):
    def fit(self, dpi=120, **overrides):
        args = dict(expected_dpi=dpi, actual_dpi=dpi, work_width=1800,
                    work_height=1300, frame_width=20, frame_height=40, margin=10)
        args.update(overrides)
        return reference_fit(640, 480, **args)

    def test_physical_clients_at_actual_scales(self):
        for dpi, expected in ((96, (640, 480)), (120, (800, 600)),
                              (144, (960, 720)), (168, (1120, 840))):
            with self.subTest(dpi=dpi):
                f = self.fit(dpi)
                self.assertEqual((f.client_width, f.client_height), expected)
                self.assertEqual((f.outer_width, f.outer_height), (expected[0]+20, expected[1]+40))

    def test_work_area_excludes_taskbar_and_requires_frame(self):
        self.assertEqual(self.fit(work_width=840, work_height=660).outer_height, 640)
        for args in ({"work_width": 839}, {"work_height": 659}, {"work_height": 600},
                     {"actual_dpi": 144}, {"frame_width": -1}, {"margin": True},
                     {"work_height": 0}, {"frame_height": 5000}):
            with self.subTest(args=args):
                with self.assertRaises(WindowRefused):
                    self.fit(**args)

    def test_rounding_and_overflow_limits(self):
        f = reference_fit(101, 102, expected_dpi=120, actual_dpi=120,
                          work_width=1000, work_height=1000, frame_width=0, frame_height=0)
        self.assertEqual((f.client_width, f.client_height), (126, 128))
        with self.assertRaisesRegex(WindowRefused, "physical client"):
            reference_fit(32768, 32768, expected_dpi=768, actual_dpi=768,
                          work_width=32768, work_height=32768, frame_width=0, frame_height=0)

    def test_untouched_startup_geometry_is_separate_from_reference_fit(self):
        initial = replace(READY, x=-50)
        state = StartupBinder(OWNER, 120)
        for t in (0, 1000):
            self.assertIsNone(state.observe(sample(t, geometry=initial)))
        bound = state.observe(sample(2000, geometry=initial))
        self.assertEqual(bound.startup_geometry, initial)
        with self.assertRaisesRegex(WindowRefused, "outside admitted work area"):
            verify_reference(bound, sample(2000, geometry=initial), self.fit())
        self.assertEqual(verify_reference(bound, sample(3000), self.fit()), READY)
        self.assertEqual(bound.startup_geometry, initial)

    def test_post_bind_freshness_requires_stateful_controller(self):
        state, bound = bind()
        observation = sample(3000)
        # Stateless check is not an anti-replay mechanism.
        self.assertEqual(bound.check(observation), READY)
        self.assertEqual(bound.check(observation), READY)
        self.assertIs(state.observe(observation), bound)
        with self.assertRaisesRegex(WindowRefused, "non-increasing"):
            state.observe(observation)

    def test_actual_retained_window_reference(self):
        _, bound = bind()
        self.assertEqual(verify_reference(bound, sample(3000), self.fit()), READY)
        # Non-primary monitors can have negative origins; fit uses work rect.
        negative = replace(READY, x=-1760, y=40, work_x=-1800)
        self.assertEqual(verify_reference(bound, sample(3000, geometry=negative), self.fit()), negative)
        near = replace(READY, client_width=799)
        self.assertEqual(verify_reference(bound, sample(3000, geometry=near), self.fit()), near)
        for geometry in (replace(READY, client_width=798), replace(READY, x=0),
                         replace(READY, outer_height=1290), replace(READY, work_height=620),
                         replace(READY, dpi=144)):
            with self.subTest(geometry=geometry):
                with self.assertRaises(WindowRefused):
                    verify_reference(bound, sample(3000, geometry=geometry), self.fit())
        with self.assertRaises(WindowRefused):
            verify_reference(bound, sample(3000), self.fit(), tolerance_pixels=2)


if __name__ == "__main__":
    unittest.main()
