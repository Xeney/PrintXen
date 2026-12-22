import 'dart:convert';

import 'package:pdfx/pdfx.dart';

/// PDF document handles for the Python side.
///
/// Every page lookup/render opens the file in a fresh [PdfDocument] instance:
/// on Android `PdfRenderer` allows only one open page per document at a time
/// and pdfx caches page objects per document, so a short-lived document keeps
/// repeated renders of the same page safe and never leaks native renderers.
class PdfBridge {
  final Map<String, String> _paths = {};
  int _counter = 0;

  Future<Map<String, dynamic>> open(String path) async {
    if (path.isEmpty) {
      throw Exception('pdf_invalid_path');
    }
    final document = await PdfDocument.openFile(path);
    try {
      final pages = document.pagesCount;
      if (pages <= 0) {
        throw Exception('pdf_empty');
      }
      final id = 'pdf_${++_counter}';
      _paths[id] = path;
      return {'id': id, 'pages': pages};
    } finally {
      await _closeQuietly(document);
    }
  }

  Future<Map<String, dynamic>> pageInfo(String id, int page) async {
    final path = _pathFor(id);
    final document = await PdfDocument.openFile(path);
    try {
      final pdfPage = await document.getPage(page, autoCloseAndroid: true);
      return {'width': pdfPage.width, 'height': pdfPage.height};
    } finally {
      await _closeQuietly(document);
    }
  }

  Future<String> render(String id, int page, int width, int height) async {
    final path = _pathFor(id);
    final document = await PdfDocument.openFile(path);
    try {
      final pdfPage = await document.getPage(page);
      try {
        final image = await pdfPage.render(
          width: width.toDouble(),
          height: height.toDouble(),
          format: PdfPageImageFormat.png,
          backgroundColor: '#FFFFFF',
          forPrint: true,
        );
        if (image == null || image.bytes.isEmpty) {
          throw Exception('pdf_render_failed');
        }
        return base64Encode(image.bytes);
      } finally {
        await _closePageQuietly(pdfPage);
      }
    } finally {
      await _closeQuietly(document);
    }
  }

  void close(String id) {
    _paths.remove(id);
  }

  void clear() {
    _paths.clear();
  }

  String _pathFor(String id) {
    final path = _paths[id];
    if (path == null) {
      throw Exception('pdf_not_open');
    }
    return path;
  }

  static Future<void> _closeQuietly(PdfDocument document) async {
    try {
      await document.close();
    } catch (_) {}
  }

  static Future<void> _closePageQuietly(PdfPage page) async {
    try {
      await page.close();
    } catch (_) {}
  }
}
