"""Compatibility import for meteor_graves.acquisition.rtlsdr_backend."""
import sys

from meteor_graves.acquisition import rtlsdr_backend as _implementation

sys.modules[__name__] = _implementation
