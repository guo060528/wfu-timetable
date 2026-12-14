import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_inappwebview/flutter_inappwebview.dart';

import '../core/theme.dart';
import '../data/api_client.dart';
import '../data/app_settings.dart';
import '../data/cookie_store.dart';
import '../state/app_controller.dart';
import 'glass/glass_background.dart';
import 'glass/glass_panel.dart';
import 'glass/glass_tokens.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key, required this.controller});

  final AppController controller;

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  InAppWebViewController? _web;
  Timer? _poll;
  Timer? _timeout;
  String _status = '请在页面内完成登录（扫码或统一身份认证）';
  String _diag = '';
  bool _finishing = false;
  DateTime _started = DateTime.now();

  static const _urls = [
    'https://e.wfu.edu.cn',
    'https://e.wfu.edu.cn/h5/',
    'https://wfu.edu.cn',
  ];

  @override
  void initState() {
    super.initState();
    _started = DateTime.now();
    _timeout = Timer(const Duration(minutes: 5), () {
      if (!mounted || _finishing) return;
      _finishing = true;
      _poll?.cancel();
      Navigator.of(context).pop(false);
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('登录超时（5 分钟），请重试')),
      );
    });
  }

  @override
  void dispose() {
    _poll?.cancel();
    _timeout?.cancel();
    super.dispose();
  }

  void _startPolling() {
    _poll ??= Timer.periodic(const Duration(seconds: 2), (_) => _probe());
  }

  Future<List<Cookie>> _allCookies() async {
    final merged = <String, Cookie>{};
    for (final url in _urls) {
      try {
        final list = await CookieManager.instance().getCookies(url: WebUri(url));
        for (final cookie in list) {
          if (cookie.name.isEmpty) continue;
          merged.putIfAbsent(cookie.name, () => cookie);
        }
      } catch (_) {
        // 单个域读取失败不影响其他域。
      }
    }
    return merged.values.toList();
  }

  Future<void> _probe() async {
    if (_finishing || !mounted) return;
    final rawCookies = await _allCookies();
    final names = rawCookies.map((c) => c.name).toList();
    final missing = CookieStore.requiredNames.where((n) => !names.contains(n)).toList();

    String pagePath = '';
    try {
      final url = await _web?.getUrl();
      if (url != null) pagePath = '${url.host}${url.path}';
    } catch (_) {}

    if (missing.isNotEmpty) {
      if (AppSettings.instance.loginDiagnostics && mounted) {
        setState(() => _diag = 'cookies=$names\nmissing=$missing\npage=$pagePath');
      }
      return;
    }

    final stored = rawCookies
        .map((c) => StoredCookie(
              name: c.name,
              value: c.value,
              domain: c.domain ?? 'e.wfu.edu.cn',
              path: c.path ?? '/',
            ))
        .toList();

    final probe = await widget.controller.api.validateCookies(
      stored,
      pagePath: pagePath,
      deviceId: defaultDeviceId,
    );
    if (!mounted) return;
    setState(() {
      _status = probe.ok ? '登录成功' : '检测中：${probe.reason}';
      if (AppSettings.instance.loginDiagnostics) {
        _diag = '${probe.diagnostics()}\nelapsed=${DateTime.now().difference(_started).inSeconds}s';
      }
    });

    if (probe.ok && !_finishing) {
      _finishing = true;
      _poll?.cancel();
      _timeout?.cancel();
      await widget.controller.completeLogin(stored, deviceId: defaultDeviceId);
      if (mounted) Navigator.of(context).pop(true);
    }
  }

  @override
  Widget build(BuildContext context) {
    final palette = Theme.of(context).brightness == Brightness.dark ? darkPalette : lightPalette;
    final tokens = GlassTokens.of(context);
    return PopScope(
      canPop: true,
      onPopInvokedWithResult: (didPop, _) {
        if (didPop) {
          _poll?.cancel();
          _timeout?.cancel();
        }
      },
      child: Stack(
        children: [
          const Positioned.fill(child: GlassBackground()),
          Scaffold(
            backgroundColor: Colors.transparent,
            appBar: AppBar(
              backgroundColor: Colors.transparent,
              surfaceTintColor: Colors.transparent,
              title: const Text('登录课程表'),
              actions: [
                IconButton(
                  tooltip: '关闭',
                  onPressed: () {
                    _poll?.cancel();
                    _timeout?.cancel();
                    Navigator.of(context).pop(false);
                  },
                  icon: const Icon(Icons.close),
                ),
              ],
            ),
            body: Column(
              children: [
                GlassPanel(
                  margin: const EdgeInsets.fromLTRB(12, 4, 12, 8),
                  radius: 18,
                  tint: palette.accent.withValues(alpha: tokens.dark ? 0.18 : 0.10),
                  padding: const EdgeInsets.fromLTRB(14, 10, 14, 10),
                  child: Row(
                    children: [
                      SizedBox(
                        width: 14,
                        height: 14,
                        child: CircularProgressIndicator(strokeWidth: 2, color: palette.accent),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          _status,
                          style: TextStyle(fontSize: 12, color: tokens.text),
                        ),
                      ),
                      Text(
                        '最多 5 分钟',
                        style: TextStyle(fontSize: 11, color: tokens.textMuted),
                      ),
                    ],
                  ),
                ),
                Expanded(
                  child: InAppWebView(
                    initialUrlRequest: URLRequest(url: WebUri(h5Url)),
                    initialSettings: InAppWebViewSettings(
                      javaScriptEnabled: true,
                      supportZoom: true,
                      builtInZoomControls: true,
                      displayZoomControls: false,
                      useHybridComposition: true,
                      mediaPlaybackRequiresUserGesture: false,
                    ),
                    onWebViewCreated: (controller) {
                      _web = controller;
                      _startPolling();
                    },
                    onLoadStop: (_, __) => _startPolling(),
                    onReceivedError: (_, request, error) {
                      if (request.isForMainFrame == true && mounted) {
                        setState(() => _status = '网络错误：${error.description}');
                      }
                    },
                  ),
                ),
                if (AppSettings.instance.loginDiagnostics && _diag.isNotEmpty)
                  GlassPanel(
                    margin: const EdgeInsets.fromLTRB(12, 4, 12, 12),
                    radius: 16,
                    padding: const EdgeInsets.all(10),
                    child: ConstrainedBox(
                      constraints: const BoxConstraints(maxHeight: 140),
                      child: SingleChildScrollView(
                        child: Text(
                          _diag,
                          style: TextStyle(fontSize: 10.5, color: tokens.textMuted, height: 1.4),
                        ),
                      ),
                    ),
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}