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
    return f"{int(hours)} h {int(minutes)} min {seconds:.3f} s (exact: {value} s)"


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
        f'<article class="card"><span>{escape(label)}</span><strong>{escape(value)}</strong></article>'
        for label, value in cards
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
    health_details = "".join(
        f'<details><summary>{escape(s.get("session_id"))} · version {escape(s.get("detector_version"))}</summary>'
        f'<h3>Health and interruptions</h3><pre>{escape(json.dumps(s.get("health"), indent=2, ensure_ascii=True))}</pre>'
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
        '<nav aria-label="Report sections"><a href="#overview">Overview</a><a href="#warnings">Warnings</a>'
        '<a href="#hourly">Hourly activity</a><a href="#filters-section">Filters</a><a href="#distributions">Charts</a>'
        '<a href="#explorer">Candidates</a><a href="#health">Health</a><a href="#provenance">Provenance</a></nav>'
        '<p class="notice"><strong>Raw candidates are not confirmed meteors.</strong> Probable echoes are manual assessments. Counts and coverage use available records only and may be incomplete.</p>'
        '<h2 id="overview">Report-wide overview</h2><p>Unfiltered totals; exposure percentages describe archived coverage, not sensitivity. Missing time is unknown.</p>'
        f'<div class="cards">{cards_html}</div>'
        '<section class="panel" id="warnings"><h2>Scientific warnings and incomplete data</h2>'
        f'<ul>{warnings}</ul><h3>Limitations</h3><ul>{limitations}</ul></section>'
        '<section class="panel" id="hourly"><h2>Hourly activity · report-wide, unfiltered</h2>'
        '<p>Counts, recorded and valid exposure, 45-minute criterion and validated rates are not affected by filters. No coverage is not a zero detection.</p>'
        '<div id="hour-chart" class="chart js-only" aria-label="Hourly counts and coverage"></div>'
        + table(["UTC hour", "Raw candidates", "Recorded s", "Valid s", "45 min", "Raw / valid hour", "Rate status", "Compatibility"], hourly_rows, "hourly-table")
        + '</section><section class="panel js-only" id="filters-section"><h2>Filter candidates</h2>'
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
        '<label>Search<input id="search" type="search" placeholder="Candidate or session"></label>'
        '<div class="actions"><button type="reset">Reset filters</button><button type="button" id="export">Export filtered CSV</button></div></form>'
        '<p id="filtered-count" role="status"></p><p id="filter-error" class="notice" role="alert" hidden></p></section>'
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
        + '<div class="js-only"><p>Use column headers to sort. Filtered export is separate from original events.csv.</p>'
        '<div class="table-wrap"><table id="candidates"><thead><tr>'
        + "".join(f'<th scope="col"><button type="button" data-sort="{key}">{label}</button></th>' for key, label in [
            ("candidate_id", "Candidate ID"), ("session_id", "Session"), ("version", "Version"),
            ("utc_start", "UTC start"), ("duration_s", "Duration s"), ("peak_bin_snr_db", "SNR dB"),
            ("doppler_peak_hz", "Doppler Hz"), ("quality", "Quality"), ("classification", "Classification")])
        + '<th scope="col">Spectrogram</th></tr></thead><tbody></tbody></table></div>'
        '<div class="actions"><button type="button" id="export-reviews">Export review drafts CSV</button>'
        '<button type="button" id="confirm-review-saved">Confirm draft CSV saved</button>'
        '<label>Import review drafts CSV <input id="import-reviews" type="file" accept=".csv,text/csv"></label></div>'
        '<p id="draft-status" role="status">No review drafts. Report totals use original classifications.</p>'
        '<p id="import-status" role="status"></p></div></section>'
        '<dialog id="viewer" aria-labelledby="viewer-title"><div class="viewer-header"><h2 id="viewer-title">Candidate viewer</h2>'
        '<button type="button" id="viewer-close" aria-label="Close candidate viewer">Close</button></div>'
        '<p id="viewer-position"></p><p id="viewer-details"></p><div id="spectrogram" role="status"></div>'
        '<div class="viewer-review"><label>Draft classification<select id="review-classification">'
        '<option>pending</option><option>meteor_probable</option><option>aircraft</option><option>carrier</option>'
        '<option>broadband_rfi</option><option>unknown</option></select></label>'
        '<label>Draft notes<textarea id="review-notes" rows="3"></textarea></label>'
        '<p id="review-original"></p><p>Drafts do not change original classifications or report-wide totals.</p></div>'
        '<div class="actions"><button type="button" id="viewer-prev">Previous candidate</button>'
        '<button type="button" id="viewer-next">Next candidate</button></div></dialog>'
        '<section class="panel" id="health"><h2>Operational health and interruptions · whole session</h2>'
        + health_details
        + '</section><section class="panel" id="provenance"><h2>Analysis provenance</h2><pre>'
        + escape(json.dumps(provenance, indent=2, ensure_ascii=True))
        + f'</pre><p>Presentation SHA-256 (report_html.py): <code>{presentation_hash}</code></p>'
        + '</section><noscript><p class="notice">JavaScript is disabled. The unfiltered tables, warnings and provenance remain available above.</p></noscript>'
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
.table-wrap{overflow:auto;max-width:100%;margin:.6rem 0}table{border-collapse:collapse;min-width:100%;font-size:.85rem}th,td{text-align:left;vertical-align:top;border-bottom:1px solid var(--border);padding:.5rem;overflow-wrap:anywhere}th{color:var(--muted);white-space:nowrap}th button{font-weight:700;min-height:0;border:0;padding:.1rem;text-align:left}pre{white-space:pre-wrap;overflow-wrap:anywhere}img{max-width:100%;height:auto}nav{display:flex;flex-wrap:wrap;gap:.8rem;margin:1rem 0}a{color:var(--accent)}details{border-bottom:1px solid var(--border);padding:.5rem}summary{cursor:pointer;font-weight:600}dialog{width:min(95vw,1100px);max-height:92vh;color:var(--text);background:var(--panel);border:1px solid var(--border);border-radius:.7rem}dialog::backdrop{background:#000a}.viewer-header{display:flex;align-items:center;justify-content:space-between;gap:1rem}.viewer-review{display:grid;gap:.5rem;margin:.7rem 0}.viewer-review label{display:grid;gap:.2rem}#spectrogram img{display:block;max-height:55vh;margin:auto}.js-only{display:none}.js .js-only{display:block}.js #static-events{display:none}@media(max-width:600px){header{flex-direction:column}.panel{padding:.8rem}}
"""


JAVASCRIPT = r"""
(() => {
  "use strict";
  const data = JSON.parse(document.getElementById("report-data").textContent);
  const presentation = JSON.parse(document.getElementById("presentation-data").textContent);
  const events = Array.isArray(data.events) ? data.events : [];
  const sessions = Array.isArray(data.sessions) ? data.sessions : [];
  const hourly = Array.isArray(data.hourly) ? data.hourly : [];
  const bySession = new Map(sessions.map(s => [s.session_id, s]));
  const $ = id => document.getElementById(id);
  const value = v => v === null || v === undefined || v === "" ? "unavailable" : String(v);
  const number = v => { if (v === null || v === undefined || String(v).trim() === "") return null; const n = Number(v); return Number.isFinite(n) ? n : null; };
  const durationText = v => {
    const n=number(v);
    if(n===null || n<0 || n>1e12) return n===null ? "unavailable" : `${value(v)} s`;
    const rounded=Math.round(n*1000)/1000, hours=Math.floor(rounded/3600), minutes=Math.floor((rounded%3600)/60), seconds=rounded-hours*3600-minutes*60;
    return `${hours} h ${minutes} min ${seconds.toFixed(3)} s (exact: ${value(v)} s)`;
  };
  const field = (event, key) => key === "version" ? value((bySession.get(event.session_id) || {}).detector_version) : value(event[key]);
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
    const width = Math.max(480, labels.length * 85), height = 220, max = Math.max(1, ...values);
    const svg = svgNode("svg", {viewBox:`0 0 ${width} ${height}`, role:"img", "aria-label":`${unit}; candidate counts`});
    svg.style.minWidth = `${width}px`;
    const plotWidth = width - 58, column = plotWidth / labels.length;
    svg.append(svgNode("line", {x1:42,y1:172,x2:width-8,y2:172,stroke:"currentColor"}));
    svg.append(svgNode("text", {x:4,y:18}, "Count"));
    labels.forEach((label, i) => {
      const h = values[i] / max * 145, x = 44 + i * column;
      const rect = svgNode("rect", {x:x+2,y:172-h,width:Math.max(1,column-5),height:h,class:"bar",tabindex:0});
      rect.append(svgNode("title", {}, `${tooltips[i]} ${unit}: ${values[i]} candidates`)); svg.append(rect);
      const tick=String(label), short=tick.length>10?tick.slice(0,9)+"…":tick;
      const text=svgNode("text", {x:x+column/2,y:188,"text-anchor":"middle"}, short);
      if(short.length>8){text.setAttribute("textLength",String(column-8));text.setAttribute("lengthAdjust","spacingAndGlyphs");}
      text.append(svgNode("title",{},String(tooltips[i]))); svg.append(text);
      svg.append(svgNode("text", {x:x+column/2,y:Math.max(18,168-h),"text-anchor":"middle"}, values[i]));
    });
    svg.append(svgNode("text", {x:width/2,y:214,"text-anchor":"middle"}, unit)); root.append(svg);
  }
  function hourlyChart() {
    const root = $("hour-chart"), width = 1150, height = 265;
    const svg = svgNode("svg", {viewBox:`0 0 ${width} ${height}`,role:"img","aria-label":"Report-wide hourly candidates and exposure; use table for exact values"});
    const maxCount = Math.max(1, ...hourly.map(h => number(h.candidate_count) || 0)), col = 45;
    svg.append(svgNode("text",{x:5,y:14},"Candidates"));
    hourly.forEach((h,i) => {
      const x = 55+i*col, recorded = number(h.recorded_s), valid = number(h.valid_s), count = number(h.candidate_count);
      const missing = recorded === null || recorded <= 0;
      const group = svgNode("g",{tabindex:0});
        const detail = `${value(h.hour_utc)} · candidates: ${missing ? (count ? `${count} available; coverage unknown` : "no coverage / unknown") : value(count)} · recorded: ${value(recorded)} s · valid: ${value(valid)} s · 45 min: ${h.coverage_45min ? "met" : "not met"} · ${value(h.rate_status)}`;
      group.append(svgNode("title",{},detail));
      if (missing) {
        group.append(svgNode("rect",{x:x-4,y:28,width:28,height:110,class:"shade"}));
        group.append(svgNode("text",{x:x+10,y:100,"text-anchor":"middle"},"?"));
        if (count) group.append(svgNode("text",{x:x+10,y:145,"text-anchor":"middle"},value(count)));
      } else {
        group.append(svgNode("rect",{x,y:135-(count || 0)/maxCount*90,width:20,height:(count || 0)/maxCount*90,class:"bar"}));
        group.append(svgNode("text",{x:x+10,y:145,"text-anchor":"middle"},value(count)));
      }
      group.append(svgNode("rect",{x,y:160,width:9,height:Math.max(0,Math.min(60,(recorded || 0)/3600*60)),class:"missing"}));
      group.append(svgNode("rect",{x:x+11,y:160,width:9,height:Math.max(0,Math.min(60,(valid || 0)/3600*60)),class:"valid"}));
      if (!h.coverage_45min || (h.rate_status && h.rate_status !== "available")) group.append(svgNode("text",{x:x+10,y:157,"text-anchor":"middle",class:"warn"},"!"));
      group.append(svgNode("text",{x:x+10,y:238,"text-anchor":"middle"},String(i).padStart(2,"0"))); svg.append(group);
    });
    svg.append(svgNode("text",{x:width/2,y:258,"text-anchor":"middle"},"UTC hour · blue: candidates · grey/green: recorded/valid exposure (0–60 min) · ?: no coverage · !: <45 min or rate withheld"));
    root.replaceChildren(svg);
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
  const drafts = new Map(), validClasses = new Set(["pending","meteor_probable","aircraft","carrier","broadband_rfi","unknown"]);
  const byCandidate = new Map(events.map(e => [e.candidate_id,e]));
  let dirty = false, viewerIndex = -1, viewerTrigger = null;
  const viewer = $("viewer");
  function draftStatus() {
    $("draft-status").textContent = `${drafts.size} review draft(s) in this browser session; ${dirty ? "unsaved changes: export CSV" : "no unexported changes"}. Report totals use original classifications.`;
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
    dirty=true; draftStatus(); $("review-original").textContent=`Original report classification: ${value(event.classification)}. Draft decision is separate and not yet exported.`;
  }
  $("review-classification").addEventListener("change",saveDraft);
  $("review-notes").addEventListener("input",saveDraft);
  $("viewer-close").addEventListener("click",()=>viewer.close());
  $("viewer-prev").addEventListener("click",()=>showViewer(viewerIndex-1));
  $("viewer-next").addEventListener("click",()=>showViewer(viewerIndex+1));
  viewer.addEventListener("keydown",event=>{
    if (event.key==="Escape") { event.preventDefault(); viewer.close(); return; }
    if (["INPUT","TEXTAREA","SELECT"].includes(event.target.tagName)) return;
    if (event.key==="ArrowLeft") { event.preventDefault(); showViewer(viewerIndex-1); }
    if (event.key==="ArrowRight") { event.preventDefault(); showViewer(viewerIndex+1); }
  });
  viewer.addEventListener("close",()=>{update(); if (viewerTrigger && viewerTrigger.isConnected) viewerTrigger.focus(); else {const button=[...document.querySelectorAll("#candidates tbody button")].find(b=>b.dataset.candidate===viewer.dataset.origin); if(button)button.focus();}});
  window.addEventListener("beforeunload",event=>{if(dirty){event.preventDefault();event.returnValue="";}});
  function renderTable(list) {
    const tbody=$("candidates").querySelector("tbody"); tbody.replaceChildren();
    const numericKeys=["duration_s","peak_bin_snr_db","doppler_peak_hz"];
    shown=[...list].sort((a,b)=>{
      if(sortKey==="utc_start"){const x=Date.parse(a.utc_start),y=Date.parse(b.utc_start);if(!Number.isFinite(x)||!Number.isFinite(y))return Number.isFinite(x)?-1:Number.isFinite(y)?1:0;return (x-y)*(descending?-1:1);}
      if(numericKeys.includes(sortKey)){const x=number(a[sortKey]),y=number(b[sortKey]);if(x===null||y===null)return x===y?0:x===null?1:-1;return (x-y)*(descending?-1:1);}
      return field(a,sortKey).localeCompare(field(b,sortKey),undefined,{numeric:true})*(descending?-1:1);
    });
    shown.forEach(e=>{
      const row=document.createElement("tr");
      ["candidate_id","session_id","version","utc_start","duration_s","peak_bin_snr_db","doppler_peak_hz","quality","classification"].forEach(k=>makeCell(row,k==="utc_start" && Number.isFinite(Date.parse(e[k])) ? new Date(e[k]).toISOString() : k==="classification" && drafts.has(e.candidate_id) ? `${field(e,k)} (draft: ${drafts.get(e.candidate_id).classification})` : field(e,k)));
      const td=document.createElement("td"), button=document.createElement("button"); button.type="button"; button.textContent="View"; button.dataset.candidate=e.candidate_id; button.setAttribute("aria-label",`View spectrogram for ${value(e.candidate_id)}`); button.onclick=()=>{viewer.dataset.origin=e.candidate_id;openViewer(e,button);}; td.append(button); row.append(td); tbody.append(row);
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
    const pairs=[["duration-min","duration-max"],["doppler-min","doppler-max"]];
    const bad=pairs.some(([a,b])=>number($(a).value)!==null && number($(b).value)!==null && number($(a).value)>number($(b).value)) || ($("time-start").value && $("time-end").value && $("time-start").value >= $("time-end").value);
    $("filter-error").hidden=!bad; $("filter-error").textContent=bad?"Invalid range: minimum/start must precede maximum/end. UTC end is exclusive.":"";
    const list=bad?[]:filtered(); $("filtered-count").textContent=`${list.length} filtered candidate(s) of ${events.length} available records. Filtered counts are not normalized rates.`;
    renderTable(list); dopplerChart(list); histogram(list,"duration_s",[0.1,0.5,1,10],"seconds","duration-chart"); histogram(list,"peak_bin_snr_db",[13,20,30,40],"dB","snr-chart"); sessionChart(list); highlights(list);
  }
  $("filters").addEventListener("input",update); $("filters").addEventListener("change",update);
  $("filters").addEventListener("reset",()=>setTimeout(update,0));
  document.querySelectorAll("[data-sort]").forEach(b=>b.addEventListener("click",()=>{const key=b.dataset.sort; descending=sortKey===key?!descending:false;sortKey=key;update();}));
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
    const csv=[reviewKeys.map(reviewCell).join(","),...[...drafts.values()].map(row=>reviewKeys.map(k=>reviewCell(row[k])).join(","))].join("\r\n")+"\r\n";
    const url=URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8"}));
    const a=document.createElement("a");a.href=url;a.download="review-drafts.csv";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
    $("import-status").textContent="CSV export initiated. Verify the download, then confirm that it was saved.";
  });
  $("confirm-review-saved").addEventListener("click",()=>{dirty=false;draftStatus();$("import-status").textContent="Draft export marked saved by reviewer.";});
  $("import-reviews").addEventListener("change",async event=>{
    const input=event.target, file=input.files[0]; if(!file)return;
    try {
      const rows=parseCSV(await file.text());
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
      incoming.forEach((entry,id)=>drafts.set(id,entry)); if(incoming.size)dirty=true;
      draftStatus(); update(); $("import-status").textContent=`Imported ${incoming.size} draft decision(s). Original observations were not changed.`;
    } catch(error) { $("import-status").textContent=`Import rejected; no decisions changed: ${error.message}`; }
    finally { input.value=""; }
  });
  $("theme").addEventListener("click",()=>{const root=document.documentElement;root.dataset.theme=root.dataset.theme==="dark"?"light":"dark";});
  hourlyChart(); update(); document.documentElement.classList.add("js");
})();
"""
