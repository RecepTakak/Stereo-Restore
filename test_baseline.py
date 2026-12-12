from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import numpy as np

from baseline import score_disparity
from compare import compare_scores
from dataset import LEVELS, read_disparity, stereo_cases
from methods.core import cost_volume, select_disparity
from restore import refinement_steps, restore_view


class BaselineTests(unittest.TestCase):
    def test_comparison_scores_use_a_shared_valid_mask(self):
        truth = np.array([[1, 2, 3]], dtype=np.float32)
        predictions = {
            "a": (np.array([[1, 2, np.nan]], dtype=np.float32), 1),
            "b": (np.array([[2, 5, 3]], dtype=np.float32), 1),
        }
        a, b = compare_scores(predictions, truth)
        self.assertAlmostEqual(a["shared_coverage_pct"], 200 / 3)
        self.assertEqual(a["shared_mae_px"], 0)
        self.assertEqual(b["shared_mae_px"], 2)
        self.assertAlmostEqual(b["mae_px"], 4 / 3)

    def test_cost_aggregation_recovers_a_consistent_displacement(self):
        cost = cost_volume((8, 16), 5)
        for d in range(5):
            cost[:, d:, d] = 0.15 * abs(d - 2)
        result = select_disparity(cost)
        np.testing.assert_allclose(result[:, 5:-1], 2, atol=0.05)

    def test_both_view_updates_use_the_same_pre_pass_images(self):
        left = np.full((9, 24, 3), 40, dtype=np.uint8)
        right = np.full_like(left, 200)
        matcher = Mock()
        matcher.compute.return_value = np.full(left.shape[:2], 48, dtype=np.int16)
        mask = np.zeros(left.shape[:2], dtype=bool)
        mask[4, 12] = True
        restored_left = left.copy()
        restored_right = right.copy()
        restored_left[mask] = 160
        restored_right[mask] = 80
        with patch("restore.restore_view", side_effect=[(restored_left, mask), (restored_right, mask)]) as blend:
            steps = list(refinement_steps(left, right, matcher, "both", 1))
        left_call, right_call = blend.call_args_list
        self.assertIs(left_call.args[1], right)
        self.assertIs(right_call.args[1], left)
        self.assertEqual((left_call.args[4], right_call.args[4]), (-1, 1))
        self.assertEqual(steps[-1][3], 2)
        np.testing.assert_array_equal(matcher.compute.call_args.args[0], restored_left)
        np.testing.assert_array_equal(matcher.compute.call_args.args[1], restored_right)

    def test_restoration_requires_a_supported_in_bounds_donor_match(self):
        target = np.full((9, 24, 3), 40, dtype=np.uint8)
        donor = np.full_like(target, 200)
        target_disp = np.full(target.shape[:2], 3, dtype=np.float32)
        donor_disp = target_disp.copy()
        target_disp[:, :3] = np.nan
        target_disp[:, 10:12] = np.nan
        donor_disp[:, 15] = np.nan
        donor_disp[:, -3:] = np.nan

        restored, mask = restore_view(target, donor, target_disp, donor_disp, direction=-1)

        expected = np.zeros_like(mask)
        expected[:, 10:12] = True
        np.testing.assert_array_equal(mask, expected)
        np.testing.assert_array_equal(restored[expected], 160)
        np.testing.assert_array_equal(restored[~expected], target[~expected])

        repeated, next_mask = restore_view(
            restored, donor, target_disp, donor_disp, direction=-1, previously_blended=mask,
        )
        self.assertFalse(next_mask.any())
        np.testing.assert_array_equal(repeated, restored)

    def test_middlebury_pfm_keeps_pixel_units_and_flips_rows(self):
        pixels = np.array([[3, np.inf], [1, 2]], dtype="<f4")
        with TemporaryDirectory() as folder:
            path = Path(folder) / "disp0.pfm"
            path.write_bytes(b"Pf\n2 2\n-0.003922\n" + pixels.tobytes())
            np.testing.assert_array_equal(read_disparity(path), [[1, 2], [3, np.inf]])

    def test_bad_pixels_include_missing_predictions_and_exclude_unknown_truth(self):
        truth = np.array([[1, 2, 3, 4, np.inf]], dtype=np.float32)
        prediction = np.array([[1, 4, 6, np.nan, 100]], dtype=np.float32)
        scores = score_disparity(prediction, truth)

        self.assertAlmostEqual(scores["mae_px"], 5 / 3)
        self.assertAlmostEqual(scores["rmse_px"], np.sqrt(13 / 3))
        self.assertEqual(scores["bad2_pct"], 50)
        self.assertEqual(scores["coverage_pct"], 75)

    def test_cases_are_reproducible_and_change_only_the_selected_views(self):
        left = np.full((16, 16, 3), 64, dtype=np.uint8)
        right = np.full((16, 16, 3), 128, dtype=np.uint8)
        cases = {
            (kind, sigma, views): (a, b)
            for kind, sigma, views, a, b in stereo_cases("Adirondack", left, right)
        }

        self.assertEqual(len(cases), 28)
        for kind, levels in LEVELS.items():
            for level in levels:
                both_left, both_right = cases[kind, level, "both"]
                np.testing.assert_array_equal(cases[kind, level, "left"][0], both_left)
                np.testing.assert_array_equal(cases[kind, level, "left"][1], right)
                np.testing.assert_array_equal(cases[kind, level, "right"][0], left)
                np.testing.assert_array_equal(cases[kind, level, "right"][1], both_right)
        left_noise, right_noise = cases["noise", 15, "both"]
        self.assertFalse(np.array_equal(left_noise - left, right_noise - right))
        mild_flare = cases["flare", 0.25, "both"][0]
        strong_flare = cases["flare", 0.85, "both"][0]
        self.assertTrue(np.all(strong_flare >= mild_flare))
        self.assertTrue(np.any(strong_flare > mild_flare))
        for kind, level, views, a, b in stereo_cases("Adirondack", left, right):
            expected_left, expected_right = cases[kind, level, views]
            np.testing.assert_array_equal(a, expected_left)
            np.testing.assert_array_equal(b, expected_right)


if __name__ == "__main__":
    unittest.main()
