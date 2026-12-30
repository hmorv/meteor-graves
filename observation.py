"""Compatibility entry point for meteor_graves.analysis.observation."""
import sys

from meteor_graves.analysis import observation as _implementation

sys.modules[__name__] = _implementation
