"""Compatibility import for meteor_graves.acquisition.rtl_receiver."""
import sys

from meteor_graves.acquisition import rtl_receiver as _implementation

sys.modules[__name__] = _implementation
