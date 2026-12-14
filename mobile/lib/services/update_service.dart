import 'dart:convert';
import 'dart:io';

import 'package:dio/dio.dart';
import 'package:flutter/services.dart';
import 'package:path_provider/path_provider.dart';

import '../data/app_settings.dart';

/// 更新源：本仓库的 GitHub Releases。
const String updateRepo = 'guo060528/wfu-timetable';
const String updateApiLatest =
    'https://api.github.com/repos/$updateRepo/releases/latest';
const String updateReleasesPage =
    'https://github.com/$updateRepo/releases/latest';

const MethodChannel _channel = MethodChannel('wfu/updater');

class AppVersion {
  const AppVersion({required this.name, required this.code});

  final String name;
  final int code;

  String get display => 'v$name';
}

class UpdateInfo {
  const UpdateInfo({
    required this.tag,
    required this.version,
    required this.notes,
    required this.apkUrl,
    required this.apkName,
    required this.size,
    this.publishedAt,
    this.htmlUrl = '',
  });

  final String tag;

  /// 去掉前缀 v 与构建号后的版本，例如 1.2.0。
  final String version;
  final String notes;
  final String apkUrl;
  final String apkName;
  final int size;
  final DateTime? publishedAt;
  final String htmlUrl;

  String get sizeLabel {
    if (size <= 0) return '未知大小';
    final mb = size / (1024 * 1024);
    return '${mb.toStringAsFixed(1)} MB';
  }

  /// 从 GitHub `releases/latest` 的 JSON 中取出版本与 APK 资产。
  static UpdateInfo? fromRelease(Map<String, dynamic> doc) {
    final tag = '${doc['tag_name'] ?? ''}'.trim();
    final assets = (doc['assets'] as List? ?? const [])
        .whereType<Map>()
        .map((m) => m.cast<String, dynamic>())
        .where((a) => '${a['name'] ?? ''}'.toLowerCase().endsWith('.apk'))
        .toList();
    if (tag.isEmpty || assets.isEmpty) return null;

    // 优先 universal 包，避免用户下到只适合某个 ABI 的拆分包。
    final asset = assets.firstWhere(
      (a) => '${a['name']}'.toLowerCase().contains('universal'),
      orElse: () => assets.first,
    );
    return UpdateInfo(
      tag: tag,
      version: normalizeVersion(tag),
      notes: '${doc['body'] ?? ''}'.trim(),
      apkUrl: '${asset['browser_download_url'] ?? ''}',
      apkName: '${asset['name'] ?? ''}',
      size: (asset['size'] as num?)?.toInt() ?? 0,
      publishedAt: DateTime.tryParse('${doc['published_at'] ?? ''}'),
      htmlUrl: '${doc['html_url'] ?? ''}',
    );
  }
}

enum UpdateStatus { upToDate, available, failed }

/// 带可读文案的更新错误，UI 直接展示 message 即可。
class UpdateException implements Exception {
  const UpdateException(this.message);

  final String message;

  @override
  String toString() => message;
}

class UpdateResult {
  const UpdateResult({
    required this.status,
    required this.version,
    this.info,
    this.message = '',
  });

  final UpdateStatus status;
  final AppVersion version;
  final UpdateInfo? info;
  final String message;
}

/// 检查并下载 GitHub Releases 上的 APK。
///
/// 检查只请求 api.github.com 上的几 KB JSON；下载走 Release 资产地址，
/// 国内可能很慢，可选设置镜像前缀（设置 → 更新 → 下载镜像）。
class UpdateService {
  UpdateService._();

  static final UpdateService instance = UpdateService._();

  final Dio _dio = Dio(
    BaseOptions(
      connectTimeout: const Duration(seconds: 12),
      receiveTimeout: const Duration(seconds: 30),
      headers: const {'User-Agent': 'wfu-timetable-android'},
      // 4xx 也当正常响应，好把 GitHub 的提示转成可读文案。
      validateStatus: (code) => code != null && code < 500,
    ),
  );

  AppVersion? _cachedVersion;

  Future<AppVersion> appVersion() async {
    if (_cachedVersion != null) return _cachedVersion!;
    try {
      final map = await _channel.invokeMapMethod<String, dynamic>('version');
      _cachedVersion = AppVersion(
        name: '${map?['name'] ?? '0.0.0'}',
        code: (map?['code'] as num?)?.toInt() ?? 0,
      );
    } on MissingPluginException {
      _cachedVersion = const AppVersion(name: '0.0.0', code: 0);
    } on PlatformException {
      _cachedVersion = const AppVersion(name: '0.0.0', code: 0);
    }
    return _cachedVersion!;
  }

  Future<UpdateResult> check() async {
    final version = await appVersion();
    try {
      final res = await _dio.get<String>(
        updateApiLatest,
        options: Options(
          responseType: ResponseType.plain,
          headers: const {'Accept': 'application/vnd.github+json'},
        ),
      );
      if (res.statusCode == 404) {
        return UpdateResult(
          status: UpdateStatus.failed,
          version: version,
          message: '仓库还没有发布 Release，无法检查更新。',
        );
      }
      if (res.statusCode == 403) {
        return UpdateResult(
          status: UpdateStatus.failed,
          version: version,
          message: 'GitHub 接口限流了，请稍后再试。',
        );
      }
      if (res.statusCode != 200) {
        return UpdateResult(
          status: UpdateStatus.failed,
          version: version,
          message: 'GitHub 返回 HTTP ${res.statusCode}。',
        );
      }
      final doc = jsonDecode(res.data ?? '{}');
      if (doc is! Map<String, dynamic>) {
        return UpdateResult(
          status: UpdateStatus.failed,
          version: version,
          message: '无法解析 GitHub 返回的数据。',
        );
      }
      final info = UpdateInfo.fromRelease(doc);
      if (info == null) {
        return UpdateResult(
          status: UpdateStatus.failed,
          version: version,
          message: '最新 Release 里没有找到 APK 文件。',
        );
      }
      final available = isNewer(info.version, version.name);
      return UpdateResult(
        status: available ? UpdateStatus.available : UpdateStatus.upToDate,
        version: version,
        info: info,
      );
    } on DioException catch (e) {
      return UpdateResult(
        status: UpdateStatus.failed,
        version: version,
        message: _friendlyError(e),
      );
    } on FormatException {
      return UpdateResult(
        status: UpdateStatus.failed,
        version: version,
        message: 'GitHub 返回的内容不是有效 JSON。',
      );
    }
  }

  /// 启动时静默检查：每天最多一次，同一个版本只提示一次。
  Future<UpdateInfo?> autoCheck() async {
    final settings = AppSettings.instance;
    if (!settings.autoUpdateCheck) return null;
    final last = settings.lastUpdateCheck;
    if (last != null && DateTime.now().difference(last) < const Duration(hours: 24)) {
      return null;
    }
    // 先记时间再请求：失败也不要在每次启动时重试。
    await settings.markUpdateChecked();
    final result = await check();
    final info = result.info;
    if (result.status != UpdateStatus.available || info == null) return null;
    if (info.version == settings.lastPromptedVersion) return null;
    return info;
  }

  Future<void> markPrompted(String version) =>
      AppSettings.instance.markUpdatePrompted(version);

  /// 下载 APK 到应用缓存目录，返回文件。
  Future<File> download(
    UpdateInfo info, {
    void Function(int received, int total)? onProgress,
    CancelToken? cancelToken,
  }) async {
    final root = await getTemporaryDirectory();
    final dir = Directory('${root.path}${Platform.pathSeparator}updates');
    if (!await dir.exists()) {
      await dir.create(recursive: true);
    }
    final file = File('${dir.path}${Platform.pathSeparator}wfu-${info.version}.apk');
    if (await file.exists()) {
      await file.delete();
    }

    DioException? lastError;
    for (final url in downloadCandidates(info.apkUrl, AppSettings.instance.updateMirror)) {
      try {
        final response = await _dio.download(
          url,
          file.path,
          cancelToken: cancelToken,
          onReceiveProgress: onProgress,
          options: Options(
            headers: const {'Accept': 'application/octet-stream'},
            receiveTimeout: const Duration(minutes: 5),
          ),
        );
        if (response.statusCode != 200) {
          lastError = DioException(
            requestOptions: response.requestOptions,
            response: response,
            message: 'HTTP ${response.statusCode}',
          );
        } else if (await _looksLikeApk(file)) {
          return file;
        } else {
          lastError = DioException(
            requestOptions: response.requestOptions,
            message: '下载到的不是 APK',
          );
        }
      } on DioException catch (e) {
        if (e.type == DioExceptionType.cancel) rethrow;
        lastError = e;
      }
      if (await file.exists()) {
        await file.delete();
      }
    }
    throw UpdateException(
      lastError == null
          ? '下载失败，请检查网络或设置下载镜像。'
          : _friendlyDownloadError(lastError),
    );
  }

  /// APK 是 ZIP 容器，开头两字节为 "PK"；避免把镜像的错误页当成安装包。
  static Future<bool> _looksLikeApk(File file) async {
    if (!await file.exists() || await file.length() < 4096) return false;
    final raf = await file.open();
    try {
      final head = await raf.read(2);
      return head.length == 2 && head[0] == 0x50 && head[1] == 0x4B;
    } finally {
      await raf.close();
    }
  }

  Future<bool> canInstall() async {    if (!Platform.isAndroid) return false;
    try {
      return await _channel.invokeMethod<bool>('canInstall') ?? false;
    } on PlatformException {
      return false;
    } on MissingPluginException {
      return false;
    }
  }

  Future<void> installApk(String path) async {
    await _channel.invokeMethod<void>('install', {'path': path});
  }

  Future<void> openInstallSettings() async {
    try {
      await _channel.invokeMethod<void>('openUnknownSources');
    } on MissingPluginException {
      // 非 Android 环境直接忽略。
    }
  }

  static String _friendlyError(DioException e) {
    if (e.type == DioExceptionType.connectionTimeout ||
        e.type == DioExceptionType.receiveTimeout ||
        e.type == DioExceptionType.sendTimeout) {
      return '连接 GitHub 超时，请检查网络或稍后再试。';
    }
    if (e.type == DioExceptionType.connectionError) {
      return '无法连接 GitHub，请检查网络。';
    }
    return '检查更新失败：${e.message ?? e.type.name}';
  }

  static String _friendlyDownloadError(DioException e) {
    if (e.type == DioExceptionType.connectionTimeout ||
        e.type == DioExceptionType.receiveTimeout ||
        e.type == DioExceptionType.sendTimeout) {
      return '下载超时。GitHub 直连较慢时，可在设置 → 更新里填写下载镜像。';
    }
    if (e.type == DioExceptionType.connectionError) {
      return '下载时无法连接 GitHub。可在设置 → 更新里填写下载镜像后重试。';
    }
    return '下载失败：${e.message ?? e.type.name}';
  }
}

/// 下载地址候选：配置了镜像就优先走镜像，失败再回退直连。
List<String> downloadCandidates(String directUrl, String mirror) {
  final trimmed = mirror.trim();
  if (trimmed.isEmpty) return [directUrl];
  final base = trimmed.endsWith('/') ? trimmed : '$trimmed/';
  final proxied = '$base$directUrl';
  if (proxied == directUrl) return [directUrl];
  return [proxied, directUrl];
}

String normalizeVersion(String raw) {
  var value = raw.trim();
  if (value.startsWith('v') || value.startsWith('V')) {
    value = value.substring(1);
  }
  return value.split(RegExp(r'[-+]')).first;
}

bool isNewer(String candidate, String current) =>
    compareVersions(candidate, current) > 0;

/// 按数字段比较版本，缺失段补 0，忽略 -beta / +3 之类的后缀。
int compareVersions(String a, String b) {
  final left = _segments(a);
  final right = _segments(b);
  final length = left.length > right.length ? left.length : right.length;
  for (var i = 0; i < length; i++) {
    final x = i < left.length ? left[i] : 0;
    final y = i < right.length ? right[i] : 0;
    if (x != y) return x > y ? 1 : -1;
  }
  return 0;
}

List<int> _segments(String version) => normalizeVersion(version)
    .split('.')
    .map((part) => int.tryParse(part) ?? 0)
    .toList();
