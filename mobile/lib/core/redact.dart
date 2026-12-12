/// 日志/提示脱敏：Cookie 值、学号、deviceId 不得外泄。
library;

class Redactor {
  Redactor({Iterable<String> secrets = const [], this.deviceId = ''})
      : _secrets = secrets.where((s) => s.trim().isNotEmpty).toList();

  final List<String> _secrets;
  final String deviceId;

  String redact(String message) {
    var text = message;
    for (final secret in _secrets) {
      if (secret.length >= 4) text = text.replaceAll(secret, '[REDACTED]');
    }
    if (deviceId.length >= 8) text = text.replaceAll(deviceId, '[REDACTED]');
    // 11~14 位连续数字视作学号（前后不能是数字）。
    text = text.replaceAllMapped(
      RegExp(r'(?<!\d)\d{11,14}(?!\d)'),
      (m) => '[学号已隐藏]',
    );
    // 32 位十六进制串通常是 deviceId / 内部 ID。
    text = text.replaceAllMapped(
      RegExp(r'(?<![0-9a-fA-F])[0-9a-fA-F]{32}(?![0-9a-fA-F])'),
      (m) => '[已隐藏]',
    );
    return text;
  }
}

/// 只保留 Cookie 名称，永远不输出值。
List<String> cookieNames(Iterable<({String name, String value})> cookies) =>
    cookies.map((c) => c.name).toList();