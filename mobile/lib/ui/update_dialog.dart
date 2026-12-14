import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../services/update_service.dart';

/// 手动检查更新后的结果：有新版就弹更新框，否则给出提示。
Future<void> showUpdateResult(
  BuildContext context,
  UpdateResult result, {
  Future<void> Function()? onRetry,
}) async {
  switch (result.status) {
    case UpdateStatus.available:
      await showUpdateDialog(context, result.info!);
    case UpdateStatus.upToDate:
      await showDialog<void>(
        context: context,
        builder: (context) => AlertDialog(
          title: const Text('已是最新版本'),
          content: Text('当前 ${result.version.display}，GitHub 上没有更新的版本。'),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context),
              child: const Text('知道了'),
            ),
          ],
        ),
      );
    case UpdateStatus.failed:
      await showDialog<void>(
        context: context,
        builder: (context) => AlertDialog(
          title: const Text('检查更新失败'),
          content: Text(result.message),
          actions: [
            if (onRetry != null)
              TextButton(
                onPressed: () {
                  Navigator.pop(context);
                  onRetry();
                },
                child: const Text('重试'),
              ),
            TextButton(
              onPressed: () => Navigator.pop(context),
              child: const Text('关闭'),
            ),
          ],
        ),
      );
  }
}

Future<void> showUpdateDialog(BuildContext context, UpdateInfo info) {
  return showDialog<void>(
    context: context,
    builder: (context) => _UpdateDialog(info: info),
  );
}

enum _Phase { idle, downloading, ready, error }

class _UpdateDialog extends StatefulWidget {
  const _UpdateDialog({required this.info});

  final UpdateInfo info;

  @override
  State<_UpdateDialog> createState() => _UpdateDialogState();
}

class _UpdateDialogState extends State<_UpdateDialog> {
  _Phase _phase = _Phase.idle;
  double? _progress;
  String? _error;
  String? _apkPath;
  CancelToken? _cancelToken;

  Future<void> _start() async {
    final cancelToken = CancelToken();
    _cancelToken = cancelToken;
    setState(() {
      _phase = _Phase.downloading;
      _progress = 0;
      _error = null;
    });
    try {
      final file = await UpdateService.instance.download(
        widget.info,
        onProgress: (received, total) {
          if (!mounted || cancelToken.isCancelled) return;
          setState(() {
            _progress = total > 0 ? received / total : null;
          });
        },
        cancelToken: cancelToken,
      );
      _apkPath = file.path;
      final allowed = await UpdateService.instance.canInstall();
      if (!mounted) return;
      if (!allowed) {
        setState(() => _phase = _Phase.ready);
        await _askInstallPermission();
        return;
      }
      await _install(file.path);
    } on DioException catch (e) {
      if (e.type == DioExceptionType.cancel || !mounted) return;
      setState(() {
        _phase = _Phase.error;
        _error = '下载被中断，请重试。';
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _phase = _Phase.error;
        _error = _readableError(e);
      });
    }
  }

  void _cancelDownload() {
    _cancelToken?.cancel();
    Navigator.pop(context);
  }

  Future<void> _install(String path) async {
    try {
      await UpdateService.instance.installApk(path);
      if (mounted) Navigator.pop(context);
    } on PlatformException catch (e) {
      if (!mounted) return;
      setState(() {
        _phase = _Phase.error;
        _error = '无法启动安装器：${e.message ?? e.code}';
      });
    } on MissingPluginException {
      if (!mounted) return;
      setState(() {
        _phase = _Phase.error;
        _error = '当前平台不支持自动安装，请复制下载链接到浏览器打开。';
      });
    }
  }

  Future<void> _askInstallPermission() async {
    final go = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('需要安装权限'),
        content: const Text(
          '系统还不允许本应用安装 APK。\n\n'
          '请在接下来的设置页里打开“允许来自此来源的应用”，返回后点“安装”。',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('取消'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('去设置'),
          ),
        ],
      ),
    );
    if (go == true) {
      await UpdateService.instance.openInstallSettings();
    }
  }

  String _readableError(Object e) {
    if (e is UpdateException) return e.message;
    if (e is PlatformException) return e.message ?? e.code;
    return '下载失败：$e';
  }

  @override
  Widget build(BuildContext context) {
    final info = widget.info;
    final theme = Theme.of(context);
    final notes = info.notes.isEmpty ? '（该版本没有填写更新说明）' : info.notes;
    return AlertDialog(
      title: Text('发现新版本 v${info.version}'),
      content: SizedBox(
        width: 360,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '当前版本较旧 · 安装包 ${info.sizeLabel}',
              style: theme.textTheme.bodySmall,
            ),
            const SizedBox(height: 10),
            ConstrainedBox(
              constraints: const BoxConstraints(maxHeight: 200),
              child: SingleChildScrollView(
                child: Text(notes, style: theme.textTheme.bodyMedium),
              ),
            ),
            if (_phase == _Phase.downloading) ...[
              const SizedBox(height: 16),
              LinearProgressIndicator(value: _progress),
              const SizedBox(height: 6),
              Text(
                _progress == null
                    ? '正在下载…'
                    : '正在下载 ${(_progress! * 100).round()}%',
                style: theme.textTheme.bodySmall,
              ),
            ],
            if (_phase == _Phase.ready && _apkPath != null) ...[
              const SizedBox(height: 14),
              Text(
                '安装包已下载，允许安装权限后即可安装。',
                style: theme.textTheme.bodySmall,
              ),
            ],
            if (_phase == _Phase.error) ...[
              const SizedBox(height: 14),
              Text(
                _error ?? '下载失败',
                style: TextStyle(color: theme.colorScheme.error, fontSize: 12.5),
              ),
            ],
          ],
        ),
      ),
      actions: [
        if (_phase == _Phase.idle) ...[
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('稍后'),
          ),
          FilledButton(
            onPressed: _start,
            child: const Text('下载并安装'),
          ),
        ] else if (_phase == _Phase.downloading) ...[
          TextButton(
            onPressed: _cancelDownload,
            child: const Text('取消'),
          ),
        ] else if (_phase == _Phase.ready) ...[
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('关闭'),
          ),
          FilledButton(
            onPressed: () async {
              if (_apkPath == null) return;
              final allowed = await UpdateService.instance.canInstall();
              if (!allowed) {
                await _askInstallPermission();
                return;
              }
              await _install(_apkPath!);
            },
            child: const Text('安装'),
          ),
        ] else ...[
          TextButton(
            onPressed: () {
              Clipboard.setData(ClipboardData(text: info.apkUrl));
              ScaffoldMessenger.of(context).showSnackBar(
                const SnackBar(content: Text('下载链接已复制')),
              );
            },
            child: const Text('复制链接'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('关闭'),
          ),
          FilledButton(onPressed: _start, child: const Text('重试')),
        ],
      ],
    );
  }
}
