import 'dart:async';
import 'dart:convert';
import 'dart:math' as math;

import 'package:flet/flet.dart';
import 'package:flutter_blue_plus/flutter_blue_plus.dart';
import 'package:permission_handler/permission_handler.dart';

import 'pdf_renderer.dart';

/// Native BLE + PDF bridge exposed to Python as the `PrintXenBle` Flet service.
class PrintXenBleService extends FletService {
  PrintXenBleService({required super.control});

  BluetoothDevice? _device;
  String? _deviceId;
  int _mtuPayload = 20;
  bool _connected = false;
  final Map<String, BluetoothCharacteristic> _characteristics = {};
  final Map<String, StreamSubscription<List<int>>> _notifySubscriptions = {};
  StreamSubscription<BluetoothConnectionState>? _connectionSubscription;
  Completer<void>? _scanDone;
  Timer? _scanTimer;
  int _scanGeneration = 0;
  final PdfBridge _pdf = PdfBridge();
  bool _disposed = false;

  @override
  void init() {
    super.init();
    control.addInvokeMethodListener(_invokeMethod);
  }

  @override
  void dispose() {
    _disposed = true;
    control.removeInvokeMethodListener(_invokeMethod);
    _finishScan();
    _connectionSubscription?.cancel();
    _connectionSubscription = null;
    _notifySubscriptions.clear();
    _characteristics.clear();
    final device = _device;
    _device = null;
    _deviceId = null;
    _connected = false;
    if (device != null) {
      try {
        device.disconnect(timeout: 5, androidDelay: 0).catchError((_) {});
      } catch (_) {}
    }
    try {
      FlutterBluePlus.stopScan().catchError((_) {});
    } catch (_) {}
    _pdf.clear();
    super.dispose();
  }

  Future<dynamic> _invokeMethod(String name, dynamic args) async {
    final a = args is Map ? args : const <String, dynamic>{};
    switch (name) {
      case 'status':
        return _status();
      case 'scan':
        return _scan(_toDouble(a['timeout'], 5.0));
      case 'stop_scan':
        return _stopScan();
      case 'connect':
        return _connect(
          _toString(a['device_id']),
          _toInt(a['mtu']),
          _toDouble(a['timeout'], 20.0),
        );
      case 'disconnect':
        return _disconnect();
      case 'start_notify':
        return _startNotify(_toString(a['characteristic']));
      case 'stop_notify':
        return _stopNotify(_toString(a['characteristic']));
      case 'write_characteristic':
        return _writeCharacteristic(
          _toString(a['characteristic']),
          _toString(a['data']),
          a['with_response'] == true,
        );
      case 'read_characteristic':
        return _readCharacteristic(_toString(a['characteristic']));
      case 'pdf_open':
        return _pdf.open(_toString(a['path']));
      case 'pdf_page_info':
        return _pdf.pageInfo(_toString(a['id']), _toInt(a['page']) ?? 1);
      case 'pdf_render':
        return _pdf.render(
          _toString(a['id']),
          _toInt(a['page']) ?? 1,
          _toInt(a['width']) ?? 1,
          _toInt(a['height']) ?? 1,
        );
      case 'pdf_close':
        return _pdf.close(_toString(a['id']));
      default:
        throw Exception('unknown_method');
    }
  }

  // ---------------------------------------------------------------------------
  // Status / permissions
  // ---------------------------------------------------------------------------
  Future<Map<String, dynamic>> _status() async {
    final state = await _adapterState();
    var locationEnabled = true;
    try {
      final serviceStatus = await Permission.location.serviceStatus;
      locationEnabled = serviceStatus != ServiceStatus.disabled;
    } catch (_) {
      // Unknown service status: do not block scanning on a failed check.
    }
    return {
      'supported': state != BluetoothAdapterState.unavailable,
      'adapter_state': state.name,
      'location_enabled': locationEnabled,
    };
  }

  Future<BluetoothAdapterState> _adapterState() async {
    try {
      final state = await FlutterBluePlus.adapterState.first.timeout(const Duration(seconds: 3));
      if (state != BluetoothAdapterState.unknown) {
        return state;
      }
    } catch (_) {}
    if (FlutterBluePlus.adapterStateNow != BluetoothAdapterState.unknown) {
      return FlutterBluePlus.adapterStateNow;
    }
    try {
      return await FlutterBluePlus.adapterState
          .where((state) => state != BluetoothAdapterState.unknown)
          .first
          .timeout(const Duration(seconds: 2));
    } catch (_) {
      return FlutterBluePlus.adapterStateNow;
    }
  }

  Future<void> _ensureReady({required bool requireLocation}) async {
    final state = await _adapterState();
    if (state == BluetoothAdapterState.unavailable) {
      throw Exception('bluetooth_unsupported');
    }
    if (state == BluetoothAdapterState.unauthorized) {
      throw Exception('bluetooth_unauthorized');
    }
    if (state != BluetoothAdapterState.on) {
      throw Exception('bluetooth_disabled');
    }
    final scanStatus = await Permission.bluetoothScan.status;
    final connectStatus = await Permission.bluetoothConnect.status;
    final locationStatus = await Permission.location.status;
    if (!scanStatus.isGranted || !connectStatus.isGranted || !locationStatus.isGranted) {
      throw Exception('permission_denied');
    }
    if (requireLocation) {
      final serviceStatus = await Permission.location.serviceStatus;
      if (serviceStatus == ServiceStatus.disabled) {
        throw Exception('location_disabled');
      }
    }
  }

  // ---------------------------------------------------------------------------
  // Scanning
  // ---------------------------------------------------------------------------
  Future<List<Map<String, dynamic>>> _scan(double timeoutSeconds) async {
    await _ensureReady(requireLocation: true);
    final seconds = timeoutSeconds.clamp(0.5, 30.0).toDouble();
    await _stopScan();
    final generation = ++_scanGeneration;
    final done = Completer<void>();
    _scanDone = done;
    final duration = Duration(milliseconds: (seconds * 1000).round());
    final timer = Timer(duration + const Duration(milliseconds: 400), () {
      if (!done.isCompleted) {
        done.complete();
      }
    });
    _scanTimer = timer;
    try {
      await FlutterBluePlus.startScan(
        timeout: duration,
        androidScanMode: AndroidScanMode.lowLatency,
        androidUsesFineLocation: true,
      );
      await done.future;
    } finally {
      timer.cancel();
      if (identical(_scanTimer, timer)) {
        _scanTimer = null;
      }
      if (identical(_scanDone, done)) {
        _scanDone = null;
      }
      if (generation == _scanGeneration) {
        try {
          if (FlutterBluePlus.isScanningNow) {
            await FlutterBluePlus.stopScan();
          }
        } catch (_) {}
      }
    }
    return FlutterBluePlus.lastScanResults.map(_scanResultToMap).toList();
  }

  Future<void> _stopScan() async {
    _scanGeneration++;
    _finishScan();
    try {
      if (FlutterBluePlus.isScanningNow) {
        await FlutterBluePlus.stopScan();
      }
    } catch (_) {}
  }

  void _finishScan() {
    _scanTimer?.cancel();
    _scanTimer = null;
    final done = _scanDone;
    _scanDone = null;
    if (done != null && !done.isCompleted) {
      done.complete();
    }
  }

  Map<String, dynamic> _scanResultToMap(ScanResult result) {
    final data = result.advertisementData;
    final name = data.advName.isNotEmpty ? data.advName : result.device.platformName;
    final manufacturerData = <String>[];
    data.manufacturerData.forEach((companyId, value) {
      final bytes = <int>[
        companyId & 0xff,
        (companyId >> 8) & 0xff,
        ...value,
      ];
      manufacturerData.add(base64Encode(bytes));
    });
    return {
      'id': result.device.remoteId.str,
      'name': name,
      'rssi': result.rssi,
      'manufacturer_data': manufacturerData,
      'service_uuids': data.serviceUuids.map((guid) => guid.str128).toList(),
    };
  }

  // ---------------------------------------------------------------------------
  // Connection
  // ---------------------------------------------------------------------------
  Future<Map<String, dynamic>> _connect(String deviceId, int? mtu, double timeoutSeconds) async {
    if (deviceId.isEmpty) {
      throw Exception('invalid_device');
    }
    await _ensureReady(requireLocation: false);
    await _stopScan();
    await _resetConnection();
    final device = BluetoothDevice.fromId(deviceId);
    final requestedMtu = (mtu == null || mtu < 23) ? 512 : math.min(mtu, 517);
    final timeoutMs = (timeoutSeconds.clamp(5.0, 60.0) * 1000).round();
    _device = device;
    _deviceId = deviceId;
    try {
      await device.connect(
        license: License.nonprofit,
        timeout: Duration(milliseconds: timeoutMs),
        mtu: null,
        autoConnect: false,
      );
    } catch (error) {
      await _resetConnection();
      final text = error.toString();
      if (text.toLowerCase().contains('timeout')) {
        throw Exception('connect_timeout');
      }
      throw Exception('connect_failed: $text');
    }

    var negotiated = device.mtuNow;
    try {
      final result = await device.requestMtu(requestedMtu, predelay: 0.35, timeout: 10);
      if (result > 0) {
        negotiated = result;
      }
    } catch (_) {
      negotiated = device.mtuNow;
    }
    if (negotiated < 23) {
      negotiated = device.mtuNow;
    }
    final attMtu = negotiated < 23 ? 23 : negotiated;
    _mtuPayload = math.max(1, math.min(attMtu - 3, 512));

    List<BluetoothService> services;
    try {
      services = await device.discoverServices(timeout: 15);
    } catch (error) {
      await _resetConnection();
      throw Exception('connect_failed: $error');
    }

    _characteristics.clear();
    final servicesJson = <Map<String, dynamic>>[];
    for (final service in services) {
      final serviceUuid = service.uuid.str128;
      final characteristics = <Map<String, dynamic>>[];
      for (final characteristic in service.characteristics) {
        final uuid = characteristic.uuid.str128;
        _characteristics[uuid] = characteristic;
        final props = characteristic.properties;
        final names = <String>[
          if (props.broadcast) 'broadcast',
          if (props.read) 'read',
          if (props.writeWithoutResponse) 'write-without-response',
          if (props.write) 'write',
          if (props.notify) 'notify',
          if (props.indicate) 'indicate',
          if (props.authenticatedSignedWrites) 'authenticated-signed-writes',
          if (props.extendedProperties) 'extended-properties',
        ];
        characteristics.add({
          'uuid': uuid,
          'service_uuid': serviceUuid,
          'properties': names,
        });
      }
      servicesJson.add({'uuid': serviceUuid, 'characteristics': characteristics});
    }

    _connected = true;
    await _connectionSubscription?.cancel();
    _connectionSubscription = device.connectionState.listen((state) {
      if (state == BluetoothConnectionState.disconnected && _connected && !_disposed) {
        _connected = false;
        _notifySubscriptions.clear();
        control.triggerEvent('disconnected', {'device_id': _deviceId ?? deviceId});
      }
    });

    return {
      'device_id': deviceId,
      'mtu': attMtu,
      'mtu_payload': _mtuPayload,
      'services': servicesJson,
    };
  }

  Future<void> _disconnect() async {
    await _resetConnection();
  }

  Future<void> _resetConnection() async {
    final device = _device;
    _connected = false;
    await _connectionSubscription?.cancel();
    _connectionSubscription = null;
    for (final entry in _notifySubscriptions.entries.toList()) {
      try {
        await entry.value.cancel();
      } catch (_) {}
      final characteristic = _characteristics[entry.key];
      if (characteristic != null) {
        try {
          await characteristic.setNotifyValue(false, timeout: 5);
        } catch (_) {}
      }
    }
    _notifySubscriptions.clear();
    _characteristics.clear();
    _device = null;
    _deviceId = null;
    _mtuPayload = 20;
    if (device != null) {
      try {
        await device.disconnect(timeout: 10, androidDelay: 2000);
      } catch (_) {}
    }
  }

  // ---------------------------------------------------------------------------
  // GATT I/O
  // ---------------------------------------------------------------------------
  Future<bool> _startNotify(String characteristicUuid) async {
    final key = _normalizeUuid(characteristicUuid);
    final characteristic = _characteristics[key];
    if (characteristic == null) {
      throw Exception('characteristic_not_found');
    }
    if (!_connected) {
      throw Exception('not_connected');
    }
    if (_notifySubscriptions.containsKey(key)) {
      return true;
    }
    await characteristic.setNotifyValue(true, timeout: 10);
    _notifySubscriptions[key] = characteristic.onValueReceived.listen((value) {
      if (_disposed) {
        return;
      }
      control.triggerEvent('notification', {
        'characteristic': key,
        'payload': base64Encode(value),
      });
    });
    return true;
  }

  Future<void> _stopNotify(String characteristicUuid) async {
    final key = _normalizeUuid(characteristicUuid);
    final subscription = _notifySubscriptions.remove(key);
    if (subscription != null) {
      try {
        await subscription.cancel();
      } catch (_) {}
    }
    final characteristic = _characteristics[key];
    if (characteristic != null) {
      try {
        await characteristic.setNotifyValue(false, timeout: 5);
      } catch (_) {}
    }
  }

  Future<void> _writeCharacteristic(
    String characteristicUuid,
    String dataBase64,
    bool withResponse,
  ) async {
    final key = _normalizeUuid(characteristicUuid);
    final characteristic = _characteristics[key];
    if (characteristic == null) {
      throw Exception('characteristic_not_found');
    }
    if (!_connected) {
      throw Exception('not_connected');
    }
    final List<int> data;
    try {
      data = base64Decode(dataBase64);
    } catch (_) {
      throw Exception('invalid_data');
    }
    final chunkSize = math.max(1, _mtuPayload);
    try {
      for (var offset = 0; offset < data.length; offset += chunkSize) {
        final end = math.min(offset + chunkSize, data.length);
        final chunk = data.sublist(offset, end);
        await characteristic.write(
          chunk,
          withoutResponse: !withResponse,
          timeout: 15,
        );
      }
    } on FlutterBluePlusException catch (error) {
      final text = error.toString().toLowerCase();
      if (text.contains('disconnected') || text.contains('not connected')) {
        throw Exception('not_connected');
      }
      rethrow;
    }
  }

  Future<String> _readCharacteristic(String characteristicUuid) async {
    final key = _normalizeUuid(characteristicUuid);
    final characteristic = _characteristics[key];
    if (characteristic == null) {
      throw Exception('characteristic_not_found');
    }
    if (!_connected) {
      throw Exception('not_connected');
    }
    final value = await characteristic.read(timeout: 10);
    return base64Encode(value);
  }

  // ---------------------------------------------------------------------------
  // Helpers
  // ---------------------------------------------------------------------------
  String _normalizeUuid(String value) {
    try {
      return Guid(value.trim()).str128;
    } catch (_) {
      return value.trim().toLowerCase();
    }
  }

  static String _toString(dynamic value) => value == null ? '' : value.toString();

  static int? _toInt(dynamic value) {
    if (value is int) {
      return value;
    }
    if (value is num) {
      return value.toInt();
    }
    if (value is String) {
      return int.tryParse(value);
    }
    return null;
  }

  static double _toDouble(dynamic value, double fallback) {
    if (value is num) {
      return value.toDouble();
    }
    if (value is String) {
      return double.tryParse(value) ?? fallback;
    }
    return fallback;
  }
}
