"""Compatibility import for meteor_graves.storage.archive_writer."""
import sys

from meteor_graves.storage import archive_writer as _implementation

sys.modules[__name__] = _implementation
