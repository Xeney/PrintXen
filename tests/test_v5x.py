import asyncio

from timiniprint.devices import PrinterCatalog
from timiniprint.printing.errors import PrinterNotReadyError
from timiniprint.protocol.families.v5x import V5X_STATUS_POLL_PACKET
from timiniprint.protocol.family import ProtocolFamily
from timiniprint.protocol.packet import make_packet
from timiniprint.protocol.status import PrinterStatusCode

from printxen.services.printer import PrinterService, V5XStatusController
from printxen.services.status import PrinterIssue, PrinterIssueError, V5XStatus, decode_printer_error


def _status_frame(*, state=0, battery=85, temperature=27, group=0, code=0) -> bytes:
    payload = bytes([state, 0x00, 0x00, battery, temperature, 0x00, group, code])
    return make_packet(0xA1, payload, ProtocolFamily.V5X)


class FakeSession:
    def __init__(self, reply, *, atomic=True, notification=True):
        self.reply = reply
        self.atomic = atomic
        self.notification = notification
        self.sent: list[tuple[str, bytes]] = []

    def can_send_control_packet(self):
        return True

    def can_send_control_packet_wait_notification(self):
        return self.atomic

    def can_wait_for_notification(self):
        return self.notification

    def report_debug(self, message):
        pass

    def report_trace(self, message):
        pass

    def report_warning(self, *, short, detail):
        pass

    def set_flow_paused(self, paused, *, payload=b""):
        pass

    async def send_control_packet_wait_notification(self, packet, *, label, match, timeout, required=True):
        self.sent.append(("atomic", packet))
        return self.reply if match(self.reply) else None

    async def send_control_packet(self, packet, *, timeout=1.0):
        self.sent.append(("send", packet))
        return True

    async def wait_for_notification(self, label, match, *, timeout, required=True):
        self.sent.append(("wait", b""))
        return self.reply if match(self.reply) else None


def test_parse_status_frame_decodes_fields():
    controller = V5XStatusController(settle_seconds=0)
    status = controller.parse_status_frame(_status_frame(state=1, battery=64, temperature=31, group=1, code=9))
    assert status is not None
    assert status.task_state == 1
    assert status.battery_percent == 64
    assert status.temperature_c == 31
    assert status.error_group == 1
    assert status.error_code == 9
    assert status.is_busy and status.has_error
    assert controller.parse_status_frame(b"\x00\x01") is None


def test_query_status_sends_poll_and_uses_atomic_notification_wait():
    controller = V5XStatusController(settle_seconds=0)
    session = FakeSession(_status_frame(battery=77))
    controller._session = session
    status = asyncio.run(controller.query_status())
    assert status is not None and status.battery_percent == 77
    assert session.sent == [("atomic", V5X_STATUS_POLL_PACKET)]
    assert controller.latest_status() == status


def test_query_status_accepts_poll_ack_and_uses_latest_status_frame():
    controller = V5XStatusController(settle_seconds=0)
    ack = make_packet(0xA3, b"\x00", ProtocolFamily.V5X)
    session = FakeSession(ack)
    controller._session = session
    status = asyncio.run(controller.query_status())
    assert status is not None
    assert status.battery_percent is None and status.error_group == 0 and status.error_code == 0
    assert controller.latest_status() == status
    # Status frames arriving on their own update the snapshot used by the pre-flight.
    controller.handle_notification(session, _status_frame(battery=63, temperature=29, group=1, code=9))
    assert controller.latest_status() is not None
    assert controller.latest_status().battery_percent == 63
    assert controller.latest_status().error_code == 9
    status2 = asyncio.run(controller.query_status())
    assert status2 is not None and status2.battery_percent == 63 and status2.error_group == 1


def test_query_status_falls_back_to_send_and_wait():
    controller = V5XStatusController(settle_seconds=0)
    session = FakeSession(_status_frame(battery=55), atomic=False)
    controller._session = session
    status = asyncio.run(controller.query_status())
    assert status is not None and status.battery_percent == 55
    assert session.sent[0] == ("send", V5X_STATUS_POLL_PACKET)
    assert session.sent[1][0] == "wait"


def test_query_status_returns_none_without_reply_or_session():
    controller = V5XStatusController(settle_seconds=0)
    assert asyncio.run(controller.query_status()) is None
    controller._session = FakeSession(None)
    assert asyncio.run(controller.query_status()) is None


def test_after_prepare_queries_status_after_settle():
    controller = V5XStatusController(settle_seconds=0)
    session = FakeSession(_status_frame(battery=42))
    asyncio.run(controller.after_prepare(session, timeout=1.0))
    assert controller.latest_status() is not None
    assert controller.latest_status().battery_percent == 42
    assert session.sent and session.sent[0][1] == V5X_STATUS_POLL_PACKET


class FakeStatusController:
    def __init__(self, status):
        self.status = status

    async def query_status(self):
        return self.status


def test_preflight_blocks_printing_on_reported_fault():
    service = PrinterService(PrinterCatalog.load())
    events = []
    service.on("status", lambda status: events.append(status))
    fault = V5XStatus(task_state=0, battery_percent=80, error_group=1, error_code=1)
    try:
        asyncio.run(service._v5x_preflight(FakeStatusController(fault)))
        raise AssertionError("pre-flight must raise on a fault status")
    except PrinterIssueError as exc:
        issue = exc.issue
        assert issue.kind == "paper_out"
        assert decode_printer_error(exc) == issue
        assert "бумага" in issue.text("ru")
    assert events == [fault]
    service.shutdown()


def test_preflight_blocks_on_low_battery_and_passes_healthy_printer():
    service = PrinterService(PrinterCatalog.load())
    low = V5XStatus(task_state=0, battery_percent=4, error_group=0, error_code=0)
    try:
        asyncio.run(service._v5x_preflight(FakeStatusController(low)))
        raise AssertionError("pre-flight must raise on low battery")
    except PrinterIssueError as exc:
        assert exc.issue.kind == "low_battery"
        assert exc.issue.percent == 4

    healthy = V5XStatus(task_state=0, battery_percent=90, error_group=0, error_code=0)
    asyncio.run(service._v5x_preflight(FakeStatusController(healthy)))
    asyncio.run(service._v5x_preflight(FakeStatusController(None)))
    service.shutdown()


def test_start_reject_from_library_maps_to_friendly_issue():
    exc = PrinterNotReadyError(
        "V5X start print was rejected (status=0x02)", PrinterStatusCode.NOT_READY
    )
    issue = decode_printer_error(exc)
    assert isinstance(issue, PrinterIssue)
    assert issue.kind == "rejected"
