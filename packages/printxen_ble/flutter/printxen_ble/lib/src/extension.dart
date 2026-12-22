import 'package:flet/flet.dart';

import 'ble_service.dart';

class Extension extends FletExtension {
  @override
  FletService? createService(Control control) {
    switch (control.type) {
      case "PrintXenBle":
        return PrintXenBleService(control: control);
      default:
        return null;
    }
  }
}
