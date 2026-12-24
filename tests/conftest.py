import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import algo_lab  # noqa: E402
import fresh_code  # noqa: E402
import terminal  # noqa: E402

# Tests patch the modules they imported, so mark these copies as current.
for package in (terminal, algo_lab):
    package.loaded_version = fresh_code.newest_change(Path(package.__file__).parent)
