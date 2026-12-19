"""Regression checks for the plug-in (from the frozen test_weather.py) and for the scoring.

    python -m unittest discover -s tests -v      (from the repo root)
"""
import sys
import unittest
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "eval")]

from common import evaluate, matchers, score  # noqa: E402
from damage import damage, mixtures  # noqa: E402
from methods.cross_view import auto_restore, restore_pair  # noqa: E402
from methods.optics import estimate_blur  # noqa: E402


def image_error(images, clean, views):
    """Pooled mean squared error over the damaged cameras, excluding any clean partner."""
    errors = [cv2.norm(a, b, cv2.NORM_L2SQR) / a.size
              for a, b, side in zip(images, clean, ("left", "right")) if views in ("both", side)]
    return float(np.mean(errors)), None


class WeatherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rng = np.random.default_rng(849)
        h, w = 320, 448
        # An exactly shared, highly textured surface with a known disparity.
        texture = np.full((h, w, 3), 130, np.float32)
        for scale in (1, 2, 4, 8, 16, 32):
            layer = rng.normal(0, 17, (h//scale, w//scale, 3)).astype(np.float32)
            texture += cv2.resize(layer, (w, h))
        left = np.rint(texture).clip(0, 255).astype(np.uint8)
        cls.clean = left, np.roll(left, -8, axis=1)
        cls.cal = {"ndisp": 32}

    def test_shared_grain_and_flat_fields_pass_through(self):
        for pair in (self.clean, tuple(np.full_like(im, 105) for im in self.clean)):
            a, b = auto_restore(*pair, self.cal)
            self.assertIs(a, pair[0])
            self.assertIs(b, pair[1])

    def test_exposure_gain_does_not_turn_shared_texture_into_noise(self):
        for i in (0, 1):
            pair = list(self.clean)
            pair[i] = self.clean[i] // 2
            before = pair[i].copy()
            out = auto_restore(*pair, self.cal)
            self.assertIs(out[1-i], pair[1-i])
            np.testing.assert_array_equal(pair[i], before)
            self.assertGreater(cv2.PSNR(out[i], self.clean[i]), cv2.PSNR(before, self.clean[i]))

    def test_spatial_response_only_changes_the_weaker_camera(self):
        # A single response curve cannot describe this continuously varying loss.
        for i in (0, 1):
            pair = list(self.clean)
            gain = np.linspace(0.15, 0.85, pair[i].shape[1])[None, :, None]
            pair[i] = np.rint(pair[i] * gain + 180 * (1 - gain)).astype(np.uint8)
            before = pair[i].copy()
            out = auto_restore(*pair, self.cal)
            self.assertIs(out[1-i], pair[1-i])
            np.testing.assert_array_equal(pair[i], before)
            self.assertGreater(cv2.PSNR(out[i], self.clean[i]), cv2.PSNR(before, self.clean[i]))

    def test_detail_outside_the_overlap_cannot_justify_calibration(self):
        from methods.artifacts import _spatial_balance

        target = self.clean[0].copy()
        target[:, 64:] = 150
        images = [target, self.clean[0]]
        h, w = target.shape[:2]
        x = np.broadcast_to(np.arange(w, dtype=np.float32), (h, w))
        mask = x < 64
        # All matched pixels already agree despite the difference in overall texture.
        _spatial_balance(images, images.copy(), (x, x), (mask, mask), (56, 40))
        self.assertIs(images[0], target)
        self.assertIs(images[1], self.clean[0])

    def test_response_needs_a_resolved_improvement_in_reverse(self):
        from methods.artifacts import _improves

        ref = np.full((256, 3), 100, np.uint8)
        # A one-code reduction can arise from rounding, even on a large grid.
        self.assertFalse(_improves(ref + 1, ref, ref, patches=256))
        self.assertTrue(_improves(ref + 2, ref, ref, patches=256))
        uncertain = ref.copy()
        uncertain[::2] += 12
        uncertain[1::2] -= 12
        self.assertFalse(_improves(ref + 14, uncertain, ref, patches=256))
        self.assertFalse(_improves(ref + 22, uncertain, ref))
        self.assertTrue(_improves(ref + 22, uncertain, ref, patches=256))

    def test_spatial_response_recovers_a_dark_view_on_either_side(self):
        from methods.artifacts import _spatial_balance

        healthy = self.clean[0]
        dark = healthy // 4
        h, w = dark.shape[:2]
        columns = np.broadcast_to(np.arange(w, dtype=np.float32), (h, w))
        # A gap wider than the smoothing kernel has no local guide samples.
        mask = columns < w // 3
        for i in range(2):
            images = [healthy, healthy]
            images[i] = dark
            with np.errstate(divide="raise", invalid="raise"):
                _spatial_balance(images, images.copy(), (columns, columns), (mask, mask), (56, 40))
            self.assertIs(images[1-i], healthy)
            self.assertGreater(cv2.PSNR(images[i], healthy), cv2.PSNR(dark, healthy))

    def test_flat_views_do_not_determine_an_exposure_curve(self):
        pair = [np.full_like(self.clean[0], v) for v in (55, 90)]
        for before, after in zip(pair, auto_restore(*pair, self.cal)):
            self.assertIs(before, after)

    def test_noise_relative_to_brightness(self):
        from methods.sensor import estimate_noise

        y = np.linspace(20, 210, self.clean[0].shape[1])
        clean = np.broadcast_to(y[None, :, None], self.clean[0].shape)
        noisy = clean * (1 + np.random.default_rng(246).normal(0, 0.12, clean.shape))
        self.assertEqual(estimate_noise(np.rint(clean).astype(np.uint8)), 0)
        self.assertGreater(estimate_noise(np.rint(noisy).clip(0, 255).astype(np.uint8)), 0)

    def test_transfer_respects_a_surface_matched_by_the_donor(self):
        from methods.artifacts import _transfer

        left, right = self.clean
        y, x = np.indices(left.shape[:2])
        radius = np.hypot(x - 200, y - 160)
        pair = left.copy(), right
        pair[0][radius < 20] = 35
        disparity = np.full(radius.shape, 8, np.float32)
        supported = radius > 24
        change = np.zeros_like(left, np.float32)
        # The proposed donor pixels are already matched to another surface.
        _transfer(pair, disparity, (supported, np.ones_like(supported)), 0, (50, 36), change)
        self.assertFalse(change.any())
        # The corresponding footprint also loses support when the target is blocked.
        _transfer(pair, disparity, (supported, np.roll(supported, -8, axis=1)), 0, (50, 36), change)
        self.assertTrue(change[160, 200].any())

    def test_one_dirty_camera(self):
        for kind, level in (("impulse", 0.075), ("gaussian", 30), ("defocus", 6), ("blur", 4),
                            ("rain", 0.12), ("droplets", 12)):
            for i, side in enumerate(("left", "right")):
                with self.subTest(kind=kind, camera=side):
                    raw, _ = damage(self.clean, "test", kind, level, side, 17)
                    before = tuple(a.copy() for a in raw)
                    out = auto_restore(*raw, self.cal)
                    self.assertIs(out[1-i], raw[1-i])
                    self.assertEqual(out[i].dtype, np.uint8)
                    for x, y in zip(raw, before):
                        np.testing.assert_array_equal(x, y)
                    original = self.clean[i]
                    self.assertGreater(cv2.PSNR(out[i], original), cv2.PSNR(raw[i], original))

    def test_switching_filter_preserves_unaffected_pixels(self):
        raw, _ = damage(self.clean, "test", "impulse", 0.2, "both", 33)
        out = auto_restore(*raw, self.cal)
        for original, damaged, fixed in zip(self.clean, raw, out):
            good = np.all((damaged != 0) & (damaged != 255), axis=2)
            np.testing.assert_equal(damaged[good], fixed[good])
            self.assertGreater(cv2.PSNR(fixed, original), cv2.PSNR(damaged, original))

    def test_blur_model_distinguishes_defocus(self):
        for kind, level in (("blur", 2.4), ("defocus", 6)):
            raw, _ = damage(self.clean, "test", kind, level, "both", 7)
            widths = estimate_blur(raw)
            for width in widths:
                self.assertAlmostEqual(width, 2.4 if kind == "blur" else -6, delta=0.5)

    def test_compound_damage_uses_the_same_public_entry_point(self):
        for (kind, _, views), pair in mixtures(self.clean, "test", "left", 17):
            with self.subTest(kind=kind):
                out = auto_restore(*pair, self.cal)
                if views == "left":
                    self.assertIs(out[1], pair[1])
                original = image_error(pair, self.clean, views)[0]
                self.assertLess(image_error(out, self.clean, views)[0], original)

    def test_one_view_with_low_contrast_cannot_activate_a_shared_correction(self):
        from methods.artifacts import _lifted_floor

        flat = np.full_like(self.clean[0], [240, 230, 196])
        self.assertFalse(_lifted_floor(flat))
        flat[:12] = 255
        self.assertTrue(_lifted_floor(flat))
        healthy = np.full_like(flat, 120)
        out = auto_restore(flat, healthy, self.cal)
        self.assertIs(out[1], healthy)

    def test_clipping_is_checked_before_downsampling_in_both_views(self):
        from methods.artifacts import _clipped_peak, _lifted_floor, repair_local

        # A bright, low-contrast pair. Sparse clipped pixels vanish on the analysis grid.
        a = np.full((512, 1536, 3), [240, 230, 196], np.uint8)
        a[:, 512:1024] = [196, 240, 230]
        a[:, 1024:] = [230, 196, 240]
        a[:24] += 10
        d = np.zeros(a.shape[:2], np.float32)
        self.assertTrue(_lifted_floor(a))
        self.assertFalse(_clipped_peak(a))
        # A perfectly consistent pair needs no change, even if shadows are raised.
        unchanged = repair_local((a, a), (d, d), (True, True))
        self.assertIs(unchanged[0], a)
        b = a[::-1].copy()
        changed = repair_local((a, b), (d, d), (True, True))
        self.assertLess(cv2.norm(*changed, cv2.NORM_L1), cv2.norm(a, b, cv2.NORM_L1))

        clipped = a.copy()
        clipped[::8, ::8, 0] = 255
        self.assertTrue(_clipped_peak(clipped))
        small = cv2.resize(clipped, (768, 256), interpolation=cv2.INTER_AREA)
        self.assertTrue(_lifted_floor(small))
        self.assertFalse(_clipped_peak(small))
        opposite = clipped[::-1].copy()
        out = repair_local((clipped, opposite), (d, d), (True, True))
        self.assertIs(out[0], clipped)
        self.assertIs(out[1], opposite)
        # One clipped view alone is insufficient evidence of a common exposure lift.
        self.assertFalse(np.array_equal(repair_local((a, opposite), (d, d), (True, True))[0], a))

    def test_plane_requires_a_hole_and_support_on_every_side(self):
        from methods.core import fit_plane

        y, x = np.indices((81, 81))
        r = np.hypot(x - 40, y - 40)
        core, ring = r < 10, (r > 15) & (r < 27)
        d = np.full(core.shape, 4, np.float32)
        # A foreground object can disagree in color and still have valid stereo matches.
        self.assertIsNone(fit_plane(d, np.ones_like(core), core, ring, -1))
        self.assertIsNone(fit_plane(d, ring & (x < 40), core, ring, -1))
        projected = fit_plane(d, ring, core, ring, -1)
        np.testing.assert_allclose(projected[core], x[core] - 4, atol=1e-5)
        # Three collinear matches can produce a nonfinite affine transform.
        line = (y == 40) & (x >= 60) & (x <= 62)
        with np.errstate(invalid="raise"):
            self.assertIsNone(fit_plane(d, line, core, ring, -1))

    def test_soft_transfer_is_bounded_and_rejects_invalid_projections(self):
        left = np.full((20, 48, 3), 80, np.uint8)
        right = left + 8
        d = np.full(left.shape[:2], 5, np.float32)
        d[:, 18] = np.nan
        reverse = np.zeros_like(d)
        valid, other = restore_pair((left, right), (d, reverse), (20, 0), soft=True)
        self.assertIs(other, right)
        self.assertTrue((valid[:, 13] > left[:, 13]).all())
        self.assertTrue((valid < right).all())
        np.testing.assert_equal(valid[:, :5], left[:, :5])
        np.testing.assert_equal(valid[:, 18], left[:, 18])


class ScoringTests(unittest.TestCase):
    def test_missing_estimates_count_as_errors(self):
        pred = np.array([[12, np.nan], [0, 9]], np.float32)
        truth = np.array([[11, 5], [np.nan, 12]], np.float32)
        result = score(pred, truth)
        self.assertEqual(result["pixels"], 3)
        self.assertAlmostEqual(result["coverage"], 200 / 3)
        self.assertAlmostEqual(result["bad2"], 200 / 3)
        self.assertAlmostEqual(result["bad1"], 200 / 3)
        self.assertEqual(result["mae"], 2.0)

    def test_untouched_pair_scores_the_same_before_and_after(self):
        left = np.random.default_rng(5).integers(0, 256, (64, 96, 3), np.uint8)
        pair = left, np.roll(left, -4, axis=1)
        truth = np.full(left.shape[:2], 4, np.float32)
        cal = dict(width=96, ndisp=16)
        row = evaluate("s", "f", ("clear", "", "none"), pair, truth, 1, cal, matchers(cal))
        self.assertFalse(row["changed_left"] or row["changed_right"])
        for m in ("sgbm", "bm"):
            self.assertEqual(row[f"raw_{m}_bad2"], row[f"auto_{m}_bad2"])


if __name__ == "__main__":
    unittest.main()
