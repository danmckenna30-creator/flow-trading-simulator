import importlib
import os
import sys

import fresh_code
import fresh_pages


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


def test_a_push_replaces_the_pages_in_memory(tmp_path, monkeypatch):
    (tmp_path / "views").mkdir()
    for name in ("dashboard.py", "views/one.py"):
        (tmp_path / name).write_text("old")
    cleared = []
    monkeypatch.setattr(fresh_pages, "_seen", {})
    monkeypatch.setattr(fresh_pages, "_forget", lambda: cleared.append(1))
    assert not fresh_pages.refresh(tmp_path) and len(cleared) == 1
    assert not fresh_pages.refresh(tmp_path) and len(cleared) == 1
    page = tmp_path / "views/one.py"
    later = page.stat().st_mtime_ns + 5_000_000_000
    os.utime(page, ns=(later, later))
    assert fresh_pages.refresh(tmp_path) and len(cleared) == 2
    assert not fresh_pages.refresh(tmp_path)
    (tmp_path / "views/two.py").write_text("a new page")
    assert fresh_pages.refresh(tmp_path)


def test_streamlit_still_keeps_page_files_where_we_clear_them():
    from streamlit.runtime import Runtime
    import inspect
    assert "self._script_cache = ScriptCache()" in inspect.getsource(Runtime.__init__)


def test_a_change_to_the_browser_code_counts_as_a_push(tmp_path):
    folder = tmp_path / "with_script"
    (folder / "browser").mkdir(parents=True)
    (folder / "__init__.py").write_text("")
    before = fresh_code.newest_change(folder)
    (folder / "browser" / "chart.js").write_text("")
    os.utime(folder / "browser" / "chart.js", ns=(before + 5_000_000_000,) * 2)
    assert fresh_code.newest_change(folder) == before + 5_000_000_000
