"""Compatibility entry point for meteor_graves.reporting.experimental_session."""
import sys

from meteor_graves.reporting import experimental_session as _implementation

sys.modules[__name__] = _implementation
