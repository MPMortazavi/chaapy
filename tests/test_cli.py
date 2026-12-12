import os
import subprocess
import sys
from pathlib import Path

import pytest

from chaapar import __version__
from chaapar.cli import create_project, main


@pytest.mark.parametrize("use_async", [False, True])
def test_new_project_tests_pass(tmp_path, use_async):
    root = create_project("mybot", use_async=use_async, path=tmp_path)
    assert {p.name for p in root.iterdir()} >= {"bot.py", "tests", "requirements.txt", ".env.example"}
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=root,
                       capture_output=True, text=True,
                       env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])})
    assert r.returncode == 0, r.stdout + r.stderr


def test_bad_name_and_existing(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["new", "1bad"]) == 1
    assert main(["new", "ok"]) == 0
    assert main(["new", "ok"]) == 1
    assert "already exists" in capsys.readouterr().err


def test_version(capsys):
    assert main(["version"]) == 0
    assert capsys.readouterr().out.strip() == __version__
