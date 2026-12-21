"""Background printer scanning, connection and print jobs."""
from __future__ import annotations

import asyncio
import threading
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QObject, Signal
from timiniprint import reporting
from timiniprint.devices import PrinterCatalog, PrinterDevice, ResolvedBluetoothTarget
from timiniprint.printing.connected import ConnectedPrinter, connect_printer
from timiniprint.printing.settings import PrintSettings
from timiniprint.protocol import PrinterProtocol
from timiniprint.transport.bluetooth import (
    BleakBluetoothConnector,
    BluetoothDiscovery,
    BluetoothScanResult,
)

from .preview import ImageAdjustments, prepared_input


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

    def stop(self, timeout: float = 2.0) -> None:
        if self._loop.is_closed():
            return
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout=timeout)


class PrinterService(QObject):
    scan_started = Signal()
    scan_finished = Signal(object)
    scan_failed = Signal(str)

    connecting = Signal(str)
    connected = Signal(object)
    connect_failed = Signal(str)

    disconnecting = Signal()
    disconnected = Signal()
    disconnect_failed = Signal(str)

    print_started = Signal()
    print_finished = Signal()
    print_failed = Signal(str)

    motion_started = Signal(str)
    motion_finished = Signal(str)
    motion_failed = Signal(str, str)

    def __init__(self, catalog: PrinterCatalog, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.catalog = catalog
        self.reporter = reporting.DUMMY_REPORTER
        self.discovery = BluetoothDiscovery(catalog, reporter=self.reporter)
        self.connector = BleakBluetoothConnector(reporter=self.reporter)
        self._runner = AsyncRunner()
        self._connected: ConnectedPrinter | None = None
        self._connected_device: PrinterDevice | None = None
        self._scan_busy = False
        self._connecting = False
        self._disconnecting = False
        self._printing = False
        self._motion_busy = False
        self._closing = False
        self._lock = threading.Lock()

    # ---- state accessors -------------------------------------------------
    @property
    def connected_printer(self) -> ConnectedPrinter | None:
        return self._connected

    @property
    def connected_device(self) -> PrinterDevice | None:
        return self._connected_device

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

    # ---- scanning --------------------------------------------------------
    def scan(self) -> None:
        with self._lock:
            if self._scan_busy or self._closing:
                return
            self._scan_busy = True
        self.scan_started.emit()

        def worker() -> None:
            try:
                result: BluetoothScanResult = self.discovery.scan_report_blocking(timeout=5.0)
                devices = list(self.discovery.devices_for_display(result))
                manual = list(self.discovery.manual_targets_for_display(result))
                failures = [
                    (failure.transport.value, str(failure.error))
                    for failure in result.failures
                ]
                outcome = ScanOutcome(
                    devices=devices,
                    manual_targets=manual,
                    failures=failures,
                    raw_endpoint_count=len(result.raw_endpoints),
                )
                if not self._closing:
                    self.scan_finished.emit(outcome)
            except Exception as exc:
                if not self._closing:
                    self.scan_failed.emit(_error_text(exc))
            finally:
                with self._lock:
                    self._scan_busy = False

        threading.Thread(target=worker, name="printxen-scan", daemon=True).start()

    # ---- connection ------------------------------------------------------
    def connect_device(self, device: PrinterDevice) -> None:
        if self._closing:
            return
        with self._lock:
            if self._connecting or self._disconnecting or self._connected is not None:
                return
            self._connecting = True
        self.connecting.emit(device.display_name or "")

        async def run() -> ConnectedPrinter:
            return await connect_printer(device, self.connector, reporter=self.reporter)

        def done(future) -> None:
            try:
                printer = future.result()
            except Exception as exc:
                with self._lock:
                    self._connecting = False
                if not self._closing:
                    self.connect_failed.emit(_error_text(exc))
                return
            with self._lock:
                self._connecting = False
                if self._closing:
                    closing = True
                else:
                    closing = False
                    self._connected = printer
                    self._connected_device = printer.printer_device()
            if closing:
                try:
                    self._runner.submit(printer.disconnect())
                except Exception:
                    pass
                return
            self.connected.emit(self._connected_device)

        self._runner.submit(run(), callback=done)

    def disconnect_printer(self) -> None:
        with self._lock:
            if self._disconnecting or self._connecting:
                return
            printer = self._connected
            if printer is None:
                self._connected_device = None
                self.disconnected.emit()
                return
            self._disconnecting = True
        self.disconnecting.emit()

        def done(future) -> None:
            error = None
            try:
                future.result()
            except Exception as exc:
                error = _error_text(exc)
            with self._lock:
                self._disconnecting = False
                self._connected = None
                self._connected_device = None
            if error and not self._closing:
                self.disconnect_failed.emit(error)
            elif not self._closing:
                self.disconnected.emit()

        self._runner.submit(printer.disconnect(), callback=done)

    # ---- printing --------------------------------------------------------
    def print_file(self, path: str, settings: PrintSettings, adjustments: ImageAdjustments) -> None:
        with self._lock:
            if self._printing or self._closing:
                return
            printer = self._connected
            if printer is None:
                self.print_failed.emit("")
                return
            self._printing = True
        self.print_started.emit()

        def worker() -> None:
            error: str | None = None
            try:
                with prepared_input(path, adjustments) as effective_path:
                    future = self._runner.submit(printer.print_file(effective_path, settings=settings))
                    future.result()
            except Exception as exc:
                error = _error_text(exc)
            finally:
                with self._lock:
                    self._printing = False
            if self._closing:
                return
            if error is None:
                self.print_finished.emit()
            else:
                self.print_failed.emit(error)

        threading.Thread(target=worker, name="printxen-print", daemon=True).start()

    def is_printing(self) -> bool:
        return self._printing

    # ---- paper motion ----------------------------------------------------
    def feed(self) -> None:
        self._paper_motion("feed")

    def retract(self) -> None:
        self._paper_motion("retract")

    def _paper_motion(self, action: str) -> None:
        with self._lock:
            if self._motion_busy or self._closing:
                return
            printer = self._connected
            if printer is None:
                self.motion_failed.emit(action, "")
                return
            self._motion_busy = True
        self.motion_started.emit(action)

        async def run() -> None:
            if action == "feed":
                await printer.feed()
            else:
                await printer.retract()

        def done(future) -> None:
            error = None
            try:
                future.result()
            except Exception as exc:
                error = _error_text(exc)
            finally:
                with self._lock:
                    self._motion_busy = False
            if self._closing:
                return
            if error is None:
                self.motion_finished.emit(action)
            else:
                self.motion_failed.emit(action, error)

        self._runner.submit(run(), callback=done)

    # ---- shutdown --------------------------------------------------------
    def shutdown(self) -> None:
        with self._lock:
            if self._closing:
                return
            self._closing = True
            printer = self._connected
            self._connected = None
            self._connected_device = None
        if printer is not None:
            try:
                future = self._runner.submit(printer.disconnect())
                future.result(timeout=3.0)
            except Exception:
                pass
        self._runner.stop(timeout=2.0)


def _error_text(exc: BaseException) -> str:
    text = str(exc).strip()
    if text:
        return text
    return exc.__class__.__name__
