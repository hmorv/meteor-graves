"""Admission marker for real-hardware development recordings."""


def is_experimental_test(session, metadata):
    """Exclude test-only recordings independently of synthetic simulation."""
    source = metadata.get("source")
    return (session.name.endswith("_RTL_TEST") or
            metadata.get("experimental_test") is True or
            metadata.get("scientific_admission") is False or
            metadata.get("version") == "1.3.0-rtl-dev" or
            (isinstance(source, dict) and source.get("type") == "rtlsdr_experimental"))
