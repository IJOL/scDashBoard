"""The CAPTURES page: record, the list of captures, and the player bar.

Recording and playing go through the CaptureController, the old window's
rules included. A capture loads in a worker thread (a capture is about
66 MiB), and Record and Open wait for it. The controller ends a recording
when a capture starts and never records a replay. Stop brings live telemetry
back only when it ran before Play.

The list is the captures folder's *.jsonl, newest first, without the replay
tool's *.sent.jsonl. Its rows are keyed by the file's path, and the capture
playing is marked. Play, rename and delete are the row's actions, and a
double click plays. A rename keeps the .jsonl, and delete asks first and
sends the file to the Recycle Bin.

Everything that touches the desktop is a seam the tests replace: the file
chooser, the Recycle Bin and the confirm dialog. The window calls refresh()
on its tick for the recording line, and refresh_list() when the tab shows.
"""

import datetime
import json
import logging
import math
import os
import threading
from pathlib import Path

import wx
from wxhud import Button, Label, Section, Segmented, Slider, Table, TableColumn
from wxhud import confirm as hud_confirm
from wxhud.layout import Column, Row
from wxhud.scroll import ScrollView
from wxhud.theme import DEFAULT_THEME as T

from ..core.channels import PLAYBACK_CHANNEL
from ..services.capture import SPEEDS, captures_dir, read_capture
from .hud_parts import set_caption
from .view_text import format_clock, fraction_seconds, playback_text, slider_fraction

log = logging.getLogger(__name__)

CAPTURE_SUFFIX = ".jsonl"
SENT_SUFFIX = ".sent.jsonl"  # what the replay tool writes next to a capture
RECORD, STOP_RECORDING = "Record", "Stop recording"
PAUSE, RESUME = "Pause", "Resume"
PLAYING_MARK = "\u25b6"
HEAD_LINES = 50          # lines read at most to find the first timestamp
TAIL_BYTES = 64 * 1024   # bytes read from the end to find the last one
INVALID_CHARS = frozenset('<>:"/\\|?*')
RESERVED_NAMES = frozenset({"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
                            *(f"LPT{i}" for i in range(1, 10))})

# SHFileOperationW: delete to the Recycle Bin, with no dialog of its own
FO_DELETE = 0x3
FOF_SILENT = 0x4
FOF_NOCONFIRMATION = 0x10
FOF_ALLOWUNDO = 0x40
FOF_NOERRORUI = 0x400
FOF_WANTNUKEWARNING = 0x4000  # a file that cannot be recycled is deleted only after a warning
RECYCLE_FLAGS = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI | FOF_WANTNUKEWARNING


# -- the duration, from the first and the last lines ---------------------------------------

def _timestamp(raw):
    """The `t` of one capture line (bytes), or None."""
    try:
        value = float(json.loads(raw)["t"])
    except (ValueError, TypeError, KeyError, OverflowError):
        return None
    return value if math.isfinite(value) else None


def capture_duration(path) -> float:
    """Seconds between the first and the last record's timestamps, read
    from the head and the tail of the file only (a capture is tens of MiB);
    a broken line at either end is passed over. 0.0 when unreadable."""
    try:
        with open(path, "rb") as handle:
            first = None
            for _ in range(HEAD_LINES):
                line = handle.readline()
                if not line:
                    break
                if line.strip():
                    first = _timestamp(line.strip())
                    if first is not None:
                        break
            if first is None:
                return 0.0
            handle.seek(0, os.SEEK_END)
            size = handle.tell()
            handle.seek(max(0, size - TAIL_BYTES))
            tail = handle.read()
    except OSError:
        return 0.0
    for raw in reversed(tail.splitlines()):
        raw = raw.strip()
        if raw:
            last = _timestamp(raw)
            if last is not None:
                return max(0.0, last - first)
    return 0.0


def _size_text(size):
    if size >= 1024 * 1024:
        return f"{size / (1024 * 1024):.1f} MB"
    return f"{math.ceil(size / 1024)} KB"


def _name_problem(name):
    """Why `name` (ending in .jsonl) cannot be a capture's name, or ""."""
    stem = name[:-len(CAPTURE_SUFFIX)]
    if not stem.strip():
        return "the name is empty"
    if any(char in INVALID_CHARS or ord(char) < 32 for char in name):
        return 'a name cannot hold < > : " / \\ | ? *'
    if name.lower().endswith(SENT_SUFFIX):
        return "names ending in .sent.jsonl belong to the replay tool"
    if stem.split(".")[0].strip().upper() in RESERVED_NAMES:
        return f"{stem} is a name Windows reserves"
    if stem.endswith((" ", ".")):
        return "a name cannot end in a space or a dot"
    return ""


# -- the desktop, behind seams ---------------------------------------------------------------

def _capture_chooser(folder):
    """The default choose_file: a modal file dialog, built only when called."""

    def choose():
        start = str(folder) if Path(folder).is_dir() else ""
        dialog = wx.FileDialog(None, "Play a capture", defaultDir=start,
                               wildcard="Captures (*.jsonl)|*.jsonl|All files (*.*)|*.*",
                               style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST)
        try:
            return dialog.GetPath() if dialog.ShowModal() == wx.ID_OK else None
        finally:
            dialog.Destroy()

    return choose


def recycle_file(path) -> bool:
    """Send a file to the Recycle Bin (SHFileOperationW, undoable, silent);
    True when it went. A drive with no Recycle Bin (a USB stick, a network
    share) would delete it for good: Windows warns first, never silently."""
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                    ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_ushort),
                    ("fAnyOperationsAborted", wintypes.BOOL), ("hNameMappings", ctypes.c_void_p),
                    ("lpszProgressTitle", wintypes.LPCWSTR)]

    operation = SHFILEOPSTRUCTW()
    operation.hwnd = None
    operation.wFunc = FO_DELETE
    operation.pFrom = str(Path(path).resolve()) + "\0"  # the list ends in two NULs
    operation.pTo = None
    operation.fFlags = RECYCLE_FLAGS
    result = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(operation))
    return result == 0 and not operation.fAnyOperationsAborted


def _confirm_delete(title, message):
    return hud_confirm(None, title, message, ok="Delete", danger=True)


# -- the page --------------------------------------------------------------------------------

class CapturesPage:
    """The CAPTURES tab. `widget` is its wxhud root (a ScrollView)."""

    def __init__(self, bus, captures, folder=None, choose_file=None, recycle=None, confirm=None):
        self._bus = bus
        self._captures = captures
        self._folder = Path(folder) if folder is not None else captures_dir()
        self._choose_file = choose_file or _capture_chooser(self._folder)
        self._recycle = recycle or recycle_file
        self._confirm = confirm or _confirm_delete
        self._closed = False
        self._loading = False
        self._was_recording = False
        self._playback = None        # the player's last status while a capture plays
        self._playing_name = None    # the file playing, as the player names it
        self._listing = []           # [(path, mtime, size, duration)], newest first
        self._durations = {}         # (path, mtime, size) -> seconds

        self.record_button = Button(RECORD, on_click=self.toggle_record)
        self.record_line = Label("", color=T.dim)
        self.record_line.flex = 1
        self.open_button = Button("Open\u2026", on_click=self.open_file)
        self.message = Label("", color=T.dim)
        self.message.flex = 1
        self.table = Table(
            [TableColumn("", width=18), TableColumn("Name", flex=3), TableColumn("Date", flex=2),
             TableColumn("Length", width=64), TableColumn("Size", width=72),
             TableColumn("", width=72)],  # room for the icons, which are painted over the end of the row
            rows=[], on_activate=self._play_key,
            actions=[("play", self._play_key), ("rename", self._rename_key), ("delete", self._delete_key)],
            on_rename=self._renamed, rename_column=1, empty="No captures yet")
        self.pause_button = Button(PAUSE, on_click=self._pause)
        self.speed = Segmented([f"{speed:g}\u00d7" for speed in SPEEDS], on_change=self._set_speed)
        self.stop_button = Button("Stop", on_click=self._stop)
        self.time_line = Label("", color=T.dim)
        self.time_line.flex = 1
        self.slider = Slider(0.0, on_commit=self._seek)

        self.widget = ScrollView(Column(
            Section("RECORD", Row(self.record_button, self.record_line, gap=10, align="center")),
            Section("CAPTURES", Row(self.open_button, self.message, gap=10, align="center"), self.table),
            Section("PLAYER", Row(self.pause_button, self.speed, self.stop_button, self.time_line,
                                  gap=10, align="center"), self.slider),
            padding=12, gap=10))
        self._subscription = bus.subscribe(
            PLAYBACK_CHANNEL, lambda message: wx.CallAfter(self._on_playback, message.content))
        self.refresh_list()
        self._sync()

    # -- the list --------------------------------------------------------------------------

    def refresh_list(self):
        """Read the folder again: a file deleted, renamed or written outside
        the page shows as it is now."""
        listing = []
        try:
            entries = list(self._folder.iterdir())
        except OSError:
            entries = []
        for path in entries:
            name = path.name.lower()
            if not name.endswith(CAPTURE_SUFFIX) or name.endswith(SENT_SUFFIX):
                continue
            try:
                if not path.is_file():
                    continue
                info = path.stat()
            except OSError:
                continue  # gone or unreadable since the folder was read
            cached = (str(path), info.st_mtime, info.st_size)
            if cached not in self._durations:
                self._durations[cached] = capture_duration(path)
            listing.append((path, info.st_mtime, info.st_size, self._durations[cached]))
        listing.sort(key=lambda entry: (-entry[1], entry[0].name.lower()))
        self._listing = listing
        self._show_rows()

    def _show_rows(self):
        rows = []
        for path, mtime, size, duration in self._listing:
            playing = self._playing_name is not None and path.name == self._playing_name
            date = datetime.datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M")
            rows.append((str(path), [(PLAYING_MARK, T.cyan) if playing else "", path.name, date,
                                     format_clock(duration), _size_text(size)]))
        self.table.set_rows(rows)

    # -- recording -------------------------------------------------------------------------

    def toggle_record(self):
        captures = self._captures
        if captures.recording:
            path, frames = captures.stop_recording()
            self._saved_line(path, frames)
            self._was_recording = False
            self.refresh_list()
        else:
            try:
                path = captures.record()
            except (OSError, RuntimeError) as exc:
                self.record_line.set_text(f"Cannot record: {exc}")
            else:
                self.record_line.set_text(f"Recording {Path(path).name}")
                self._was_recording = True
        self._sync()

    def _saved_line(self, path, frames):
        text = f"Saved {Path(path).name} ({frames} frames)"
        error = getattr(self._captures.recorder, "error", None)
        if error:
            text += f", last write failed: {error}"  # the last lines never reached the disk
        self.record_line.set_text(text)

    def refresh(self):
        """The window's tick: the recording line (the frame count, or why the
        disk stopped it) and what the buttons offer."""
        if self._closed:
            return
        recorder = self._captures.recorder
        if self._captures.recording:
            self._was_recording = True
            self.record_line.set_text(f"Recording {Path(recorder.path).name}  {recorder.frames} frames")
        elif self._was_recording and not self._loading:
            self._was_recording = False
            if recorder.error:
                self.record_line.set_text(f"Recording stopped: {recorder.error}")
            self.refresh_list()
        self._sync()

    # -- playing ---------------------------------------------------------------------------

    @property
    def loading(self) -> bool:
        return self._loading

    def open_file(self):
        """Open...: play a capture chosen anywhere."""
        if self._loading:
            return
        chosen = self._choose_file()
        if chosen:
            self.play(chosen)

    def play(self, path):
        """Load `path` in a worker thread, then hand it to the controller; a
        second Play during a load is dropped."""
        if self._loading or self._closed:
            return
        path = Path(path)
        self._loading = True
        self.message.set_text(f"Loading {path.name}\u2026")
        self._sync()
        threading.Thread(target=self._load_worker, args=(path,), name="capture-load", daemon=True).start()

    def _load_worker(self, path):
        try:
            records, says = read_capture(path)
        except Exception as exc:  # anything unreadable: a dying worker would leave the page loading
            wx.CallAfter(self._load_failed, path, exc)
            return
        if not records:
            wx.CallAfter(self._load_failed, path, ValueError(f"no frames in {path.name}"))
            return
        wx.CallAfter(self._load_done, path, records, says)

    def _load_failed(self, path, exc):
        if self._closed:
            return
        self._loading = False
        self.message.set_text(f"Cannot play {path.name}: {exc}")
        self._sync()

    def _load_done(self, path, records, says=()):
        if self._closed:
            return  # the page went while the capture loaded: nothing is handed over
        self._loading = False
        # read now, not at click time: a recording started during the load
        # ends here, and its Saved line shows
        was_recording = self._captures.recording or self._was_recording
        try:
            self._captures.play_records(records, path.name, says)
        except (OSError, ValueError, RuntimeError) as exc:
            self.message.set_text(f"Cannot play {path.name}: {exc}")
            self._sync()
            return
        if was_recording:
            recorder = self._captures.recorder
            self._saved_line(recorder.path, recorder.frames)
            self._was_recording = False
            self.refresh_list()
        self.message.set_text("")
        self._playback = None
        self._playing_name = path.name
        self.speed.set_index(0)
        self.time_line.set_text(path.name)
        self._show_rows()
        self._sync()

    def _on_playback(self, status):
        if self._closed:
            return
        status = status or {}
        if status.get("state") == "stopped":
            self._clear_playback()
            return
        self._playback = status
        self.time_line.set_text(playback_text(status))
        self.slider.set_value(slider_fraction(float(status.get("position_s") or 0.0),
                                              float(status.get("duration_s") or 0.0)))  # held: ignored
        speed = float(status.get("speed") or 1.0)
        self.speed.set_index(min(range(len(SPEEDS)), key=lambda i: abs(SPEEDS[i] - speed)))
        name = status.get("file") or self._playing_name
        if name != self._playing_name:
            self._playing_name = name
            self._show_rows()
        self._sync()

    def _clear_playback(self):
        self._playback = None
        self.time_line.set_text("")
        self.slider.set_value(0.0)
        if self._playing_name is not None:
            self._playing_name = None
            self._show_rows()
        self._sync()

    def _pause(self):
        player = self._captures.player
        if player is None:
            return
        if (self._playback or {}).get("state") == "paused":
            player.resume()
        else:
            player.pause()

    def _set_speed(self, index):
        player = self._captures.player
        if player is not None and 0 <= index < len(SPEEDS):
            player.set_speed(SPEEDS[index])

    def _seek(self, value):
        """The time bar was released: seek there (never while it is held)."""
        player = self._captures.player
        if player is not None:
            player.seek(fraction_seconds(value, float((self._playback or {}).get("duration_s") or 0.0)))

    def _stop(self):
        self._captures.stop_playback()  # live telemetry comes back only if it ran before Play
        self._clear_playback()

    # -- the row actions ---------------------------------------------------------------------

    def _play_key(self, key):
        self.play(key)

    def _rename_key(self, key):
        self.table.start_rename(key)

    def _renamed(self, key, text):
        self.rename(key, text)

    def rename(self, path, text):
        """Rename a capture; the .jsonl stays, and a taken or invalid name is
        refused with the reason."""
        source = Path(path)
        name = str(text).strip()
        if not name.lower().endswith(CAPTURE_SUFFIX):
            name += CAPTURE_SUFFIX
        problem = _name_problem(name)
        if problem:
            self.message.set_text(f"Cannot rename {source.name}: {problem}")
            return
        target = source.with_name(name)
        if target.exists() and target.name.lower() != source.name.lower():
            self.message.set_text(f"Cannot rename {source.name}: {name} is taken")
            return
        try:
            source.rename(target)
        except OSError as exc:
            self.message.set_text(f"Cannot rename {source.name}: {exc}")
            return
        self.message.set_text(f"Renamed to {name}")
        self.refresh_list()

    def _delete_key(self, key):
        self.delete(key)

    def delete(self, path):
        """Ask, then send the capture to the Recycle Bin."""
        name = Path(path).name
        if not self._confirm("Delete capture", f"Send {name} to the Recycle Bin?"):
            return
        try:
            sent = bool(self._recycle(str(path)))
        except Exception:  # the Recycle Bin's failure is shown, never raised into the click
            log.exception("could not recycle %s", path)
            sent = False
        self.message.set_text(f"Sent {name} to the Recycle Bin" if sent else f"Cannot delete {name}")
        self.refresh_list()

    # -- state -----------------------------------------------------------------------------

    def _sync(self):
        """Enable what applies: Record while no capture plays or loads, Open
        while nothing loads, the player bar while a capture plays (Pause
        not at the end: the time bar seeks back first)."""
        captures = self._captures
        playing = bool(captures.playing)
        set_caption(self.record_button, STOP_RECORDING if captures.recording else RECORD)
        self.record_button.set_enabled(not playing and not self._loading)
        self.open_button.set_enabled(not self._loading)
        playback = self._playback or {}
        set_caption(self.pause_button, RESUME if playback.get("state") == "paused" else PAUSE)
        self.pause_button.set_enabled(playing and not playback.get("ended"))
        for control in (self.speed, self.stop_button, self.slider):
            control.set_enabled(playing)

    def close(self):
        """Unsubscribe; a load still in flight hands nothing over. A second
        close() does nothing."""
        if self._closed:
            return
        self._closed = True
        self._bus.unsubscribe(self._subscription)
