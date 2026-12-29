import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.mark.skipif(not shutil.which("node"), reason="the page's script runs in Node here")
def test_formulas_are_read_from_the_left_in_every_question():
    done = subprocess.run(["node", str(Path(__file__).with_name("formulas.js"))], capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stdout + done.stderr
