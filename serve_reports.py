#!/usr/bin/env python3
"""Temporarily serve only generated daily report files, without directory listings."""
import argparse
import datetime as dt
import mimetypes
import shutil
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from report_assets import contained_path, safe_id


def published_file(root, request_path):
    raw = unquote(urlsplit(request_path).path)
    if "\\" in raw or "\x00" in raw:
        raise ValueError("Invalid path")
    parts = raw.split("/")[1:]
    if parts == [""] or parts == ["index.html"]:
        parts = ["index.html"]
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
    path = contained_path(root, *parts)
    if not path.is_file() or path.stat().st_nlink > 1:
        raise ValueError("File unavailable")
    return path


class ReportHandler(BaseHTTPRequestHandler):
    def send_file(self, head=False):
        try:
            path = published_file(self.server.report_root, self.path)
            with path.open("rb") as stream:
                self.send_response(200)
                self.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "application/octet-stream")
                self.send_header("Content-Length", str(path.stat().st_size))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                if not head:
                    shutil.copyfileobj(stream, self.wfile)
        except (OSError, ValueError):
            self.send_error(404, "Report file unavailable")

    def do_GET(self):
        self.send_file()

    def do_HEAD(self):
        self.send_file(head=True)


class ReportServer(ThreadingHTTPServer):
    def __init__(self, address, report_root):
        self.report_root = Path(report_root).resolve()
        if not self.report_root.is_dir():
            raise ValueError("Report directory does not exist")
        super().__init__(address, ReportHandler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-dir", type=Path, default=Path("reports") / "daily")
    parser.add_argument("--bind", default="127.0.0.1", help="Local interface address (default: loopback only).")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    try:
        with ReportServer((args.bind, args.port), args.report_dir) as server:
            print(f"Serving report files on {args.bind}:{server.server_port}; Ctrl+C to stop.")
            server.serve_forever()
    except KeyboardInterrupt:
        print("\nReport server stopped.")
    except (OSError, ValueError) as error:
        parser.exit(2, f"ERROR: {error}\n")


if __name__ == "__main__":
    main()
