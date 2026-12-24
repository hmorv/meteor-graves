"""Recorded archive-writer diagnostics, not live queue telemetry."""
def writer_health(metadata, records, health_incomplete=False):
    """Describe declared mode and terminal accounting without assuming zero."""
    declared = metadata.get("archive_writer")
    if "archive_writer" not in metadata and metadata.get("version") != "1.2.0-dev":
        return {}
    mode = declared if isinstance(declared, dict) else None
    stop = records[-1] if records and records[-1].get("type") == "stop" else None
    summary = stop.get("async_archive") if stop else None
    terminal = summary if isinstance(summary, dict) and not health_incomplete else None
    return {"recorded_archive_writer": {
        "configuration": mode,
        "terminal_utc": stop.get("utc") if terminal is not None else None,
        "terminal_reason": stop.get("reason") if terminal is not None else None,
        "terminal_accounting": terminal,
        "note": ("Whole-session recorded diagnostics only; not a validation of clean closure. "
                 "The acquisition IQ queue and archive writer are different queues. "
                 "Live writer backlog is unavailable; absent terminal fields are unknown."),
    }}
