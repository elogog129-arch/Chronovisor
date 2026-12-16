"""Interface import and smoke tests.

The Tkinter GUI is import-tested only when the sandbox has Tkinter; the
Textual app is exercised with Textual's headless run_test harness.
"""

from __future__ import annotations

import importlib
import sys

import pytest

from conftest import PROJECT_ROOT


def test_core_has_no_ui_imports():
    source = ""
    for module in ("engine", "database", "signal", "historical_search",
                   "observation"):
        source += (PROJECT_ROOT / "core" / f"{module}.py").read_text()
    assert "textual" not in source
    assert "tkinter" not in source


def test_terminal_interface_importable():
    module = importlib.import_module("interfaces.terminal")
    assert hasattr(module, "ChronovisorTerminal")
    assert hasattr(module, "run")


def test_terminal_app_composes(engine):
    textual = pytest.importorskip("textual")
    from interfaces.terminal import ChronovisorTerminal

    async def exercise():
        app = ChronovisorTerminal(engine)
        async with app.run_test() as pilot:
            await pilot.pause()
            assert app.query_one("#evidence-table") is not None
            assert app.query_one("#log-table") is not None
            app.query_one("#target-date").value = "1969-07-20"
            app.query_one("#target-time").value = "20:17"
            app.query_one("#target-location").value = "Mare Tranquillitatis"
            app.query_one("#profile-select").value = "calibration"
            app.action_acquire()
            for _ in range(80):
                await pilot.pause(0.25)
                if app._sim is not None and app._sim.finished:
                    break
            assert app._sim is not None
            assert app._sim.finished

    import asyncio

    asyncio.run(exercise())


def test_graphical_interface_importable_or_skipped():
    try:
        import tkinter  # noqa: F401
    except (ImportError, OSError):
        pytest.skip("Tkinter is not available in this environment")
    module = importlib.import_module("interfaces.graphical")
    assert hasattr(module, "ChronovisorGUI")
    assert hasattr(module, "run")


def test_launcher_importable():
    sys.path.insert(0, str(PROJECT_ROOT))
    launcher = importlib.import_module("chronovisor")
    assert launcher.tkinter_available() in (True, False)
    with pytest.raises(SystemExit) as excinfo:
        launcher.build_parser().parse_args(["--version"])
    assert excinfo.value.code == 0
