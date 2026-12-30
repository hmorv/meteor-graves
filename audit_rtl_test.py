"""Compatibility entry point; prefer python -m tools.audit_rtl_test."""
import sys
from tools import audit_rtl_test as _implementation

if __name__ == "__main__":
    sys.exit(_implementation.main())
else:
    # Keep one module object so imports, patches and state remain shared.
    sys.modules[__name__] = _implementation
