"""Compatibility entry point; prefer python -m tools.diagnose_rtlsdr."""
import sys
from tools import diagnose_rtlsdr as _implementation

if __name__ == "__main__":
    sys.exit(_implementation.main())
else:
    # Keep one module object so imports, patches and state remain shared.
    sys.modules[__name__] = _implementation
