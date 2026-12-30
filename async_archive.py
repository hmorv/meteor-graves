"""Compatibility import for meteor_graves.storage.async_archive."""
import sys

from meteor_graves.storage import async_archive as _implementation

sys.modules[__name__] = _implementation
