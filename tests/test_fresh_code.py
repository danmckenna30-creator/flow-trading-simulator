import importlib
import os
import sys

import fresh_code


def test_a_push_replaces_the_code_in_memory(tmp_path, monkeypatch):
    folder = tmp_path / "pretend_package"
    folder.mkdir()
    (folder / "__init__.py").write_text("")
    (folder / "logic.py").write_text("ANSWER = 'old'")
    monkeypatch.syspath_prepend(str(tmp_path))

    def answer():
        return importlib.import_module("pretend_package.logic").ANSWER

    assert not fresh_code.refresh("pretend_package", folder) and answer() == "old"
    assert not fresh_code.refresh("pretend_package", folder)        # nothing changed, so nothing to do
    (folder / "logic.py").write_text("ANSWER = 'new version'")
    later = fresh_code.newest_change(folder) + 5_000_000_000
    os.utime(folder / "logic.py", ns=(later, later))
    assert answer() == "old"                                        # what Streamlit does on its own
    assert fresh_code.refresh("pretend_package", folder) and answer() == "new version"
    for name in [n for n in sys.modules if n.startswith("pretend_package")]:
        del sys.modules[name]


def test_code_loaded_before_this_check_existed_is_replaced_too(tmp_path, monkeypatch):
    folder = tmp_path / "unmarked_package"
    folder.mkdir()
    (folder / "__init__.py").write_text("")
    monkeypatch.syspath_prepend(str(tmp_path))
    importlib.import_module("unmarked_package")
    assert fresh_code.refresh("unmarked_package", folder)
    del sys.modules["unmarked_package"]
