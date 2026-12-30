"""Compatibility entry point for meteor_graves.reporting.report_writer_health."""
import sys

from meteor_graves.reporting import report_writer_health as _implementation

sys.modules[__name__] = _implementation
