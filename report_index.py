#!/usr/bin/env python3
"""Create a static index of daily report packages."""
import datetime as dt
import html
import json
from pathlib import Path

from observation import parse_utc
from report_assets import contained_path


def report_entries(output_dir):
    root = Path(output_dir).resolve()
    entries, warnings = [], []
    if not root.is_dir():
        return entries, warnings
    for directory in sorted(root.iterdir(), reverse=True):
        if directory.is_symlink() or not directory.is_dir():
            continue
        # The snapshot updater keeps its temporary environment here until
        # report generation completes. It is not a daily report package.
        if directory.name == ".runtime":
            continue
        try:
            date = dt.date.fromisoformat(directory.name)
            if date.isoformat() != directory.name:
                continue
            summary = contained_path(root, directory.name, "summary.json")
            document = contained_path(root, directory.name, "report.html")
            if not summary.is_file() or not document.is_file():
                continue
            report = json.loads(summary.read_text(encoding="utf-8"))
            if report.get("date_utc") != directory.name:
                raise ValueError("report date does not match directory")
            generated = report.get("provenance", {}).get("generated_utc")
            parse_utc(generated)
            hours = [h.get("hour_utc") for h in report.get("hourly", [])
                     if isinstance(h, dict) and isinstance(h.get("recorded_s"), (int, float))
                     and h["recorded_s"] > 0]
            stamps = [parse_utc(hour) for hour in hours]
            latest = max(stamps).isoformat().replace("+00:00", "Z") if stamps else None
            entries.append((directory.name, generated, latest))
        except (OSError, UnicodeError, ValueError, TypeError, AttributeError) as error:
            warnings.append(f"{directory.name}: index entry unavailable: {error}")
    return entries, warnings


def write_index(output_dir, archived_entries=()):
    root = Path(output_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    entries, warnings = report_entries(root)
    combined = [(day, generated, latest, f"{day}/report.html")
                for day, generated, latest in entries]
    current_days = {day for day, _, _ in entries}
    combined += [(day, generated, latest, f"../../archive/{day}/report.html")
                 for day, generated, latest in archived_entries if day not in current_days]
    combined.sort(reverse=True)
    rows = "".join(
        f'<li><a href="{html.escape(href, quote=True)}">{html.escape(day)}</a>'
        f' · generated {html.escape(generated)}'
        f' · latest recorded UTC hour {html.escape(latest or "unknown")}'
        f' <span class="freshness" data-latest="{html.escape(latest or "", quote=True)}"></span></li>'
        for day, generated, latest, href in combined
    ) or "<li>No available daily reports.</li>"
    options = "".join(f'<option value="{html.escape(href, quote=True)}">{day}</option>'
                      for day, _, _, href in combined)
    document = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Daily observation reports</title><style>body{font:16px/1.6 system-ui;'
        'max-width:60rem;margin:auto;padding:1.5rem}li{margin:.8rem 0}'
        'select,button{font:inherit;padding:.4rem}</style></head><body>'
        '<h1>Daily observation reports</h1><p>Dates and times are UTC. '
        'The latest recorded hour is not an exact last-sample time or proof that acquisition is running. '
        'Reports are snapshots and are not refreshed automatically.</p>'
        '<form id="select-report"><label for="date">Observation date</label> '
        f'<select id="date">{options}</select> <button type="submit">Open report</button></form>'
        f'<ul>{rows}</ul><script>document.getElementById("select-report").addEventListener("submit",'
        'function(e){e.preventDefault();const d=document.getElementById("date").value;'
        'if(/^(?:\\.\\.\\/\\.\\.\\/archive\\/)?\\d{4}-\\d{2}-\\d{2}\\/report\\.html$/.test(d))location.href=d;});'
        'document.querySelectorAll(".freshness").forEach(function(e){const t=Date.parse(e.dataset.latest);'
        'if(!Number.isFinite(t)){e.textContent="(freshness unknown)";return;}'
        'const age=Date.now()-t-3600000;'
        'e.textContent=age>=0?"(hour ended at least "+Math.floor(age/60000)+" min ago; actual last frame unknown)":'
        '"(current or future hour; actual last frame unknown)";});'
        '</script></body></html>'
    )
    index = contained_path(root, "index.html")
    if index.exists() and index.stat().st_nlink > 1:
        raise ValueError(f"Refusing to overwrite a linked file: {index}")
    index.write_text(document, encoding="utf-8")
    return warnings
