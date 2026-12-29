"""Experimental time-linked morphology measurements (no source decisions)."""

import numpy as np

PARAMETERS = {
    "max_step_bins": 4,
    "min_track_frames": 4,
    "min_third_frames": 4,
    "max_fit_points": 32,
    "plateau_margin_db": 3.0,
}

FIELDS = [
    "event_dual_near_occupancy", "ridge_status", "ridge_left_stop", "ridge_right_stop",
    "ridge_linked_frames", "ridge_event_fraction", "ridge_start_offset_s",
    "ridge_end_offset_s", "ridge_support_s", "ridge_band_edge_frames",
    "ridge_median_width_bins", "ridge_span_hz", "ridge_net_shift_hz",
    "ridge_max_step_hz", "ridge_same_bin_step_fraction", "ridge_slope_hz_s",
    "ridge_line_residual_mad_hz", "ridge_early_slope_hz_s", "ridge_late_slope_hz_s",
    "ridge_early_span_hz", "ridge_late_span_hz", "ridge_excess_peak_db",
    "ridge_contrast_peak_db", "ridge_contrast_median_db", "ridge_contrast_iqr_db",
    "ridge_contrast_peak_minus_median_db", "ridge_contrast_plateau_fraction",
    "ridge_contrast_first_quarter_db", "ridge_contrast_last_quarter_db",
]


# Schema 3 appends diagnostic fields; all schema 2 names and definitions stay
# unchanged. Fragment metrics describe only the uniquely linked portion.
DIAGNOSTIC_FIELDS = [
    "ridge_seed_candidate_count", "ridge_seed_offset_s", "ridge_seed_relative_hz",
    "ridge_seed_contrast_db",
    "ridge_left_stop_offset_s", "ridge_left_stop_options",
    "ridge_left_stop_option_span_hz", "ridge_left_stop_contrast_gap_db",
    "ridge_right_stop_offset_s", "ridge_right_stop_options",
    "ridge_right_stop_option_span_hz", "ridge_right_stop_contrast_gap_db",
    "ridge_fragment_span_hz", "ridge_fragment_net_shift_hz",
    "ridge_fragment_slope_hz_s", "ridge_fragment_line_residual_mad_hz",
    "ridge_fragment_early_slope_hz_s", "ridge_fragment_late_slope_hz_s",
    "ridge_fragment_early_span_hz", "ridge_fragment_late_span_hz",
    "ridge_fragment_contrast_median_db", "ridge_fragment_contrast_iqr_db",
    "ridge_fragment_contrast_plateau_fraction",
    "ridge_fragment_contrast_first_quarter_db", "ridge_fragment_contrast_last_quarter_db",
]
FIELDS += DIAGNOSTIC_FIELDS


def components(raw, contrast, strong_db, contrast_db):
    """One peak per contiguous run satisfying both cutoffs in the same bin.

    Peak selection uses contrast, ties use the lower frequency bin. Adjacent
    cells are not independent lines; the run width is descriptive only.
    """
    supported = (raw >= strong_db) & (contrast >= contrast_db)
    edges = np.flatnonzero(np.diff(np.r_[False, supported, False]))
    return [(lo + int(np.argmax(contrast[lo:hi])), hi - lo)
            for lo, hi in zip(edges[::2], edges[1::2])]


def robust_line(frequencies, hop):
    """Bounded Theil-Sen slope; all frames contribute to residual MAD."""
    # Use relative frequencies and times for numerical stability. The
    # deterministic subsampling bounds pairwise slope work for long events.
    y = np.asarray(frequencies, dtype=np.float64) - frequencies[0]
    t = np.arange(len(y), dtype=np.float64) * hop
    points = np.linspace(0, len(y)-1, min(len(y), PARAMETERS["max_fit_points"]), dtype=int)
    i, j = np.triu_indices(len(points), 1)
    a, b = points[i], points[j]
    slope = float(np.median((y[b] - y[a]) / (t[b] - t[a])))
    residual = y - slope*t
    mad = float(np.median(np.abs(residual - np.median(residual))))
    return slope, mad


def measure(event, background, axis, k, hop, strong_db, contrast_db, near_bins):
    """Link an anchored contrast ridge only across consecutive clean frames.

    `event` contains the complete event interval in increasing UTC order with
    no invalid frames. `background` is the phase 1a per-bin context reference.
    No frame outside the original event is used in this trajectory.
    """
    cfg = PARAMETERS
    n = len(event)
    near = slice(k-near_bins, k+near_bins+1)
    near_raw = event[:, near]
    near_contrast = near_raw - background[near]
    near_supported = (near_raw >= strong_db) & (near_contrast >= contrast_db)
    result = dict(event_dual_near_occupancy=float(near_supported.any(axis=1).mean()),
                  ridge_status="no_seed", ridge_linked_frames=0, ridge_event_fraction=0.,
                  ridge_seed_candidate_count=0)

    def peaks(frame):
        raw = event[frame]
        return components(raw, raw-background, strong_db, contrast_db)

    # Seed must be a run maximum near the original candidate peak, not the
    # strongest signal from an arbitrary frequency. Select the greatest C,
    # with earliest UTC frame then lower bin as deterministic tie breakers.
    seed = None
    strength = -np.inf
    for frame in np.flatnonzero(near_supported.any(axis=1)):
        for b, width in peaks(frame):
            if abs(b-k) <= near_bins:
                value = event[frame, b] - background[b]
                if value > strength:
                    seed, strength = (int(frame), int(b), int(width)), value
    if seed is None:
        return result
    frame, b, _ = seed
    seed_candidates = int(sum(abs(other-k) <= near_bins for other, _ in peaks(frame)))
    result.update(ridge_seed_candidate_count=seed_candidates,
                  ridge_seed_offset_s=float((frame + .5)*hop),
                  ridge_seed_relative_hz=float(axis[b]-axis[k]),
                  ridge_seed_contrast_db=float(strength))
    if seed_candidates != 1:
        return dict(result, ridge_status="ambiguous_seed")

    def follow(direction):
        current_frame, current_bin, _ = seed
        linked = []
        while 0 <= current_frame + direction < n:
            next_frame = current_frame + direction
            nearby = [(int(other), int(width)) for other, width in peaks(next_frame)
                      if abs(other-current_bin) <= cfg["max_step_bins"]]
            if len(nearby) != 1:
                # Record only candidate options in the first failed frame;
                # do not select a branch or search beyond it. Event-boundary
                # stops have no failed frame and therefore no diagnostics.
                diag = dict(offset_s=float((next_frame + .5)*hop), options=len(nearby))
                if len(nearby) >= 2:
                    options = np.array([b for b, _ in nearby], dtype=int)
                    strengths = np.sort(event[next_frame, options]-background[options])
                    diag.update(option_span_hz=float(np.ptp(axis[options])),
                                contrast_gap_db=float(strengths[-1]-strengths[-2]))
                return linked, "ambiguous_link" if nearby else "no_link", diag
            current_frame = next_frame
            current_bin, width = nearby[0]
            linked.append((current_frame, current_bin, width))
        return linked, "event_boundary", {}

    left, left_stop, left_diag = follow(-1)
    right, right_stop, right_diag = follow(1)
    for side, diag in (("left", left_diag), ("right", right_diag)):
        result.update({f"ridge_{side}_stop_{key}": value for key, value in diag.items()})
    track = list(reversed(left)) + [seed] + right
    frames, bins, widths = np.asarray(track, dtype=int).T
    count = len(track)
    result.update(ridge_left_stop=left_stop, ridge_right_stop=right_stop,
                  ridge_linked_frames=count, ridge_event_fraction=count/n,
                  ridge_start_offset_s=float(frames[0]*hop),
                  ridge_end_offset_s=float((frames[-1]+1)*hop),
                  ridge_support_s=float(count*hop),
                  ridge_band_edge_frames=int(((bins < cfg["max_step_bins"]) |
                                               (bins >= len(axis)-cfg["max_step_bins"])).sum()))
    # Preserve the schema 2 abstention even if schema 3 can describe an
    # unambiguous fragment preceding a failed link. Never bridge the branch.
    ambiguous = "ambiguous_link" in (left_stop, right_stop)
    if count < cfg["min_track_frames"]:
        return dict(result, ridge_status="ambiguous_link" if ambiguous else "insufficient_support")

    frequencies = axis[bins]
    steps = np.diff(frequencies)
    slope, mad = robust_line(frequencies, hop)
    raw = event[frames, bins]
    contrast = raw - background[bins]
    peak = float(contrast.max())
    median = float(np.median(contrast))
    q25, q75 = np.percentile(contrast, [25, 75])
    quarter = count//4
    result.update(
        ridge_fragment_span_hz=float(np.ptp(frequencies)),
        ridge_fragment_net_shift_hz=float(frequencies[-1]-frequencies[0]),
        ridge_fragment_slope_hz_s=slope, ridge_fragment_line_residual_mad_hz=mad,
        ridge_fragment_contrast_median_db=median,
        ridge_fragment_contrast_iqr_db=float(q75-q25),
        ridge_fragment_contrast_plateau_fraction=float((contrast >= peak-cfg["plateau_margin_db"]).mean()),
        ridge_fragment_contrast_first_quarter_db=float(np.median(contrast[:quarter])),
        ridge_fragment_contrast_last_quarter_db=float(np.median(contrast[-quarter:])),
    )
    third = count//3
    if third >= cfg["min_third_frames"]:
        early, late = frequencies[:third], frequencies[-third:]
        result.update(ridge_fragment_early_slope_hz_s=robust_line(early, hop)[0],
                      ridge_fragment_late_slope_hz_s=robust_line(late, hop)[0],
                      ridge_fragment_early_span_hz=float(np.ptp(early)),
                      ridge_fragment_late_span_hz=float(np.ptp(late)))
    if ambiguous:
        return dict(result, ridge_status="ambiguous_link")
    result.update(
        ridge_status="ok", ridge_median_width_bins=float(np.median(widths)),
        ridge_span_hz=float(np.ptp(frequencies)),
        ridge_net_shift_hz=float(frequencies[-1]-frequencies[0]),
        ridge_max_step_hz=float(np.abs(steps).max()),
        ridge_same_bin_step_fraction=float((steps == 0).mean()),
        ridge_slope_hz_s=slope, ridge_line_residual_mad_hz=mad,
        ridge_excess_peak_db=float(raw.max()), ridge_contrast_peak_db=peak,
        ridge_contrast_median_db=median, ridge_contrast_iqr_db=float(q75-q25),
        ridge_contrast_peak_minus_median_db=peak-median,
        ridge_contrast_plateau_fraction=float((contrast >= peak-cfg["plateau_margin_db"]).mean()),
        ridge_contrast_first_quarter_db=float(np.median(contrast[:quarter])),
        ridge_contrast_last_quarter_db=float(np.median(contrast[-quarter:])),
    )
    if third >= cfg["min_third_frames"]:
        result.update({f"ridge_{key}": result[f"ridge_fragment_{key}"] for key in
                       ("early_slope_hz_s", "late_slope_hz_s", "early_span_hz", "late_span_hz")})
    return result
