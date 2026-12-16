"""Tkinter graphical interface for Chronovisor.

A retro-scientific workstation for Linux and Windows desktops (including
a Linux desktop reached through VNC on Android). Standard-library Tkinter
only: no extra native dependencies, no platform-specific assumptions.

Every signal reading shown here is a simulation; the interface labels it
as such at all times. Import this module where Tkinter is unavailable
(e.g. plain Termux) raises ImportError; the terminal interface covers
that case.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Optional

from core.engine import ChronovisorEngine, TargetValidationError
from core.signal import SIMULATION_TAG, SignalReading, SignalSimulator

ACQ_POLL_MILLISECONDS = 350
METER_WIDTH = 360
METER_HEIGHT = 46


class ChronovisorGUI:
    """Main Tkinter workstation window."""

    def __init__(self, engine: ChronovisorEngine) -> None:
        self.engine = engine
        self.root = tk.Tk()
        self.root.title("Chronovisor — Temporal Observation Workstation")
        self.root.geometry("960x640")
        self.root.minsize(760, 520)

        self._sim: Optional[SignalSimulator] = None
        self._after_id: Optional[str] = None
        self._selected_event_id: Optional[int] = None

        self._apply_theme()
        self._build_layout()

    # ------------------------------------------------------------------
    # Theme and layout
    # ------------------------------------------------------------------
    def _apply_theme(self) -> None:
        self.bg = "#0b0f0b"
        self.panel = "#101810"
        self.fg = "#7ce07c"
        self.amber = "#e0b34a"
        self.red = "#e05a5a"
        self.dim = "#3f5f3f"
        self.root.configure(bg=self.bg)
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:  # pragma: no cover - theme not always present
            pass
        style.configure(".", background=self.bg, foreground=self.fg)
        style.configure("TLabel", background=self.bg, foreground=self.fg)
        style.configure("TFrame", background=self.bg)
        style.configure(
            "TLabelframe",
            background=self.panel,
            foreground=self.fg,
            bordercolor=self.dim,
        )
        style.configure(
            "TLabelframe.Label",
            background=self.panel,
            foreground=self.fg,
            font=("TkFixedFont", 9, "bold"),
        )
        style.configure("TEntry", fieldbackground="#071007", foreground=self.fg)
        style.configure("TButton", background="#14301a", foreground=self.fg)
        style.map("TButton", background=[("active", "#1d4524")])
        style.configure("Treeview", background="#071007", fieldbackground="#071007",
                        foreground=self.fg)
        style.configure("Treeview.Heading", background="#14301a", foreground=self.fg)

    def _build_layout(self) -> None:
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)

        target = ttk.Labelframe(self.root, text="TARGET COORDINATES")
        target.grid(row=0, column=0, sticky="ew", padx=6, pady=(6, 3))
        for column in range(7):
            target.columnconfigure(column, weight=1 if column in (1, 3, 5) else 0)

        ttk.Label(target, text="Date").grid(row=0, column=0, padx=(6, 2), pady=4)
        self.date_var = tk.StringVar()
        ttk.Entry(target, textvariable=self.date_var, width=12).grid(
            row=0, column=1, padx=2, pady=4, sticky="ew"
        )
        ttk.Label(target, text="Time").grid(row=0, column=2, padx=2)
        self.time_var = tk.StringVar()
        ttk.Entry(target, textvariable=self.time_var, width=7).grid(
            row=0, column=3, padx=2, pady=4, sticky="ew"
        )
        ttk.Label(target, text="Location").grid(row=0, column=4, padx=2)
        self.location_var = tk.StringVar()
        ttk.Entry(target, textvariable=self.location_var, width=24).grid(
            row=0, column=5, padx=2, pady=4, sticky="ew"
        )
        self.profile_var = tk.StringVar(value="standard")
        ttk.Combobox(
            target,
            textvariable=self.profile_var,
            values=list(self.engine.simulation_profiles),
            state="readonly",
            width=12,
        ).grid(row=0, column=6, padx=2)
        ttk.Button(target, text="ACQUIRE", command=self.on_acquire).grid(
            row=1, column=0, columnspan=2, padx=6, pady=(0, 6), sticky="ew"
        )
        ttk.Button(target, text="ABORT", command=self.on_abort).grid(
            row=1, column=2, columnspan=2, padx=2, pady=(0, 6), sticky="ew"
        )
        ttk.Button(target, text="SAVE OBSERVATION", command=self.on_save).grid(
            row=1, column=4, columnspan=3, padx=2, pady=(0, 6), sticky="ew"
        )

        body = ttk.Frame(self.root)
        body.grid(row=1, column=0, sticky="nsew", padx=6, pady=3)
        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=2)
        body.rowconfigure(0, weight=1)

        acquisition = ttk.Labelframe(
            body, text=f"ACQUISITION  ({SIMULATION_TAG} simulated readings only)"
        )
        acquisition.grid(row=0, column=0, sticky="nsew", padx=(0, 3))
        self.meter = tk.Canvas(
            acquisition,
            width=METER_WIDTH,
            height=METER_HEIGHT,
            bg="#050805",
            highlightthickness=1,
            highlightbackground=self.dim,
        )
        self.meter.pack(fill="x", padx=8, pady=(8, 2))
        self.meter_text = tk.Label(
            acquisition,
            text=f"{SIMULATION_TAG} idle — no simulated run in progress",
            bg=self.panel,
            fg=self.amber,
            font=("TkFixedFont", 10),
            anchor="w",
        )
        self.meter_text.pack(fill="x", padx=8)
        self.progress = ttk.Progressbar(acquisition, maximum=100)
        self.progress.pack(fill="x", padx=8, pady=6)

        evidence = ttk.Labelframe(body, text="HISTORICAL EVIDENCE (documented)")
        evidence.grid(row=0, column=1, sticky="nsew", padx=(3, 0))
        evidence.rowconfigure(1, weight=2)
        evidence.rowconfigure(3, weight=1)
        evidence.columnconfigure(0, weight=1)

        search_row = ttk.Frame(evidence)
        search_row.grid(row=0, column=0, sticky="ew", padx=6, pady=(6, 2))
        self.evidence_query = tk.StringVar()
        entry = ttk.Entry(search_row, textvariable=self.evidence_query)
        entry.pack(side="left", fill="x", expand=True)
        entry.bind("<Return>", lambda _e: self.on_search_evidence())
        ttk.Button(search_row, text="SEARCH", command=self.on_search_evidence).pack(
            side="left", padx=(4, 0)
        )

        self.evidence_tree = ttk.Treeview(
            evidence, columns=("date", "event", "source", "status"), show="headings",
            height=8,
        )
        for column, heading, width in (
            ("date", "Date", 80),
            ("event", "Event", 160),
            ("source", "Source", 110),
            ("status", "Status", 80),
        ):
            self.evidence_tree.heading(column, text=heading)
            self.evidence_tree.column(column, width=width, anchor="w")
        self.evidence_tree.grid(row=1, column=0, sticky="nsew", padx=6, pady=2)
        self.evidence_tree.bind("<<TreeviewSelect>>", self.on_select_event)

        self.evidence_detail = tk.Text(
            evidence, height=8, wrap="word", bg="#071007", fg=self.fg,
            insertbackground=self.fg,
        )
        self.evidence_detail.grid(row=2, column=0, sticky="nsew", padx=6, pady=2)
        self.evidence_detail.configure(state="disabled")

        log = ttk.Labelframe(body, text="OBSERVATION LOG")
        log.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(3, 0))
        log.columnconfigure(1, weight=1)
        ttk.Label(log, text="Filter").grid(row=0, column=0, padx=6, pady=4)
        self.log_query = tk.StringVar()
        log_entry = ttk.Entry(log, textvariable=self.log_query)
        log_entry.grid(row=0, column=1, sticky="ew", padx=4, pady=4)
        log_entry.bind("<Return>", lambda _e: self.on_search_log())
        ttk.Button(log, text="REFRESH", command=self.on_search_log).grid(
            row=0, column=2, padx=4, pady=4
        )
        self.log_tree = ttk.Treeview(
            log,
            columns=("id", "date", "time", "location", "signal", "status", "notes"),
            show="headings",
            height=6,
        )
        for column, heading, width in (
            ("id", "#", 40),
            ("date", "Date", 80),
            ("time", "Time", 50),
            ("location", "Location", 140),
            ("signal", "Sig", 40),
            ("status", "Status", 80),
            ("notes", "Notes", 200),
        ):
            self.log_tree.heading(column, text=heading)
            self.log_tree.column(column, width=width, anchor="w")
        self.log_tree.grid(row=1, column=0, columnspan=3, sticky="nsew", padx=6, pady=(0, 6))

        self.status_var = tk.StringVar(
            value=f"{SIMULATION_TAG} Ready. Database: (not shown)"
        )
        ttk.Label(
            self.root, textvariable=self.status_var, anchor="w",
            background="#071007", foreground=self.amber,
        ).grid(row=2, column=0, sticky="ew", padx=6, pady=(3, 6))

    # ------------------------------------------------------------------
    # Evidence panel
    # ------------------------------------------------------------------
    def on_search_evidence(self) -> None:
        self.evidence_tree.delete(*self.evidence_tree.get_children())
        try:
            rows = self.engine.search_history(
                query=self.evidence_query.get(), limit=100
            )
        except Exception as exc:
            self._set_status(f"Evidence search failed: {exc}", error=True)
            return
        for row in rows:
            self.evidence_tree.insert(
                "",
                "end",
                iid=str(row["id"]),
                values=(
                    row.get("event_date", ""),
                    row.get("title", ""),
                    row.get("source_name") or "—",
                    row.get("verification_status") or "unverified",
                ),
            )
        self._set_status(
            f"Evidence search returned {len(rows)} documented event(s)."
        )

    def on_select_event(self, _event: Any) -> None:
        selection = self.evidence_tree.selection()
        if not selection:
            return
        event_id = int(selection[0])
        detail = self.engine.get_event(event_id)
        if not detail:
            return
        self._selected_event_id = event_id
        text = (
            f"{detail.get('title')} ({detail.get('event_date')} "
            f"{detail.get('event_time') or ''})\n"
            f"Location: {detail.get('location_name') or 'unspecified'}\n\n"
            f"{detail.get('description') or ''}\n\n"
            f"Source: {detail.get('source_name') or 'unspecified'}\n"
            f"Reference: {detail.get('source_url') or 'none'}\n"
            f"Verification: {detail.get('verification_status') or 'unverified'} "
            f"(confidence: "
            f"{detail.get('confidence') if detail.get('confidence') is not None else 'n/a'})\n"
        )
        self.evidence_detail.configure(state="normal")
        self.evidence_detail.delete("1.0", "end")
        self.evidence_detail.insert("1.0", text)
        self.evidence_detail.configure(state="disabled")

    # ------------------------------------------------------------------
    # Acquisition
    # ------------------------------------------------------------------
    def on_acquire(self) -> None:
        try:
            target = self.engine.make_target(
                date=self.date_var.get().strip(),
                time=self.time_var.get().strip(),
                location_name=self.location_var.get().strip(),
            )
        except TargetValidationError as exc:
            self._set_status(f"Invalid target: {exc}", error=True)
            return
        try:
            self._sim = self.engine.begin_acquisition(
                target, profile_name=self.profile_var.get()
            )
        except KeyError as exc:
            self._set_status(str(exc), error=True)
            return
        self._cancel_poll()
        self._poll_acquisition()

    def on_abort(self) -> None:
        if self._sim is None or self._sim.finished:
            self._set_status("No simulated acquisition running.")
            return
        reading = self._sim.abort()
        self._cancel_poll()
        self._show_reading(reading)
        self._set_status("Simulated acquisition aborted.")

    def _poll_acquisition(self) -> None:
        if self._sim is None or self._sim.finished:
            return
        try:
            reading = self._sim.step()
        except RuntimeError:
            return
        self._show_reading(reading)
        if reading.status.value == "complete":
            self._set_status(
                f"{SIMULATION_TAG} run complete. Use SAVE OBSERVATION to log it."
            )
            return
        self._after_id = self.root.after(
            ACQ_POLL_MILLISECONDS, self._poll_acquisition
        )

    def on_save(self) -> None:
        if self._sim is None or self._sim.latest is None:
            self._set_status(
                "Nothing to save: run a simulated acquisition first.", error=True
            )
            return
        try:
            target = self.engine.make_target(
                date=self.date_var.get().strip(),
                time=self.time_var.get().strip(),
                location_name=self.location_var.get().strip(),
            )
            self.engine.record_observation(
                target,
                reading=self._sim.latest,
                session_id=self.engine.ensure_session(),
                event_id=self._selected_event_id,
                notes="Recorded from graphical interface",
            )
            self.on_search_log()
            self._set_status(
                f"Observation saved ({SIMULATION_TAG} data flagged in log)."
            )
        except (TargetValidationError, Exception) as exc:
            self._set_status(f"Could not save observation: {exc}", error=True)

    # ------------------------------------------------------------------
    # Observation log
    # ------------------------------------------------------------------
    def on_search_log(self) -> None:
        self.log_tree.delete(*self.log_tree.get_children())
        try:
            rows = self.engine.search_observations(
                query=self.log_query.get(), limit=200
            )
        except Exception as exc:
            self._set_status(f"Log search failed: {exc}", error=True)
            return
        for row in rows:
            signal = (
                f"{row['signal_strength']:.0f}"
                if row.get("signal_strength") is not None
                else "—"
            )
            self.log_tree.insert(
                "",
                "end",
                values=(
                    row.get("id", ""),
                    row.get("target_date", ""),
                    row.get("target_time") or "—",
                    row.get("location_name") or "—",
                    signal,
                    row.get("acquisition_status") or "—",
                    row.get("notes") or "",
                ),
            )
        self._set_status(f"Observation log shows {len(rows)} entry(ies).")

    # ------------------------------------------------------------------
    # Rendering helpers
    # ------------------------------------------------------------------
    def _show_reading(self, reading: SignalReading) -> None:
        self.meter.delete("all")
        strength_color = self.fg
        if reading.status.value in ("degraded", "lost"):
            strength_color = self.red
        filled = int(round(reading.signal_strength / 100.0 * METER_WIDTH))
        self.meter.create_rectangle(
            2, 2, 2 + filled, METER_HEIGHT - 2,
            fill=strength_color, outline="",
        )
        interference = int(round(reading.interference_level / 100.0 * METER_WIDTH))
        if interference > 0:
            for start in range(filled, min(METER_WIDTH - 2, filled + interference), 8):
                self.meter.create_rectangle(
                    start, 2, min(start + 4, METER_WIDTH - 2), METER_HEIGHT - 2,
                    fill=self.red, outline="",
                )
        self.meter_text.configure(
            text=(
                f"{SIMULATION_TAG} STR {reading.signal_strength:5.1f}   "
                f"INTF {reading.interference_level:5.1f}   "
                f"{reading.status.value.upper()}"
            ),
            fg=strength_color,
        )
        self.progress.configure(maximum=reading.total_steps, value=reading.step)
        self._set_status(reading.message)

    def _set_status(self, text: str, error: bool = False) -> None:
        self.status_var.set(f"{SIMULATION_TAG} {text}" if not error else text)

    def _cancel_poll(self) -> None:
        if self._after_id is not None:
            self.root.after_cancel(self._after_id)
            self._after_id = None

    # ------------------------------------------------------------------
    # Run
    # ------------------------------------------------------------------
    def run(self) -> None:
        self.on_search_evidence()
        self.on_search_log()
        self.root.mainloop()


def run(engine: ChronovisorEngine) -> None:
    """Run the Tkinter graphical interface."""
    ChronovisorGUI(engine).run()
