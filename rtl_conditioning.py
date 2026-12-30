"""Compatibility import for meteor_graves.acquisition.rtl_conditioning."""
import sys

from meteor_graves.acquisition import rtl_conditioning as _implementation

sys.modules[__name__] = _implementation
