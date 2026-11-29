import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="smriti-test-")
os.environ["DATA_DIR"] = _tmp

_backend_root = Path(__file__).resolve().parent.parent
if str(_backend_root) not in sys.path:
    sys.path.insert(0, str(_backend_root))
