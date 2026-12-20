"""The Windows compatibility check of the compat-windows skill."""

import importlib.util
from pathlib import Path

import pytest

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / ".claude/skills/compat-windows/scripts/check_windows_compat.py"
)


@pytest.fixture(scope="module")
def compat():
    spec = importlib.util.spec_from_file_location("check_windows_compat", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _problems(compat, tmp_path, code: str) -> list[str]:
    path = tmp_path / "m.py"
    path.write_text(code, encoding="utf-8")
    return [message for _, message in compat.find_problems(path)]


def test_open_without_encoding(compat, tmp_path):
    [message] = _problems(compat, tmp_path, "open(p)\n")
    assert message.startswith("text file opened without encoding=")


def test_binary_and_encoded_files_are_fine(compat, tmp_path):
    code = 'open(p, "rb")\np.read_text(encoding="utf-8")\np.open("wb")\n'
    assert _problems(compat, tmp_path, code) == []


def test_read_and_write_text_without_encoding(compat, tmp_path):
    assert len(_problems(compat, tmp_path, "p.read_text()\np.write_text(s)\n")) == 2


def test_shell_true(compat, tmp_path):
    [message] = _problems(compat, tmp_path, 'subprocess.run("ls", shell=True)\n')
    assert message.startswith("shell=True")


@pytest.mark.parametrize("literal", ['"/Users/x"', '"/home/x"', '"C:\\\\x"'])
def test_hard_coded_path(compat, tmp_path, literal):
    [message] = _problems(compat, tmp_path, f"p = {literal}\n")
    assert message.startswith("hard-coded path")


def test_main_exits_1_and_names_the_line(compat, tmp_path, capsys):
    (tmp_path / "m.py").write_text("x = 1\nopen(p)\n", encoding="utf-8")
    assert compat.main([str(tmp_path)]) == 1
    assert "m.py:2: text file opened without encoding=" in capsys.readouterr().out


def test_main_exits_0_when_clean(compat, tmp_path):
    (tmp_path / "m.py").write_text("x = 1\n", encoding="utf-8")
    assert compat.main([str(tmp_path)]) == 0
