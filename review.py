#!/usr/bin/env python3
"""Render session spectrograms and hourly exposure without changing observations."""
import argparse
import csv
import datetime as dt
import json
import math
import os
import sys
import tempfile
import zipfile
from collections import defaultdict
from pathlib import Path

import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


MANUAL_REVIEW_FIELDS = ["id", "classification", "notes"]
EVENT_REQUIRED_FIELDS = {"id", "utc_start", "quality", "spectrogram"}


def warn(message):
    print(f"WARNING: {message}", file=sys.stderr)


def ts(value):
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def iso(value):
    return dt.datetime.fromtimestamp(value, dt.timezone.utc).isoformat()


def load_session_metadata(session):
    path = session / "session.json"
    try:
        metadata = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ValueError(f"Session metadata is missing: {path}") from error
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"Session metadata is incomplete or unreadable: {error}") from error
    if not isinstance(metadata, dict):
        raise ValueError("Session metadata must contain a JSON object.")
    step = metadata.get("hop_s")
    if (
        isinstance(step, bool)
        or not isinstance(step, (int, float))
        or not math.isfinite(step)
        or step <= 0
    ):
        raise ValueError("Session metadata has no valid positive 'hop_s' value.")
    return metadata


def read_events(session):
    path = session / "events.csv"
    if not path.exists():
        warn(f"Event file is missing; reviewing available spectra only: {path}")
        return []
    try:
        with path.open(newline="", encoding="utf-8-sig") as stream:
            reader = csv.DictReader(stream)
            if not reader.fieldnames or not EVENT_REQUIRED_FIELDS.issubset(reader.fieldnames):
                warn(f"Event file has an incomplete header and will not be used: {path}")
                return []
            events = []
            incomplete_rows = 0
            for row in reader:
                if None in row or any(not row.get(field) for field in EVENT_REQUIRED_FIELDS):
                    incomplete_rows += 1
                    continue
                try:
                    ts(row["utc_start"])
                except (TypeError, ValueError):
                    incomplete_rows += 1
                    continue
                events.append(row)
    except OSError as error:
        warn(f"Could not read event file '{path}': {error}")
        return []
    if incomplete_rows:
        warn(f"Ignored {incomplete_rows} incomplete event row(s) in {path}.")
    return events


def plot(path, out, event, meta):
    with np.load(path, allow_pickle=False) as archive:
        t = archive["utc_unix"]
        f = archive["doppler_axis_hz"]
        p = archive["power_db_x10"] / 10
        if not len(t) or not len(f):
            raise ValueError("The spectral archive contains no frames or frequency bins.")
        sn = p - archive["noise_dbfs"][:, None]
        step = meta["hop_s"]
        df = meta["bin_hz"]
        fig, ax = plt.subplots(figsize=(10, 5), layout="constrained")
        im = ax.imshow(
            sn.T,
            origin="lower",
            aspect="auto",
            cmap="magma",
            extent=[
                -step / 2,
                t[-1] - t[0] + step / 2,
                f[0] - df / 2,
                f[-1] + df / 2,
            ],
            vmin=-5,
            vmax=max(16, min(45, np.percentile(sn, 99.9))),
        )
        ax.axhline(0, color="white", lw=0.8, alpha=0.55, ls="--")
        if event:
            ax.axvspan(
                ts(event["utc_start"]) - t[0],
                ts(event["utc_end"]) - t[0],
                facecolor="none",
                edgecolor="#42e8ef",
                linewidth=1.1,
            )
        ax.set(
            xlabel="Seconds since " + iso(t[0]),
            ylabel="Offset from 143.050 MHz (Hz)",
            title=("SIMULATION - " if meta.get("simulation", False) else "")
            + "GRAVES - "
            + path.stem,
        )
        fig.colorbar(im, ax=ax, label="Spectral-bin power above local noise (dB)")
        fig.savefig(out, dpi=130)
        plt.close(fig)


def update_manual_review(path, events):
    rows = []
    fields = list(MANUAL_REVIEW_FIELDS)
    if path.exists():
        with path.open(newline="", encoding="utf-8-sig") as stream:
            reader = csv.DictReader(stream)
            if not reader.fieldnames or not set(MANUAL_REVIEW_FIELDS).issubset(
                reader.fieldnames
            ):
                raise ValueError(
                    f"Manual review file has an incompatible header: {path}"
                )
            fields = list(reader.fieldnames)
            for row in reader:
                if None in row or any(value is None for value in row.values()):
                    raise ValueError(
                        f"Manual review file contains an incomplete row: {path}"
                    )
                rows.append(row)

    known_ids = {row["id"] for row in rows}
    for event in events:
        event_id = event["id"]
        if event_id not in known_ids:
            new_row = {field: "" for field in fields}
            new_row.update(id=event_id, classification="pending", notes="")
            rows.append(new_row)
            known_ids.add(event_id)

    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            newline="",
            encoding="utf-8",
            dir=path.parent,
            prefix=path.name + ".",
            suffix=".tmp",
            delete=False,
        ) as stream:
            temporary_path = Path(stream.name)
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_path, path)
    except Exception:
        if temporary_path is not None:
            try:
                temporary_path.unlink()
            except FileNotFoundError:
                pass
        raise


def review(session, plots=False, archive=None):
    session = Path(session)
    if not session.is_dir():
        raise ValueError(f"Session directory does not exist: {session}")
    metadata = load_session_metadata(session)
    from experimental_session import is_experimental_test
    if is_experimental_test(session, metadata):
        raise ValueError("Experimental RTL test: scientific review and hourly totals are not admitted.")
    events = read_events(session)
    out = session / "review"
    out.mkdir(exist_ok=True)
    step = metadata["hop_s"]
    sums = defaultdict(
        lambda: dict(frames=0, valid=0, broad=0, events=0, flagged=0)
    )

    spectra_dir = session / "spectra"
    if not spectra_dir.is_dir():
        warn(f"Spectral archive directory is missing: {spectra_dir}")
    else:
        for path in sorted(spectra_dir.glob("S*.npz")):
            try:
                with np.load(path, allow_pickle=False) as spectral_archive:
                    hours = np.floor(
                        spectral_archive["utc_unix"] / 3600
                    ).astype(np.int64)
                    valid = spectral_archive["valid"]
                    broadband = spectral_archive["broadband"]
                    if len(hours) != len(valid) or len(hours) != len(broadband):
                        raise ValueError("Archive arrays have inconsistent lengths.")
                    for hour in np.unique(hours):
                        mask = hours == hour
                        summary = sums[int(hour)]
                        summary["frames"] += int(mask.sum())
                        summary["valid"] += int((mask & valid).sum())
                        summary["broad"] += int(
                            (mask & valid & broadband).sum()
                        )
            except (OSError, EOFError, ValueError, KeyError, zipfile.BadZipFile) as error:
                warn(f"Skipping incomplete spectral archive '{path.name}': {error}")

    for event in events:
        hour = int(ts(event["utc_start"]) // 3600)
        summary = sums[hour]
        summary["events"] += 1
        if event["quality"] != "candidate":
            summary["flagged"] += 1
        if plots:
            event_path = session / event["spectrogram"]
            if not event_path.is_file():
                warn(f"Event spectrum is missing for {event['id']}: {event_path}")
                continue
            try:
                plot(event_path, out / f"{event['id']}.png", event, metadata)
            except (OSError, EOFError, ValueError, KeyError, zipfile.BadZipFile) as error:
                warn(f"Could not plot event {event['id']}: {error}")

    if archive:
        path = spectra_dir / archive
        if not path.is_file():
            warn(f"Requested archive is missing: {path}")
        else:
            try:
                plot(path, out / f"{path.stem}.png", None, metadata)
            except (OSError, EOFError, ValueError, KeyError, zipfile.BadZipFile) as error:
                warn(f"Could not plot archive '{archive}': {error}")

    fields = [
        "hour_utc",
        "recorded_s",
        "valid_s",
        "broadband_veto_s",
        "candidate_count",
        "flagged_count",
        "candidates_per_valid_hour",
    ]
    with (out / "hourly.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(fields)
        for hour, summary in sorted(sums.items()):
            valid_seconds = summary["valid"] * step
            writer.writerow(
                [
                    iso(hour * 3600),
                    round(summary["frames"] * step, 3),
                    round(valid_seconds, 3),
                    round(summary["broad"] * step, 3),
                    summary["events"],
                    summary["flagged"],
                    round(summary["events"] * 3600 / valid_seconds, 3)
                    if valid_seconds
                    else "",
                ]
            )

    update_manual_review(out / "manual_review.csv", events)
    print(f"{session}: {len(events)} candidates; output: {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session")
    parser.add_argument("--plots", action="store_true")
    parser.add_argument("--archive", help="For example: S000001.npz")
    arguments = parser.parse_args()
    try:
        review(arguments.session, arguments.plots, arguments.archive)
    except (OSError, ValueError) as error:
        parser.error(str(error))
