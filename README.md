# Chronovisor

An experimental **historical exploration and temporal observation simulation**.
Select a historical date, time, and location, run a *simulated* signal
acquisition, search a database of documented historical events, and keep a
searchable observation log.

> **What Chronovisor is and is not.** Every signal reading in Chronovisor is a
> simulation produced by `core/signal.py`. The application cannot physically
> observe, contact, or retrieve the past, and it never presents simulated
> readings as real observations. Documented historical evidence lives in the
> separate evidence database with source attribution and verification status;
> the two are never mixed.

One Python core, one shared SQLite database, two interfaces:

| Interface | Toolkit | Runs on |
|---|---|---|
| Terminal (primary on Android) | [Textual](https://github.com/Textualize/textual) | Termux and any POSIX/Windows terminal |
| Graphical workstation | Tkinter (standard library) | Linux and Windows desktops, incl. a Linux desktop over VNC on Android |

Both interfaces talk to the same `ChronovisorEngine` facade and the same
database — no functionality is duplicated between them.

---

## Architecture

```
chronovisor/               (project root / repository root)
├── core/                  Platform-independent engine (no UI imports)
│   ├── engine.py          ChronovisorEngine facade: the only API interfaces use
│   ├── database.py        SQLite persistence, migrations, data integrity
│   ├── signal.py          Simulated signal acquisition (profiles, readings)
│   ├── historical_search.py  Provider-based historical search + sample data
│   └── observation.py     Sessions and observation log
├── interfaces/
│   ├── terminal.py        Textual retro-futuristic instrument (Termux-ready)
│   └── graphical.py       Tkinter retro-scientific workstation
├── data/                  chronovisor.db (created at runtime; user data)
├── assets/
├── tests/
├── chronovisor.py         Launcher
├── requirements.txt
└── README.md
```

New data sources implement the small `SearchProvider` protocol in
`core/historical_search.py` and register with the engine; new interfaces call
only engine methods.

## Installation

Python 3.9+ is required (tested on 3.12).

### Android Termux

```bash
pkg update
pkg install python
python -m pip install --upgrade pip
python -m pip install textual          # or: python -m pip install -r requirements.txt
python chronovisor.py                  # auto-selects the terminal interface
```

Notes:

- Tkinter does **not** work inside plain Termux. To use the graphical
  workstation on Android, install a Linux desktop distribution (e.g. via
  proot-distro), run it inside that desktop, and reach it through VNC.
- No root access is required. Only the Python standard library plus Textual
  are used.

### Linux (Pop!\_OS, Debian, etc.)

```bash
sudo apt install python3 python3-pip python3-tk   # python3-tk for the GUI
python3 -m pip install -r requirements.txt
python3 chronovisor.py                 # GUI when a display is present
python3 chronovisor.py --terminal      # terminal interface
```

### Windows

Install Python from <https://www.python.org> (Tkinter is included), then:

```bat
python -m pip install -r requirements.txt
python chronovisor.py
```

## Usage

```
python chronovisor.py               auto-select interface (GUI if a display exists)
python chronovisor.py --terminal    force the Textual terminal interface
python chronovisor.py --gui         force the Tkinter interface
python chronovisor.py --data-dir DIR   use a custom data directory
python chronovisor.py --no-samples  do not seed bundled sample events
```

The data directory defaults to `./data` (override with `--data-dir` or the
`CHRONOVISOR_DATA_DIR` environment variable). Both interfaces use the same
`chronovisor.db` in that directory.

### Terminal interface keys

| Key | Action |
|---|---|
| `a` | Start simulated acquisition |
| `x` | Abort simulated acquisition |
| `f2` / `f3` / `f4` | Focus target fields / evidence search / log filter |
| `f5` | Refresh evidence and log tables |
| `q` | Quit |

### Sample data

On first run (empty events table only) Chronovisor seeds a small set of
widely documented events (Apollo 11 landing, fall of the Berlin Wall,
Chernobyl, the Titanic, the Wright Flyer's first flight, the storming of the
Bastille) with public source references. These are demonstration records;
verify any citation independently before relying on it. Use `--no-samples` to
start with an empty evidence database. User-added events and all observations
are never overwritten or deleted by updates.

## Honesty rules baked into the design

- All simulated readings carry the `[SIMULATION]` tag, an `is_simulated` flag,
  and `signal_simulated = 1` in the database.
- Observation recording refuses readings that are not flagged simulated.
- Evidence rows carry `source_name`, `source_url`, `verification_status`, and
  `confidence`; nothing in the core invents facts or citations.
- A damaged database raises a clear error and is left untouched — Chronovisor
  never silently deletes or overwrites user data.

## Simulation profiles

Configurable, repeatable scenarios in `core/signal.py`:

| Profile | Behaviour |
|---|---|
| `standard` | Balanced default run (24 steps) |
| `calibration` | Deterministic strong signal (seeded) for testing |
| `deep_field` | Weak, noisy signal with frequent interference |

Custom `SignalProfile` instances (including seeds) can be passed directly to
`ChronovisorEngine.begin_acquisition`, giving fully repeatable test scenarios.

## Running tests

```bash
python -m pip install pytest
python -m pytest tests/ -q
```

The Tkinter GUI test is skipped automatically where Tkinter is unavailable
(e.g. plain Termux or a headless CI sandbox); it runs wherever Tkinter exists.

## Roadmap

Planned extensions, in line with the extensible core: multiple historical
data providers, evidence comparison and verification tooling, geographic and
timeline visualization, configurable simulation profiles exposed in the UIs,
observation archives and exportable research reports, and optional local AI
analysis/reconstruction — with any generated reconstruction clearly labelled
as AI-generated content, never as documented evidence.

## Version

0.1.0 — initial release: shared core, SQLite layer with migrations, signal
simulation, provider-based historical search, observation logging, Textual
terminal interface, Tkinter graphical interface, and a 43-test suite.
