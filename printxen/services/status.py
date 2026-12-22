"""Human-friendly decoding of printer status and refusal errors.

The library (``timiniprint``) reports printer conditions as stable reason
codes plus a family-specific detail string.  This module turns those into a
small, UI-agnostic ``PrinterIssue`` with an i18n key, so both the desktop and
the mobile interface can explain *why* a job was refused instead of showing a
raw protocol message.

For the V5X family the start-print command (0xA9) is answered with a one byte
status:

* ``0x00`` — the page was accepted;
* ``0x01`` — the printer is still busy with the previous page (the library
  retries this automatically);
* ``0x02`` — the printer refused to start.  Firmware does not tell which
  physical condition caused it, so PrintXen asks the user to check paper,
  the cover latch and the battery charge;
* any other value — an unspecified refusal.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from timiniprint.printing.errors import PrinterNotReadyError
from timiniprint.protocol.status import PrinterStatusCode

# Status byte values of the V5X 0xA9 (start print) acknowledgement.
V5X_START_OK = 0x00
V5X_START_BUSY = 0x01
V5X_START_REJECTED = 0x02

# Battery percentage at or below which V5X printing is not started.
V5X_LOW_BATTERY_PERCENT = 10

_V5X_REJECT_RE = re.compile(r"V5X start print was rejected \(status=0x([0-9a-fA-F]+)\)")
_V5X_ERROR_RE = re.compile(r"V5X printer error: group=0x([0-9a-fA-F]+), code=0x([0-9a-fA-F]+)")

# Error codes reported in the V5X 0xA1 status frame (error group 0x01).
# Mirrors the decoding performed by the library's V5X runtime controller.
_V5X_ERROR_KEYS: dict[int, tuple[str, str]] = {
    0x01: ("paper_out", "status.paper_out"),
    0x09: ("paper_out", "status.paper_out"),
    0x04: ("overheated", "status.overheated"),
    0x08: ("low_battery", "status.low_battery"),
}


@dataclass(frozen=True)
class V5XStatus:
    """Snapshot of the last V5X 0xA1 status frame."""

    task_state: int = 0
    battery_percent: int | None = None
    temperature_c: int | None = None
    error_group: int = 0
    error_code: int = 0
    firmware: str = ""

    @property
    def is_busy(self) -> bool:
        return self.task_state != 0

    @property
    def has_error(self) -> bool:
        return self.error_group != 0 or self.error_code != 0


@dataclass(frozen=True)
class PrinterIssue:
    """A decoded, translatable reason why the printer cannot print now."""

    kind: str
    message_key: str
    status: int | None = None
    group: int | None = None
    code: int | None = None
    percent: int | None = None

    def text(self, language: str) -> str:
        from ..i18n import tr

        return tr(
            language,
            self.message_key,
            status=self._status_text(),
            percent="" if self.percent is None else self.percent,
        )

    def _status_text(self) -> str:
        if self.status is not None:
            return f"0x{self.status:02x}"
        if self.group is not None:
            code = 0 if self.code is None else self.code
            return f"0x{self.group:02x}/0x{code:02x}"
        return "?"


class PrinterIssueError(RuntimeError):
    """Raised by the service when a pre-flight check found a blocking condition."""

    def __init__(self, issue: PrinterIssue) -> None:
        self.issue = issue
        super().__init__(issue.text("ru"))


def issue_for_v5x_status(status: V5XStatus) -> PrinterIssue | None:
    """Return the blocking condition described by a status frame, if any."""
    if status.has_error:
        kind, key = _V5X_ERROR_KEYS.get(status.error_code, ("printer_error", "status.printer_error"))
        return PrinterIssue(
            kind=kind,
            message_key=key,
            group=status.error_group,
            code=status.error_code,
        )
    if status.battery_percent is not None and status.battery_percent <= V5X_LOW_BATTERY_PERCENT:
        return PrinterIssue(
            kind="low_battery",
            message_key="status.low_battery_percent",
            percent=status.battery_percent,
        )
    return None


def decode_printer_error(exc: BaseException) -> PrinterIssue | None:
    """Decode a ``PrinterNotReadyError`` (or similar) into a ``PrinterIssue``."""
    text = str(exc).strip()
    if isinstance(exc, PrinterIssueError):
        return exc.issue
    if not text:
        return None

    reject = _V5X_REJECT_RE.search(text)
    if reject:
        status = int(reject.group(1), 16)
        if status == V5X_START_REJECTED:
            return PrinterIssue("rejected", "status.rejected_0x02", status=status)
        return PrinterIssue("rejected", "status.rejected_other", status=status)

    v5x_error = _V5X_ERROR_RE.search(text)
    if v5x_error:
        group = int(v5x_error.group(1), 16)
        code = int(v5x_error.group(2), 16)
        kind, key = _V5X_ERROR_KEYS.get(code, ("printer_error", "status.printer_error"))
        return PrinterIssue(kind=kind, message_key=key, group=group, code=code)

    if "Timed out waiting for V5X printer to accept the page" in text:
        return PrinterIssue("busy", "status.busy_timeout")

    if not isinstance(exc, PrinterNotReadyError):
        return None

    by_reason = {
        PrinterStatusCode.PAPER_OUT: ("paper_out", "status.paper_out"),
        PrinterStatusCode.COVER_OPEN: ("cover_open", "status.cover_open"),
        PrinterStatusCode.OVERHEATED: ("overheated", "status.overheated"),
        PrinterStatusCode.LOW_BATTERY: ("low_battery", "status.low_battery"),
        PrinterStatusCode.BUSY: ("busy", "status.busy"),
        PrinterStatusCode.NOT_READY: ("not_ready", "status.not_ready"),
        PrinterStatusCode.PRINTER_ERROR: ("printer_error", "status.printer_error"),
        PrinterStatusCode.RIBBON_ERROR: ("printer_error", "status.printer_error"),
        PrinterStatusCode.CUTTER_ERROR: ("printer_error", "status.printer_error"),
    }
    for reason in exc.reasons:
        if reason is PrinterStatusCode.NOT_READY:
            # Generic refusal; if another, more specific reason is present it
            # is picked on the next loop iteration.
            continue
        kind, key = by_reason[reason]
        return PrinterIssue(kind, key)
    return PrinterIssue("not_ready", "status.not_ready")
