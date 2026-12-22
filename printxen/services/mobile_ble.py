"""Android native BLE and PDF bridge adapter for ``timiniprint``.

The Dart side of the ``printxen-ble`` Flet extension (``packages/printxen_ble``)
exposes a single ``PrintXenBle`` service.  This module wraps it as:

* :class:`MobileBridge` — thread-safe access to the Flet service from the
  ``PrinterService`` worker loop and worker threads.  Calls are marshalled to
  the Flet event loop; notifications and disconnect events travel back to the
  worker loop.
* :class:`MobileBluetoothDiscovery` — ``BluetoothDiscovery`` subclass that
  turns Dart BLE scan results into ``timiniprint`` endpoints.
* :class:`MobileBleConnection` / :class:`MobileBleConnector` — a
  ``timiniprint`` connection backed by a bleak-like GATT client that reuses
  ``_BleakTransportSession`` (characteristic selection, chunking, flow control
  and runtime controller notifications such as V5X ``0xA3``/``0xA1`` frames).
* :class:`MobilePdfRenderer` — ``PdfRenderer`` implementation that renders PDF
  pages through ``pdfx`` on the phone.

Nothing here is imported on desktop platforms: ``app.py`` imports this module
only for ``ft.PagePlatform.ANDROID`` builds and ``preview.py`` lazily when
``pypdfium2`` is missing.
"""
from __future__ import annotations

import asyncio
import base64
import concurrent.futures
import json
import threading
from collections.abc import Callable
from datetime import datetime, timezone
from io import BytesIO
from typing import Any

from PIL import Image
from timiniprint import reporting
from timiniprint.devices import BluetoothTarget, PrinterCatalog, PrinterDevice
from timiniprint.devices.bluetooth_channels import ble_uuid
from timiniprint.devices.bluetooth_profiles import BleTransportProfile
from timiniprint.protocol.job import ProtocolJob
from timiniprint.rendering.errors import DocumentReadError
from timiniprint.transport.base import _require_stream_job
from timiniprint.transport.bluetooth import (
    BleDeviceInformation,
    BluetoothDiscovery,
)
from timiniprint.transport.bluetooth.adapters.bleak_adapter_endpoint_resolver import (
    _BleWriteEndpointResolver,
)
from timiniprint.transport.bluetooth.adapters.bleak_adapter_transport import (
    _BleakTransportSession,
)
from timiniprint.transport.bluetooth.types import (
    DeviceInfo,
    DeviceTransport,
    ScanFailure,
)
from timiniprint.transport.gatt import gatt_inventory

__all__ = [
    "MobileBackendError",
    "MobileBleConnection",
    "MobileBleConnector",
    "MobileBluetoothDiscovery",
    "MobileBridge",
    "MobilePdfDocument",
    "MobilePdfRenderer",
    "clear_mobile_bridge",
    "get_mobile_bridge",
    "mobile_pdf_available",
    "mobile_pdf_renderer",
    "register_mobile_ble_backend",
    "set_mobile_bridge",
]

# Error codes thrown by the Dart service as ``Exception("<code>")``.
_BRIDGE_ERROR_CODES = frozenset(
    {
        "bluetooth_disabled",
        "bluetooth_unauthorized",
        "bluetooth_unsupported",
        "location_disabled",
        "permission_denied",
        "not_connected",
        "characteristic_not_found",
        "connect_timeout",
        "scan_timeout",
        "invalid_device",
        "invalid_data",
        "unknown_method",
        "pdf_invalid_path",
        "pdf_not_open",
        "pdf_empty",
        "pdf_render_failed",
    }
)


class MobileBackendError(RuntimeError):
    """Error reported by the Dart side of the mobile bridge.

    The message is a stable code (e.g. ``bluetooth_disabled``) so the UI layer
    can translate it, or a cleaned-up native error text.
    """


def _parse_bridge_error(message: str) -> Exception:
    text = str(message).strip()
    while text.startswith("Exception: "):
        text = text[len("Exception: ") :].strip()
    code = text.split(":", 1)[0].strip().lower()
    if code in _BRIDGE_ERROR_CODES:
        return MobileBackendError(code)
    if code == "connect_failed":
        detail = text.split(":", 1)[1].strip() if ":" in text else ""
        return MobileBackendError(detail or "connect_failed")
    return RuntimeError(text)


def _error_text(exc: BaseException) -> str:
    text = str(exc).strip()
    return text or exc.__class__.__name__


# ---------------------------------------------------------------------------
# Bridge to the Dart service
# ---------------------------------------------------------------------------
class MobileBridge:
    """Thread-safe access to the ``PrintXenBle`` Flet service."""

    def __init__(self, control: Any | None = None) -> None:
        self._control = control
        self._loop: asyncio.AbstractEventLoop | None = None
        self._loop_thread_id: int | None = None
        self._sink_owner: object | None = None
        self._notification_sink: Callable[[str, bytes], None] | None = None
        self._disconnect_sink: Callable[[], None] | None = None

    # ---- wiring ----------------------------------------------------------
    def attach(self, control: Any) -> None:
        self._control = control

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        """Bind the Flet event loop that executes Dart method invocations."""
        self._loop = loop
        self._loop_thread_id = threading.get_ident()

    @property
    def control(self) -> Any | None:
        return self._control

    @property
    def available(self) -> bool:
        loop = self._loop
        return self._control is not None and loop is not None and not loop.is_closed()

    def _ensure_loop(self) -> asyncio.AbstractEventLoop:
        loop = self._loop
        if self._control is None or loop is None or loop.is_closed():
            raise RuntimeError("Bluetooth LE bridge is not available on this device")
        return loop

    def _on_bridge_loop(self) -> bool:
        return self._loop_thread_id is not None and threading.get_ident() == self._loop_thread_id

    # ---- events from Dart (dispatched on the Flet loop) ------------------
    def handle_notification(self, event: Any) -> None:
        characteristic = getattr(event, "characteristic", None)
        payload = getattr(event, "payload", None)
        if characteristic is None or payload is None:
            data = getattr(event, "data", None)
            if isinstance(data, dict):
                characteristic = data.get("characteristic")
                payload = data.get("payload")
        if not characteristic or not payload:
            return
        try:
            raw = base64.b64decode(str(payload))
        except Exception:
            return
        sink = self._notification_sink
        if sink is None:
            return
        try:
            sink(str(characteristic).strip().lower(), raw)
        except Exception:
            pass

    def handle_disconnected(self, _event: Any = None) -> None:
        sink = self._disconnect_sink
        if sink is None:
            return
        try:
            sink()
        except Exception:
            pass

    def set_sinks(
        self,
        owner: object,
        on_notification: Callable[[str, bytes], None],
        on_disconnected: Callable[[], None],
    ) -> None:
        self._sink_owner = owner
        self._notification_sink = on_notification
        self._disconnect_sink = on_disconnected

    def clear_sinks(self, owner: object) -> None:
        if self._sink_owner is not owner:
            return
        self._sink_owner = None
        self._notification_sink = None
        self._disconnect_sink = None

    # ---- method invocation ----------------------------------------------
    async def _invoke(self, method: str, arguments: dict[str, Any], timeout: float | None) -> Any:
        control = self._control
        if control is None:
            raise RuntimeError("Bluetooth LE bridge is not available on this device")
        try:
            return await control._invoke_method(method, arguments, timeout=timeout)
        except RuntimeError as exc:
            raise _parse_bridge_error(str(exc)) from exc

    async def acall(
        self,
        method: str,
        arguments: dict[str, Any] | None = None,
        *,
        timeout: float | None = None,
    ) -> Any:
        """Await a Dart method from any asyncio loop (Flet loop or worker loop)."""
        args = dict(arguments or {})
        if self._on_bridge_loop():
            return await self._invoke(method, args, timeout)
        loop = self._ensure_loop()
        try:
            running = asyncio.get_running_loop()
        except RuntimeError as exc:
            raise RuntimeError("Mobile bridge async call requires a running event loop") from exc
        concurrent_future = asyncio.run_coroutine_threadsafe(self._invoke(method, args, timeout), loop)
        wrapped = asyncio.wrap_future(concurrent_future, loop=running)
        if timeout is None:
            return await wrapped
        try:
            return await asyncio.wait_for(wrapped, timeout=timeout + 5.0)
        except TimeoutError:
            concurrent_future.cancel()
            raise TimeoutError(f"Timed out waiting for mobile bridge method {method}") from None

    def call(
        self,
        method: str,
        arguments: dict[str, Any] | None = None,
        *,
        timeout: float | None = None,
    ) -> Any:
        """Blocking call for worker threads (never call from the Flet loop)."""
        loop = self._ensure_loop()
        if self._on_bridge_loop():
            raise RuntimeError("Blocking mobile bridge call from the Flet event loop is not allowed")
        args = dict(arguments or {})
        concurrent_future = asyncio.run_coroutine_threadsafe(self._invoke(method, args, timeout), loop)
        wait_timeout = None if timeout is None else timeout + 5.0
        try:
            return concurrent_future.result(timeout=wait_timeout)
        except concurrent.futures.TimeoutError:
            concurrent_future.cancel()
            raise TimeoutError(f"Timed out waiting for mobile bridge method {method}") from None


_bridge_lock = threading.Lock()
_mobile_bridge: MobileBridge | None = None


def set_mobile_bridge(bridge: MobileBridge | None) -> None:
    global _mobile_bridge
    with _bridge_lock:
        _mobile_bridge = bridge


def get_mobile_bridge() -> MobileBridge | None:
    with _bridge_lock:
        return _mobile_bridge


def clear_mobile_bridge() -> None:
    set_mobile_bridge(None)


def register_mobile_ble_backend(bridge: MobileBridge) -> None:
    """Register the Android discovery/connector factory in ``PrinterService``."""
    from .printer import MobileBackend, register_mobile_backend

    register_mobile_backend(
        lambda catalog: MobileBackend(
            discovery=MobileBluetoothDiscovery(catalog, bridge),
            connector=MobileBleConnector(bridge),
        )
    )


def mobile_pdf_available() -> bool:
    bridge = get_mobile_bridge()
    return bridge is not None and bridge.available


def mobile_pdf_renderer() -> MobilePdfRenderer | None:
    bridge = get_mobile_bridge()
    if bridge is None or not bridge.available:
        return None
    return MobilePdfRenderer(bridge)


# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------
class MobileBluetoothDiscovery(BluetoothDiscovery):
    """``BluetoothDiscovery`` fed by the native Dart BLE scanner."""

    def __init__(
        self,
        catalog: PrinterCatalog,
        bridge: MobileBridge,
        reporter: reporting.Reporter | None = None,
    ) -> None:
        super().__init__(catalog, reporter=reporter)
        self._bridge = bridge

    @staticmethod
    def _devices_from_payload(payload: Any) -> list[DeviceInfo]:
        devices: list[DeviceInfo] = []
        for item in payload or ():
            if not isinstance(item, dict):
                continue
            address = str(item.get("id") or item.get("address") or "").strip()
            if not address:
                continue
            manufacturer: list[bytes] = []
            for raw in item.get("manufacturer_data") or ():
                try:
                    decoded = base64.b64decode(str(raw))
                except Exception:
                    decoded = b""
                if decoded:
                    manufacturer.append(decoded)
            devices.append(
                DeviceInfo(
                    name=str(item.get("name") or "").strip(),
                    address=address,
                    paired=None,
                    transport=DeviceTransport.BLE,
                    manufacturer_data=tuple(manufacturer),
                )
            )
        return DeviceInfo.dedupe(devices)

    def _scan_endpoints_blocking(
        self,
        *,
        timeout: float = 5.0,
        include_classic: bool = True,
        include_ble: bool = True,
    ) -> tuple[list[DeviceInfo], list[ScanFailure]]:
        if not include_ble:
            return [], []
        payload = self._bridge.call(
            "scan",
            {"timeout": float(timeout)},
            timeout=float(timeout) + 15.0,
        )
        return self._devices_from_payload(payload), []

    async def _scan_endpoints(
        self,
        *,
        timeout: float = 5.0,
        include_classic: bool = True,
        include_ble: bool = True,
    ) -> tuple[list[DeviceInfo], list[ScanFailure]]:
        if not include_ble:
            return [], []
        payload = await self._bridge.acall(
            "scan",
            {"timeout": float(timeout)},
            timeout=float(timeout) + 15.0,
        )
        return self._devices_from_payload(payload), []


# ---------------------------------------------------------------------------
# GATT objects exposed to timiniprint
# ---------------------------------------------------------------------------
class _BridgeCharacteristic:
    __slots__ = ("properties", "service_uuid", "uuid")

    def __init__(self, uuid: str, service_uuid: str, properties: tuple[str, ...]) -> None:
        self.uuid = uuid
        self.service_uuid = service_uuid
        self.properties = properties

    def __repr__(self) -> str:
        return (
            f"_BridgeCharacteristic(uuid={self.uuid!r}, service_uuid={self.service_uuid!r}, "
            f"properties={self.properties!r})"
        )


class _BridgeService:
    __slots__ = ("characteristics", "uuid")

    def __init__(self, uuid: str, characteristics: tuple[_BridgeCharacteristic, ...]) -> None:
        self.uuid = uuid
        self.characteristics = characteristics


def _parse_services(services_data: Any) -> tuple[_BridgeService, ...]:
    services: list[_BridgeService] = []
    for service in services_data or ():
        if not isinstance(service, dict):
            continue
        service_uuid = ble_uuid(str(service.get("uuid") or ""))
        if not service_uuid:
            continue
        characteristics: list[_BridgeCharacteristic] = []
        for item in service.get("characteristics") or ():
            if not isinstance(item, dict):
                continue
            char_uuid = ble_uuid(str(item.get("uuid") or ""))
            if not char_uuid:
                continue
            properties = tuple(
                sorted(
                    {
                        str(prop).strip().lower()
                        for prop in (item.get("properties") or ())
                        if str(prop).strip()
                    }
                )
            )
            characteristics.append(
                _BridgeCharacteristic(
                    char_uuid,
                    ble_uuid(str(item.get("service_uuid") or service_uuid)),
                    properties,
                )
            )
        services.append(_BridgeService(service_uuid, tuple(characteristics)))
    return tuple(services)


def _characteristic_uuid(target: Any) -> str:
    raw = getattr(target, "uuid", target)
    return ble_uuid(str(raw))


class _BridgeClient:
    """Bleak-like GATT client whose I/O goes through the Dart bridge."""

    def __init__(self, connection: MobileBleConnection, services: tuple[_BridgeService, ...]) -> None:
        self._connection = connection
        self.services = services

    async def write_gatt_char(self, characteristic: Any, data: bytes, response: bool = False) -> None:
        uuid = _characteristic_uuid(characteristic)
        payload = base64.b64encode(bytes(data)).decode("ascii")
        await self._connection._write_gatt(uuid, payload, with_response=bool(response))

    async def read_gatt_char(self, characteristic: Any, **_kwargs: Any) -> bytes:
        uuid = _characteristic_uuid(characteristic)
        encoded = await self._connection._read_gatt(uuid)
        return base64.b64decode(encoded)

    async def start_notify(self, target: Any, callback: Callable[[Any, bytes], None]) -> None:
        uuid = _characteristic_uuid(target)
        await self._connection._subscribe_notify(uuid, callback)

    async def stop_notify(self, target: Any) -> None:
        uuid = _characteristic_uuid(target)
        await self._connection._unsubscribe_notify(uuid)


# ---------------------------------------------------------------------------
# Connection
# ---------------------------------------------------------------------------
class MobileBleConnection:
    """``timiniprint`` BLE connection backed by the Dart GATT bridge."""

    def __init__(
        self,
        bridge: MobileBridge,
        device: PrinterDevice,
        *,
        address: str,
        ble_profile: BleTransportProfile,
        mtu_payload: int,
        services_data: list[dict[str, Any]],
        reporter: reporting.Reporter = reporting.DUMMY_REPORTER,
    ) -> None:
        self._bridge = bridge
        self._device = device
        self._address = address
        self._ble_profile = ble_profile
        self._reporter = reporter
        self._mtu_size = max(1, int(mtu_payload))
        self._timeout = 30.0
        self._loop = asyncio.get_running_loop()
        self._closed = False
        self._disconnecting = False
        self._notify_callbacks: dict[str, Callable[[Any, bytes], None]] = {}
        self._dart_notifications: set[str] = set()
        self._write_resolver = _BleWriteEndpointResolver(reporter=reporter)
        self._transport = _BleakTransportSession(
            transport_profile=ble_profile,
            write_resolver=self._write_resolver,
            reporter=reporter,
        )
        self._client = _BridgeClient(self, _parse_services(services_data))
        self.device_information: BleDeviceInformation | None = None

    # ---- setup -----------------------------------------------------------
    async def open(self) -> None:
        client = self._client
        self._reporter.debug(
            short="BLE GATT inventory",
            detail=json.dumps(gatt_inventory(client.services)),
        )
        selection = self._write_resolver.resolve(
            client.services,
            preferred_service_uuid=self._ble_profile.preferred_service_uuid,
            preferred_write_char_uuid=self._ble_profile.preferred_write_char_uuid,
            required_write_char_uuid=self._ble_profile.required_write_char_uuid,
            gatt_layouts=self._ble_profile.gatt_layouts,
        )
        if selection is None:
            raise RuntimeError(
                f"Could not find a writable GATT characteristic on device {self._address}. "
                "The device may not support BLE printing, or uses unknown UUIDs."
            )
        # Skip optional Device Information GATT reads: on Android a hanging
        # read would hold flutter_blue_plus' per-device operation mutex and
        # delay the first write.  The snapshot is diagnostic metadata only.
        self.device_information = BleDeviceInformation(
            address=self._address,
            read_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            service_present=False,
            values={},
            errors={},
        )
        self.device_information.log(self._reporter)
        self._transport.apply_write_selection(selection)
        self._transport.configure_endpoints(client.services)
        # Install bridge sinks before subscribing so early notifications are
        # recorded by the session (and replayed to the runtime controller).
        self._bridge.set_sinks(self, self._bridge_notification, self._bridge_disconnected)
        await self._transport.start_notify_if_available(client, self._handle_notification)
        await self._transport.initialize_connection(
            client,
            mtu_size=self._mtu_size,
            timeout=self._timeout,
        )

    # ---- bridge plumbing -------------------------------------------------
    async def _write_gatt(self, uuid: str, data_base64: str, *, with_response: bool) -> None:
        if self._closed:
            raise ConnectionError("BLE connection is closed")
        await self._bridge.acall(
            "write_characteristic",
            {"characteristic": uuid, "data": data_base64, "with_response": with_response},
            timeout=20.0,
        )

    async def _read_gatt(self, uuid: str) -> str:
        if self._closed:
            raise ConnectionError("BLE connection is closed")
        result = await self._bridge.acall(
            "read_characteristic",
            {"characteristic": uuid},
            timeout=5.0,
        )
        return str(result or "")

    async def _subscribe_notify(self, uuid: str, callback: Callable[[Any, bytes], None]) -> None:
        if self._closed:
            raise ConnectionError("BLE connection is closed")
        self._notify_callbacks[uuid] = callback
        if uuid in self._dart_notifications:
            return
        await self._bridge.acall("start_notify", {"characteristic": uuid}, timeout=15.0)
        self._dart_notifications.add(uuid)

    async def _unsubscribe_notify(self, uuid: str) -> None:
        self._notify_callbacks.pop(uuid, None)
        if uuid not in self._dart_notifications:
            return
        self._dart_notifications.discard(uuid)
        try:
            await self._bridge.acall("stop_notify", {"characteristic": uuid}, timeout=10.0)
        except Exception:
            pass

    def _handle_notification(self, sender: Any, data: bytes) -> None:
        self._transport.handle_notification(bytes(data), source=sender)

    def _bridge_notification(self, characteristic: str, payload: bytes) -> None:
        """Called on the Flet loop; hands the bytes over to the worker loop."""
        loop = self._loop
        if self._closed or loop.is_closed():
            return
        try:
            loop.call_soon_threadsafe(self._deliver_notification, characteristic, payload)
        except RuntimeError:
            pass

    def _deliver_notification(self, characteristic: str, payload: bytes) -> None:
        if self._closed:
            return
        callback = self._notify_callbacks.get(characteristic)
        if callback is None:
            return
        try:
            callback(characteristic, payload)
        except Exception:
            self._reporter.debug(short="BLE", detail="notification callback failed")

    def _bridge_disconnected(self) -> None:
        loop = self._loop
        if loop.is_closed():
            return
        try:
            loop.call_soon_threadsafe(self._handle_remote_disconnect)
        except RuntimeError:
            pass

    def _handle_remote_disconnect(self) -> None:
        if self._closed or self._disconnecting:
            return
        self._reporter.debug(short="BLE", detail="BLE native connection closed")
        self._transport.connection_lost()

    # ---- PrinterConnection / RuntimeProbeConnection ----------------------
    @property
    def active_ble_profile(self) -> BleTransportProfile:
        return self._ble_profile

    async def read_device_information(self) -> BleDeviceInformation | None:
        return self.device_information

    async def attach_runtime_controller(self, runtime_controller: Any, *, timeout: float = 1.0) -> None:
        await self._transport.attach_runtime_controller(
            runtime_controller,
            mtu_size=self._mtu_size,
            timeout=timeout,
        )

    async def check_connection(self) -> None:
        if self._closed:
            raise ConnectionError("BLE connection is closed")
        await self._transport.check_connection()

    def can_send_control_packet(self) -> bool:
        return not self._closed and self._transport.can_send_control_packet()

    def can_send_bulk_payload(self) -> bool:
        return not self._closed and self._transport.can_send_bulk_payload()

    def can_query_control_packet(self) -> bool:
        return not self._closed and self._transport.can_query_control_packet()

    def can_wait_for_reply(self) -> bool:
        return self.can_wait_for_notification()

    def can_wait_for_notification(self) -> bool:
        return not self._closed and self._transport.can_wait_for_notification()

    def can_send_control_packet_wait_notification(self) -> bool:
        return not self._closed and self._transport.can_send_control_packet_wait_notification()

    def can_send_standard_payload(self) -> bool:
        return not self._closed and self._transport.can_send_control_packet()

    def can_observe_control_notifications(self) -> bool:
        return not self._closed and self._transport.can_observe_control_notifications()

    def set_flow_paused(self, paused: bool, *, payload: bytes = b"") -> None:
        self._transport.set_flow_paused(paused, payload=payload)

    async def send_control_packet(self, packet: bytes, *, timeout: float = 1.0) -> bool:
        if self._closed:
            return False
        return await self._transport.send_control_packet(packet, timeout=timeout)

    async def send_bulk_payload(
        self,
        data: bytes,
        *,
        chunk_cap: int | None = None,
        timeout: float = 1.0,
    ) -> bool:
        if self._closed:
            return False
        return await self._transport.send_bulk_payload(
            self._client,
            data,
            mtu_size=self._mtu_size,
            chunk_cap=chunk_cap,
            timeout=timeout,
        )

    async def query_control_packet(
        self,
        packet: bytes,
        *,
        timeout: float = 1.0,
        reply_complete: Callable[[bytes], bool] | None = None,
    ) -> bytes | None:
        if self._closed:
            return None
        return await self._transport.query_control_packet(
            packet,
            timeout=timeout,
            reply_complete=reply_complete,
        )

    async def wait_for_notification(
        self,
        label: str,
        match: Callable[[bytes], bool],
        *,
        timeout: float,
        required: bool = True,
    ) -> bytes | None:
        return await self._transport.wait_for_notification(
            label,
            match,
            timeout=timeout,
            required=required,
        )

    async def wait_for_reply(
        self,
        label: str,
        match: Callable[[bytes], bool],
        *,
        timeout: float,
        required: bool = True,
    ) -> bytes | None:
        return await self.wait_for_notification(
            label,
            match,
            timeout=timeout,
            required=required,
        )

    async def send_control_packet_wait_notification(
        self,
        packet: bytes,
        *,
        label: str,
        match: Callable[[bytes], bool],
        timeout: float,
        required: bool = True,
    ) -> bytes | None:
        return await self._transport.send_control_packet_wait_notification(
            packet,
            label=label,
            match=match,
            timeout=timeout,
            required=required,
        )

    async def send_standard_payload(self, data: bytes) -> None:
        if self._closed:
            raise ConnectionError("BLE connection is closed")
        await self._transport.send(
            self._client,
            data,
            mtu_size=self._mtu_size,
            timeout=self._timeout,
        )

    async def send(self, job: ProtocolJob) -> None:
        _require_stream_job(job)
        await self.send_standard_payload(job.payload)

    async def disconnect(self) -> None:
        if self._disconnecting:
            return
        self._disconnecting = True
        self._closed = True
        self._bridge.clear_sinks(self)
        try:
            self._transport.report_disconnect_diagnostics()
        except Exception:
            pass
        try:
            await self._transport.stop_notify_if_started(self._client)
        except Exception:
            pass
        self._notify_callbacks.clear()
        self._dart_notifications.clear()
        try:
            await self._bridge.acall("disconnect", timeout=15.0)
        except Exception:
            pass
        self._disconnecting = False


class MobileBleConnector:
    """Create ``MobileBleConnection`` objects for BLE printer devices."""

    def __init__(
        self,
        bridge: MobileBridge,
        reporter: reporting.Reporter = reporting.DUMMY_REPORTER,
    ) -> None:
        self._bridge = bridge
        self._reporter = reporter

    async def connect(self, device: PrinterDevice) -> MobileBleConnection:
        target = device.transport_target
        if not isinstance(target, BluetoothTarget):
            raise TypeError("MobileBleConnector requires a PrinterDevice with BluetoothTarget")
        endpoint = target.ble_endpoint or target.ble_candidate
        if endpoint is None:
            raise RuntimeError("This printer does not have a Bluetooth LE endpoint")
        address = endpoint.address
        ble_profile = device.ble_transport_profile
        mtu_request = device.profile.ble_mtu_request or 512
        self._reporter.debug(
            short="BLE connect",
            detail=f"Connecting mobile BLE endpoint address={address} mtu={mtu_request}",
        )
        try:
            result = await self._bridge.acall(
                "connect",
                {"device_id": address, "mtu": mtu_request, "timeout": 20.0},
                timeout=50.0,
            )
        except MobileBackendError:
            raise
        except Exception as exc:
            raise RuntimeError(f"Failed to connect to BLE device {address}: {_error_text(exc)}") from exc
        if not isinstance(result, dict):
            result = {}
        connection = MobileBleConnection(
            self._bridge,
            device,
            address=address,
            ble_profile=ble_profile,
            mtu_payload=int(result.get("mtu_payload") or 20),
            services_data=list(result.get("services") or []),
            reporter=self._reporter,
        )
        try:
            await connection.open()
        except BaseException:
            await connection.disconnect()
            raise
        return connection


# ---------------------------------------------------------------------------
# PDF renderer
# ---------------------------------------------------------------------------
class MobilePdfDocument:
    """``PdfDocument`` protocol implementation backed by the Dart ``pdfx`` bridge."""

    def __init__(self, bridge: MobileBridge, document_id: str, page_count: int) -> None:
        self._bridge = bridge
        self._document_id = document_id
        self._page_count = page_count
        self._page_sizes: dict[int, tuple[float, float]] = {}
        self._closed = False

    @property
    def page_count(self) -> int:
        return self._page_count

    def _page_size(self, index: int) -> tuple[float, float]:
        cached = self._page_sizes.get(index)
        if cached is not None:
            return cached
        info = self._bridge.call(
            "pdf_page_info",
            {"id": self._document_id, "page": index + 1},
            timeout=20.0,
        )
        if not isinstance(info, dict):
            raise DocumentReadError("PDF", TypeError("Invalid page info"))
        width = float(info.get("width") or 0.0)
        height = float(info.get("height") or 0.0)
        if width <= 0.0 or height <= 0.0:
            raise DocumentReadError("PDF", RuntimeError("PDF page has no size"))
        size = (width, height)
        self._page_sizes[index] = size
        return size

    def render_page(self, index: int, scale: float) -> Image.Image:
        if self._closed:
            raise DocumentReadError("PDF", RuntimeError("PDF document is closed"))
        if index < 0 or index >= self._page_count:
            raise DocumentReadError("PDF", IndexError(f"PDF page out of range: {index + 1}"))
        try:
            width_pt, height_pt = self._page_size(index)
            pixel_width = max(1, round(width_pt * scale))
            pixel_height = max(1, round(height_pt * scale))
            encoded = self._bridge.call(
                "pdf_render",
                {
                    "id": self._document_id,
                    "page": index + 1,
                    "width": pixel_width,
                    "height": pixel_height,
                },
                timeout=60.0,
            )
            raw = base64.b64decode(str(encoded or ""))
            if not raw:
                raise RuntimeError("Empty PDF render result")
            with Image.open(BytesIO(raw)) as image:
                image.load()
                if image.mode == "RGB":
                    return image.copy()
                return image.convert("RGB")
        except DocumentReadError:
            raise
        except Exception as exc:
            raise DocumentReadError("PDF", exc) from exc

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._bridge.call("pdf_close", {"id": self._document_id}, timeout=10.0)
        except Exception:
            pass


class MobilePdfRenderer:
    """``timiniprint`` ``PdfRenderer`` that delegates rendering to Dart ``pdfx``."""

    def __init__(self, bridge: MobileBridge) -> None:
        self._bridge = bridge

    def open(self, path: str) -> MobilePdfDocument:
        try:
            result = self._bridge.call("pdf_open", {"path": str(path)}, timeout=20.0)
        except Exception as exc:
            raise DocumentReadError("PDF", exc) from exc
        if not isinstance(result, dict):
            raise DocumentReadError("PDF", TypeError("Invalid PDF open result"))
        document_id = str(result.get("id") or "")
        page_count = int(result.get("pages") or 0)
        if not document_id or page_count <= 0:
            raise DocumentReadError("PDF", RuntimeError("PDF has no pages"))
        return MobilePdfDocument(self._bridge, document_id, page_count)
