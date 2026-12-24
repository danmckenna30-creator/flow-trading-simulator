import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fresh_code  # noqa: E402
import terminal  # noqa: E402

# Tests patch the modules they imported, so mark this copy as current.
terminal.loaded_version = fresh_code.newest_change(Path(terminal.__file__).parent)
