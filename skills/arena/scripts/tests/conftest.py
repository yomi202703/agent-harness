"""Put the scripts directory on sys.path so tests import the modules by name.

skills/arxiv/scripts/tests repeats this path shuffle inside every test file;
one conftest does the same job once.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
