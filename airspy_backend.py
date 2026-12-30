"""Compatibility import for meteor_graves.acquisition.airspy_backend."""
import sys

from meteor_graves.acquisition import airspy_backend as _implementation

sys.modules[__name__] = _implementation
