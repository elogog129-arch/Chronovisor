#!/usr/bin/env python3
"""Chronovisor launcher.

One engine, one shared database, two interfaces:

  python chronovisor.py              auto-select (Tkinter GUI when a
                                     display is available, otherwise
                                     the Textual terminal interface)
  python chronovisor.py --terminal   force the Textual interface
  python chronovisor.py --gui        force the Tkinter interface
  python chronovisor.py --data-dir DIR
                                     use a custom data directory
  python chronovisor.py --no-samples start without bundled sample events

All signal readings in Chronovisor are simulations. Nothing here can
physically observe or retrieve the past.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from core.engine import ChronovisorEngine, ChronovisorDataError  # noqa: E402

__version__ = "0.1.0"


def tkinter_available() -> bool:
    """Tkinter works on Linux/Windows desktops, not in plain Termux."""
    try:
        import tkinter  # noqa: F401
    except (ImportError, OSError):
        return False
    if sys.platform.startswith("win"):
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="chronovisor",
        description=(
            "Chronovisor — experimental historical exploration simulation. "
            "All signals are simulated; documented evidence is kept "
            "separate and clearly attributed."
        ),
    )
    interface = parser.add_mutually_exclusive_group()
    interface.add_argument(
        "--terminal", action="store_true",
        help="run the Textual terminal interface (Termux-ready)",
    )
    interface.add_argument(
        "--gui", action="store_true",
        help="run the Tkinter graphical interface (Linux/Windows desktop)",
    )
    parser.add_argument(
        "--data-dir", type=Path, default=None,
        help="data directory (default: ./data or $CHRONOVISOR_DATA_DIR)",
    )
    parser.add_argument(
        "--no-samples", action="store_true",
        help="do not seed bundled documented sample events on first run",
    )
    parser.add_argument("--version", action="version", version=__version__)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        engine = ChronovisorEngine(data_dir=args.data_dir)
        engine.initialize(seed_samples=not args.no_samples)
    except ChronovisorDataError as exc:
        print(f"Chronovisor cannot start: {exc}", file=sys.stderr)
        return 1

    try:
        if args.terminal or (not args.gui and not tkinter_available()):
            from interfaces.terminal import run as run_terminal

            run_terminal(engine)
        else:
            from interfaces.graphical import run as run_graphical

            run_graphical(engine)
    except ImportError as exc:
        print(
            f"Requested interface is unavailable: {exc}\n"
            "Install dependencies with:  python -m pip install -r requirements.txt\n"
            "On Termux, use the terminal interface:  python chronovisor.py --terminal",
            file=sys.stderr,
        )
        return 1
    finally:
        engine.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
