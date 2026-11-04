import shutil
import subprocess
from pathlib import Path

import pytest


def test_viewer_explode_rendering():
    node = shutil.which('node')
    if not node:
        pytest.skip('Node.js is required for the viewer rendering regression test')
    subprocess.run([node, '--test', str(Path(__file__).with_suffix('.cjs'))], check=True)
