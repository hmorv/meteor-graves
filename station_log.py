"""Compatibility import for meteor_graves.station_log."""
import sys

from meteor_graves import station_log as _implementation

sys.modules[__name__] = _implementation
