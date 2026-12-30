"""Compatibility entry point for meteor_graves.analysis.morphology_ridge."""
import sys

from meteor_graves.analysis import morphology_ridge as _implementation

sys.modules[__name__] = _implementation
