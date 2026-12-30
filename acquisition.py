"""Compatibility import for meteor_graves.acquisition.contracts."""
import sys

from meteor_graves.acquisition import contracts as _implementation

sys.modules[__name__] = _implementation
