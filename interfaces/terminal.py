"""Textual terminal interface for Chronovisor.

Primary interface on Android Termux: runs natively in a terminal, needs
no graphical desktop, and works on phone-sized screens. Retro-futuristic
instrument styling with green/amber phosphor typography.

Every signal reading shown here is a simulation; the interface labels it
as such at all times.
"""

from __future__ import annotations

from typing import Optional

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import (
    Button,
    DataTable,
    Footer,
    Header,
    Input,
    ProgressBar,
    Select,
    Static,
    TabbedContent,
    TabPane,
)

from core.engine import ChronovisorEngine, TargetValidationError
from core.signal import SIMULATION_TAG, SignalReading, SignalSimulator

ACQ_POLL_SECONDS = 0.35

BLOCK_FULL = "█"
BLOCK_EMPTY = "░"


def render_meter(reading: Optional[SignalReading], width: int = 40) -> str:
    """Return a rich-markup meter bar for a simulated reading."""
    if reading is None:
        return f"[dim]{BLOCK_EMPTY * width}[/dim]"
    filled = int(round(reading.signal_strength / 100.0 * width))
    interference_cells = int(round(reading.interference_level / 100.0 * width))
    color = "green"
    if reading.status.value in ("degraded", "lost"):
        color = "red"
    elif reading.status.value == "acquiring":
        color = "amber"
    bar = f"[{color}]{BLOCK_FULL * filled}[/]"
    noise = BLOCK_FULL * max(0, min(width - filled, interference_cells // 4))
    if noise:
        bar += f"[red]{noise}[/red]"
    bar += f"[dim]{BLOCK_EMPTY * (width - filled - len(noise))}[/dim]"
    return bar


class ChronovisorTerminal(App[None]):
    """Retro-futuristic temporal observation terminal."""

    TITLE = "CHRONOVISOR — TEMPORAL OBSERVATION TERMINAL"
    SUB_TITLE = f"{SIMULATION_TAG} all signals simulated · no real observation of the past"

    CSS = """
    Screen {
        background: #050a05;
    }
    #target-bar {
        height: auto;
        padding: 0 1;
        background: #0b140b;
    }
    #target-bar Input {
        width: 1fr;
        min-width: 12;
    }
    #target-bar Select {
        width: 1fr;
        min-width: 14;
    }
    #acq-panel {
        height: 8;
        padding: 0 1;
        background: #070d07;
    }
    #meter-box {
        width: 1fr;
        padding: 0 1;
    }
    #signal-meter {
        width: 100%;
        content-align: left middle;
        color: $success;
        text-style: bold;
    }
    #right-gauges {
        width: 42;
    }
    ProgressBar {
        width: 100%;
    }
    #status-line {
        width: 100%;
        color: $warning;
    }
    #evidence-detail {
        height: 10;
        border-top: solid $success-darken-2;
        padding: 0 1;
        background: #071107;
    }
    DataTable {
        height: 1fr;
    }
    Input {
        border: tall $success-darken-2;
    }
    Button {
        border: tall $success-darken-2;
        min-width: 10;
    }
    Footer {
        background: #0b140b;
    }
    """

    BINDINGS = [
        Binding("a", "acquire", "Acquire"),
        Binding("x", "abort", "Abort"),
        Binding("f2", "focus_target", "Target"),
        Binding("f3", "focus_search", "Search"),
        Binding("f4", "focus_log", "Log filter"),
        Binding("f5", "refresh", "Refresh"),
        Binding("q", "quit", "Quit", key_display="Q"),
    ]

    def __init__(self, engine: ChronovisorEngine) -> None:
        super().__init__()
        self.engine = engine
        self._sim: Optional[SignalSimulator] = None
        self._acq_timer = None
        self._selected_event_id: Optional[int] = None

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Horizontal(id="target-bar"):
            yield Input(placeholder="Date YYYY-MM-DD", id="target-date")
            yield Input(placeholder="Time HH:MM", id="target-time")
            yield Input(placeholder="Location", id="target-location")
            yield Select(
                options=[
                    (name, name) for name in self.engine.simulation_profiles
                ],
                value="standard",
                id="profile-select",
                allow_blank=False,
            )
            yield Button("ACQUIRE [A]", id="acquire-btn", variant="success")
            yield Button("ABORT [X]", id="abort-btn", variant="error")
        with Horizontal(id="acq-panel"):
            with Vertical(id="meter-box"):
                yield Static(
                    f"[dim]{BLOCK_EMPTY * 40}[/dim]", id="signal-meter"
                )
                yield Static(
                    f"{SIMULATION_TAG} awaiting operator input",
                    id="signal-summary",
                )
            with Vertical(id="right-gauges"):
                yield ProgressBar(total=100, show_eta=False, id="acq-progress")
                yield Static("", id="status-line")
        with TabbedContent():
            with TabPane("EVIDENCE"):
                yield Input(placeholder="Search documented events…", id="evidence-search")
                yield DataTable(id="evidence-table", cursor_type="row", zebra_stripes=True)
                yield Static("Select an event row for details.", id="evidence-detail")
            with TabPane("OBSERVATION LOG"):
                yield Input(placeholder="Filter observation log…", id="log-filter")
                yield DataTable(id="log-table", cursor_type="row", zebra_stripes=True)
        yield Footer()

    def on_mount(self) -> None:
        evidence = self.query_one("#evidence-table", DataTable)
        evidence.add_columns("Date", "Time", "Event", "Location", "Source", "Status")
        log = self.query_one("#log-table", DataTable)
        log.add_columns("#", "Date", "Time", "Location", "Sig", "Status", "Notes")
        self.action_refresh()
        self.query_one("#target-date", Input).focus()

    # ------------------------------------------------------------------
    # Keyboard bindings
    # ------------------------------------------------------------------
    def action_focus_target(self) -> None:
        self.query_one("#target-date", Input).focus()

    def action_focus_search(self) -> None:
        self.query_one("#evidence-search", Input).focus()

    def action_focus_log(self) -> None:
        self.query_one("#log-filter", Input).focus()

    def action_refresh(self) -> None:
        self._load_evidence()
        self._load_log()

    # ------------------------------------------------------------------
    # Evidence panel
    # ------------------------------------------------------------------
    def _load_evidence(self, query: str = "") -> None:
        table = self.query_one("#evidence-table", DataTable)
        table.clear()
        try:
            rows = self.engine.search_history(query=query, limit=100)
        except Exception as exc:  # pragma: no cover - defensive UI path
            self._set_status(f"[red]Evidence search failed: {exc}[/red]")
            return
        for row in rows:
            key = f"event-{row['id']}"
            table.add_row(
                str(row.get("event_date", "")),
                str(row.get("event_time") or "—"),
                str(row.get("title", "")),
                str(row.get("location_name") or "—"),
                str(row.get("source_name") or "—"),
                str(row.get("verification_status") or "unverified"),
                key=key,
            )
        if not rows:
            table.add_row("—", "—", "No documented events match.", "—", "—", "—")

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "evidence-search":
            self._load_evidence(query=event.value)
        elif event.input.id == "log-filter":
            self._load_log(query=event.value)

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.data_table.id != "evidence-table" or event.row_key is None:
            return
        key = str(event.row_key.value or "")
        if not key.startswith("event-"):
            return
        event_id = int(key.removeprefix("event-"))
        detail = self.engine.get_event(event_id)
        if not detail:
            return
        self._selected_event_id = event_id
        text = (
            f"[bold green]{detail.get('title')}[/]  "
            f"[dim]({detail.get('event_date')} {detail.get('event_time') or ''})[/]\n"
            f"{detail.get('description') or ''}\n"
            f"[bold]Source:[/] {detail.get('source_name') or 'unspecified'} "
            f"{detail.get('source_url') or ''}\n"
            f"[bold]Verification:[/] {detail.get('verification_status') or 'unverified'}"
            f" · confidence {detail.get('confidence') if detail.get('confidence') is not None else 'n/a'}"
        )
        self.query_one("#evidence-detail", Static).update(text)

    # ------------------------------------------------------------------
    # Acquisition
    # ------------------------------------------------------------------
    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "acquire-btn":
            self.action_acquire()
        elif event.button.id == "abort-btn":
            self.action_abort()

    def action_acquire(self) -> None:
        if self._sim is not None and not self._sim.finished:
            self._set_status("[amber]Acquisition already running.[/amber]")
            return
        date = self.query_one("#target-date", Input).value.strip()
        time = self.query_one("#target-time", Input).value.strip()
        location = self.query_one("#target-location", Input).value.strip()
        profile = str(self.query_one("#profile-select", Select).value)
        try:
            target = self.engine.make_target(
                date=date, time=time, location_name=location
            )
        except TargetValidationError as exc:
            self._set_status(f"[red]Invalid target: {exc}[/red]")
            return
        try:
            self._sim = self.engine.begin_acquisition(target, profile_name=profile)
        except KeyError as exc:
            self._set_status(f"[red]{exc}[/red]")
            return
        self._cancel_timer()
        self._acq_timer = self.set_interval(ACQ_POLL_SECONDS, self._tick_acquisition)
        self._set_status(f"[green]{SIMULATION_TAG} acquisition started[/green]")

    def action_abort(self) -> None:
        if self._sim is None or self._sim.finished:
            self._set_status("No acquisition running.")
            return
        reading = self._sim.abort()
        self._cancel_timer()
        self._show_reading(reading)
        self._set_status("[amber]Simulated acquisition aborted.[/amber]")

    def _tick_acquisition(self) -> None:
        if self._sim is None or self._sim.finished:
            self._cancel_timer()
            return
        try:
            reading = self._sim.step()
        except RuntimeError:
            self._cancel_timer()
            return
        self._show_reading(reading)
        if reading.status.value == "complete":
            self._save_observation(reading)
            self._cancel_timer()

    def _save_observation(self, reading: SignalReading) -> None:
        date = self.query_one("#target-date", Input).value.strip()
        time = self.query_one("#target-time", Input).value.strip()
        location = self.query_one("#target-location", Input).value.strip()
        try:
            target = self.engine.make_target(
                date=date, time=time, location_name=location
            )
            self.engine.record_observation(
                target,
                reading=reading,
                session_id=self.engine.ensure_session(),
                event_id=self._selected_event_id,
                notes="Recorded from terminal interface",
            )
            self._load_log()
            self._set_status(
                f"[green]Observation saved to log ({SIMULATION_TAG} data flagged).[/green]"
            )
        except Exception as exc:  # pragma: no cover - defensive UI path
            self._set_status(f"[red]Could not save observation: {exc}[/red]")

    def _show_reading(self, reading: SignalReading) -> None:
        self.query_one("#signal-meter", Static).update(render_meter(reading))
        self.query_one("#signal-summary", Static).update(
            f"{SIMULATION_TAG} STR {reading.signal_strength:5.1f}  "
            f"INTF {reading.interference_level:5.1f}  "
            f"{reading.status.value.upper()}"
        )
        progress = self.query_one("#acq-progress", ProgressBar)
        progress.update(total=reading.total_steps, progress=reading.step)
        self._set_status(reading.message)

    def _load_log(self, query: str = "") -> None:
        table = self.query_one("#log-table", DataTable)
        table.clear()
        try:
            rows = self.engine.search_observations(query=query, limit=200)
        except Exception as exc:  # pragma: no cover - defensive UI path
            self._set_status(f"[red]Log search failed: {exc}[/red]")
            return
        for row in rows:
            table.add_row(
                str(row.get("id", "")),
                str(row.get("target_date", "")),
                str(row.get("target_time") or "—"),
                str(row.get("location_name") or "—"),
                (
                    f"{row['signal_strength']:.0f}"
                    if row.get("signal_strength") is not None
                    else "—"
                ),
                str(row.get("acquisition_status") or "—"),
                str(row.get("notes") or ""),
            )
        if not rows:
            table.add_row("—", "—", "—", "No observations recorded yet.", "—", "—", "")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _set_status(self, text: str) -> None:
        self.query_one("#status-line", Static).update(text)

    def _cancel_timer(self) -> None:
        if self._acq_timer is not None:
            self._acq_timer.stop()
            self._acq_timer = None


def run(engine: ChronovisorEngine) -> None:
    """Run the Textual terminal interface."""
    ChronovisorTerminal(engine).run()
