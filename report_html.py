#!/usr/bin/env python3
"""Render a self-contained, offline presentation of a daily report."""
import html
import hashlib
import json
import math
from pathlib import Path

from observation import parse_utc


def display(value):
    if value is None or value == "":
        return "unavailable"
    if isinstance(value, float):
        return f"{value:.3f}"
    return str(value)


def escape(value):
    return html.escape(display(value), quote=True)


def table(headers, rows, table_id=""):
    head = "".join(f'<th scope="col">{escape(value)}</th>' for value in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{escape(value)}</td>" for value in row) + "</tr>"
        for row in rows
    )
    return f'<div class="table-wrap"><table id="{escape(table_id)}"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def percent(numerator, denominator):
    if not isinstance(numerator, (float, int)) or not isinstance(denominator, (float, int)) or denominator <= 0:
        return None
    return f"{numerator / denominator * 100:.2f}%"


def utc_text(value):
    try:
        return parse_utc(value).isoformat().replace("+00:00", "Z")
    except (ValueError, OverflowError):
        return "unavailable"


def elapsed(value):
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or value < 0:
        return "unavailable"
    hours, remainder = divmod(round(value, 3), 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{int(hours)} h {int(minutes)} min {seconds:.1f} s"


def html_report(report, presentation=None):
    """Render the existing schema without modifying report data or observations."""
    sessions = report.get("sessions") or []
    events = report.get("events") or []
    hourly = report.get("hourly") or []
    totals = report.get("totals") or {}
    provenance = report.get("provenance") or {}
    session_map = {s.get("session_id"): s for s in sessions}
    configurations = [s.get("configuration") for s in sessions if isinstance(s.get("configuration"), dict)]
    incomplete = any(
        not s.get("events_complete", False) or s.get("potentially_incomplete_intervals_utc")
        for s in sessions
    )

    def available_count(key):
        count = totals.get(key)
        if not sessions or count is None:
            return None
        if incomplete:
            return f"at least {count} (incomplete)" if count else "unknown (incomplete)"
        return count

    def station_field(key):
        values = sorted({str(c.get(key)) for c in configurations if c.get(key)})
        if len(configurations) < len(sessions):
            values.append("unknown for some sessions")
        return ", ".join(values) if values else None

    cards = [
        ("Recorded time", elapsed(totals.get("recorded_s")) if totals.get("recorded_s") else "unavailable"),
        ("Valid exposure", elapsed(totals.get("valid_s")) if totals.get("recorded_s") else "unavailable"),
        ("Valid / recorded", percent(totals.get("valid_s"), totals.get("recorded_s"))),
        ("Recorded / UTC day", percent(totals.get("recorded_s"), 86400) if totals.get("recorded_s") else None),
        ("Valid / UTC day", percent(totals.get("valid_s"), 86400) if totals.get("recorded_s") else None),
        ("Raw candidates", available_count("candidate_count")),
        ("Flagged candidates", available_count("flagged_count")),
        ("Reviewed", available_count("reviewed_count")),
        ("Pending review", available_count("pending_count")),
        ("Probable echoes", available_count("meteor_probable_count")),
        ("Sessions", len(sessions)),
    ]
    cards_html = "".join(
        f'<article class="card"><span>{escape(label)}</span><strong'
        + (f' title="Exact: {escape(totals.get(key))} seconds"' if key and totals.get(key) is not None else '')
        + f'>{escape(value)}</strong></article>'
        for (label, value), key in zip(cards, ["recorded_s", "valid_s"] + [None] * (len(cards) - 2))
    )
    versions = sorted({str(s.get("detector_version") or "unknown") for s in sessions})
    warnings = "".join(f"<li>{escape(item)}</li>" for item in report.get("warnings", []))
    warnings = warnings or "<li>None reported; this does not establish complete coverage.</li>"
    limitations = "".join(f"<li>{escape(item)}</li>" for item in report.get("limitations", []))
    hourly_rows = [
        (
            h.get("hour_utc"), (
                h.get("candidate_count") if h.get("recorded_s")
                else f"{h['candidate_count']} (coverage unknown)" if h.get("candidate_count")
                else "no coverage / unknown"
            ),
            h.get("recorded_s"), h.get("valid_s"),
            "yes" if h.get("coverage_45min") else "no",
            h.get("candidates_per_valid_hour"), h.get("rate_status"),
            h.get("compatibility_status"),
        ) for h in hourly
    ]
    event_rows = [
        (e.get("candidate_id"), e.get("session_id"),
         session_map.get(e.get("session_id"), {}).get("detector_version"),
         utc_text(e.get("utc_start")), e.get("duration_s"), e.get("peak_bin_snr_db"),
         e.get("doppler_peak_hz"), e.get("quality"), e.get("classification"))
        for e in events
    ]
    suggestions = (presentation or {}).get("suggestions")
    suggestion_rows = suggestions["rows"] if suggestions is not None else {}
    suggestion_panel = ""
    if suggestions is not None:
        labels = suggestions["labels"]
        def suggestion_label(event):
            return suggestion_rows.get(event["candidate_id"], {}).get("combined_suggestion", "not analyzed")
        stats = [(label, sum(suggestion_label(e) == label for e in events))
                 for label in [*labels, "not analyzed"]]
        conflicts = sum(suggestion_rows.get(e["candidate_id"], {}).get("combined_reason", "").startswith("conflicting_")
                        for e in events)
        suggestion_panel = (
            '<section class="panel" id="automatic-suggestions"><h2>Experimental automatic suggestions</h2>'
            '<p>Report-wide candidate counts only. Suggestions are not manual decisions, confirmed meteors or rates. '
            'Not analyzed means no verified run was supplied for the candidate.</p>'
            f'<p>Analyzed: {len(suggestion_rows)} / {len(events)} · Conflicting evidence: {conflicts}</p>'
            + table(["Suggestion", "Candidates"], stats, "suggestion-totals")
            + '<details><summary>Classifier provenance and decision reasons</summary>'
            + table(["Candidate ID", "Suggestion", "Decision reason", "Morphology", "Context"], [
                (e["candidate_id"], suggestion_label(e),
                 suggestion_rows.get(e["candidate_id"], {}).get("combined_reason"),
                 suggestion_rows.get(e["candidate_id"], {}).get("morphology_suggestion"),
                 suggestion_rows.get(e["candidate_id"], {}).get("context_suggestion"))
                for e in events], "suggestion-static")
            + '<h3>Verified run provenance</h3><pre>'
            + escape(json.dumps({"runs": suggestions["runs"], "loader_sha256": suggestions["loader_sha256"]},
                                indent=2, ensure_ascii=True))
            + '</pre><p>Source tables and combined output verified; underlying spectra and upstream files '
              'are not rehashed by the report. Retain the original runs and stable session copies.</p></details></section>'
        )
    refinement = suggestions.get("refinement") if suggestions is not None else None
    refinement_panel = ""
    if refinement is not None:
        refined = refinement["rows"]
        changed = sum(row["changed"] == "yes" for row in refined.values())
        stats = [(label, sum(r["v1_suggestion"] == label for r in refined.values()),
                  sum(r["v2_suggestion"] == label for r in refined.values()))
                 for label in suggestions["labels"]]
        refinement_panel = (
            '<section class="panel" id="refinement-comparison"><h2>Experimental classifier comparison: v0.1 vs v0.2</h2>'
            '<p>Both columns describe the same paired candidates on this UTC day. '
            'Neither version provides confirmed meteors or rates. Manual decisions remain separate.</p>'
            f'<p>Paired: {len(refined)} / {len(events)} · Changed: {changed} · '
            f'Not compared: {len(events)-len(refined)}</p>'
            + table(["Suggestion", "v0.1", "v0.2"], stats, "refinement-totals")
            + '<details><summary>Comparison decisions and provenance</summary>'
            + table(["Candidate ID", "v0.1", "v0.2", "Changed", "v0.2 reason"], [
                (ident, r["v1_suggestion"], r["v2_suggestion"], r["changed"], r["v2_reason"])
                for ident, r in refined.items()], "refinement-static")
            + '<h3>Verified comparison provenance (whole sessions)</h3><pre>'
            + escape(json.dumps({"runs": refinement["runs"], "loader_sha256": refinement["loader_sha256"]},
                                indent=2, ensure_ascii=True))
            + '</pre><p>Metadata, CSV hashes, baseline linkage, inventory and exported evidence checked. '
              'Underlying spectra are not rehashed and decisions are not independently replayed by the report. '
              'Retain the original runs and closed copies.</p></details></section>'
        )
    v3_view = suggestions.get("v3") if suggestions is not None else None
    v3_panel = ""
    if v3_view is not None:
        paired = v3_view["rows"]
        stats = [(label, *(sum(r[f"v{v}_suggestion"] == label for r in paired.values())
                           for v in (1, 2, 3))) for label in suggestions["labels"]]
        changed = sum(r["v3_changed"] == "yes" for r in paired.values())
        v3_panel = (
            '<section class="panel" id="v3-comparison"><h2>Experimental classifier comparison: v0.1 / v0.2 / v0.3</h2>'
            '<p>Same paired candidates on this UTC day. Changes are relative to v0.2. '
            'Suggestions are not manual decisions, confirmed meteors or rates.</p>'
            f'<p>Paired: {len(paired)} / {len(events)} · Changed: {changed} · Not compared: {len(events)-len(paired)}</p>'
            + table(["Suggestion", "v0.1", "v0.2", "v0.3"], stats, "v3-totals")
            + '<details><summary>Width evidence and provenance</summary>'
            + table(["Candidate ID", "v0.1", "v0.2", "v0.3", "Changed", "v0.3 reason",
                     "Total strong bins", "Local component bins"], [
                (ident, r["v1_suggestion"], r["v2_suggestion"], r["v3_suggestion"],
                 r["v3_changed"], r["v3_reason"], r["median_strong_bins"], r["component_median_bins"])
                for ident,r in paired.items()], "v3-static")
            + '<h3>Verified comparison provenance (whole sessions)</h3><pre>'
            + escape(json.dumps({"runs":v3_view["runs"],"loader_sha256":v3_view["loader_sha256"]},
                                indent=2,ensure_ascii=True))
            + '</pre><p>Artifact hashes, frozen rows, exported evidence and decision consistency checked. '
              'The dashboard does not replay the underlying NPZ spectra. Independent scientific review remains pending.</p></details></section>'
        )
    def writer_details(session):
        recorded = (session.get("health") or {}).get("recorded_archive_writer")
        if recorded is None:
            return ""
        configuration = recorded.get("configuration") or {}
        terminal = recorded.get("terminal_accounting")
        writer = (terminal or {}).get("writer")
        writer = writer if isinstance(writer, dict) else {}
        return (
            '<h3>Archive writer (recorded)</h3>'
            + table(["Field", "Value"], [
                ("Mode", configuration.get("mode")),
                ("Job limit", configuration.get("max_jobs")),
                ("Byte limit", configuration.get("max_bytes")),
                ("Terminal record UTC", recorded.get("terminal_utc")),
                ("Terminal stop reason", recorded.get("terminal_reason")),
                ("Terminal writer state", writer.get("state")),
                ("Accepted jobs", writer.get("accepted")),
                ("Completed jobs", writer.get("completed")),
                ("Indexed jobs", (terminal or {}).get("indexed")),
                ("Failed jobs", writer.get("failed")),
                ("Cancelled jobs", writer.get("cancelled")),
                ("Peak jobs", writer.get("peak_jobs")),
                ("Peak bytes", writer.get("peak_bytes")),
            ])
            + f'<p>{escape(recorded["note"])}</p>'
        )

    health_details = "".join(
        f'<details><summary>{escape(s.get("session_id"))} · version {escape(s.get("detector_version"))}</summary>'
        + writer_details(s)
        + f'<h3>Health and interruptions</h3><pre>{escape(json.dumps(s.get("health"), indent=2, ensure_ascii=True))}</pre>'
        f'<h3>Station configuration</h3><pre>{escape(json.dumps(s.get("configuration"), indent=2, ensure_ascii=True))}</pre>'
        f'<h3>Receiver source</h3><pre>{escape(json.dumps(s.get("source"), indent=2, ensure_ascii=True))}</pre></details>'
        for s in sessions
    ) or "<p>No session health records available.</p>"
    payload = json.dumps(report, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    payload = payload.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    presentation_data = json.dumps(presentation or {}, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    presentation_data = presentation_data.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    presentation_hash = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>UTC observation dashboard</title><style>' + CSS + '</style></head>'
        '<body><main><header><div><p class="eyebrow">METEOR GRAVES / OFFLINE ANALYSIS</p>'
        f'<h1>Observation dashboard</h1><p>{escape(report.get("date_utc"))} UTC · Generated {escape(provenance.get("generated_utc"))}</p>'
        f'<p>Station: {escape(station_field("station"))} · Locator: {escape(station_field("locator"))} · Detector versions: {escape(", ".join(versions) if versions else None)}</p></div>'
        '<button type="button" id="theme" class="js-only" aria-label="Toggle light and dark themes">Toggle theme</button></header>'
        '<nav aria-label="Report sections"><span class="nav-brand">METEOR GRAVES</span>'
        '<a href="#overview">Overview</a><a href="#explorer">Candidates</a><a href="#distributions">Analysis</a>'
        '<a href="#health">Sessions</a><a href="../index.html">Report index</a></nav>'
        '<p class="notice"><strong>Raw candidates are not confirmed meteors.</strong> Probable echoes are manual assessments. Counts and coverage use available records only and may be incomplete.</p>'
        '<h2 id="overview">Report-wide overview</h2><p>Historical snapshot · generated from available records, not live status.</p>'
        '<section class="panel" aria-label="Independent operational status"><h2>Independent status</h2>'
        '<p id="live-status">Live acquisition: not checked; freshness unknown.</p>'
        '<p id="live-monitor-link" hidden></p>'
        '<p id="generation-status">Report generation: current publication status unavailable offline.</p>'
        '<p id="copy-status">Copied-session status: unavailable offline; not live telemetry.</p>'
        '<p id="latest-status">Latest publication check unavailable offline.</p></section>'
        f'<div class="cards">{cards_html}</div>'
        '<section class="panel" id="warnings"><details open><summary>Scientific warnings and incomplete data</summary>'
        f'<ul>{warnings}</ul></details><details><summary>Scientific limitations</summary><ul>{limitations}</ul></details></section>'
        + suggestion_panel + refinement_panel + v3_panel
        + '<section class="panel" id="hourly"><h2>Hourly activity · report-wide, unfiltered</h2>'
        '<p>Counts, recorded and valid exposure, 45-minute criterion and validated rates are not affected by filters. No coverage is not a zero detection.</p>'
        '<div id="hour-chart" class="chart js-only" aria-label="Hourly counts and coverage"></div>'
        '<label class="js-only hourly-toggle"><input type="checkbox" id="hide-empty-hours"> Hide hours without coverage from table</label>'
        + table(["UTC hour", "Raw candidates", "Recorded s", "Valid s", "45 min", "Raw / valid hour", "Rate status", "Compatibility"], hourly_rows, "hourly-table")
        + '</section><section class="panel js-only" id="filters-section"><details><summary>Filter candidates</summary>'
        '<p>Filters affect event counts, event-based charts and the explorer only. Exposure and normalized rates remain report-wide.</p>'
        '<form id="filters" class="filters">'
        '<label>Session<select id="session"><option value="">All sessions</option></select></label>'
        '<label>Detector version<select id="version"><option value="">All versions</option></select></label>'
        '<label>UTC start<input id="time-start" type="time" step="1"></label>'
        '<label>UTC end (exclusive)<input id="time-end" type="time" step="1"></label>'
        '<label>Minimum duration (s)<input id="duration-min" type="number" step="any"></label>'
        '<label>Maximum duration (s)<input id="duration-max" type="number" step="any"></label>'
        '<label>Minimum Doppler (Hz)<input id="doppler-min" type="number" step="any"></label>'
        '<label>Maximum Doppler (Hz)<input id="doppler-max" type="number" step="any"></label>'
        '<label>Minimum spectral SNR (dB)<input id="snr-min" type="number" step="any"></label>'
        '<label>Quality<select id="quality"><option value="">All qualities</option></select></label>'
        '<label>Classification<select id="classification"><option value="">All classifications</option></select></label>'
        '<label>Review queue<select id="review-queue"><option value="">All review states</option>'
        '<option value="pending">Pending (draft if present)</option></select></label>'
        + ('<label>Automatic suggestion<select id="auto-suggestion"><option value="">All suggestions</option></select></label>'
           '<label>Evidence<select id="evidence"><option value="">All evidence states</option>'
           '<option value="conflict">Conflicting evidence</option></select></label>' if suggestions is not None else '')
        + ('<label>v0.2 suggestion<select id="refined-suggestion"><option value="">All suggestions</option></select></label>'
           '<label>Comparison<select id="refinement-state"><option value="">All comparison states</option>'
           '<option value="changed">Changed suggestion</option><option value="unchanged">Unchanged suggestion</option>'
           '<option value="not compared">Not compared</option></select></label>' if refinement is not None else '')
        + ('<label>v0.3 suggestion<select id="v3-suggestion"><option value="">All suggestions</option></select></label>'
           '<label>v0.3 vs v0.2<select id="v3-state"><option value="">All comparison states</option>'
           '<option value="changed">Changed suggestion</option><option value="unchanged">Unchanged suggestion</option>'
           '<option value="not compared">Not compared</option></select></label>' if v3_view is not None else '')
        + '<label>Search<input id="search" type="search" placeholder="Candidate or session"></label>'
        '<div class="actions"><button type="reset">Reset filters</button><button type="button" id="export">Export candidate data (CSV)</button></div></form>'
        '<p id="filter-error" class="notice" role="alert" hidden></p></details><p id="filtered-count" role="status"></p>'
        + ('<p id="filtered-suggestions" role="status"></p>' if suggestions is not None else '')
        + ('<p id="filtered-refinement" role="status"></p>' if refinement is not None else '')
        + ('<p id="filtered-v3" role="status"></p>' if v3_view is not None else '')
        + '</section>'
        '<section class="panel js-only" id="distributions"><h2>Filtered event distributions</h2>'
        '<div class="chart-grid"><div><h3>Apparent Doppler · Hz</h3><p id="doppler-note"></p><div id="doppler-chart" class="chart"></div></div>'
        '<div><h3>Detection duration · seconds</h3><div id="duration-chart" class="chart"></div></div>'
        '<div><h3>Peak spectral SNR · dB</h3><div id="snr-chart" class="chart"></div></div>'
        '<div class="session-chart"><h3>Session comparison · filtered candidates</h3><div id="session-chart" class="chart"></div></div></div>'
        '<p>Session health counters below cover the whole session, not only this UTC day.</p></section>'
        '<section class="panel js-only"><h2>Descriptive highlights · filtered candidates</h2>'
        '<p>Strongest and longest are measured detector values; flags require review. None implies confirmation.</p><div id="highlights"></div></section>'
        '<section class="panel" id="explorer"><h2>Candidate explorer</h2><p>Unique IDs combine session and event. Spectrograms are optional report-package images.</p>'
        + table(["Candidate ID", "Session", "Version", "UTC start", "Duration s", "Peak SNR dB", "Doppler Hz", "Quality", "Classification"], event_rows, "static-events")
        + '<div class="js-only"><label class="mobile-sort">Sort candidates <select id="mobile-sort">'
        '<option value="utc_start:asc">UTC time</option><option value="peak_bin_snr_db:desc">Strongest first</option>'
        '<option value="duration_s:desc">Longest first</option><option value="doppler_peak_hz:asc">Doppler</option>'
        '<option value="candidate_id:asc">Candidate ID</option>'
        + ('<option value="auto_suggestion:asc">Automatic suggestion</option>' if suggestions is not None else '')
        + ('<option value="refined_suggestion:asc">v0.2 suggestion</option>' if refinement is not None else '')
        + ('<option value="v3_suggestion:asc">v0.3 suggestion</option>' if v3_view is not None else '')
        + '</select></label>'
        '<div class="table-wrap candidate-table"><table id="candidates"><thead><tr>'
        + "".join(f'<th scope="col"><button type="button" data-sort="{key}">{label}</button></th>' for key, label in [
            ("candidate_id", "Candidate ID"), ("session_id", "Session"), ("version", "Version"),
            ("utc_start", "UTC start"), ("duration_s", "Duration s"), ("peak_bin_snr_db", "SNR dB"),
            ("doppler_peak_hz", "Doppler Hz"), ("quality", "Quality"), ("classification", "Classification")])
        + ('<th scope="col"><button type="button" data-sort="auto_suggestion">Automatic suggestion</button></th>'
           if suggestions is not None else '')
        + ('<th scope="col"><button type="button" data-sort="refined_suggestion">v0.2 suggestion</button></th>'
           if refinement is not None else '')
        + ('<th scope="col"><button type="button" data-sort="v3_suggestion">v0.3 suggestion</button></th>'
           if v3_view is not None else '')
        + '<th scope="col">Spectrogram</th></tr></thead><tbody></tbody></table></div>'
        '<div id="candidate-cards" class="mobile-cards"></div>'
        '<div class="actions"><button type="button" id="export-reviews" disabled>Export manual reviews (CSV)</button>'
        '<button type="button" id="confirm-review-saved" disabled>Confirm draft CSV saved</button>'
        '<label>Import review drafts CSV <input id="import-reviews" type="file" accept=".csv,text/csv"></label></div>'
        '<p id="draft-status" role="status">No review drafts. Report totals use original classifications.</p>'
        '<p id="import-status" role="status"></p></div></section>'
        '<dialog id="viewer" aria-labelledby="viewer-title"><div class="viewer-toolbar"><div class="viewer-header"><h2 id="viewer-title">Candidate viewer</h2>'
        '<button type="button" id="viewer-close" aria-label="Close candidate viewer">Close</button></div>'
        '<p id="viewer-position"></p><div class="actions viewer-nav"><button type="button" id="viewer-prev">Previous candidate</button>'
        '<button type="button" id="viewer-next">Next candidate</button>'
        '<button type="button" id="viewer-next-pending">Next pending</button></div></div>'
        '<p id="viewer-details"></p><div id="spectrogram" role="status"></div>'
        + ('<section class="suggestion-detail" id="viewer-suggestion" aria-label="Automatic suggestion"></section>'
           if suggestions is not None else '')
        + ('<section class="suggestion-detail" id="viewer-refinement" aria-label="Classifier comparison"></section>'
           if refinement is not None else '')
        + ('<section class="suggestion-detail" id="viewer-v3" aria-label="v0.3 classifier comparison"></section>'
           if v3_view is not None else '')
        + '<div class="viewer-review"><label>Draft classification<select id="review-classification">'
        '<option>pending</option><option>meteor_probable</option><option>aircraft</option><option>carrier</option>'
        '<option>broadband_rfi</option><option>unknown</option></select></label>'
        '<label>Draft notes<textarea id="review-notes" rows="3"></textarea></label>'
        '<p id="review-original"></p><p>Drafts do not change original classifications or report-wide totals.</p></div></dialog>'
        '<section class="panel" id="health"><h2>Operational health and interruptions · whole session</h2>'
        + health_details
        + '</section><section class="panel" id="provenance"><details><summary>Analysis provenance</summary><pre>'
        + escape(json.dumps(provenance, indent=2, ensure_ascii=True))
        + f'</pre><p>Presentation SHA-256 (report_html.py): <code>{presentation_hash}</code></p>'
        + '</details></section><noscript><p class="notice">JavaScript is disabled. The unfiltered tables, warnings and provenance remain available above.</p></noscript>'
        + '</main><script type="application/json" id="report-data">' + payload
        + '</script><script type="application/json" id="presentation-data">' + presentation_data
        + '</script><script>' + JAVASCRIPT + '</script></body></html>'
    )


CSS = r"""
:root{color-scheme:light;--bg:#edf2f7;--panel:#fff;--text:#142639;--muted:#41556b;--border:#b8c8d6;--accent:#075b86;--accent2:#05755d;--warn:#7c4100;--warnbg:#fff0d6}
:root[data-theme="dark"]{color-scheme:dark;--bg:#101b28;--panel:#1b2b3c;--text:#ecf4fb;--muted:#c0d0df;--border:#62798f;--accent:#75cfff;--accent2:#73e0c0;--warn:#ffdc95;--warnbg:#493319}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}main{max-width:1500px;margin:auto;padding:clamp(1rem,3vw,2.4rem)}
header{display:flex;justify-content:space-between;align-items:start;gap:1rem}header p{margin:.25rem 0;color:var(--muted)}h1{font-size:clamp(1.7rem,4vw,2.7rem);line-height:1.1;margin:.3rem 0}h2{font-size:1.3rem;margin:0 0 .4rem}h3{font-size:1rem}p{margin:.5rem 0}.eyebrow{font-size:.75rem;letter-spacing:.14em;font-weight:700;color:var(--accent)}
.panel,.card{background:var(--panel);border:1px solid var(--border);border-radius:.7rem}.panel{padding:1.1rem;margin:1rem 0}.notice{background:var(--warnbg);color:var(--warn);padding:.8rem;border-left:4px solid var(--warn);border-radius:.3rem}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:.65rem}.card{padding:.8rem}.card span{display:block;color:var(--muted);font-size:.8rem}.card strong{display:block;font-size:1.3rem}
button,input,select,textarea{font:inherit;color:var(--text);background:var(--panel);border:1px solid var(--border);border-radius:.35rem;padding:.45rem;min-height:2.4rem}button{cursor:pointer}button:hover{border-color:var(--accent)}:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
.filters{display:grid;grid-template-columns:repeat(auto-fit,minmax(165px,1fr));gap:.7rem}.filters label{display:flex;flex-direction:column;font-size:.85rem;font-weight:600;gap:.2rem}.actions{display:flex;gap:.4rem;align-items:end;flex-wrap:wrap}
.chart-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,400px),1fr));gap:1rem}.session-chart{grid-column:1/-1}.chart{overflow-x:auto;min-height:3rem}.chart svg{display:block;width:100%;min-width:450px;max-height:300px}svg text{fill:var(--text);font-size:11px}svg .bar{fill:var(--accent)}svg .valid{fill:var(--accent2)}svg .missing{fill:var(--border)}svg .shade{fill:var(--border);opacity:.4}svg .warn{fill:var(--warn)}
.table-wrap{overflow:auto;max-width:100%;margin:.6rem 0}table{border-collapse:collapse;min-width:100%;font-size:.85rem}th,td{text-align:left;vertical-align:top;border-bottom:1px solid var(--border);padding:.5rem;overflow-wrap:anywhere}th{color:var(--muted);white-space:nowrap}th button{font-weight:700;min-height:0;border:0;padding:.1rem;text-align:left}pre{white-space:pre-wrap;overflow-wrap:anywhere}img{max-width:100%;height:auto}a{color:var(--accent)}details{border-bottom:1px solid var(--border);padding:.5rem}summary{cursor:pointer;font-weight:600}dialog{width:min(95vw,1100px);max-height:92vh;color:var(--text);background:var(--panel);border:1px solid var(--border);border-radius:.7rem}dialog::backdrop{background:#000a}.viewer-header{display:flex;align-items:center;justify-content:space-between;gap:1rem}.viewer-review{display:grid;gap:.5rem;margin:.7rem 0}.viewer-review label{display:grid;gap:.2rem}#spectrogram img{display:block;max-height:55vh;margin:auto}.js-only{display:none}.js .js-only{display:block}.js #static-events{display:none}
.suggestion-detail{padding:.75rem;border:1px solid var(--border);border-radius:.5rem;margin:.75rem 0}.suggestion-detail h3{margin:0}
:root[data-theme="dark"]{--bg:#0b1523;--panel:#17263a;--accent:#78d5ff;--accent2:#70e1d0}
body,main,.panel,.card,.chart-grid>*{min-width:0}body{overflow-wrap:anywhere}main{max-width:1600px}.panel{overflow:hidden}.card strong{font-size:clamp(1rem,2vw,1.3rem);overflow-wrap:anywhere}.cards{grid-template-columns:repeat(auto-fit,minmax(min(100%,150px),1fr))}
button,input,select,textarea{max-width:100%;min-width:0}button,select{min-height:2.75rem}button:disabled{opacity:.55;cursor:not-allowed}.actions{align-items:center}.actions label{min-width:0;overflow-wrap:anywhere}.hourly-toggle{margin:.5rem 0}.hourly-toggle input{min-height:0;width:1.2em;height:1.2em}
.chart{overflow:visible}.chart svg{width:100%;min-width:0;max-height:none}.mobile-cards,.mobile-sort{display:none}.viewer-toolbar{position:sticky;top:0;z-index:2;background:var(--panel);padding-bottom:.2rem}.viewer-header h2{min-width:0;overflow-wrap:anywhere}.viewer-nav{margin:.5rem 0}
nav{z-index:5;background:var(--panel);border:1px solid var(--border)}nav a{text-decoration:none;font-weight:650}nav a:hover{text-decoration:underline}.nav-brand{font-size:.75rem;letter-spacing:.1em;color:var(--muted);font-weight:700}
@media(min-width:801px){main{margin-left:13rem}nav{position:fixed;left:0;top:0;bottom:0;width:12rem;padding:1.5rem 1rem;display:flex;flex-direction:column;gap:1rem}nav a{padding:.5rem}}
@media(max-width:800px){main{padding:1rem 1rem 5.5rem}header{flex-direction:column}.panel{padding:.8rem}nav{position:fixed;bottom:0;left:0;right:0;display:flex;justify-content:space-around;gap:0;padding:.4rem .1rem max(.4rem,env(safe-area-inset-bottom))}nav a{text-align:center;font-size:.73rem;padding:.5rem .15rem;min-width:0;flex:1}.nav-brand{display:none}.js .candidate-table{display:none}.js .mobile-cards{display:grid;gap:.6rem;max-height:70vh;overflow-y:auto}.js .mobile-sort{display:grid;gap:.25rem;margin:.6rem 0}.candidate-card{border:1px solid var(--border);border-radius:.5rem;padding:.7rem;min-width:0}.candidate-card p{margin:.25rem 0}.candidate-card button{width:100%}dialog{position:fixed;inset:0;margin:0;width:100vw;max-width:100vw;height:100dvh;max-height:100dvh;border-radius:0}.viewer-nav button{flex:1}#spectrogram img{max-height:45vh}}
"""


JAVASCRIPT = r"""
(() => {
  "use strict";
  const data = JSON.parse(document.getElementById("report-data").textContent);
  const presentation = JSON.parse(document.getElementById("presentation-data").textContent);
  const events = Array.isArray(data.events) ? data.events : [];
  const suggestionData = presentation.suggestions || null;
  const autoRows = new Map(Object.entries(suggestionData ? suggestionData.rows : {}));
  const autoLabel = e => (autoRows.get(e.candidate_id) || {}).combined_suggestion || "not analyzed";
  const refinementData = suggestionData ? suggestionData.refinement || null : null;
  const refinedRows = new Map(Object.entries(refinementData ? refinementData.rows : {}));
  const refinedLabel = e => (refinedRows.get(e.candidate_id) || {}).v2_suggestion || "not compared";
  const refinementState = e => !refinedRows.has(e.candidate_id) ? "not compared" :
      refinedRows.get(e.candidate_id).changed === "yes" ? "changed" : "unchanged";
  const v3Data = suggestionData ? suggestionData.v3 || null : null;
  const v3Rows = new Map(Object.entries(v3Data ? v3Data.rows : {}));
  const v3Label = e => (v3Rows.get(e.candidate_id) || {}).v3_suggestion || "not compared";
  const v3State = e => !v3Rows.has(e.candidate_id) ? "not compared" :
      v3Rows.get(e.candidate_id).v3_changed === "yes" ? "changed" : "unchanged";
  const conflict = e => String((autoRows.get(e.candidate_id) || {}).combined_reason || "").startsWith("conflicting_");
  const sessions = Array.isArray(data.sessions) ? data.sessions : [];
  const hourly = Array.isArray(data.hourly) ? data.hourly : [];
  const bySession = new Map(sessions.map(s => [s.session_id, s]));
  const $ = id => document.getElementById(id);
  const value = v => v === null || v === undefined || v === "" ? "unavailable" : String(v);
  const number = v => { if (v === null || v === undefined || String(v).trim() === "") return null; const n = Number(v); return Number.isFinite(n) ? n : null; };
  const durationText = v => {
    const n=number(v);
    if(n===null || n<0 || n>1e12) return n===null ? "unavailable" : `${value(v)} s`;
    if(n<1) return `${(n*1000).toFixed(1)} ms (exact: ${value(v)} s)`;
    if(n<60) return `${n.toFixed(2)} s (exact: ${value(v)} s)`;
    const rounded=Math.round(n*1000)/1000, hours=Math.floor(rounded/3600), minutes=Math.floor((rounded%3600)/60), seconds=rounded-hours*3600-minutes*60;
    return `${hours} h ${minutes} min ${seconds.toFixed(3)} s (exact: ${value(v)} s)`;
  };
  const field = (event, key) => key === "v3_suggestion" ? v3Label(event) : key === "refined_suggestion" ? refinedLabel(event) : key === "auto_suggestion" ? autoLabel(event) : key === "version" ? value((bySession.get(event.session_id) || {}).detector_version) : value(event[key]);
  function optionList(id, values) {
    const select = $(id);
    [...new Set(values.map(value))].sort().forEach(v => {
      const option = document.createElement("option"); option.value = v; option.textContent = v; select.append(option);
    });
  }
  optionList("session", sessions.map(s => s.session_id));
  optionList("version", sessions.map(s => s.detector_version));
  optionList("quality", events.map(e => e.quality));
  optionList("classification", events.map(e => e.classification));
  if(suggestionData) optionList("auto-suggestion",[...suggestionData.labels,"not analyzed"]);
  if(refinementData) optionList("refined-suggestion",[...suggestionData.labels,"not compared"]);
  if(v3Data) optionList("v3-suggestion",[...suggestionData.labels,"not compared"]);
  const svgNS = "http://www.w3.org/2000/svg";
  function svgNode(name, attrs, text) {
    const n = document.createElementNS(svgNS, name);
    Object.entries(attrs).forEach(([k,v]) => n.setAttribute(k, String(v)));
    if (text !== undefined) n.textContent = text;
    return n;
  }
  function barChart(target, labels, values, unit, tooltips=labels) {
    const root = $(target); root.replaceChildren();
    if (!values.length) { root.textContent = "No numeric values available for the selected candidates."; return; }
    const width=Math.max(240,root.clientWidth || 320), cols=Math.max(2,Math.min(8,Math.floor((width-45)/65)));
    const rows=Math.ceil(labels.length/cols), height=rows*160+20, max = Math.max(1, ...values);
    const svg = svgNode("svg", {viewBox:`0 0 ${width} ${height}`, role:"img", "aria-label":`${unit}; candidate counts`});
    const column=(width-45)/cols;
    labels.forEach((label, i) => {
      const top=Math.floor(i/cols)*160, h=values[i]/max*90, x=38+(i%cols)*column;
      const rect = svgNode("rect", {x:x+3,y:top+110-h,width:Math.max(1,column-8),height:h,class:"bar",tabindex:0});
      rect.append(svgNode("title", {}, `${tooltips[i]} ${unit}: ${values[i]} candidates`)); svg.append(rect);
      const tick=String(label), short=tick.length>8?tick.slice(0,7)+"…":tick;
      const text=svgNode("text", {x:x+column/2,y:top+126,"text-anchor":"middle"}, short);
      if(short.length>6){text.setAttribute("textLength",String(column-8));text.setAttribute("lengthAdjust","spacingAndGlyphs");}
      text.append(svgNode("title",{},String(tooltips[i]))); svg.append(text);
      const count=values[i]>9999?Number(values[i]).toExponential(1):values[i];
      svg.append(svgNode("text", {x:x+column/2,y:top+Math.max(16,106-h),"text-anchor":"middle"}, count));
    });
    svg.append(svgNode("text", {x:width/2,y:height-3,"text-anchor":"middle"}, `${unit} · candidates`)); root.append(svg);
  }
  function hourlyChart() {
    const root=$("hour-chart"), width=Math.max(240,root.clientWidth || 320);
    const cols=Math.max(4,Math.min(12,Math.floor((width-35)/32))), height=Math.ceil(hourly.length/cols)*145+5;
    const svg = svgNode("svg", {viewBox:`0 0 ${width} ${height}`,role:"img","aria-label":"Report-wide hourly candidates and exposure; use table for exact values"});
    const maxCount=Math.max(1,...hourly.map(h => number(h.candidate_count) || 0)), col=(width-35)/cols;
    hourly.forEach((h,i) => {
      const top=Math.floor(i/cols)*145, x=30+(i%cols)*col, recorded = number(h.recorded_s), valid = number(h.valid_s), count = number(h.candidate_count);
      const missing = recorded === null || recorded <= 0;
      const group = svgNode("g",{tabindex:0});
      const detail = `${value(h.hour_utc)} · candidates: ${missing ? (count ? `${count} available; coverage unknown` : "no coverage / unknown") : value(count)} · recorded: ${value(recorded)} s · valid: ${value(valid)} s · 45 min: ${h.coverage_45min ? "met" : "not met"} · ${value(h.rate_status)}`;
      group.append(svgNode("title",{},detail));
      if (missing) {
        group.append(svgNode("rect",{x:x-3,y:top+10,width:26,height:66,class:"shade"}));
        group.append(svgNode("text",{x:x+10,y:top+50,"text-anchor":"middle"},"?"));
        if (count) group.append(svgNode("text",{x:x+10,y:top+85,"text-anchor":"middle"},value(count)));
      } else {
        group.append(svgNode("rect",{x,y:top+75-(count || 0)/maxCount*55,width:20,height:(count || 0)/maxCount*55,class:"bar"}));
        group.append(svgNode("text",{x:x+10,y:top+85,"text-anchor":"middle"},value(count)));
      }
      group.append(svgNode("rect",{x,y:top+92,width:9,height:Math.max(0,Math.min(22,(recorded || 0)/3600*22)),class:"missing"}));
      group.append(svgNode("rect",{x:x+11,y:top+92,width:9,height:Math.max(0,Math.min(22,(valid || 0)/3600*22)),class:"valid"}));
      if (!h.coverage_45min || (h.rate_status && h.rate_status !== "available")) group.append(svgNode("text",{x:x+10,y:top+125,"text-anchor":"middle",class:"warn"},"!"));
      group.append(svgNode("text",{x:x+10,y:top+142,"text-anchor":"middle"},String(i).padStart(2,"0"))); svg.append(group);
    });
    root.replaceChildren(svg);
    const legend=document.createElement("p"); legend.textContent="UTC hour · blue: candidates · grey/green: recorded/valid time · ?: no coverage · !: <45 min or rate withheld"; root.append(legend);
  }
  function numericBounds(event, eventKey, minId, maxId) {
    const n = number(event[eventKey]), min = number($(minId).value), max = maxId ? number($(maxId).value) : null;
    if (min === null && max === null) return true;
    return n !== null && (min === null || n >= min) && (max === null || n <= max);
  }
  function filtered() {
    const start = $("time-start").value, end = $("time-end").value;
    return events.filter(e => {
      const time = Date.parse(e.utc_start), date = new Date(time);
      const sec = Number.isFinite(time) ? date.getUTCHours()*3600+date.getUTCMinutes()*60+date.getUTCSeconds()+date.getUTCMilliseconds()/1000 : null;
      const seconds = t => { const p=t.split(":").map(Number); return p[0]*3600+p[1]*60+(p[2]||0); };
      return (!$("session").value || value(e.session_id) === $("session").value)
        && (!$("version").value || field(e,"version") === $("version").value)
        && (!$("quality").value || value(e.quality) === $("quality").value)
        && (!$("classification").value || value(e.classification) === $("classification").value)
        && (!$("review-queue").value || isPending(e))
        && (!suggestionData || !$("auto-suggestion").value || autoLabel(e) === $("auto-suggestion").value)
        && (!suggestionData || !$("evidence").value || conflict(e))
        && (!refinementData || !$("refined-suggestion").value || refinedLabel(e) === $("refined-suggestion").value)
        && (!refinementData || !$("refinement-state").value || refinementState(e) === $("refinement-state").value)
        && (!v3Data || !$("v3-suggestion").value || v3Label(e) === $("v3-suggestion").value)
        && (!v3Data || !$("v3-state").value || v3State(e) === $("v3-state").value)
        && (!start || (sec !== null && sec >= seconds(start)))
        && (!end || (sec !== null && sec < seconds(end)))
        && numericBounds(e,"duration_s","duration-min","duration-max")
        && numericBounds(e,"doppler_peak_hz","doppler-min","doppler-max")
        && numericBounds(e,"peak_bin_snr_db","snr-min",null)
        && (!$("search").value || ["candidate_id","session_id","version","utc_start","duration_s","peak_bin_snr_db","doppler_peak_hz","quality","classification"].some(k => field(e,k).toLowerCase().includes($("search").value.toLowerCase())));
    });
  }
  function histogram(list, key, cuts, unit, target) {
    const values = list.map(e => number(e[key])).filter(n => n !== null);
    const counts = Array(cuts.length+1).fill(0);
    values.forEach(n => { let i=0; while(i<cuts.length && n>=cuts[i]) i++; counts[i]++; });
    const labels = [`<${cuts[0]}`, ...cuts.slice(1).map((v,i)=>`${cuts[i]}–${v}`), `≥${cuts[cuts.length-1]}`];
    if (values.length) barChart(target,labels,counts,unit); else barChart(target,[],[],unit);
    const note=document.createElement("p"); note.textContent=`Missing or invalid: ${list.length-values.length}`; $(target).append(note);
  }
  function dopplerChart(list) {
    const nums = list.map(e => number(e.doppler_peak_hz)).filter(n => n !== null);
    const ids = [...new Set(list.map(e=>e.session_id))];
    const resolutions = ids.map(id => { const s=bySession.get(id)||{}, fs=number(s.sample_rate), n=number(s.fft_size); return fs && n && fs>0 && n>0 ? fs/n : null; });
    const compatible = ids.length <= 1 || ((data.totals||{}).compatibility_status === "compatible");
    const resolution = resolutions.length && resolutions.every(r=>r!==null && Math.abs(r-resolutions[0])<1e-9) && compatible ? resolutions[0] : null;
    if (resolution && nums.length) {
      const groups = new Map(); nums.forEach(n=>groups.set(n,(groups.get(n)||0)+1));
      const keys=[...groups.keys()].sort((a,b)=>a-b);
      if (keys.length <= 30) {
        $("doppler-note").textContent=`Recorded FFT bin spacing: ${resolution.toFixed(5)} Hz; grouped by recorded rounded peak values. Missing: ${list.length-nums.length}.`;
        barChart("doppler-chart",keys.map(k=>String(k)),keys.map(k=>groups.get(k)),"Hz (recorded peaks)"); return;
      }
    }
    $("doppler-note").textContent=resolution ? "Too many occupied FFT bins; broad display bins used." : "Resolution missing or mixed/incompatible; broad display bins, not FFT bins.";
    histogram(list,"doppler_peak_hz",[-1000,-250,0,250,1000],"Hz","doppler-chart");
  }
  function sessionChart(list) {
    const labels=sessions.map((s,i)=>`S${i+1}`), counts=sessions.map(s=>list.filter(e=>e.session_id===s.session_id).length);
    const full=sessions.map(s=>`${value(s.session_id)} (${value(s.detector_version)})`);
    barChart("session-chart",labels,counts,"Session / version",full);
  }
  let sortKey="utc_start", descending=false, shown=[];
  const drafts = new Map(), imported = new Set(), unsaved = new Set();
  const isPending = e => ((drafts.get(e.candidate_id) || {}).classification || e.classification || "pending") === "pending";
  const validClasses = new Set(["pending","meteor_probable","aircraft","carrier","broadband_rfi","unknown"]);
  const byCandidate = new Map(events.map(e => [e.candidate_id,e]));
  let lastExport=null, viewerIndex = -1, viewerTrigger = null;
  const storageKey=`meteor-graves-review-v1:${location.pathname.replace(/\/snapshots\/[^/]+\/\d{4}-\d\d-\d\d\/report\.html$/, "/").replace(/\/archive\/\d{4}-\d\d-\d\d\/report\.html$/, "/").replace(/\/\d{4}-\d\d-\d\d\/report\.html$/, "/")}:${value(data.date_utc)}`;
  let storageWarning="";
  const viewer = $("viewer");
  function persistDrafts() {
    if(storageWarning)return;
    try {
      sessionStorage.setItem(storageKey,JSON.stringify({version:1,entries:[...drafts.values()],imported:[...imported],unsaved:[...unsaved]}));
    } catch(error) {
      storageWarning="Browser draft recovery is unavailable; export your drafts before leaving.";
    }
  }
  function restoreDrafts() {
    try {
      const text=sessionStorage.getItem(storageKey); if(text===null)return;
      const saved=JSON.parse(text);
      if(!saved || saved.version!==1 || !Array.isArray(saved.entries) || !Array.isArray(saved.imported) || !Array.isArray(saved.unsaved))throw new Error("invalid saved draft data");
      const recovered=new Map();
      for(const row of saved.entries) {
        if(!row || typeof row.session_id!=="string" || typeof row.event_id!=="string" ||
           row.candidate_id!==`${row.session_id}/${row.event_id}` || !validClasses.has(row.classification) ||
           typeof row.notes!=="string" || !validReviewTime(row.reviewed_utc) || recovered.has(row.candidate_id)) throw new Error("invalid saved draft");
        const event=byCandidate.get(row.candidate_id);
        if(event && (event.session_id!==row.session_id || event.event_id!==row.event_id))throw new Error("saved candidate identity mismatch");
        recovered.set(row.candidate_id,row);
      }
      if([...saved.imported,...saved.unsaved].some(id=>!recovered.has(id)))throw new Error("invalid saved draft state");
      recovered.forEach((row,id)=>drafts.set(id,row));
      saved.imported.forEach(id=>imported.add(id)); saved.unsaved.forEach(id=>unsaved.add(id));
    } catch(error) {
      storageWarning="Browser draft recovery failed; existing stored data was not overwritten. Export drafts and investigate browser storage.";
    }
  }
  function draftStatus() {
    $("export-reviews").disabled=drafts.size===0;
    $("confirm-review-saved").disabled=lastExport===null;
    const absent=[...drafts.keys()].filter(id=>!byCandidate.has(id)).length;
    $("draft-status").textContent = `${drafts.size} review draft(s) ready for export; ${imported.size} imported; ${unsaved.size} with unsaved changes. ${absent?`${absent} draft(s) are absent from this report but retained for export. `:""}${storageWarning || "Drafts are temporarily recoverable in this tab; export them for durable storage."} Report totals use original classifications.`;
  }
  function makeCell(row,text) { const td=document.createElement("td"); td.textContent=value(text); row.append(td); }
  function showSpectrum(event) {
    const box=$("spectrogram"); box.replaceChildren();
    const label=document.createElement("p"); label.textContent=`Spectrogram for ${value(event.candidate_id)}: loading packaged image…`; box.append(label);
    if (Array.isArray(presentation.unavailable) && presentation.unavailable.includes(event.candidate_id)) { label.textContent="Spectrogram unavailable: generation failed for this report."; return; }
    const safe = s => typeof s === "string" && /^[A-Za-z0-9_-][A-Za-z0-9_.-]*$/.test(s)
      && !s.endsWith(".") && !/^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])$/i.test(s.split(".")[0]);
    if (!safe(event.session_id) || !safe(event.event_id)) { label.textContent="Spectrogram unavailable: unsupported session or event ID."; return; }
    const img=document.createElement("img"); img.alt=`Candidate spectrogram for ${event.session_id}/${event.event_id}`;
    img.onload=()=>{label.textContent=`Packaged spectrogram: ${event.session_id}/${event.event_id}`;};
    img.onerror=()=>{img.remove(); label.textContent=`Spectrogram unavailable in this report package for ${event.session_id}/${event.event_id}.`;};
    img.src=`spectrograms/${encodeURIComponent(event.session_id)}/${encodeURIComponent(event.event_id)}.png`; box.append(img);
  }
  function nextPending() { return shown.findIndex((e,i)=> i>viewerIndex && isPending(e)); }
  function showSuggestion(event) {
    if(!suggestionData)return;
    const box=$("viewer-suggestion"), row=autoRows.get(event.candidate_id);
    box.replaceChildren();
    const heading=document.createElement("h3"); heading.textContent="Experimental automatic suggestion"; box.append(heading);
    const add=(text)=>{const p=document.createElement("p");p.textContent=text;box.append(p);};
    if(!row){add("Not analyzed: no verified combined run supplied.");return;}
    add(row.combined_suggestion+" · "+row.combined_reason);
    add("Morphology: "+row.morphology_suggestion+" · "+row.morphology_reason);
    add("Continuous context: "+row.context_suggestion+" · "+row.context_reason);
    add("Clean context coverage: before "+(Number(row.pre_coverage)*100).toFixed(1)+"% · after "+(Number(row.post_coverage)*100).toFixed(1)+"%");
    if(row.nearby_candidate_ids)add("Nearby candidate IDs (not merged): "+row.nearby_candidate_ids);
    const run=suggestionData.runs[event.session_id];
    add("Classifier v"+run.combined_version+" · executed "+run.executed_utc+" · review required. See classifier provenance for hashes.");
  }
  function showRefinement(event) {
    if(!refinementData)return;
    const box=$("viewer-refinement"), r=refinedRows.get(event.candidate_id);
    box.replaceChildren();
    const h=document.createElement("h3");h.textContent="Experimental v0.1 / v0.2 comparison";box.append(h);
    const add=t=>{const p=document.createElement("p");p.textContent=t;box.append(p);};
    if(!r){add("Not compared: no verified refinement supplied.");return;}
    add("v0.1: "+r.v1_suggestion+" · v0.2: "+r.v2_suggestion+" · "+refinementState(event));
    add("Reason: "+r.v2_reason);
    add("Near-peak excess: "+value(r.near_peak_db)+" dB · Late-event median: "+value(r.late_event_median_db)
        +" dB · Post-end median: "+value(r.post_end_median_db)+" dB · Event frames: "+value(r.event_frames));
    add("Same logged frequency in session (including this candidate): "+value(r.same_bin_session_count)
        +" · Other nearby candidates (±60 s, ±2 bins): "+value(r.nearby_frequency_count_60s));
    add("Independent review required. Frequency recurrence is descriptive, not an automatic rejection.");
  }
  function showV3(event) {
    if(!v3Data)return;
    const box=$("viewer-v3"), r=v3Rows.get(event.candidate_id);
    box.replaceChildren();
    const h=document.createElement("h3");h.textContent="Experimental v0.3 width refinement";box.append(h);
    const add=t=>{const p=document.createElement("p");p.textContent=t;box.append(p);};
    if(!r){add("Not compared: no verified v0.3 run supplied.");return;}
    add("v0.2: "+r.v2_suggestion+" · v0.3: "+r.v3_suggestion+" · "+v3State(event));
    add("Reason: "+r.v3_reason);
    add("Total strong bins: "+value(r.median_strong_bins)+" · Local component bins: "+value(r.component_median_bins)
        +" · Width gate: "+value(r.gate_local_component_width));
    add("Local peak excess: "+value(r.near_peak_db)+" dB · Active component frames: "+value(r.component_active_frames));
    add("Independent review required; no manual classification is assigned.");
  }
  function showViewer(index) {
    if (index < 0 || index >= shown.length) return;
    viewerIndex=index;
    const event=shown[index], draft=drafts.get(event.candidate_id);
    $("viewer-title").textContent=`Candidate ${value(event.candidate_id)}`;
    $("viewer-position").textContent=`${index+1} / ${shown.length} · Session ${value(event.session_id)}`;
    const time=Date.parse(event.utc_start);
    $("viewer-details").textContent=`UTC: ${Number.isFinite(time)?new Date(time).toISOString():"unavailable"} · Duration: ${durationText(event.duration_s)} · Peak spectral SNR: ${value(event.peak_bin_snr_db)} dB · Apparent Doppler: ${value(event.doppler_peak_hz)} Hz`;
    $("review-original").textContent=`Original report classification: ${value(event.classification)}. ${draft?"Draft decision is separate.":"No draft decision yet."}`;
    $("review-classification").value=draft ? draft.classification : (validClasses.has(event.classification) ? event.classification : "pending");
    $("review-notes").value=draft ? draft.notes : "";
    $("viewer-prev").disabled=index===0; $("viewer-next").disabled=index===shown.length-1;
    $("viewer-next-pending").disabled=nextPending()<0;
    showSuggestion(event);
    showRefinement(event);
    showV3(event);
    showSpectrum(event);
  }
  function openViewer(event, trigger) {
    viewerTrigger=trigger;
    showViewer(shown.indexOf(event));
    viewer.showModal();
    $("viewer-close").focus();
  }
  function saveDraft() {
    const event=shown[viewerIndex], classification=$("review-classification").value;
    if (!event || !validClasses.has(classification)) return;
    drafts.set(event.candidate_id,{session_id:event.session_id,event_id:event.event_id,candidate_id:event.candidate_id,
      classification,notes:$("review-notes").value,reviewed_utc:new Date().toISOString()});
    unsaved.add(event.candidate_id); persistDrafts(); draftStatus(); $("review-original").textContent=`Original report classification: ${value(event.classification)}. Draft decision is separate and not yet exported.`;
  }
  $("review-classification").addEventListener("change",saveDraft);
  $("review-notes").addEventListener("input",saveDraft);
  $("viewer-close").addEventListener("click",()=>viewer.close());
  $("viewer-prev").addEventListener("click",()=>showViewer(viewerIndex-1));
  $("viewer-next").addEventListener("click",()=>showViewer(viewerIndex+1));
  $("viewer-next-pending").addEventListener("click",()=>showViewer(nextPending()));
  viewer.addEventListener("keydown",event=>{
    if (event.key==="Escape") { event.preventDefault(); viewer.close(); return; }
    if (["INPUT","TEXTAREA","SELECT"].includes(event.target.tagName)) return;
    if (event.key==="ArrowLeft") { event.preventDefault(); showViewer(viewerIndex-1); }
    if (event.key==="ArrowRight") { event.preventDefault(); showViewer(viewerIndex+1); }
  });
  function focusCandidate(id) {
    const button=[...document.querySelectorAll("[data-candidate]")].find(b=>b.dataset.candidate===id && b.getClientRects().length);
    if(button)button.focus();
  }
  viewer.addEventListener("close",()=>{update(); if (viewerTrigger && viewerTrigger.isConnected) viewerTrigger.focus(); else focusCandidate(viewer.dataset.origin);});
  window.addEventListener("beforeunload",event=>{if(unsaved.size){event.preventDefault();event.returnValue="";}});
  function renderTable(list) {
    const tbody=$("candidates").querySelector("tbody"), cards=$("candidate-cards"); tbody.replaceChildren(); cards.replaceChildren();
    const numericKeys=["duration_s","peak_bin_snr_db","doppler_peak_hz"];
    shown=[...list].sort((a,b)=>{
      if(sortKey==="utc_start"){const x=Date.parse(a.utc_start),y=Date.parse(b.utc_start);if(!Number.isFinite(x)||!Number.isFinite(y))return Number.isFinite(x)?-1:Number.isFinite(y)?1:0;return (x-y)*(descending?-1:1);}
      if(numericKeys.includes(sortKey)){const x=number(a[sortKey]),y=number(b[sortKey]);if(x===null||y===null)return x===y?0:x===null?1:-1;return (x-y)*(descending?-1:1);}
      return field(a,sortKey).localeCompare(field(b,sortKey),undefined,{numeric:true})*(descending?-1:1);
    });
    shown.forEach(e=>{
      const row=document.createElement("tr");
      ["candidate_id","session_id","version","utc_start","duration_s","peak_bin_snr_db","doppler_peak_hz","quality","classification"].forEach(k=>makeCell(row,k==="utc_start" && Number.isFinite(Date.parse(e[k])) ? new Date(e[k]).toISOString() : k==="classification" && drafts.has(e.candidate_id) ? `${field(e,k)} (draft: ${drafts.get(e.candidate_id).classification})` : field(e,k)));
      if(suggestionData)makeCell(row,autoLabel(e)+(conflict(e)?" (conflict)":""));
      if(refinementData)makeCell(row,refinedLabel(e)+(refinementState(e)==="changed"?" (changed)":""));
      if(v3Data)makeCell(row,v3Label(e)+(v3State(e)==="changed"?" (changed)":""));
      const td=document.createElement("td"), button=document.createElement("button"); button.type="button"; button.textContent="View"; button.dataset.candidate=e.candidate_id; button.setAttribute("aria-label",`View spectrogram for ${value(e.candidate_id)}`); button.onclick=()=>{viewer.dataset.origin=e.candidate_id;openViewer(e,button);}; td.append(button); row.append(td); tbody.append(row);
      const card=document.createElement("article"); card.className="candidate-card";
      const title=document.createElement("strong"); title.textContent=value(e.event_id); title.title=value(e.candidate_id); card.append(title);
      const session=document.createElement("p"); const sid=value(e.session_id); session.textContent=`Session: ${sid.length>22?sid.slice(0,19)+"…":sid}`; session.title=sid; card.append(session);
      const details=document.createElement("p"); const time=Date.parse(e.utc_start);
      details.textContent=`${Number.isFinite(time)?new Date(time).toISOString():"unavailable"} · ${durationText(e.duration_s)} · ${value(e.peak_bin_snr_db)} dB · ${value(e.doppler_peak_hz)} Hz`; card.append(details);
      const quality=document.createElement("p"); quality.textContent=`${value(e.quality)} · ${value(e.classification)}${drafts.has(e.candidate_id)?` (draft: ${drafts.get(e.candidate_id).classification})`:""}`; card.append(quality);
      if(suggestionData){const hint=document.createElement("p");hint.textContent="Automatic: "+autoLabel(e)+(conflict(e)?" (conflict)":"");card.append(hint);}
      if(refinementData){const hint=document.createElement("p");hint.textContent="v0.2: "+refinedLabel(e)+" · "+refinementState(e);card.append(hint);}
      if(v3Data){const hint=document.createElement("p");hint.textContent="v0.3: "+v3Label(e)+" · "+v3State(e);card.append(hint);}
      const open=document.createElement("button"); open.type="button"; open.textContent="View candidate"; open.dataset.candidate=e.candidate_id; open.setAttribute("aria-label",`View spectrogram for ${value(e.candidate_id)}`); open.onclick=()=>{viewer.dataset.origin=e.candidate_id;openViewer(e,open);}; card.append(open); cards.append(card);
    });
  }
  function highlights(list) {
    const box=$("highlights"); box.replaceChildren();
    [["Highest peak SNR","peak_bin_snr_db"],["Longest detection","duration_s"]].forEach(([label,key])=>{
      const ordered=list.filter(e=>number(e[key])!==null).sort((a,b)=>number(b[key])-number(a[key])).slice(0,3);
      const p=document.createElement("p"); p.textContent=`${label}: ${ordered.length?ordered.map(e=>`${value(e.candidate_id)} (${value(e[key])})`).join(", "):"unavailable"}`; box.append(p);
    });
    const flagged=list.filter(e=>e.quality && e.quality!=="candidate");
    const p=document.createElement("p"); p.textContent=`Flagged: ${flagged.length?flagged.map(e=>value(e.candidate_id)).join(", "):"none among available selected records"}`; box.append(p);
  }
  function update() {
    const focusedCandidate=document.activeElement.dataset.candidate;
    const pairs=[["duration-min","duration-max"],["doppler-min","doppler-max"]];
    const bad=pairs.some(([a,b])=>number($(a).value)!==null && number($(b).value)!==null && number($(a).value)>number($(b).value)) || ($("time-start").value && $("time-end").value && $("time-start").value >= $("time-end").value);
    $("filter-error").hidden=!bad; $("filter-error").textContent=bad?"Invalid range: minimum/start must precede maximum/end. UTC end is exclusive.":"";
    const list=bad?[]:filtered(); $("filtered-count").textContent=`${list.length} filtered candidate(s) of ${events.length} available records. Filtered counts are not normalized rates.`;
    if(suggestionData){
      const labels=[...suggestionData.labels,"not analyzed"];
      const tally=labels.map(label=>label+": "+list.filter(e=>autoLabel(e)===label).length);
      $("filtered-suggestions").textContent="Filtered automatic suggestions: "+tally.join(" · ")+" · conflicts: "+list.filter(conflict).length;
    }
    if(refinementData) $("filtered-refinement").textContent="Filtered comparison: "+["changed","unchanged","not compared"].map(state=>state+": "+list.filter(e=>refinementState(e)===state).length).join(" · ");
    if(v3Data) $("filtered-v3").textContent="Filtered v0.3 comparison: "+["changed","unchanged","not compared"].map(state=>state+": "+list.filter(e=>v3State(e)===state).length).join(" · ");
    renderTable(list); dopplerChart(list); histogram(list,"duration_s",[0.1,0.5,1,10],"seconds","duration-chart"); histogram(list,"peak_bin_snr_db",[13,20,30,40],"dB","snr-chart"); sessionChart(list); highlights(list);
    if(focusedCandidate && !viewer.open)focusCandidate(focusedCandidate);
  }
  $("filters").addEventListener("input",update); $("filters").addEventListener("change",update);
  $("filters").addEventListener("reset",()=>setTimeout(update,0));
  document.querySelectorAll("[data-sort]").forEach(b=>b.addEventListener("click",()=>{const key=b.dataset.sort; descending=sortKey===key?!descending:false;sortKey=key;update();}));
  $("mobile-sort").addEventListener("change",()=>{const [key,order]=$("mobile-sort").value.split(":");sortKey=key;descending=order==="desc";update();});
  $("hide-empty-hours").addEventListener("change",()=>{[...$("hourly-table").tBodies[0].rows].forEach((row,i)=>{row.hidden=$("hide-empty-hours").checked && !(number((hourly[i]||{}).recorded_s)>0);});});
  $("export").addEventListener("click",()=>{
    const keys=["candidate_id","session_id","version","utc_start","duration_s","peak_bin_snr_db","doppler_peak_hz","quality","classification"];
    const csvCell=(v,numeric=false)=>{let s=value(v); if(!(numeric && number(s)!==null) && /^[\s]*[=+\-@]/.test(s))s="'"+s; return '"'+s.replace(/"/g,'""')+'"';};
    const csv=[keys.map(k=>csvCell(k)).join(","),...shown.map(e=>keys.map(k=>csvCell(k==="utc_start" && Number.isFinite(Date.parse(e[k])) ? new Date(e[k]).toISOString() : field(e,k),["duration_s","peak_bin_snr_db","doppler_peak_hz"].includes(k))).join(","))].join("\r\n")+"\r\n";
    const url=URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8"})); const a=document.createElement("a");a.href=url;a.download="filtered-candidates.csv";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  });
  const reviewKeys=["session_id","event_id","candidate_id","classification","notes","reviewed_utc"];
  function reviewCell(value) {
    let s=String(value ?? "");
    if (/^'/.test(s) || /^[\s]*[=+\-@]/.test(s) || /^[\t\r\n]/.test(s)) s="'"+s;
    return '"'+s.replace(/"/g,'""')+'"';
  }
  function unescapeReviewCell(s) {
    return /^'('|\s*[=+\-@]|[\t\r\n])/.test(s) ? s.slice(1) : s;
  }
  function validReviewTime(s) {
    const m=/^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)(?:\.\d+)?(Z|[+-](\d\d):(\d\d))$/.exec(s);
    if(!m || !Number.isFinite(Date.parse(s))) return false;
    const year=Number(m[1]), month=Number(m[2]), day=Number(m[3]);
    const date=new Date(0); date.setUTCFullYear(year,month-1,day);
    return date.getUTCFullYear()===year && date.getUTCMonth()===month-1 && date.getUTCDate()===day
      && Number(m[4])<24 && Number(m[5])<60 && Number(m[6])<60
      && (m[7]==="Z" || (Number(m[8])<24 && Number(m[9])<60));
  }
  function parseCSV(text) {
    const rows=[]; let row=[], cell="", quoted=false, afterQuote=false;
    text=text.replace(/^\uFEFF/,"");
    for(let i=0;i<text.length;i++) {
      const c=text[i];
      if(quoted) {
        if(c==='"' && text[i+1]==='"'){cell+='"';i++;}
        else if(c==='"'){quoted=false;afterQuote=true;}
        else cell+=c;
      } else if(c===',' || c==='\n' || c==='\r') {
        row.push(cell);cell="";afterQuote=false;
        if(c!==','){rows.push(row);row=[];if(c==='\r' && text[i+1]==='\n')i++;}
      } else if(c==='"' && cell==="" && !afterQuote) quoted=true;
      else if(c==='"' || afterQuote) throw new Error("Invalid CSV quoting.");
      else cell+=c;
    }
    if(quoted) throw new Error("Incomplete CSV quoted field.");
    if(cell!=="" || row.length || afterQuote){row.push(cell);rows.push(row);}
    return rows;
  }
  $("export-reviews").addEventListener("click",()=>{
    if(!drafts.size)return;
    const csv=[reviewKeys.map(reviewCell).join(","),...[...drafts.values()].map(row=>reviewKeys.map(k=>reviewCell(row[k])).join(","))].join("\r\n")+"\r\n";
    const url=URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8"}));
    const a=document.createElement("a");a.href=url;a.download="review-drafts.csv";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
    lastExport=new Map([...drafts].map(([id,row])=>[id,JSON.stringify(row)]));draftStatus();
    $("import-status").textContent="CSV export initiated. Verify the download, then confirm that it was saved.";
  });
  $("confirm-review-saved").addEventListener("click",()=>{
    if(!lastExport)return;
    lastExport.forEach((snapshot,id)=>{if(drafts.has(id) && JSON.stringify(drafts.get(id))===snapshot)unsaved.delete(id);});
    lastExport=null;persistDrafts();draftStatus();$("import-status").textContent=unsaved.size?"Export confirmed; later edits still need export.":"Draft export marked saved by reviewer.";
  });
  $("import-reviews").addEventListener("change",async event=>{
    const input=event.target, file=input.files[0]; if(!file)return;
    try {
      const rows=parseCSV(await file.text());
      if(rows.length && rows[0].includes("candidate_id") && rows[0].includes("utc_start")) throw new Error("This is candidate data, not a manual review CSV.");
      if(!rows.length || rows[0].length!==reviewKeys.length || rows[0].some((v,i)=>v!==reviewKeys[i])) throw new Error("Expected review draft CSV header.");
      const incoming=new Map(), conflicts=[];
      for(const row of rows.slice(1)) {
        if(row.length!==reviewKeys.length) throw new Error("Invalid review CSV row length.");
        const entry=Object.fromEntries(reviewKeys.map((k,i)=>[k,unescapeReviewCell(row[i])]));
        const original=byCandidate.get(entry.candidate_id);
        if(!original || original.session_id!==entry.session_id || original.event_id!==entry.event_id) throw new Error(`Unknown or mismatched candidate: ${entry.candidate_id}`);
        if(!validClasses.has(entry.classification)) throw new Error(`Invalid classification for ${entry.candidate_id}.`);
        if(!validReviewTime(entry.reviewed_utc)) throw new Error(`Invalid review UTC for ${entry.candidate_id}.`);
        if(incoming.has(entry.candidate_id)) throw new Error(`Duplicate review for ${entry.candidate_id}.`);
        const previous=drafts.get(entry.candidate_id);
        if((previous && (previous.classification!==entry.classification || previous.notes!==entry.notes)) ||
           (!previous && original.classification && original.classification!=="pending" && original.classification!==entry.classification)) conflicts.push(entry.candidate_id);
        incoming.set(entry.candidate_id,entry);
      }
      if(conflicts.length && !window.confirm(`Import conflicts with existing decisions for ${conflicts.join(", ")}. Replace these drafts? Original observations will not change.`)) {
        $("import-status").textContent="Import cancelled; no decisions changed."; return;
      }
      incoming.forEach((entry,id)=>{drafts.set(id,entry);imported.add(id);unsaved.delete(id);});
      persistDrafts(); draftStatus(); update(); $("import-status").textContent=`Imported ${incoming.size} draft decision(s). Original observations were not changed.`;
    } catch(error) { $("import-status").textContent=`Import rejected; no decisions changed: ${error.message}`; }
    finally { input.value=""; }
  });
  $("theme").addEventListener("click",()=>{const root=document.documentElement;root.dataset.theme=root.dataset.theme==="dark"?"light":"dark";});
  async function publicationStatus() {
    const match=/^\/snapshots\/(s-[0-9a-f]{32})\/\d{4}-\d\d-\d\d\/report\.html$/.exec(location.pathname);
    if(!match || !["http:","https:"].includes(location.protocol))return;
    try {
      const response=await fetch("/latest.json",{cache:"no-store"});
      if(!response.ok)throw new Error(`HTTP ${response.status}`);
      const latest=await response.json();
      if(typeof latest.snapshot!=="string" || !/^s-[0-9a-f]{32}$/.test(latest.snapshot))throw new Error("invalid publication");
      if(latest.snapshot!==match[1]) {
        const link=document.createElement("a");
        link.href=`/latest/${encodeURIComponent(data.date_utc)}/report.html`;
        link.textContent="Open latest report snapshot";
        $("latest-status").replaceChildren("A newer snapshot is available. ",link);
      } else $("latest-status").textContent="This is the latest published snapshot.";
    } catch(error) {
      $("latest-status").textContent=`Latest publication check unavailable: ${error.message}`;
    }
    try {
      const response=await fetch("/status.json",{cache:"no-store"});
      if(!response.ok)throw new Error(`HTTP ${response.status}`);
      const state=await response.json(), generation=state.report_generation||{}, copy=state.copied_session||{};
      const freshness=(stamp,threshold)=>{
        const age=Date.now()-Date.parse(stamp);
        return !Number.isFinite(age) || age<0 || !(number(threshold)>0) ? "unknown" : age>threshold*1000?"stale":"recent";
      };
      $("generation-status").textContent=`Report generation: ${value(generation.status)} · completed ${value(generation.completed_utc)} · freshness ${freshness(generation.completed_utc,generation.stale_after_s)}.`;
      const latest=copy.latest_session||{};
      $("copy-status").textContent=`Copied-session status: checked ${value(copy.generated_utc)} · latest health ${value(latest.latest_health_utc)} · freshness ${freshness(latest.latest_health_utc,copy.stale_after_s)}. This is not live telemetry.`;
      $("live-status").textContent=`Live acquisition: ${value((state.live_acquisition||{}).status)} · timestamp ${value((state.live_acquisition||{}).timestamp_utc)} · freshness ${value((state.live_acquisition||{}).freshness)}.`;
    } catch(error) {
      $("generation-status").textContent=`Current report-generation status unavailable: ${error.message}`;
      $("copy-status").textContent="Copied-session status unavailable; this is not live telemetry.";
    }
  }
  document.documentElement.classList.add("js"); restoreDrafts(); draftStatus(); hourlyChart(); update();
  publicationStatus();
  async function liveMonitorLink() {
    if(!["http:","https:"].includes(location.protocol))return;
    try {
      const response=await fetch("/live-status.json",{cache:"no-store"});
      if(!response.ok)return;
      const sample=await response.json();
      if(sample.schema_version!==1)return;
      const link=document.createElement("a");
      link.href="/live.html"; link.textContent="Open independent station monitor";
      $("live-monitor-link").replaceChildren(link);
      $("live-monitor-link").hidden=false;
    } catch(error) { /* Optional endpoint unavailable. */ }
  }
  liveMonitorLink();
  let resizeTimer; window.addEventListener("resize",()=>{clearTimeout(resizeTimer);resizeTimer=setTimeout(()=>{hourlyChart();update();},100);});
})();
"""
