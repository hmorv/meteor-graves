import unittest

import numpy as np

import morphology_ridge as ridge


class RidgeMeasurementsTests(unittest.TestCase):
    def setUp(self):
        self.hop = 4096/192000
        self.spacing = 192000/16384
        self.axis = (np.arange(81)-40)*self.spacing
        self.k = 40

    def fixture(self, bins, levels=20.):
        event = np.zeros((len(bins), len(self.axis)), dtype=np.float32)
        for i, b in enumerate(bins):
            if b is not None:
                event[i, b] = levels if np.isscalar(levels) else levels[i]
        return event

    def measure(self, event, background=None, axis=None, k=None):
        return ridge.measure(event, np.zeros(len(self.axis)) if background is None else background,
                             self.axis if axis is None else axis, self.k if k is None else k,
                             self.hop, 8., 6., 2)

    def test_isolated_constant_pulse(self):
        r = self.measure(self.fixture([self.k]*12))
        self.assertEqual(r["ridge_status"], "ok")
        self.assertEqual(r["ridge_linked_frames"], 12)
        self.assertEqual(r["ridge_event_fraction"], 1.)
        self.assertEqual(r["ridge_left_stop"], "event_boundary")
        self.assertEqual(r["ridge_right_stop"], "event_boundary")
        self.assertEqual(r["ridge_net_shift_hz"], 0.)
        self.assertEqual(r["ridge_slope_hz_s"], 0.)
        self.assertEqual(r["ridge_contrast_iqr_db"], 0.)
        self.assertEqual(r["ridge_contrast_plateau_fraction"], 1.)
        self.assertEqual(r["ridge_same_bin_step_fraction"], 1.)
        self.assertAlmostEqual(r["ridge_support_s"], 12*self.hop)

    def test_signed_sweep_slopes(self):
        for sign in (-1, 1):
            with self.subTest(sign=sign):
                event = self.fixture(self.k + sign*np.arange(-6, 6))
                r = self.measure(event)
                self.assertEqual(r["ridge_status"], "ok")
                self.assertEqual(r["ridge_linked_frames"], 12)
                self.assertLess(r["event_dual_near_occupancy"], 1.)
                self.assertAlmostEqual(r["ridge_slope_hz_s"], sign*self.spacing/self.hop)
                self.assertEqual(r["ridge_net_shift_hz"], sign*11*self.spacing)
                self.assertAlmostEqual(r["ridge_line_residual_mad_hz"], 0.)
                self.assertEqual(r["ridge_span_hz"], 11*self.spacing)

    def test_sweep_to_stationary_tail_and_decay(self):
        bins = [self.k+i for i in range(-10, 0, 2)] + [self.k]*13
        levels = np.linspace(27., 12., len(bins))
        r = self.measure(self.fixture(bins, levels))
        self.assertEqual(r["ridge_status"], "ok")
        self.assertAlmostEqual(r["ridge_early_slope_hz_s"], 2*self.spacing/self.hop)
        self.assertEqual(r["ridge_late_slope_hz_s"], 0.)
        self.assertGreater(r["ridge_early_span_hz"], r["ridge_late_span_hz"])
        self.assertGreater(r["ridge_contrast_first_quarter_db"], r["ridge_contrast_last_quarter_db"])
        self.assertLess(r["ridge_contrast_plateau_fraction"], 1.)

    def test_no_seed_for_unrelated_distant_line(self):
        r = self.measure(self.fixture([self.k+20]*10))
        self.assertEqual(r["ridge_status"], "no_seed")
        self.assertEqual(r["ridge_linked_frames"], 0)
        self.assertNotIn("ridge_slope_hz_s", r)

    def test_steady_background_not_a_ridge(self):
        bg = np.zeros(len(self.axis))
        bg[self.k] = 20.
        r = self.measure(self.fixture([self.k]*12), bg)
        self.assertEqual(r["ridge_status"], "no_seed")
        self.assertEqual(r["event_dual_near_occupancy"], 0.)

    def test_transient_on_persistent_line(self):
        bg = np.zeros(len(self.axis))
        bg[self.k] = 20.
        r = self.measure(self.fixture([self.k]*12, 35.), bg)
        self.assertEqual(r["ridge_status"], "ok")
        self.assertEqual(r["ridge_excess_peak_db"], 35.)
        self.assertEqual(r["ridge_contrast_peak_db"], 15.)

    def test_requires_both_cutoffs_in_same_cell(self):
        bg = np.zeros(len(self.axis))
        bg[self.k] = 20.
        bg[self.k+2] = -10.
        a = self.fixture([self.k]*12, 20.)
        # One bin has raw power but no contrast. The other has contrast
        # but insufficient raw excess. Neither is supported.
        a[:, self.k+2] = 2.
        r = self.measure(a, bg)
        self.assertEqual(r["event_dual_near_occupancy"], 0.)
        self.assertEqual(r["ridge_status"], "no_seed")

    def test_large_jump_does_not_link(self):
        a = self.fixture([self.k]*6 + [self.k+8]*6)
        r = self.measure(a)
        self.assertEqual(r["ridge_status"], "ok")
        self.assertEqual(r["ridge_linked_frames"], 6)
        self.assertEqual(r["ridge_right_stop"], "no_link")
        self.assertEqual(r["ridge_event_fraction"], .5)
        self.assertEqual(r["ridge_span_hz"], 0.)

    def test_missing_support_cannot_bridge_one_frame(self):
        a = self.fixture([self.k]*5 + [None] + [self.k]*6)
        r = self.measure(a)
        self.assertEqual(r["ridge_linked_frames"], 5)
        self.assertEqual(r["ridge_right_stop"], "no_link")
        self.assertAlmostEqual(r["ridge_end_offset_s"], 5*self.hop)

    def test_distant_stronger_signal_cannot_steal_track(self):
        a = self.fixture([self.k]*12)
        a[:, self.k+15] = 45.
        r = self.measure(a)
        self.assertEqual(r["ridge_linked_frames"], 12)
        self.assertEqual(r["ridge_span_hz"], 0.)
        self.assertEqual(r["ridge_contrast_peak_db"], 20.)

    def test_multiple_plausible_links_withhold_shape(self):
        a = self.fixture([self.k]*12)
        a[5:, self.k+3] = 19.
        r = self.measure(a)
        self.assertEqual(r["ridge_status"], "ambiguous_link")
        self.assertEqual(r["ridge_linked_frames"], 5)
        self.assertEqual(r["ridge_right_stop"], "ambiguous_link")
        self.assertNotIn("ridge_slope_hz_s", r)
        self.assertNotIn("ridge_contrast_plateau_fraction", r)

    def test_ambiguous_seed(self):
        a = self.fixture([self.k-2]*12)
        a[:, self.k+2] = 19.
        r = self.measure(a)
        self.assertEqual(r["ridge_status"], "ambiguous_seed")
        self.assertEqual(r["ridge_linked_frames"], 0)
        self.assertNotIn("ridge_slope_hz_s", r)

    def test_ambiguous_backward_link_does_not_publish_shape(self):
        a = self.fixture([self.k]*12)
        a[:5, self.k-4] = 18.
        a[7, self.k] = 30.
        r = self.measure(a)
        self.assertEqual(r["ridge_left_stop"], "ambiguous_link")
        self.assertEqual(r["ridge_status"], "ambiguous_link")
        self.assertNotIn("ridge_span_hz", r)

    def test_short_support_withheld_and_no_partial_thirds(self):
        for n in (1, 2, 3):
            r = self.measure(self.fixture([self.k]*n))
            self.assertEqual(r["ridge_status"], "insufficient_support")
            self.assertEqual(r["ridge_linked_frames"], n)
            self.assertNotIn("ridge_slope_hz_s", r)
        r = self.measure(self.fixture([self.k]*11))
        self.assertEqual(r["ridge_status"], "ok")
        self.assertNotIn("ridge_early_span_hz", r)

    def test_ambiguous_link_records_branch_without_promoting_status(self):
        a = self.fixture([self.k]*12)
        a[5:, self.k+3] = 19.
        r = self.measure(a)
        self.assertEqual(r["ridge_status"], "ambiguous_link")
        self.assertEqual(r["ridge_right_stop_options"], 2)
        self.assertAlmostEqual(r["ridge_right_stop_offset_s"], 5.5*self.hop)
        self.assertEqual(r["ridge_right_stop_option_span_hz"], 3*self.spacing)
        self.assertEqual(r["ridge_right_stop_contrast_gap_db"], 1.)
        self.assertEqual(r["ridge_fragment_slope_hz_s"], 0.)
        self.assertEqual(r["ridge_fragment_contrast_median_db"], 20.)
        self.assertNotIn("ridge_slope_hz_s", r)
        self.assertNotIn("ridge_left_stop_options", r)

    def test_backward_branch_reason_and_seed_position(self):
        a = self.fixture([self.k]*12)
        a[:5, self.k-4] = 18.
        a[7, self.k] = 30.
        r = self.measure(a)
        self.assertEqual(r["ridge_seed_candidate_count"], 1)
        self.assertAlmostEqual(r["ridge_seed_offset_s"], 7.5*self.hop)
        self.assertEqual(r["ridge_seed_relative_hz"], 0.)
        self.assertEqual(r["ridge_seed_contrast_db"], 30.)
        self.assertEqual(r["ridge_left_stop_options"], 2)
        self.assertAlmostEqual(r["ridge_left_stop_offset_s"], 4.5*self.hop)
        self.assertEqual(r["ridge_left_stop_option_span_hz"], 4*self.spacing)
        self.assertEqual(r["ridge_left_stop_contrast_gap_db"], 2.)
        self.assertNotIn("ridge_right_stop_options", r)

    def test_no_link_reports_zero_options_not_censored_boundary(self):
        a = self.fixture([self.k]*5 + [None] + [self.k]*6)
        r = self.measure(a)
        self.assertEqual(r["ridge_right_stop"], "no_link")
        self.assertEqual(r["ridge_right_stop_options"], 0)
        self.assertAlmostEqual(r["ridge_right_stop_offset_s"], 5.5*self.hop)
        self.assertNotIn("ridge_right_stop_contrast_gap_db", r)
        self.assertNotIn("ridge_left_stop_offset_s", r)

    def test_ambiguous_seed_and_no_seed_are_distinct(self):
        a = self.fixture([self.k-2]*12)
        a[:, self.k+2] = 19.
        r = self.measure(a)
        self.assertEqual(r["ridge_status"], "ambiguous_seed")
        self.assertEqual(r["ridge_seed_candidate_count"], 2)
        self.assertNotIn("ridge_fragment_slope_hz_s", r)
        no = self.measure(self.fixture([self.k+20]*10))
        self.assertEqual(no["ridge_seed_candidate_count"], 0)
        self.assertNotIn("ridge_seed_offset_s", no)

    def test_short_ambiguous_fragment_has_no_shape(self):
        a = self.fixture([self.k]*10)
        a[2:, self.k+3] = 19.
        r = self.measure(a)
        self.assertEqual(r["ridge_status"], "ambiguous_link")
        self.assertEqual(r["ridge_linked_frames"], 2)
        self.assertEqual(r["ridge_right_stop_options"], 2)
        self.assertNotIn("ridge_fragment_slope_hz_s", r)

    def test_fragment_metrics_agree_with_unambiguous_metrics(self):
        bins = [self.k+i for i in range(-10, 0, 2)] + [self.k]*13
        r = self.measure(self.fixture(bins, np.linspace(27., 12., len(bins))))
        self.assertEqual(r["ridge_status"], "ok")
        for key in ("span_hz", "net_shift_hz", "slope_hz_s", "line_residual_mad_hz",
                    "early_slope_hz_s", "late_slope_hz_s", "early_span_hz", "late_span_hz",
                    "contrast_median_db", "contrast_iqr_db", "contrast_plateau_fraction",
                    "contrast_first_quarter_db", "contrast_last_quarter_db"):
            self.assertEqual(r["ridge_"+key], r["ridge_fragment_"+key])

    def test_contiguous_cells_form_one_component(self):
        a = self.fixture([self.k]*12)
        a[:, self.k-1] = 19.
        a[:, self.k+1] = 18.
        r = self.measure(a)
        self.assertEqual(r["ridge_status"], "ok")
        self.assertEqual(r["ridge_median_width_bins"], 3.)

    def test_band_edge_steps_are_reported(self):
        r = self.measure(self.fixture([4, 3, 2, 1, 0]), k=4)
        self.assertEqual(r["ridge_status"], "ok")
        self.assertEqual(r["ridge_band_edge_frames"], 4)

    def test_frequency_translation_invariance(self):
        a = self.fixture(self.k+np.arange(-6, 6))
        self.assertEqual(self.measure(a), self.measure(a, axis=self.axis+200*self.spacing))

    def test_long_fit_uses_all_frames_for_residual(self):
        n = 1200
        f = np.arange(n)*self.spacing
        slope, mad = ridge.robust_line(f, self.hop)
        self.assertAlmostEqual(slope, self.spacing/self.hop)
        self.assertAlmostEqual(mad, 0.)

    def test_robust_line_resists_single_outlier(self):
        f = np.arange(20)*self.spacing
        f[7] += 50*self.spacing
        slope, mad = ridge.robust_line(f, self.hop)
        self.assertAlmostEqual(slope, self.spacing/self.hop)
        self.assertAlmostEqual(mad, 0.)


if __name__ == "__main__":
    unittest.main()
