"""Compatibility entry point for meteor_graves.reporting.report_refinement."""
import sys

from meteor_graves.reporting import report_refinement as _implementation

sys.modules[__name__] = _implementation
