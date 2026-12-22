import asyncio
import base64
import inspect
import sys
import threading
import types
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image
from timiniprint import reporting
from timiniprint.devices import PrinterCatalog
from timiniprint.printing.builder import PrintJobBuilder
from timiniprint.printing.runtime.session import RuntimeConnectionSession
from timiniprint.printing.settings import PrintSettings
from timiniprint.protocol.families.v5x import (
    V5X_NOTIFY_PAUSE_PACKETS,
    V5X_NOTIFY_RESUME_PACKETS,
    V5X_STATUS_POLL_PACKET,
)
from timiniprint.protocol.family import ProtocolFamily
from timiniprint.protocol.packet import make_packet
from timiniprint.rendering.errors import DocumentReadError

from printxen import app as app_module
from printxen.i18n import tr
from printxen.services import mobile_ble, preview
from printxen.services import printer as printer_module
from printxen.services.mobile_ble import (
    MobileBackendError,
    MobileBleConnector,
    MobileBluetoothDiscovery,
    MobileBridge,
    MobilePdfRenderer,
    clear_mobile_bridge,
    register_mobile_ble_backend,
    set_mobile_bridge,
)
from printxen.services.preview import ImageAdjustments
from printxen.services.printer import PrinterService, V5XStatusController, register_mobile_backend

ROOT = Path(__file__).resolve().parent.parent

TINY_SERVICE = "0000ff00-0000-1000-8000-00805f9b34fb"
TINY_WRITE = "0000ff02-0000-1000-8000-00805f9b34fb"
TINY_NOTIFY = "0000ff01-0000-1000-8000-00805f9b34fb"
V5X_SERVICE = "0000ae30-0000-1000-8000-00805f9b34fb"
V5X_WRITE = "0000ae01-0000-1000-8000-00805f9b34fb"
V5X_NOTIFY = "0000ae02-0000-1000-8000-00805f9b34fb"
V5X_BULK = "0000ae03-0000-1000-8000-00805f9b34fb"


def _services_tiny() -> list[dict]:
    return [
        {
            "uuid": TINY_SERVICE,
            "characteristics": [
                {"uuid": TINY_WRITE, "service_uuid": TINY_SERVICE, "properties": ["write", "write-without-response"]},
                {"uuid": TINY_NOTIFY, "service_uuid": TINY_SERVICE, "properties": ["notify", "read"]},
            ],
        }
    ]


def _services_v5x() -> list[dict]:
    return [
        {
            "uuid": V5X_SERVICE,
            "characteristics": [
                {"uuid": V5X_WRITE, "service_uuid": V5X_SERVICE, "properties": ["write", "write-without-response"]},
                {"uuid": V5X_NOTIFY, "service_uuid": V5X_SERVICE, "properties": ["notify", "read"]},
                {"uuid": V5X_BULK, "service_uuid": V5X_SERVICE, "properties": ["write-without-response"]},
            ],
        }
    ]


class FletLoopHarness:
    """Runs a background asyncio loop that emulates Flet's event loop."""

    def __init__(self, handler):
        self.loop = asyncio.new_event_loop()
        self.handler = handler
        self.calls: list[tuple[str, dict]] = []
        self.bridge: MobileBridge | None = None
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, name="fake-flet-loop", daemon=True)
        self._thread.start()
        assert self._ready.wait(2.0)

    def _run(self) -> None:
        asyncio.set_event_loop(self.loop)
        self._ready.set()
        self.loop.run_forever()

    async def _invoke(self, method, arguments=None, timeout=None):
        args = dict(arguments or {})
        self.calls.append((method, args))
        result = self.handler(method, args)
        if inspect.isawaitable(result):
            result = await result
        return result

    def control(self):
        return types.SimpleNamespace(_invoke_method=self._invoke)

    async def _bind(self, bridge: MobileBridge) -> None:
        bridge.bind_loop(asyncio.get_running_loop())

    def bind(self, bridge: MobileBridge) -> None:
        self.bridge = bridge
        asyncio.run_coroutine_threadsafe(self._bind(bridge), self.loop).result(5.0)

    def emit_notification(self, characteristic: str, data: bytes) -> None:
        assert self.bridge is not None
        event = types.SimpleNamespace(
            characteristic=characteristic,
            payload=base64.b64encode(data).decode("ascii"),
        )
        self.loop.call_soon_threadsafe(self.bridge.handle_notification, event)

    def emit_disconnected(self) -> None:
        assert self.bridge is not None
        self.loop.call_soon_threadsafe(self.bridge.handle_disconnected, None)

    def stop(self) -> None:
        self.loop.call_soon_threadsafe(self.loop.stop)
        self._thread.join(timeout=2.0)
        self.loop.close()


class FakeBleDevice:
    """Emulates the Dart ``PrintXenBle`` service for one connected printer."""

    def __init__(self, *, services: list[dict], mtu: int = 247, scan_results: list[dict] | None = None):
        self.services = services
        self.mtu = mtu
        self.mtu_payload = max(1, min(mtu - 3, 512))
        self.scan_results = scan_results or []
        self.writes: list[tuple[str, bytes, bool]] = []
        self.notify_started: set[str] = set()
        self.connected = False
        self.disconnected = False
        self.on_write = None
        self.harness: FletLoopHarness | None = None

    def handle(self, method: str, args: dict):
        if method == "status":
            return {"supported": True, "adapter_state": "on", "location_enabled": True}
        if method == "scan":
            return list(self.scan_results)
        if method == "connect":
            self.connected = True
            return {
                "device_id": args["device_id"],
                "mtu": self.mtu,
                "mtu_payload": self.mtu_payload,
                "services": self.services,
            }
        if method == "disconnect":
            self.connected = False
            self.disconnected = True
            return None
        if method == "start_notify":
            self.notify_started.add(args["characteristic"])
            return True
        if method == "stop_notify":
            self.notify_started.discard(args["characteristic"])
            return None
        if method == "write_characteristic":
            data = base64.b64decode(args["data"])
            self.writes.append((args["characteristic"], data, bool(args.get("with_response"))))
            if self.on_write is not None:
                for notify_uuid, payload in self.on_write(args["characteristic"], data) or []:
                    assert self.harness is not None
                    self.harness.emit_notification(notify_uuid, payload)
            return None
        if method == "read_characteristic":
            return base64.b64encode(b"").decode("ascii")
        raise AssertionError(f"Unexpected method: {method}")


def _make_bridge(device: FakeBleDevice) -> tuple[FletLoopHarness, MobileBridge]:
    harness = FletLoopHarness(device.handle)
    device.harness = harness
    bridge = MobileBridge(harness.control())
    harness.bind(bridge)
    return harness, bridge


def _device_from_scan(catalog: PrinterCatalog, bridge: MobileBridge, device_state: FakeBleDevice, name: str, model_key: str):
    device_state.scan_results = [
        {
            "id": "AA:BB:CC:DD:EE:01",
            "name": name,
            "rssi": -42,
            "manufacturer_data": [base64.b64encode(b"\x01\x02\x03").decode("ascii")],
            "service_uuids": [],
        }
    ]
    discovery = MobileBluetoothDiscovery(catalog, bridge)
    result = discovery.scan_report_blocking(timeout=0.01)
    devices = [d for d in discovery.devices_for_display(result) if d.model_key == model_key]
    assert devices, f"model {model_key} was not resolved from scan"
    return devices[0], result


# ---------------------------------------------------------------------------
# Bridge plumbing
# ---------------------------------------------------------------------------
def test_mobile_bridge_threading_and_error_mapping():
    def handler(method, args):
        if method == "echo":
            return {"value": args.get("value")}
        if method == "disabled":
            raise RuntimeError("Exception: bluetooth_disabled")
        if method == "connect_fail":
            raise RuntimeError("Exception: connect_failed: adapter is off")
        if method == "closed":
            raise RuntimeError("Session closed")
        raise AssertionError(method)

    harness = FletLoopHarness(handler)
    bridge = MobileBridge(harness.control())
    harness.bind(bridge)
    try:
        assert bridge.available is True
        assert bridge.call("echo", {"value": 7}, timeout=5.0) == {"value": 7}

        async def worker():
            assert await bridge.acall("echo", {"value": 9}, timeout=5.0) == {"value": 9}
            with pytest.raises(MobileBackendError) as disabled:
                await bridge.acall("disabled", timeout=5.0)
            assert str(disabled.value) == "bluetooth_disabled"
            with pytest.raises(MobileBackendError) as connect_fail:
                await bridge.acall("connect_fail", timeout=5.0)
            assert str(connect_fail.value) == "adapter is off"
            with pytest.raises(RuntimeError) as closed:
                await bridge.acall("closed", timeout=5.0)
            assert not isinstance(closed.value, MobileBackendError)
            assert "Session closed" in str(closed.value)

        asyncio.run(worker())

        # Blocking calls must never be issued from the Flet loop itself.
        async def blocking_on_loop():
            with pytest.raises(RuntimeError):
                bridge.call("echo", {"value": 1}, timeout=1.0)

        asyncio.run_coroutine_threadsafe(blocking_on_loop(), harness.loop).result(5.0)
    finally:
        bridge.clear_sinks(bridge)
        harness.stop()


def test_mobile_discovery_decodes_scan_payload():
    catalog = PrinterCatalog.load()

    class StubBridge:
        def __init__(self, payload):
            self.payload = payload
            self.calls = []

        def call(self, method, arguments=None, *, timeout=None):
            self.calls.append((method, arguments, timeout))
            return self.payload

    payload = [
        {
            "id": "AA:BB:CC:DD:EE:01",
            "name": "GT01",
            "rssi": -50,
            "manufacturer_data": [base64.b64encode(b"\x01\x02\x03").decode("ascii")],
            "service_uuids": [],
        }
    ]
    bridge = StubBridge(payload)
    discovery = MobileBluetoothDiscovery(catalog, bridge)
    result = discovery.scan_report_blocking(timeout=2.5)
    assert bridge.calls == [("scan", {"timeout": 2.5}, 17.5)]
    assert result.failures == []
    assert len(result.raw_endpoints) == 1
    endpoint = result.raw_endpoints[0]
    assert endpoint.address == "AA:BB:CC:DD:EE:01"
    assert endpoint.transport.value == "ble"
    assert endpoint.manufacturer_data == (b"\x01\x02\x03",)
    devices = discovery.devices_for_display(result)
    assert [d.model_key for d in devices] == ["gt01"]
    assert devices[0].transport_target.ble_endpoint.address == "AA:BB:CC:DD:EE:01"


def test_mobile_discovery_returns_empty_without_ble():
    catalog = PrinterCatalog.load()
    discovery = MobileBluetoothDiscovery(catalog, object())
    assert discovery._scan_endpoints_blocking(include_classic=True, include_ble=False) == ([], [])


# ---------------------------------------------------------------------------
# GATT connection (V5X status notifications and flow control)
# ---------------------------------------------------------------------------
def test_mobile_v5x_connection_status_notifications_and_flow_control():
    catalog = PrinterCatalog.load()
    device_state = FakeBleDevice(services=_services_v5x(), mtu=247)
    status_payload = bytes([0, 0, 0, 77, 28, 0, 0, 0])
    status_frame = make_packet(0xA1, status_payload, ProtocolFamily.V5X)

    def on_write(characteristic, data):
        if characteristic == V5X_WRITE and data == V5X_STATUS_POLL_PACKET:
            return [(V5X_NOTIFY, status_frame)]
        return []

    device_state.on_write = on_write
    harness, bridge = _make_bridge(device_state)
    try:
        device, _result = _device_from_scan(catalog, bridge, device_state, "MXW01", "v5x")
        worker_loop = asyncio.new_event_loop()

        async def scenario():
            connection = await MobileBleConnector(bridge).connect(device)
            assert device_state.connected is True
            assert V5X_NOTIFY in device_state.notify_started
            assert connection.active_ble_profile.preferred_service_uuid == V5X_SERVICE
            session = RuntimeConnectionSession(connection, reporter=reporting.DUMMY_REPORTER)

            controller = V5XStatusController(settle_seconds=0)
            await connection.attach_runtime_controller(controller, timeout=1.0)
            await controller.after_prepare(session, timeout=1.0)
            status = controller.latest_status()
            assert status is not None
            assert status.battery_percent == 77
            assert status.temperature_c == 28
            assert any(w[0] == V5X_WRITE and w[1] == V5X_STATUS_POLL_PACKET for w in device_state.writes)

            # Flow control: a pause notification blocks bulk writes until resume.
            pause_packet = next(iter(V5X_NOTIFY_PAUSE_PACKETS))
            resume_packet = next(iter(V5X_NOTIFY_RESUME_PACKETS))
            harness.emit_notification(V5X_NOTIFY, pause_packet)
            await asyncio.sleep(0.1)
            assert connection._transport.flow_can_write is False
            payload = bytes(range(256)) * 4
            task = asyncio.create_task(connection.send_bulk_payload(payload, timeout=2.0))
            await asyncio.sleep(0.15)
            assert [w for w in device_state.writes if w[0] == V5X_BULK] == []
            harness.emit_notification(V5X_NOTIFY, resume_packet)
            assert await asyncio.wait_for(task, 3.0) is True
            bulk_writes = [w for w in device_state.writes if w[0] == V5X_BULK]
            assert b"".join(w[1] for w in bulk_writes) == payload
            assert all(w[2] is False for w in bulk_writes)
            assert max(len(w[1]) for w in bulk_writes) <= device_state.mtu_payload - 5
            assert all(len(w[1]) <= 480 for w in bulk_writes)

            # A native disconnect event marks the transport as lost.
            harness.emit_disconnected()
            await asyncio.sleep(0.1)
            with pytest.raises(ConnectionError):
                await connection.check_connection()

            await connection.disconnect()
            assert device_state.disconnected is True
            assert bridge._sink_owner is None

        worker_loop.run_until_complete(scenario())
        worker_loop.close()
    finally:
        harness.stop()


# ---------------------------------------------------------------------------
# End-to-end: scan -> connect -> print -> disconnect through PrinterService
# ---------------------------------------------------------------------------
class _RecordingPrinter:
    def __init__(self, device):
        self.device = device
        self.jobs = []
        self.disconnected = False

    def printer_device(self):
        return self.device

    def print_capabilities(self):
        return None

    async def send_job(self, job, *, timeout=1.0):
        self.jobs.append(job)

    async def disconnect(self):
        self.disconnected = True


def test_mobile_backend_scans_connects_and_prints(monkeypatch, tmp_path):
    catalog = PrinterCatalog.load()
    scan_results = [
        {
            "id": "AA:BB:CC:DD:EE:01",
            "name": "GT01",
            "rssi": -40,
            "manufacturer_data": [],
            "service_uuids": [],
        }
    ]
    device_state = FakeBleDevice(services=_services_tiny(), mtu=247, scan_results=scan_results)
    harness, bridge = _make_bridge(device_state)
    monkeypatch.setenv("PRINTXEN_PLATFORM", "android")
    register_mobile_ble_backend(bridge)
    set_mobile_bridge(bridge)
    service = PrinterService(catalog)
    events: list[str] = []
    for name in ("scan_started", "scan_finished", "connected", "print_finished", "disconnected"):
        service.on(name, lambda *args, _n=name: events.append(_n))
    try:
        outcome = asyncio.run(service.scan(timeout=0.05))
        assert outcome is not None
        device = next(d for d in outcome.devices if d.model_key == "gt01")
        assert asyncio.run(service.connect_device(device)) is True
        assert service.connected_device is not None
        assert TINY_NOTIFY in device_state.notify_started

        note = tmp_path / "note.txt"
        note.write_text("PrintXen", encoding="utf-8")
        settings = PrintSettings()
        assert asyncio.run(service.print_file(str(note), settings, ImageAdjustments())) is True
        writes = [w for w in device_state.writes if w[0] == TINY_WRITE]
        assert writes
        assert all(w[2] is False for w in writes)
        assert all(len(w[1]) <= device_state.mtu_payload for w in writes)
        expected = PrintJobBuilder(service.connected_device, settings=settings).build_from_file(str(note))
        assert b"".join(w[1] for w in writes) == expected.payload
        assert events == ["scan_started", "scan_finished", "connected", "print_finished"]

        assert asyncio.run(service.disconnect_printer()) is True
        assert device_state.disconnected is True
        assert events[-1] == "disconnected"
    finally:
        register_mobile_backend(None)
        clear_mobile_bridge()
        service.shutdown()
        harness.stop()


def test_printer_service_builds_job_with_platform_pdf_renderer(tmp_path, monkeypatch):
    catalog = PrinterCatalog.load()
    device = catalog.device_from_model("gt01")
    captured: dict = {}

    class StubBuilder:
        def __init__(self, dev, *, settings=None, pdf_renderer=None, runtime_capabilities=None, reporter=None):
            captured["device"] = dev
            captured["settings"] = settings
            captured["pdf_renderer"] = pdf_renderer

        def build_from_file(self, path):
            captured["path"] = path
            return types.SimpleNamespace(payload=b"job")

    sentinel = object()
    monkeypatch.setattr(printer_module, "PrintJobBuilder", StubBuilder)
    monkeypatch.setattr(printer_module, "get_pdf_renderer", lambda: sentinel)
    service = PrinterService(catalog)
    printer = _RecordingPrinter(device)
    service._connected = printer
    service._connected_device = device
    service._v5x = None
    photo = tmp_path / "photo.png"
    Image.new("RGB", (8, 8), "white").save(photo)
    settings = PrintSettings()
    try:
        assert asyncio.run(service.print_file(str(photo), settings, ImageAdjustments())) is True
        assert captured["pdf_renderer"] is sentinel
        assert captured["device"] is device
        assert captured["settings"] is settings
        assert len(printer.jobs) == 1
        assert printer.jobs[0].payload == b"job"
    finally:
        service.shutdown()


# ---------------------------------------------------------------------------
# PDF rendering
# ---------------------------------------------------------------------------
class _PdfBridgeStub:
    def __init__(self, *, pages=2, size=(595.0, 842.0), png=b"", fail_open=False):
        self.pages = pages
        self.size = size
        self.png = png
        self.fail_open = fail_open
        self.calls: list[tuple[str, dict]] = []

    def call(self, method, arguments=None, *, timeout=None):
        args = dict(arguments or {})
        self.calls.append((method, args))
        if method == "pdf_open":
            if self.fail_open:
                raise RuntimeError("pdf_not_open")
            return {"id": "pdf_7", "pages": self.pages}
        if method == "pdf_page_info":
            return {"width": self.size[0], "height": self.size[1]}
        if method == "pdf_render":
            return base64.b64encode(self.png).decode("ascii")
        if method == "pdf_close":
            return None
        raise AssertionError(method)


def _png_bytes(size=(8, 6), color="white") -> bytes:
    output = BytesIO()
    Image.new("RGB", size, color).save(output, format="PNG")
    return output.getvalue()


def test_mobile_pdf_renderer_renders_via_bridge():
    png = _png_bytes()
    bridge = _PdfBridgeStub(png=png)
    renderer = MobilePdfRenderer(bridge)
    document = renderer.open("sample.pdf")
    assert document.page_count == 2
    image = document.render_page(1, 200 / 72.0)
    assert image.mode == "RGB" and image.size == (8, 6)
    assert ("pdf_page_info", {"id": "pdf_7", "page": 2}) in bridge.calls
    render_calls = [args for method, args in bridge.calls if method == "pdf_render"]
    assert render_calls == [
        {
            "id": "pdf_7",
            "page": 2,
            "width": round(595.0 * 200 / 72.0),
            "height": round(842.0 * 200 / 72.0),
        }
    ]
    document.close()
    document.close()  # idempotent
    assert bridge.calls.count(("pdf_close", {"id": "pdf_7"})) == 1

    failing = MobilePdfRenderer(_PdfBridgeStub(fail_open=True))
    with pytest.raises(DocumentReadError):
        failing.open("broken.pdf")


def test_mobile_pdf_renderer_reports_empty_render_as_document_error():
    bridge = _PdfBridgeStub(png=b"")
    document = MobilePdfRenderer(bridge).open("sample.pdf")
    with pytest.raises(DocumentReadError):
        document.render_page(0, 1.0)
    document.close()


def test_preview_selects_platform_pdf_renderer(monkeypatch):
    from timiniprint.rendering.converters.pdf import Pypdfium2PdfRenderer

    assert isinstance(preview.get_pdf_renderer(), Pypdfium2PdfRenderer)
    assert preview.pdf_support_available() is True

    sentinel = object()
    monkeypatch.setattr(preview, "_pypdfium2_available", lambda: False)
    monkeypatch.setattr(mobile_ble, "mobile_pdf_available", lambda: True)
    monkeypatch.setattr(mobile_ble, "mobile_pdf_renderer", lambda: sentinel)
    assert preview.pdf_support_available() is True
    assert preview.get_pdf_renderer() is sentinel

    monkeypatch.setattr(mobile_ble, "mobile_pdf_available", lambda: False)
    monkeypatch.setattr(mobile_ble, "mobile_pdf_renderer", lambda: None)
    assert preview.pdf_support_available() is False
    assert preview.get_pdf_renderer() is None


# ---------------------------------------------------------------------------
# Android state banner / error translation / Flet control
# ---------------------------------------------------------------------------
def test_android_problem_detection_and_friendly_errors():
    app = app_module.PrintXenApp.__new__(app_module.PrintXenApp)
    app.page = types.SimpleNamespace(platform=app_module.ft.PagePlatform.ANDROID)
    app._permission_state = "granted"
    app._ble_status = {"supported": True, "adapter_state": "on", "location_enabled": True}
    assert app._android_problem_key() is None
    app._ble_status = {"supported": True, "adapter_state": "off", "location_enabled": True}
    assert app._android_problem_key() == "devices.bluetooth.off"
    app._ble_status = {"supported": True, "adapter_state": "on", "location_enabled": False}
    assert app._android_problem_key() == "devices.location.off"
    app._ble_status = {"supported": False, "adapter_state": "unavailable", "location_enabled": True}
    assert app._android_problem_key() == "devices.bluetooth.unavailable"
    app._permission_state = "denied"
    assert app._android_problem_key() == "devices.permission.denied"

    app.lang = "en"
    app._t = lambda key, **kwargs: tr("en", key, **kwargs)
    assert "Turn on Bluetooth" in app._friendly_error("bluetooth_disabled")
    assert "location" in app._friendly_error("Exception: location_disabled").lower()
    assert "Bluetooth scanning" in app._friendly_error("Bluetooth LE bridge is not available on this device")
    assert app._friendly_error("some other error") == "some other error"

    app.page = types.SimpleNamespace(platform=app_module.ft.PagePlatform.WINDOWS)
    assert app._android_problem_key() is None


def test_printxen_ble_control_exposes_methods_and_event_fields():
    package_root = ROOT / "packages" / "printxen_ble"
    sys.path.insert(0, str(package_root))
    try:
        from printxen_ble import BleDisconnectedEvent, BleNotificationEvent, PrintXenBle
    finally:
        sys.path.remove(str(package_root))
    assert "on_notification" in PrintXenBle._event_fields
    assert "on_disconnected" in PrintXenBle._event_fields
    control = PrintXenBle(on_notification=lambda event: None, on_disconnected=lambda event: None)
    assert control._c == "PrintXenBle"
    for name in (
        "status",
        "scan",
        "stop_scan",
        "connect",
        "disconnect",
        "start_notify",
        "stop_notify",
        "write_characteristic",
        "read_characteristic",
        "pdf_open",
        "pdf_page_info",
        "pdf_render",
        "pdf_close",
    ):
        assert callable(getattr(control, name)), name
    event = BleNotificationEvent(
        name="notification",
        control=control,
        characteristic=V5X_NOTIFY,
        payload="AAA=",
    )
    assert event.characteristic == V5X_NOTIFY
    gone = BleDisconnectedEvent(
        name="disconnected",
        control=control,
        device_id="AA:BB:CC:DD:EE:01",
    )
    assert gone.device_id == "AA:BB:CC:DD:EE:01"


def test_printxen_ble_event_dispatch_resolves_typed_events():
    """Regression test for Flet 1.1.4 ``get_event_field_type()`` IndexError.

    Flet 1.1.4 resolves event handler fields with ``typing.get_args()`` and does
    not evaluate postponed (string) annotations.  Before the fix the first BLE
    notification crashed with
    ``RuntimeError: [resolve error] on_notification: tuple index out of range``.
    Dispatch must build typed event dataclasses and reach the bridge handlers.
    """
    from flet.controls.control_event import get_event_field_type

    package_root = ROOT / "packages" / "printxen_ble"
    sys.path.insert(0, str(package_root))
    try:
        from printxen_ble import BleDisconnectedEvent, BleNotificationEvent, PrintXenBle
    finally:
        sys.path.remove(str(package_root))

    # Annotations must be real typing objects, not strings from PEP 563.
    for field in ("on_notification", "on_disconnected"):
        assert not isinstance(PrintXenBle.__annotations__[field], str)

    received: list = []
    disconnected: list = []
    control = PrintXenBle(
        on_notification=lambda event: received.append(event),
        on_disconnected=lambda event: disconnected.append(event),
    )
    assert get_event_field_type(control, "on_notification") is BleNotificationEvent
    assert get_event_field_type(control, "on_disconnected") is BleDisconnectedEvent

    after_events: list = []

    class _FakeSession:
        def __init__(self) -> None:
            self.index: dict = {}

        async def after_event(self, _control):
            after_events.append(_control)

    fake_page = types.SimpleNamespace(session=_FakeSession())

    class _PageBackedControl(PrintXenBle):
        @property
        def page(self):
            return fake_page

    dispatched = _PageBackedControl(
        on_notification=lambda event: received.append(event),
        on_disconnected=lambda event: disconnected.append(event),
    )
    asyncio.run(
        dispatched._trigger_event(
            "notification",
            {"characteristic": V5X_NOTIFY, "payload": "AQID"},
        )
    )
    assert len(received) == 1
    notification = received[0]
    assert isinstance(notification, BleNotificationEvent)
    assert notification.name == "notification"
    assert notification.control is dispatched
    assert notification.characteristic == V5X_NOTIFY
    assert notification.payload == "AQID"

    asyncio.run(
        dispatched._trigger_event(
            "disconnected",
            {"device_id": "AA:BB:CC:DD:EE:01"},
        )
    )
    assert len(disconnected) == 1
    gone = disconnected[0]
    assert isinstance(gone, BleDisconnectedEvent)
    assert gone.name == "disconnected"
    assert gone.device_id == "AA:BB:CC:DD:EE:01"
    assert after_events == [None, None]

    # The same events reach MobileBridge handlers and decode notification bytes.
    bridge = MobileBridge()
    bridge_control = _PageBackedControl(
        on_notification=bridge.handle_notification,
        on_disconnected=bridge.handle_disconnected,
    )
    bridge.attach(bridge_control)
    notifications: list = []
    disconnects: list = []
    bridge._notification_sink = lambda uuid, data: notifications.append((uuid, data))
    bridge._disconnect_sink = lambda: disconnects.append(True)
    asyncio.run(
        bridge_control._trigger_event(
            "notification",
            {"characteristic": V5X_NOTIFY, "payload": "AQID"},
        )
    )
    asyncio.run(
        bridge_control._trigger_event(
            "disconnected",
            {"device_id": "AA:BB:CC:DD:EE:01"},
        )
    )
    assert notifications == [(V5X_NOTIFY, b"\x01\x02\x03")]
    assert disconnects == [True]
