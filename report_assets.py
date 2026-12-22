"""Generate optional report images without writing to observation sessions."""
import io
import hashlib
import json
import os
import re
import sys
import tempfile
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


def file_digest(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_bytes(path, content):
    if path.is_symlink() or (path.exists() and path.stat().st_nlink > 1):
        raise ValueError(f"Refusing to overwrite a linked file: {path}")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def package_spectrograms(report, data_dir, destination):
    """Return image failures separately from scientific report data."""
    import matplotlib
    import numpy
    import PIL
    from PIL import Image
    from review import plot, plt

    data = Path(data_dir).resolve()
    destination = Path(destination).resolve()
    warnings = []
    unavailable = []
    rows_by_session = {}
    manifest_path = contained_path(destination, "spectrograms", "manifest.json")
    previous = {}
    if manifest_path.exists():
        try:
            if manifest_path.stat().st_nlink > 1:
                raise ValueError("linked manifest")
            stored = json.loads(manifest_path.read_text(encoding="utf-8"))
            if stored.get("version") != 1 or not isinstance(stored.get("images"), dict):
                raise ValueError("unsupported manifest")
            previous = stored["images"]
        except (OSError, UnicodeError, ValueError, AttributeError) as error:
            warnings.append(f"Spectrogram cache unavailable; regenerating: {error}")
    plotting = {
        "review_sha256": file_digest(Path(__file__).with_name("review.py")),
        "packager_sha256": file_digest(Path(__file__)),
        "matplotlib_version": matplotlib.__version__,
        "numpy_version": numpy.__version__,
        "pillow_version": PIL.__version__,
        "python_version": sys.version,
        "matplotlib_settings_sha256": hashlib.sha256(repr(sorted(
            (key, str(value)) for key, value in matplotlib.rcParams.items()
        )).encode("utf-8")).hexdigest(),
    }
    images = {}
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
            provenance = {
                "event_archive_sha256": file_digest(source),
                "session_metadata": metadata,
                "event_record": row,
                "plotting": plotting,
            }
            source_hash = hashlib.sha256(json.dumps(
                provenance, sort_keys=True, separators=(",", ":"), allow_nan=False,
            ).encode("utf-8")).hexdigest()
            cached = previous.get(candidate)
            if isinstance(cached, dict) and cached.get("source_sha256") == source_hash and image.is_file():
                try:
                    with Image.open(image) as existing:
                        if existing.format != "PNG":
                            raise ValueError("cached image is not PNG")
                        existing.verify()
                    if file_digest(image) == cached.get("image_sha256"):
                        images[candidate] = cached
                        continue
                except (OSError, ValueError, SyntaxError):
                    pass
            buffer = io.BytesIO()
            existing_figures = set(plt.get_fignums())
            try:
                plot(source, buffer, row, metadata)
            finally:
                for number in set(plt.get_fignums()) - existing_figures:
                    plt.close(number)
            content = buffer.getvalue()
            atomic_bytes(image, content)
            images[candidate] = {
                "source_sha256": source_hash,
                "event_archive_sha256": provenance["event_archive_sha256"],
                "image_sha256": hashlib.sha256(content).hexdigest(),
                "plotting": plotting,
            }
        except (OSError, EOFError, ValueError, KeyError, TypeError, IndexError,
                OverflowError, RuntimeError, zipfile.BadZipFile, zlib.error) as error:
            unavailable.append(candidate)
            warnings.append(f"{candidate}: spectrogram unavailable: {error}")
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    atomic_bytes(manifest_path, (
        json.dumps({"version": 1, "images": images}, indent=2, allow_nan=False) + "\n"
    ).encode("utf-8"))
    return {"requested": True, "unavailable": unavailable, "warnings": warnings}
