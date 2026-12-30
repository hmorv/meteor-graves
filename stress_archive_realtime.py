"""Compatibility entry point; prefer python -m tools.stress_archive_realtime."""
import sys
from tools import stress_archive_realtime as _implementation

if __name__ == "__main__":
    sys.exit(_implementation.main())
else:
    # Keep one module object so imports, patches and state remain shared.
    sys.modules[__name__] = _implementation
