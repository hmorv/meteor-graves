"""Compatibility entry point; prefer python -m tools.validate_rtl_iq."""
import sys
from tools import validate_rtl_iq as _implementation

if __name__ == "__main__":
    sys.exit(_implementation.main())
else:
    # Keep one module object so imports, patches and state remain shared.
    sys.modules[__name__] = _implementation
