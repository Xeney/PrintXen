from timiniprint.printing.errors import PrinterNotReadyError
from timiniprint.protocol.status import PrinterStatusCode

from printxen.services.status import (
    PrinterIssue,
    PrinterIssueError,
    V5XStatus,
    decode_printer_error,
    issue_for_v5x_status,
)


def test_v5x_start_reject_0x02_is_explained_in_ru_and_en():
    exc = PrinterNotReadyError(
        "V5X start print was rejected (status=0x02)", PrinterStatusCode.NOT_READY
    )
    issue = decode_printer_error(exc)
    assert issue is not None
    assert issue.kind == "rejected"
    assert issue.message_key == "status.rejected_0x02"
    assert issue.status == 0x02
    ru = issue.text("ru")
    en = issue.text("en")
    assert "Принтер отклонил печать: проверьте наличие бумаги, плотность закрытия крышки и заряд батареи" in ru
    assert "0x02" in ru
    assert "The printer rejected printing: check the paper" in en
    assert "0x02" in en


def test_v5x_other_start_reject_codes_keep_the_code():
    exc = PrinterNotReadyError(
        "V5X start print was rejected (status=0x07)", PrinterStatusCode.NOT_READY
    )
    issue = decode_printer_error(exc)
    assert issue is not None
    assert issue.kind == "rejected"
    assert issue.message_key == "status.rejected_other"
    assert "0x07" in issue.text("ru")


def test_v5x_printer_error_groups_are_decoded():
    paper = decode_printer_error(
        PrinterNotReadyError("V5X printer error: group=0x01, code=0x01", PrinterStatusCode.PAPER_OUT)
    )
    assert paper is not None and paper.kind == "paper_out" and paper.message_key == "status.paper_out"

    paper9 = decode_printer_error(
        PrinterNotReadyError("V5X printer error: group=0x01, code=0x09", PrinterStatusCode.PAPER_OUT)
    )
    assert paper9 is not None and paper9.message_key == "status.paper_out"

    hot = decode_printer_error(
        PrinterNotReadyError("V5X printer error: group=0x01, code=0x04", PrinterStatusCode.OVERHEATED)
    )
    assert hot is not None and hot.kind == "overheated" and hot.message_key == "status.overheated"

    low = decode_printer_error(
        PrinterNotReadyError("V5X printer error: group=0x01, code=0x08", PrinterStatusCode.LOW_BATTERY)
    )
    assert low is not None and low.kind == "low_battery" and low.message_key == "status.low_battery"

    unknown = decode_printer_error(
        PrinterNotReadyError("V5X printer error: group=0x01, code=0x33", PrinterStatusCode.PRINTER_ERROR)
    )
    assert unknown is not None and unknown.kind == "printer_error"
    assert "0x01/0x33" in unknown.text("ru")


def test_generic_reasons_and_timeout_are_decoded():
    cover = decode_printer_error(PrinterNotReadyError("cover", PrinterStatusCode.COVER_OPEN))
    assert cover is not None and cover.kind == "cover_open" and cover.message_key == "status.cover_open"

    busy = decode_printer_error(
        PrinterNotReadyError("Timed out waiting for V5X printer to accept the page", PrinterStatusCode.NOT_READY)
    )
    assert busy is not None and busy.kind == "busy" and busy.message_key == "status.busy_timeout"

    generic = decode_printer_error(PrinterNotReadyError("refused", PrinterStatusCode.NOT_READY))
    assert generic is not None and generic.message_key == "status.not_ready"

    assert decode_printer_error(RuntimeError("")) is None
    assert decode_printer_error(ValueError("some transport problem")) is None


def test_issue_error_roundtrip():
    issue = PrinterIssue(kind="paper_out", message_key="status.paper_out", group=1, code=1)
    exc = PrinterIssueError(issue)
    assert decode_printer_error(exc) == issue
    assert "бумага" in str(exc)


def test_issue_for_v5x_status():
    assert issue_for_v5x_status(V5XStatus(task_state=0, battery_percent=80, error_group=0, error_code=0)) is None

    low = issue_for_v5x_status(V5XStatus(task_state=0, battery_percent=7, error_group=0, error_code=0))
    assert low is not None and low.kind == "low_battery"
    assert low.message_key == "status.low_battery_percent"
    assert low.percent == 7
    assert "7%" in low.text("ru")
    assert "7%" in low.text("en")

    paper = issue_for_v5x_status(V5XStatus(task_state=0, battery_percent=80, error_group=1, error_code=9))
    assert paper is not None and paper.kind == "paper_out"
    assert paper.group == 1 and paper.code == 9

    unknown = issue_for_v5x_status(V5XStatus(task_state=0, battery_percent=80, error_group=2, error_code=0))
    assert unknown is not None and unknown.kind == "printer_error"
    assert "0x02/0x00" in unknown.text("ru")
