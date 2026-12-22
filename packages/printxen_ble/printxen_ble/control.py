"""Flet service (control) exposed by the ``printxen-ble`` extension.

The Python side never talks to Flutter directly: every method below is an
``_invoke_method`` call handled by ``PrintXenBleService`` in Dart, and the Dart
side reports notifications back through the ``on_notification`` event.

IMPORTANT: do not add ``from __future__ import annotations`` to this module.
Flet 1.1.4 resolves event handler field types with ``get_event_field_type()``,
which only evaluates ``typing.ForwardRef`` objects, not plain strings produced
by postponed annotations: string annotations make ``typing.get_args()`` return
an empty tuple and event dispatch fails with
``RuntimeError: [resolve error] on_<event>: tuple index out of range``.
"""
from dataclasses import dataclass
from typing import Any, Optional

from flet.controls.base_control import control
from flet.controls.control_event import Event, EventHandler
from flet.controls.services.service import Service

__all__ = ["BleDisconnectedEvent", "BleNotificationEvent", "PrintXenBle"]


@dataclass
class BleNotificationEvent(Event["PrintXenBle"]):
    """A raw notification received from a subscribed GATT characteristic.

    Built from the Dart payload of
    ``control.triggerEvent("notification", {"characteristic": ..., "payload": ...})``.
    """

    characteristic: str
    """Full 128-bit lowercase UUID of the source characteristic."""

    payload: str
    """Base64-encoded notification bytes."""


@dataclass
class BleDisconnectedEvent(Event["PrintXenBle"]):
    """The remote device dropped the BLE connection unexpectedly.

    Built from the Dart payload of
    ``control.triggerEvent("disconnected", {"device_id": ...})``.
    """

    device_id: str = ""
    """Identifier (MAC address on Android) of the disconnected device."""


@control("PrintXenBle")
class PrintXenBle(Service):
    """Native Bluetooth LE and PDF rendering bridge (Android only)."""

    # Use EventHandler[<custom event dataclass>] (like flet's Battery service).
    # ControlEventHandler[X] resolves to Event[X] in Flet 1.1.4 and from_dict()
    # then drops the custom event fields.
    on_notification: Optional[EventHandler[BleNotificationEvent]] = None
    """Fired for every value received from a subscribed characteristic."""

    on_disconnected: Optional[EventHandler[BleDisconnectedEvent]] = None
    """Fired when the remote device drops the BLE connection unexpectedly."""

    async def status(self, timeout: float = 5.0) -> dict[str, Any]:
        """Return adapter/location state: ``supported``, ``adapter_state``, ``location_enabled``."""
        result = await self._invoke_method("status", {}, timeout=timeout)
        return dict(result or {})

    async def scan(self, timeout: float = 5.0) -> list[dict[str, Any]]:
        """Scan for BLE advertisements and return ``id/name/rssi/manufacturer_data`` entries."""
        result = await self._invoke_method("scan", {"timeout": timeout}, timeout=timeout + 10.0)
        return [dict(item) for item in (result or []) if isinstance(item, dict)]

    async def stop_scan(self, timeout: float = 5.0) -> None:
        """Stop an in-progress scan early."""
        await self._invoke_method("stop_scan", {}, timeout=timeout)

    async def connect(
        self,
        device_id: str,
        mtu: int | None = None,
        timeout: float = 20.0,
    ) -> dict[str, Any]:
        """Connect, negotiate MTU and return the discovered GATT table."""
        result = await self._invoke_method(
            "connect",
            {"device_id": device_id, "mtu": mtu, "timeout": timeout},
            timeout=timeout + 10.0,
        )
        return dict(result or {})

    async def disconnect(self, timeout: float = 15.0) -> None:
        """Disconnect the current device and release notifications."""
        await self._invoke_method("disconnect", {}, timeout=timeout)

    async def start_notify(self, characteristic: str, timeout: float = 10.0) -> bool:
        """Enable notifications on a characteristic (values arrive via ``on_notification``)."""
        result = await self._invoke_method(
            "start_notify",
            {"characteristic": characteristic},
            timeout=timeout,
        )
        return bool(result)

    async def stop_notify(self, characteristic: str, timeout: float = 10.0) -> None:
        """Disable notifications on a characteristic."""
        await self._invoke_method(
            "stop_notify",
            {"characteristic": characteristic},
            timeout=timeout,
        )

    async def write_characteristic(
        self,
        characteristic: str,
        data_base64: str,
        with_response: bool = False,
        timeout: float = 20.0,
    ) -> None:
        """Write base64 data to a characteristic, split into ``MTU - 3`` chunks."""
        await self._invoke_method(
            "write_characteristic",
            {
                "characteristic": characteristic,
                "data": data_base64,
                "with_response": with_response,
            },
            timeout=timeout,
        )

    async def read_characteristic(self, characteristic: str, timeout: float = 10.0) -> str:
        """Read a characteristic and return base64-encoded bytes."""
        result = await self._invoke_method(
            "read_characteristic",
            {"characteristic": characteristic},
            timeout=timeout,
        )
        return str(result or "")

    async def pdf_open(self, path: str, timeout: float = 20.0) -> dict[str, Any]:
        """Open a PDF file and return ``{id, pages}``."""
        result = await self._invoke_method("pdf_open", {"path": path}, timeout=timeout)
        return dict(result or {})

    async def pdf_page_info(
        self,
        document_id: str,
        page: int,
        timeout: float = 20.0,
    ) -> dict[str, Any]:
        """Return page size in points (1/72 inch): ``{width, height}``."""
        result = await self._invoke_method(
            "pdf_page_info",
            {"id": document_id, "page": page},
            timeout=timeout,
        )
        return dict(result or {})

    async def pdf_render(
        self,
        document_id: str,
        page: int,
        width: int,
        height: int,
        timeout: float = 60.0,
    ) -> str:
        """Render a page to PNG of ``width`` x ``height`` pixels and return base64 bytes."""
        result = await self._invoke_method(
            "pdf_render",
            {"id": document_id, "page": page, "width": width, "height": height},
            timeout=timeout,
        )
        return str(result or "")

    async def pdf_close(self, document_id: str, timeout: float = 10.0) -> None:
        """Release a PDF document handle."""
        await self._invoke_method("pdf_close", {"id": document_id}, timeout=timeout)
