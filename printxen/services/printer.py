"""Printer scanning, connection and print jobs (UI-agnostic, asyncio based).

The service owns a dedicated background asyncio event loop.  Every public
operation is an ``async`` method that can be awaited directly from Flet's
``page.run_task()``: the coroutine is executed on the worker loop (so blocking
Bluetooth I/O never freezes the interface) and its result is delivered back
to the caller's loop.

State changes are published as plain callbacks registered with
``service.on(event, callback)``.  Callbacks are invoked on the worker loop;
the UI layer is responsible for marshalling them to its own loop.

Bluetooth transport
-------------------
On desktop (Windows/macOS/Linux) the transport is ``timiniprint``'s
Bleak-based connector.  On Android, where ``bleak`` has no backend, an
optional native bridge can be registered with ``register_mobile_backend``;
until one is registered the service reports a clear, translatable error
instead of crashing.
"""
from __future__ import annotations

import asyncio
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from timiniprint import reporting
from timiniprint.devices import PrinterCatalog, PrinterDevice, ResolvedBluetoothTarget
from timiniprint.printing.builder import PrintJobBuilder
from timiniprint.printing.connected import ConnectedPrinter, connect_printer
from timiniprint.printing.runtime.v5x import V5XRuntimeController
from timiniprint.printing.settings import PrintSettings
from timiniprint.protocol import PrinterProtocol
from timiniprint.protocol.families.v5x import V5X_STATUS_POLL_PACKET
from timiniprint.protocol.family import ProtocolFamily
from timiniprint.protocol.packet import prefixed_packet_opcode, prefixed_packet_payload
from timiniprint.transport.bluetooth import (
    BleakBluetoothConnector,
    BluetoothDiscovery,
    BluetoothScanResult,
)

from .preview import ImageAdjustments, get_pdf_renderer, prepared_input
from .status import PrinterIssueError, V5XStatus, decode_printer_error, issue_for_v5x_status

# Pause after the BLE link is up so the V5X firmware settles before the first
# command is sent (the library itself only waits 200 ms before its init packet).
V5X_SETTLE_SECONDS = 0.8
# How long to wait for the 0xA1 status frame after sending the 0xA3 poll.
V5X_STATUS_TIMEOUT_SECONDS = 1.5


class AndroidBleUnavailableError(RuntimeError):
    """Raised on Android when no native BLE bridge has been registered."""


# ---------------------------------------------------------------------------
# Mobile (Android) backend hook
# ---------------------------------------------------------------------------
_mobile_backend_factory: Callable[[PrinterCatalog], MobileBackend] | None = None


class MobileBackend:
    """Interface of a native BLE bridge usable on Android.

    ``discovery`` must implement ``scan_report_blocking(timeout)`` and
    ``devices_for_display`` / ``manual_targets_for_display`` like
    ``timiniprint.transport.bluetooth.BluetoothDiscovery``; ``connector`` must
    implement ``async connect(device)`` returning a connection compatible with
    ``timiniprint.printing.connected.connect_printer``.
    """

    def __init__(self, discovery: Any, connector: Any) -> None:
        self.discovery = discovery
        self.connector = connector


def register_mobile_backend(factory: Callable[[PrinterCatalog], MobileBackend] | None) -> None:
    """Register (or clear) the native BLE backend used on Android."""
    global _mobile_backend_factory
    _mobile_backend_factory = factory


def is_mobile_platform() -> bool:
    """True when running inside an Android (or iOS) app package."""
    import os

    return sys.platform in ("android", "ios") or os.environ.get("PRINTXEN_PLATFORM", "").lower() == "android"


# ---------------------------------------------------------------------------
# V5X controller with an explicit status pre-flight
# ---------------------------------------------------------------------------
class V5XStatusController(V5XRuntimeController):
    """V5X runtime controller that can query printer status on demand.

    Before the first job it waits ``V5X_SETTLE_SECONDS`` after the BLE link is
    established.  ``query_status()`` sends the 0xA3 status poll and parses the
    0xA1 reply (task state, battery, temperature, error group/code).
    """

    def __init__(self, *, settle_seconds: float = V5X_SETTLE_SECONDS) -> None:
        super().__init__()
        self._settle_seconds = settle_seconds
        self._session: Any = None
        self._status: V5XStatus | None = None
        self._settled = False
        self.diagnostics: dict[str, Any] = {}
        self._frames: list[str] = []

    def handle_notification(self, session, payload: bytes) -> None:
        if len(self._frames) < 80:
            self._frames.append(payload.hex())
        super().handle_notification(session, payload)
        if prefixed_packet_opcode(payload, ProtocolFamily.V5X) == 0xA1:
            parsed = self.parse_status_frame(payload)
            if parsed is not None:
                self._status = parsed

    # -- lifecycle ---------------------------------------------------------
    async def after_prepare(self, session, *, timeout: float) -> None:
        await super().after_prepare(session, timeout=timeout)
        self._session = session
        if not self._settled:
            if self._settle_seconds > 0:
                await asyncio.sleep(self._settle_seconds)
            self._settled = True
            await self.query_status()

    def latest_status(self) -> V5XStatus | None:
        return self._status

    # -- status query ------------------------------------------------------
    async def query_status(self, *, timeout: float = V5X_STATUS_TIMEOUT_SECONDS) -> V5XStatus | None:
        """Ask the printer for a fresh 0xA1 status frame.

        Returns ``None`` when the transport cannot answer the poll (the caller
        should then simply proceed without blocking the user).
        """
        session = self._session
        if session is None or not session.can_send_control_packet():
            self.diagnostics = {"session": session is not None, "can_send": False}
            return None
        diag: dict[str, Any] = {
            "atomic": bool(session.can_send_control_packet_wait_notification()),
            "wait": bool(session.can_wait_for_notification()),
            "error": None,
            "reply": None,
        }
        # The printer acknowledges the 0xA3 poll with a 0xA3 frame; 0xA1 status
        # frames (task state, battery, temperature, errors) are sent by the
        # firmware on its own.  Accept either frame as a successful answer.
        self.diagnostics = diag
        reply: bytes | None = None
        is_status_frame = (
            lambda payload: prefixed_packet_opcode(payload, ProtocolFamily.V5X) in (0xA1, 0xA3)
        )
        try:
            if diag["atomic"]:
                reply = await session.send_control_packet_wait_notification(
                    V5X_STATUS_POLL_PACKET,
                    label="V5X status poll 0xa3",
                    match=is_status_frame,
                    timeout=timeout,
                    required=False,
                )
            else:
                sent = await session.send_control_packet(V5X_STATUS_POLL_PACKET, timeout=timeout)
                if sent and diag["wait"]:
                    reply = await session.wait_for_notification(
                        "V5X status reply 0xa3",
                        is_status_frame,
                        timeout=timeout,
                        required=False,
                    )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            diag["error"] = f"{type(exc).__name__}: {exc}"
            return None
        diag["reply"] = reply.hex() if reply else None
        if not reply:
            return None
        if prefixed_packet_opcode(reply, ProtocolFamily.V5X) == 0xA1:
            status = self.parse_status_frame(reply)
            if status is not None:
                self._status = status
                return status
        # 0xA3 acknowledgement (or an unparsable 0xA1): report the latest known
        # printer state collected from status frames.
        status = self.status_from_state()
        self._status = status
        return status

    def status_from_state(self) -> V5XStatus:
        """Build a snapshot from the controller state updated by 0xA1 frames."""
        try:
            snapshot = self.debug_snapshot()
        except Exception:
            snapshot = {}
        battery = snapshot.get("battery_level")
        temperature = snapshot.get("temperature_c")
        return V5XStatus(
            task_state=int(snapshot.get("task_state") or 0),
            battery_percent=int(battery) if battery is not None else None,
            temperature_c=int(temperature) if temperature is not None else None,
            error_group=int(snapshot.get("error_group") or 0),
            error_code=int(snapshot.get("error_code") or 0),
            firmware=str(snapshot.get("firmware_version") or ""),
        )

    def parse_status_frame(self, frame: bytes) -> V5XStatus | None:
        """Decode a 0xA1 status frame into a :class:`V5XStatus` snapshot."""
        raw = prefixed_packet_payload(frame, ProtocolFamily.V5X)
        if raw is None or len(raw) < 8:
            return None
        firmware = ""
        try:
            firmware = str(self.debug_snapshot().get("firmware_version") or "")
        except Exception:
            firmware = ""
        return V5XStatus(
            task_state=raw[0],
            battery_percent=raw[3],
            temperature_c=raw[4],
            error_group=raw[6],
            error_code=raw[7],
            firmware=firmware,
        )


# ---------------------------------------------------------------------------
# Data holders
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ScanOutcome:
    devices: list[PrinterDevice]
    manual_targets: list[ResolvedBluetoothTarget]
    failures: list[tuple[str, str]]
    raw_endpoint_count: int


class AsyncRunner:
    """A tiny persistent asyncio event loop running in a daemon thread."""

    def __init__(self) -> None:
        self._loop = asyncio.new_event_loop()
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, name="printxen-async", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=2.0)

    def _run(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._ready.set()
        try:
            self._loop.run_forever()
            pending = [task for task in asyncio.all_tasks(self._loop) if not task.done()]
            for task in pending:
                task.cancel()
            if pending:
                self._loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        finally:
            self._loop.close()

    def submit(self, coro, callback: Callable | None = None):
        self._ready.wait(timeout=2.0)
        future = asyncio.run_coroutine_threadsafe(coro, self._loop)
        if callback is not None:
            future.add_done_callback(callback)
        return future

    async def run(self, coro):
        """Await ``coro`` on the worker loop from any other asyncio loop."""
        return await asyncio.wrap_future(self.submit(coro))

    def call_soon(self, fn: Callable, *args) -> None:
        if not self._loop.is_closed():
            self._loop.call_soon_threadsafe(fn, *args)

    def stop(self, timeout: float = 2.0) -> None:
        if self._loop.is_closed():
            return
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout=timeout)


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------
class PrinterService:
    """Asyncio-friendly facade over ``timiniprint``.

    Events (registered with :meth:`on`):
      scan_started(), scan_finished(ScanOutcome), scan_failed(str)
      connecting(str), connected(PrinterDevice), connect_failed(str)
      disconnecting(), disconnected(), disconnect_failed(str)
      print_started(), print_finished(), print_failed(str, PrinterIssue | None)
      motion_started(str), motion_finished(str), motion_failed(str, str)
      status(V5XStatus)
    """

    def __init__(self, catalog: PrinterCatalog, *, reporter: Any = None) -> None:
        self.catalog = catalog
        self.reporter = reporter or reporting.DUMMY_REPORTER
        self.discovery: Any = None
        self.connector: Any = None
        self._mobile_backend: MobileBackend | None = None
        self._runner: AsyncRunner | None = None
        self._connected: ConnectedPrinter | None = None
        self._connected_device: PrinterDevice | None = None
        self._v5x: V5XStatusController | None = None
        self._last_status: V5XStatus | None = None
        self._scan_busy = False
        self._connecting = False
        self._disconnecting = False
        self._printing = False
        self._motion_busy = False
        self._closing = False
        self._listeners: dict[str, list[Callable[..., Any]]] = {}

    # ---- events ----------------------------------------------------------
    def on(self, event: str, callback: Callable[..., Any]) -> Callable[[], None]:
        self._listeners.setdefault(event, []).append(callback)

        def unsubscribe() -> None:
            try:
                self._listeners.get(event, []).remove(callback)
            except ValueError:
                pass

        return unsubscribe

    def _emit(self, event: str, *args: Any) -> None:
        for callback in tuple(self._listeners.get(event, ())):
            try:
                callback(*args)
            except Exception:
                # A broken listener must never break printer I/O.
                pass

    # ---- state accessors -------------------------------------------------
    @property
    def connected_printer(self) -> ConnectedPrinter | None:
        return self._connected

    @property
    def connected_device(self) -> PrinterDevice | None:
        return self._connected_device

    @property
    def last_status(self) -> V5XStatus | None:
        return self._last_status

    @property
    def scanning(self) -> bool:
        return self._scan_busy

    @property
    def connecting(self) -> bool:
        return self._connecting

    @property
    def disconnecting(self) -> bool:
        return self._disconnecting

    @property
    def printing(self) -> bool:
        return self._printing

    @property
    def motion_busy(self) -> bool:
        return self._motion_busy

    def capabilities(self):
        if self._connected is None:
            return None
        try:
            return self._connected.print_capabilities()
        except Exception:
            return None

    def supports_motion(self, action: str) -> bool:
        device = self._connected_device
        if device is None:
            return False
        try:
            return bool(PrinterProtocol(device).supports_paper_motion(action))
        except Exception:
            return False

    # ---- worker loop -----------------------------------------------------
    def _ensure_runner(self) -> AsyncRunner:
        if self._runner is None:
            self._runner = AsyncRunner()
        return self._runner

    async def _run(self, coro):
        runner = self._ensure_runner()
        if asyncio.get_running_loop() is runner._loop:
            return await coro
        return await runner.run(coro)

    def _prepare_backend(self) -> None:
        """Resolve discovery/connector for the current platform."""
        if is_mobile_platform():
            factory = _mobile_backend_factory
            if factory is None:
                raise AndroidBleUnavailableError(
                    "Bluetooth LE bridge is not available on this device"
                )
            backend = factory(self.catalog)
            self._mobile_backend = backend
            self.discovery = backend.discovery
            self.connector = backend.connector
            return
        self.discovery = BluetoothDiscovery(self.catalog, reporter=self.reporter)
        self.connector = BleakBluetoothConnector(reporter=self.reporter)

    # ---- scanning --------------------------------------------------------
    async def scan(self, timeout: float = 5.0) -> ScanOutcome | None:
        """Scan for Bluetooth printers.  Returns ``None`` when already busy."""
        if self._scan_busy or self._closing or self._connecting or self._connected is not None:
            return None
        self._scan_busy = True
        self._emit("scan_started")
        try:
            outcome = await self._run(self._scan(timeout))
        except Exception as exc:
            self._scan_busy = False
            self._emit("scan_failed", error_text(exc))
            return None
        self._scan_busy = False
        self._emit("scan_finished", outcome)
        return outcome

    async def _scan(self, timeout: float) -> ScanOutcome:
        self._prepare_backend()
        discovery = self.discovery
        result: BluetoothScanResult = await asyncio.to_thread(
            discovery.scan_report_blocking, timeout=timeout
        )
        devices = list(discovery.devices_for_display(result))
        manual = list(discovery.manual_targets_for_display(result))
        failures = [(failure.transport.value, str(failure.error)) for failure in result.failures]
        return ScanOutcome(
            devices=devices,
            manual_targets=manual,
            failures=failures,
            raw_endpoint_count=len(result.raw_endpoints),
        )

    # ---- connection ------------------------------------------------------
    async def connect_device(self, device: PrinterDevice) -> bool:
        if self._closing or self._connecting or self._disconnecting or self._connected is not None:
            return False
        self._connecting = True
        self._emit("connecting", device.display_name or "")
        try:
            await self._run(self._connect(device))
        except Exception as exc:
            self._connecting = False
            if not self._closing:
                self._emit("connect_failed", error_text(exc))
            return False
        self._connecting = False
        if self._closing:
            await self._close_connected()
            return False
        self._emit("connected", self._connected_device)
        return True

    async def _connect(self, device: PrinterDevice) -> None:
        self._prepare_backend()
        controller: V5XStatusController | None = None
        if device.protocol_family is ProtocolFamily.V5X:
            controller = V5XStatusController()
        printer = await connect_printer(
            device,
            self.connector,
            reporter=self.reporter,
            controller=controller,
        )
        self._connected = printer
        self._connected_device = printer.printer_device()
        self._v5x = controller
        if controller is not None:
            _debug_log(
                f"V5X connected: diagnostics={controller.diagnostics} "
                f"frames={controller._frames[:24]}"
            )
            self._publish_status(controller.latest_status())

    def _publish_status(self, status: V5XStatus | None) -> None:
        if status is None:
            return
        self._last_status = status
        self._emit("status", status)

    async def disconnect_printer(self) -> bool:
        if self._disconnecting or self._connecting:
            return False
        printer = self._connected
        if printer is None:
            self._connected_device = None
            self._v5x = None
            self._emit("disconnected")
            return True
        self._disconnecting = True
        self._emit("disconnecting")
        error: str | None = None
        try:
            await self._run(printer.disconnect())
        except Exception as exc:
            error = error_text(exc)
        self._disconnecting = False
        self._connected = None
        self._connected_device = None
        self._v5x = None
        if error and not self._closing:
            self._emit("disconnect_failed", error)
        elif not self._closing:
            self._emit("disconnected")
        return error is None

    async def _close_connected(self) -> None:
        printer = self._connected
        self._connected = None
        self._connected_device = None
        self._v5x = None
        if printer is not None:
            try:
                await self._run(printer.disconnect())
            except Exception:
                pass

    # ---- printing --------------------------------------------------------
    async def print_file(
        self,
        path: str,
        settings: PrintSettings,
        adjustments: ImageAdjustments,
    ) -> bool:
        """Render and send a file.  Returns ``True`` when the job was sent."""
        if self._printing or self._closing or self._connected is None:
            if self._connected is None:
                self._emit("print_failed", "", None)
            return False
        self._printing = True
        self._emit("print_started")
        error: BaseException | None = None
        try:
            await self._run(self._print(path, settings, adjustments))
        except Exception as exc:
            error = exc
        self._printing = False
        if self._closing:
            return False
        if error is None:
            self._emit("print_finished")
            return True
        self._emit("print_failed", error_text(error), decode_printer_error(error))
        return False

    async def _print(self, path: str, settings: PrintSettings, adjustments: ImageAdjustments) -> None:
        printer = self._connected
        if printer is None:
            raise RuntimeError("Printer is not connected")
        controller = self._v5x
        if controller is not None:
            await self._v5x_preflight(controller)
        with prepared_input(path, adjustments) as effective_path:
            # Build the job explicitly so PDF pages can be rendered by the
            # platform renderer: pypdfium2 on desktop, pdfx on Android.
            job = PrintJobBuilder(
                printer.printer_device(),
                settings=settings,
                pdf_renderer=get_pdf_renderer(),
                runtime_capabilities=printer.print_capabilities(),
                reporter=self.reporter,
            ).build_from_file(effective_path)
            await printer.send_job(job)

    async def _v5x_preflight(self, controller: V5XStatusController) -> None:
        """Query status right before a job and refuse to start on a fault."""
        status = await controller.query_status()
        if status is None:
            return
        self._publish_status(status)
        issue = issue_for_v5x_status(status)
        if issue is not None:
            raise PrinterIssueError(issue)

    # ---- paper motion ----------------------------------------------------
    async def feed(self) -> bool:
        return await self._paper_motion("feed")

    async def retract(self) -> bool:
        return await self._paper_motion("retract")

    async def _paper_motion(self, action: str) -> bool:
        if self._motion_busy or self._closing:
            return False
        printer = self._connected
        if printer is None:
            self._emit("motion_failed", action, "")
            return False
        self._motion_busy = True
        self._emit("motion_started", action)
        error: str | None = None
        try:
            if action == "feed":
                await self._run(printer.feed())
            else:
                await self._run(printer.retract())
        except Exception as exc:
            error = error_text(exc)
        self._motion_busy = False
        if self._closing:
            return False
        if error is None:
            self._emit("motion_finished", action)
            return True
        self._emit("motion_failed", action, error)
        return False

    # ---- shutdown --------------------------------------------------------
    def shutdown(self, timeout: float = 3.0) -> None:
        """Synchronously disconnect and stop the worker loop."""
        if self._closing:
            return
        self._closing = True
        printer = self._connected
        self._connected = None
        self._connected_device = None
        self._v5x = None
        runner = self._runner
        if printer is not None and runner is not None:
            try:
                runner.submit(printer.disconnect()).result(timeout=timeout)
            except Exception:
                pass
        if runner is not None:
            runner.stop(timeout=2.0)
        self._runner = None


def error_text(exc: BaseException) -> str:
    text = str(exc).strip()
    if text:
        return text
    return exc.__class__.__name__


def _debug_log(message: str) -> None:
    """Append diagnostics to PRINTXEN_DEBUG_LOG when the variable is set."""
    import os

    path = os.environ.get("PRINTXEN_DEBUG_LOG")
    if not path:
        return
    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(message + "\n")
    except Exception:
        pass
