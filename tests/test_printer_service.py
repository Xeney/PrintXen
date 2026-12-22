import asyncio
import types
from pathlib import Path

from PIL import Image, ImageDraw
from timiniprint.devices import PrinterCatalog
from timiniprint.printing.settings import PrintSettings

from printxen.services.preview import ImageAdjustments
from printxen.services.printer import (
    PrinterService,
    ScanOutcome,
    is_mobile_platform,
    register_mobile_backend,
)
from printxen.services.status import PrinterIssue


def _sample_photo(tmp_path: Path) -> Path:
    image = Image.new("RGB", (240, 320), "white")
    draw = ImageDraw.Draw(image)
    for y in range(320):
        draw.line([(0, y), (240, y)], fill=(40 + y // 3, 90, 220 - y // 4))
    path = tmp_path / "photo.png"
    image.save(path)
    return path


class FakePrinter:
    def __init__(self, device):
        self.device = device
        self.jobs = []
        self.sent_settings = []
        self.disconnected = False

    def printer_device(self):
        return self.device

    def print_capabilities(self):
        return None

    async def send_job(self, job, *, timeout=1.0):
        self.jobs.append(job)
        self.sent_settings.append(getattr(job, "settings", None))

    async def feed(self):
        pass

    async def retract(self):
        pass

    async def disconnect(self):
        self.disconnected = True


def test_events_can_be_unsubscribed_and_unknown_events_are_safe():
    service = PrinterService(PrinterCatalog.load())
    seen = []
    unsubscribe = service.on("scan_started", lambda: seen.append("a"))
    service.on("scan_started", lambda: seen.append("b"))
    unsubscribe()
    service._emit("scan_started")
    assert seen == ["b"]
    service._emit("nothing_registered", 1, 2)
    service.shutdown()


def test_print_file_uses_prepared_input_and_emits_events(tmp_path, monkeypatch):
    from timiniprint.printing.builder import PrintJobBuilder

    catalog = PrinterCatalog.load()
    service = PrinterService(catalog)
    events: list[tuple] = []
    for name in ("print_started", "print_finished", "print_failed"):
        service.on(name, lambda *args, _n=name: events.append((_n, *args)))
    device = catalog.device_from_model("gt01")
    printer = FakePrinter(device)
    service._connected = printer
    service._connected_device = device
    service._v5x = None
    photo = _sample_photo(tmp_path)
    settings = PrintSettings()
    adjustments = ImageAdjustments(brightness=25)
    built_paths: list[str] = []
    original_build = PrintJobBuilder.build_from_file

    def spy_build(self, path):
        built_paths.append(path)
        return original_build(self, path)

    monkeypatch.setattr(PrintJobBuilder, "build_from_file", spy_build)

    ok = asyncio.run(service.print_file(str(photo), settings, adjustments))
    assert ok is True
    assert [event[0] for event in events] == ["print_started", "print_finished"]
    # The job was built from a temporary adjusted image, not the original file.
    assert built_paths and built_paths[0] != str(photo)
    assert not Path(built_paths[0]).exists()
    assert len(printer.jobs) == 1
    assert printer.jobs[0].payload
    assert printer.jobs[0].payload != photo.read_bytes()
    service.shutdown()
    assert printer.disconnected is True


def test_print_file_without_printer_reports_failure():
    service = PrinterService(PrinterCatalog.load())
    events = []
    service.on("print_failed", lambda *args: events.append(args))
    ok = asyncio.run(service.print_file("x.png", PrintSettings(), ImageAdjustments()))
    assert ok is False
    assert events == [("", None)]
    service.shutdown()


def test_print_failure_is_decoded_for_the_ui(tmp_path):
    catalog = PrinterCatalog.load()
    service = PrinterService(catalog)
    failures = []
    service.on("print_failed", lambda detail, issue: failures.append((detail, issue)))

    class FailingPrinter(FakePrinter):
        async def send_job(self, job, *, timeout=1.0):
            from timiniprint.printing.errors import PrinterNotReadyError
            from timiniprint.protocol.status import PrinterStatusCode

            raise PrinterNotReadyError(
                "V5X start print was rejected (status=0x02)", PrinterStatusCode.NOT_READY
            )

    device = catalog.device_from_model("gt01")
    service._connected = FailingPrinter(device)
    service._connected_device = device
    service._v5x = None
    photo = _sample_photo(tmp_path)
    ok = asyncio.run(service.print_file(str(photo), PrintSettings(), ImageAdjustments()))
    assert ok is False
    detail, issue = failures[0]
    assert "status=0x02" in detail
    assert isinstance(issue, PrinterIssue)
    assert issue.kind == "rejected"
    assert "Принтер отклонил печать" in issue.text("ru")
    service.shutdown()


def test_mobile_backend_hook_drives_scanning(monkeypatch):
    class FakeDiscovery:
        def scan_report_blocking(self, *, timeout=5.0):
            assert timeout == 0.01
            return types.SimpleNamespace(raw_endpoints=[1, 2, 3], failures=[])

        def devices_for_display(self, result):
            return ["device-a", "device-b"]

        def manual_targets_for_display(self, result):
            return ["manual-a"]

    class Backend:
        discovery = FakeDiscovery()
        connector = object()

    monkeypatch.setenv("PRINTXEN_PLATFORM", "android")
    assert is_mobile_platform() is True
    register_mobile_backend(lambda catalog: Backend())
    service = PrinterService(PrinterCatalog.load())
    events = []
    service.on("scan_started", lambda: events.append("started"))
    service.on("scan_finished", lambda outcome: events.append(("finished", outcome)))
    try:
        outcome = asyncio.run(service.scan(timeout=0.01))
        assert isinstance(outcome, ScanOutcome)
        assert outcome.devices == ["device-a", "device-b"]
        assert outcome.manual_targets == ["manual-a"]
        assert outcome.raw_endpoint_count == 3
        assert events[0] == "started" and events[1][0] == "finished"
    finally:
        register_mobile_backend(None)
        service.shutdown()


def test_missing_mobile_backend_reports_clear_error(monkeypatch):
    monkeypatch.setenv("PRINTXEN_PLATFORM", "android")
    register_mobile_backend(None)
    service = PrinterService(PrinterCatalog.load())
    failures = []
    service.on("scan_failed", lambda detail: failures.append(detail))
    outcome = asyncio.run(service.scan(timeout=0.01))
    assert outcome is None
    assert failures and "bridge is not available" in failures[0]
    service.shutdown()


def test_desktop_platform_detection(monkeypatch):
    monkeypatch.delenv("PRINTXEN_PLATFORM", raising=False)
    assert is_mobile_platform() is False
