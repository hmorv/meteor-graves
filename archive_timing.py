"""Compatibility import for meteor_graves.storage.archive_timing."""
import sys

from meteor_graves.storage import archive_timing as _implementation

sys.modules[__name__] = _implementation
