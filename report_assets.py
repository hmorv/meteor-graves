"""Generate optional report images without writing to observation sessions."""
import io
import re
import zipfile
import zlib
from pathlib import Path, PurePosixPath, PureWindowsPath

from observation import read_events, read_metadata


SAFE_ID = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9_.-]*$")
RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL"} | {
    f"{prefix}{number}" for prefix in ("COM", "LPT") for number in range(1, 10)
}


def safe_id(value):
    return (isinstance(value, str) and bool(SAFE_ID.fullmatch(value))
            and not value.endswith(".") and value.split(".")[0].upper() not in RESERVED_NAMES)


def contained_path(root, *parts):
    """Reject symlinks, including dangling links, and escapes below root."""
    root = Path(root).resolve()
    path = root
    for part in parts:
        path = path / part
        if path.is_symlink():
            raise ValueError(f"Refusing symbolic link: {path}")
    resolved = path.resolve()
    if resolved != root and root not in resolved.parents:
        raise ValueError(f"Path outside allowed directory: {path}")
    return path


def package_spectrograms(report, data_dir, destination):
    """Return image failures separately from scientific report data."""
    from review import plot, plt

    data = Path(data_dir).resolve()
    destination = Path(destination).resolve()
    warnings = []
    unavailable = []
    rows_by_session = {}
    for event in report["events"]:
        session_id, event_id = event.get("session_id"), event.get("event_id")
        candidate = event.get("candidate_id", "")
        try:
            if not safe_id(session_id) or not safe_id(event_id):
                raise ValueError("unsupported session or event ID")
            session = contained_path(data, session_id)
            if not session.is_dir():
                raise ValueError("session directory is missing")
            if session_id not in rows_by_session:
                # Do not let a linked input file escape the observation tree.
                contained_path(session, "events.csv")
                contained_path(session, "session.json")
                local_warnings = []
                rows = read_events(session, local_warnings) or []
                metadata = read_metadata(session, local_warnings)
                warnings.extend(local_warnings)
                rows_by_session[session_id] = ({row["id"].strip(): row for row in rows}, metadata)
            rows, metadata = rows_by_session[session_id]
            row = rows.get(event_id)
            if row is None:
                raise ValueError("event record is unavailable")
            reference = row.get("spectrogram", "")
            posix = PurePosixPath(reference)
            windows = PureWindowsPath(reference)
            if (not reference or posix.is_absolute() or windows.is_absolute()
                    or windows.drive or "\\" in reference or posix.parts != ("events", event_id + ".npz")):
                raise ValueError("unsupported or unsafe event archive path")
            source = contained_path(session, "events", event_id + ".npz")
            if not source.is_file():
                raise ValueError("event archive is missing")
            image_dir = contained_path(destination, "spectrograms", session_id)
            image_dir.mkdir(parents=True, exist_ok=True)
            image = contained_path(destination, "spectrograms", session_id, event_id + ".png")
            if image.exists() and image.stat().st_nlink > 1:
                raise ValueError("refusing to overwrite a linked image")
            buffer = io.BytesIO()
            existing_figures = set(plt.get_fignums())
            try:
                plot(source, buffer, row, metadata)
            finally:
                for number in set(plt.get_fignums()) - existing_figures:
                    plt.close(number)
            image.write_bytes(buffer.getvalue())
        except (OSError, EOFError, ValueError, KeyError, TypeError, IndexError,
                OverflowError, RuntimeError, zipfile.BadZipFile, zlib.error) as error:
            unavailable.append(candidate)
            warnings.append(f"{candidate}: spectrogram unavailable: {error}")
    return {"requested": True, "unavailable": unavailable, "warnings": warnings}
