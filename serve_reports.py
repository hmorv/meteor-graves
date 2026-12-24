#!/usr/bin/env python3
"""Temporarily serve only generated daily report files, without directory listings."""
import argparse
import datetime as dt
import json
import mimetypes
import os
import stat
import shutil
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from observation import parse_utc, reject_nonfinite
from report_assets import contained_path, safe_id
from update_reports import REVISION_ID, SNAPSHOT_ID, current_snapshot


def published_file(root, request_path):
    raw = unquote(urlsplit(request_path).path)
    if "\\" in raw or "\x00" in raw:
        raise ValueError("Invalid path")
    parts = raw.split("/")[1:]
    prefix = []
    if len(parts) >= 3 and parts[0] == "snapshots":
        if not SNAPSHOT_ID.fullmatch(parts[1]):
            raise ValueError("Invalid snapshot")
        prefix, parts = parts[:2], parts[2:]
    elif len(parts) >= 3 and parts[0] == "revisions":
        if not REVISION_ID.fullmatch(parts[1]):
            raise ValueError("Invalid revision")
        prefix, parts = parts[:2], parts[2:]
    elif len(parts) >= 2 and parts[0] == "archive":
        prefix, parts = parts[:1], parts[1:]
    if parts == [""] or parts == ["index.html"]:
        parts = ["index.html"]
    elif prefix and ((prefix[0] == "snapshots" and parts == ["status.json"])
                     or (prefix[0] == "revisions" and parts == ["revision.json"])):
        pass
    else:
        try:
            date = dt.date.fromisoformat(parts[0])
            if date.isoformat() != parts[0]:
                raise ValueError("Invalid date")
        except (IndexError, ValueError):
            raise ValueError("Invalid report date") from None
        is_report = len(parts) == 2 and parts[1] in {
            "report.html", "summary.json", "events.csv", "hourly.csv"
        }
        is_image = (len(parts) == 4 and parts[1] == "spectrograms"
                    and safe_id(parts[2]) and parts[3].endswith(".png")
                    and safe_id(parts[3][:-4]))
        if not (is_report or is_image):
            raise ValueError("Not a published report file")
    path = contained_path(root, *prefix, *parts)
    if not path.is_file() or path.stat().st_nlink > 1:
        raise ValueError("File unavailable")
    return path


class ReportHandler(BaseHTTPRequestHandler):
    def send_file(self, head=False):
        try:
            request = urlsplit(self.path).path
            if request in ("/live.html", "/live-status.json"):
                # Optional independent telemetry endpoints. Never resolve a
                # request path into the detector data tree.
                source = self.server.live_status_file
                if source is None:
                    raise ValueError("Live telemetry is not configured")
                if request == "/live.html":
                    content = Path(__file__).with_name("live_status.html").read_bytes()
                    mime = "text/html; charset=utf-8"
                else:
                    if source.is_symlink() or not source.is_file():
                        raise ValueError("Live telemetry unavailable")
                    with source.open("rb") as stream:
                        st = os.fstat(stream.fileno())
                        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_size > 16 * 1024:
                            raise ValueError("Invalid live telemetry file")
                        content = stream.read(16 * 1024 + 1)
                    if len(content) > 16 * 1024:
                        raise ValueError("Live telemetry too large")
                    data = json.loads(content, parse_constant=reject_nonfinite)
                    if (not isinstance(data, dict) or type(data.get("schema_version")) is not int
                            or data["schema_version"] != 1
                            or not isinstance(data.get("service"), dict)
                            or not isinstance(data.get("hardware"), dict)):
                        raise ValueError("Invalid live telemetry schema")
                    parse_utc(data.get("sample_utc"))
                    mime = "application/json"
                self.send_response(200)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(len(content)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                if not head:
                    self.wfile.write(content)
                return
            if request == "/latest.json":
                current = current_snapshot(self.server.report_root)
                if current is None:
                    raise ValueError("No current snapshot")
                content = json.dumps({"snapshot": current.name}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(content)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                if not head:
                    self.wfile.write(content)
                return
            parts = request.split("/")
            if len(parts) == 4 and parts[1] == "latest" and parts[3] == "report.html":
                day = dt.date.fromisoformat(parts[2])
                if day.isoformat() != parts[2]:
                    raise ValueError("Invalid date")
                current = current_snapshot(self.server.report_root)
                if current is None:
                    raise ValueError("No current snapshot")
                target = f"/snapshots/{current.name}/{parts[2]}/report.html"
                try:
                    published_file(self.server.report_root, target)
                except ValueError:
                    target = f"/archive/{parts[2]}/report.html"
                    published_file(self.server.report_root, target)
                self.send_response(302)
                self.send_header("Location", target)
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                return
            if request in ("/", "/index.html", "/status.json"):
                current = current_snapshot(self.server.report_root)
                if current is not None:
                    suffix = "status.json" if request == "/status.json" else "index.html"
                    self.send_response(302)
                    self.send_header("Location", f"/snapshots/{current.name}/{suffix}")
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    return
            path = published_file(self.server.report_root, self.path)
            with path.open("rb") as stream:
                self.send_response(200)
                self.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "application/octet-stream")
                self.send_header("Content-Length", str(path.stat().st_size))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                if not head:
                    shutil.copyfileobj(stream, self.wfile)
        except (OSError, ValueError, UnicodeError):
            self.send_error(404, "Report file unavailable")

    def do_GET(self):
        self.send_file()

    def do_HEAD(self):
        self.send_file(head=True)


class ReportServer(ThreadingHTTPServer):
    def __init__(self, address, report_root, live_status_file=None):
        self.report_root = Path(report_root).resolve()
        if not self.report_root.is_dir():
            raise ValueError("Report directory does not exist")
        self.live_status_file = Path(live_status_file).absolute() if live_status_file is not None else None
        super().__init__(address, ReportHandler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-dir", type=Path, default=Path("reports") / "daily")
    parser.add_argument("--bind", default="127.0.0.1", help="Local interface address (default: loopback only).")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--live-status-file", type=Path, help="Optional independent live telemetry JSON file.")
    args = parser.parse_args()
    try:
        with ReportServer((args.bind, args.port), args.report_dir, args.live_status_file) as server:
            print(f"Serving report files on {args.bind}:{server.server_port}; Ctrl+C to stop.")
            server.serve_forever()
    except KeyboardInterrupt:
        print("\nReport server stopped.")
    except (OSError, ValueError) as error:
        parser.exit(2, f"ERROR: {error}\n")


if __name__ == "__main__":
    main()
