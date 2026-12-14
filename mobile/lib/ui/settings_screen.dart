import 'package:flutter/material.dart';

import '../core/theme.dart';
import '../data/app_settings.dart';
import '../services/notification_service.dart';
import '../state/app_controller.dart';
import 'glass/glass_panel.dart';
import 'glass/glass_tokens.dart';

class SettingsScreen extends StatelessWidget {
  const SettingsScreen({super.key, required this.controller, required this.onLogin});

  final AppController controller;
  final VoidCallback onLogin;

  @override
  Widget build(BuildContext context) {
    final settings = AppSettings.instance;
    return AnimatedBuilder(
      animation: Listenable.merge([controller, settings.revision]),
      builder: (context, _) {
        final palette = Theme.of(context).brightness == Brightness.dark ? darkPalette : lightPalette;
        return ListView(
          padding: const EdgeInsets.fromLTRB(14, 10, 14, 28),
          children: [
            Padding(
              padding: const EdgeInsets.only(left: 6, bottom: 12),
              child: Text('设置', style: TextStyle(fontSize: 25, fontWeight: FontWeight.w800, color: palette.text)),
            ),
            _Section(
              title: '数据刷新',
              palette: palette,
              children: [
                _row(
                  palette,
                  icon: Icons.sync,
                  title: '刷新间隔',
                  subtitle: '后台任务受系统省电策略限制，可能晚于设定时间',
                  trailing: DropdownButton<int>(
                    value: settings.refreshIntervalMinutes,
                    underline: const SizedBox.shrink(),
                    items: AppSettings.refreshOptions
                        .map((m) => DropdownMenuItem(
                              value: m,
                              child: Text(_intervalLabel(m), style: const TextStyle(fontSize: 12)),
                            ))
                        .toList(),
                    onChanged: (v) async {
                      if (v != null) {
                        await settings.setRefresh(v);
                        await controller.configureBackgroundRefresh();
                      }
                    },
                  ),
                ),
                _divider(palette),
                _row(
                  palette,
                  icon: Icons.schedule,
                  title: '上次更新',
                  subtitle: controller.lastUpdated == null
                      ? '尚未更新'
                      : _formatTime(controller.lastUpdated!),
                  trailing: IconButton(
                    tooltip: '立即刷新',
                    onPressed: controller.refreshing ? null : () => controller.refresh(),
                    icon: controller.refreshing
                        ? const SizedBox(
                            width: 16,
                            height: 16,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : const Icon(Icons.refresh, size: 20),
                  ),
                ),
              ],
            ),
            _Section(
              title: '外观',
              palette: palette,
              children: [
                _row(
                  palette,
                  icon: Icons.palette_outlined,
                  title: '主题',
                  subtitle: '默认跟随系统',
                  trailing: SegmentedButton<String>(
                    showSelectedIcon: false,
                    style: ButtonStyle(
                      visualDensity: VisualDensity.compact,
                      textStyle: WidgetStateProperty.all(const TextStyle(
                        fontSize: 11,
                        fontFamily: 'Microsoft YaHei',
                        fontFamilyFallback: ['Noto Sans SC', 'sans-serif'],
                      )),
                    ),
                    segments: const [
                      ButtonSegment(value: 'auto', label: Text('自动')),
                      ButtonSegment(value: 'light', label: Text('亮色')),
                      ButtonSegment(value: 'dark', label: Text('暗色')),
                    ],
                    selected: {settings.themeMode},
                    onSelectionChanged: (v) => settings.setTheme(v.first),
                  ),
                ),
              ],
            ),
            _Section(
              title: '视觉效果',
              palette: palette,
              children: [
                _row(
                  palette,
                  icon: Icons.auto_awesome_outlined,
                  title: '液态玻璃效果',
                  subtitle: settings.visualLevel == VisualLevel.full
                      ? '完整：白色玻璃 + 柔和模糊'
                      : '关闭：使用原来的实色主题',
                  trailing: SegmentedButton<VisualLevel>(
                    showSelectedIcon: false,
                    style: ButtonStyle(
                      visualDensity: VisualDensity.compact,
                      textStyle: WidgetStateProperty.all(const TextStyle(
                        fontSize: 10,
                        fontFamily: 'Microsoft YaHei',
                        fontFamilyFallback: ['Noto Sans SC', 'sans-serif'],
                      )),
                      padding: WidgetStateProperty.all(
                        const EdgeInsets.symmetric(horizontal: 8),
                      ),
                    ),
                    segments: const [
                      ButtonSegment(value: VisualLevel.full, label: Text('完整')),
                      ButtonSegment(value: VisualLevel.off, label: Text('关闭')),
                    ],
                    selected: {settings.visualLevel},
                    onSelectionChanged: (v) => settings.setVisualLevel(v.first),
                  ),
                ),
              ],
            ),
            _Section(
              title: '上课提醒',
              palette: palette,
              children: [
                _row(
                  palette,
                  icon: Icons.notifications_active_outlined,
                  title: '上课提醒',
                  subtitle: '同一节课只提醒一次',
                  trailing: Switch(
                    value: settings.reminderEnabled,
                    onChanged: (v) async {
                      await settings.setReminder(enabled: v);
                      if (v) {
                        await NotificationService.instance.requestPermissions();
                        if (controller.data != null) {
                          await NotificationService.instance.scheduleReminders(controller.data!.instances);
                        }
                      } else {
                        await NotificationService.instance.cancelReminders();
                      }
                    },
                  ),
                ),
                _divider(palette),
                _row(
                  palette,
                  icon: Icons.timer_outlined,
                  title: '提前分钟数',
                  subtitle: '默认提前 10 分钟',
                  trailing: DropdownButton<int>(
                    value: settings.reminderMinutes,
                    underline: const SizedBox.shrink(),
                    items: const [5, 10, 15, 20, 30]
                        .map((m) => DropdownMenuItem(
                              value: m,
                              child: Text('$m 分钟', style: const TextStyle(fontSize: 12)),
                            ))
                        .toList(),
                    onChanged: (v) async {
                      if (v != null) {
                        await settings.setReminder(minutes: v);
                        if (controller.data != null) {
                          await NotificationService.instance.scheduleReminders(controller.data!.instances);
                        }
                      }
                    },
                  ),
                ),
                _divider(palette),
                _action(
                  palette,
                  icon: Icons.battery_saver_outlined,
                  title: '通知与省电设置',
                  subtitle: '允许通知、精确闹钟、忽略电池优化',
                  onTap: () => _showPermissionGuide(context, palette),
                ),
              ],
            ),
            _Section(
              title: '数据',
              palette: palette,
              children: [
                _action(
                  palette,
                  icon: Icons.ios_share,
                  title: '导出 ICS',
                  subtitle: '通过系统分享面板发送到日历',
                  onTap: () async {
                    final message = await controller.exportIcs();
                    if (context.mounted) {
                      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(message)));
                    }
                  },
                ),
                _divider(palette),
                _action(
                  palette,
                  icon: Icons.delete_sweep_outlined,
                  title: '清除变动日志',
                  subtitle: '只清理记录，不影响课表',
                  onTap: () async {
                    await controller.clearLogs();
                    if (context.mounted) {
                      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('已清除变动日志')));
                    }
                  },
                ),
              ],
            ),
            _Section(
              title: '账号',
              palette: palette,
              children: [
                _action(
                  palette,
                  icon: Icons.login,
                  title: '重新登录',
                  subtitle: '在应用内打开课程表 H5 登录页',
                  onTap: onLogin,
                ),
                _divider(palette),
                _action(
                  palette,
                  icon: Icons.logout,
                  title: '退出登录',
                  subtitle: '清除保存在安全存储中的 Cookie',
                  danger: true,
                  onTap: () => _confirmLogout(context, palette),
                ),
              ],
            ),
            _Section(
              title: '高级',
              palette: palette,
              children: [
                _row(
                  palette,
                  icon: Icons.wifi_tethering,
                  title: '使用代理',
                  subtitle: settings.proxyUrl,
                  trailing: Switch(
                    value: settings.useProxy,
                    onChanged: (v) => settings.setProxy(enabled: v),
                  ),
                ),
                _divider(palette),
                _action(
                  palette,
                  icon: Icons.edit_outlined,
                  title: '代理地址',
                  subtitle: '默认 http://127.0.0.1:10808',
                  onTap: () => _editProxy(context, palette),
                ),
                _divider(palette),
                _row(
                  palette,
                  icon: Icons.bug_report_outlined,
                  title: '登录诊断',
                  subtitle: '只输出 Cookie 名称与状态码，不输出值',
                  trailing: Switch(
                    value: settings.loginDiagnostics,
                    onChanged: (v) => settings.setDiagnostics(v),
                  ),
                ),
              ],
            ),
            _Section(
              title: '关于',
              palette: palette,
              children: [
                _action(
                  palette,
                  icon: Icons.info_outline,
                  title: '潍坊学院课程表 手机版',
                  subtitle: 'v1.1.0 · Flutter 3.50.3',
                  onTap: () => _showAbout(context, palette),
                ),
              ],
            ),
          ],
        );
      },
    );
  }

  Widget _row(
    AppPalette palette, {
    required IconData icon,
    required String title,
    String? subtitle,
    Widget? trailing,
  }) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 9),
      child: Row(
        children: [
          Icon(icon, size: 19, color: palette.textMuted),
          const SizedBox(width: 11),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title, style: TextStyle(fontSize: 13, color: palette.text)),
                if (subtitle != null) ...[
                  const SizedBox(height: 2),
                  Text(subtitle, style: TextStyle(fontSize: 10.5, color: palette.textMuted, height: 1.3)),
                ],
              ],
            ),
          ),
          if (trailing != null) ...[const SizedBox(width: 8), trailing],
        ],
      ),
    );
  }

  Widget _action(
    AppPalette palette, {
    required IconData icon,
    required String title,
    String? subtitle,
    required VoidCallback onTap,
    bool danger = false,
  }) {
    return InkWell(
      onTap: onTap,
      child: _row(
        palette,
        icon: icon,
        title: title,
        subtitle: subtitle,
        trailing: Icon(Icons.chevron_right, size: 18, color: danger ? palette.danger : palette.textMuted),
      ),
    );
  }

  Widget _divider(AppPalette palette) => Divider(height: 1, indent: 44, color: palette.border);

  String _intervalLabel(int m) {
    if (m < 60) return '$m 分钟';
    return '${m ~/ 60} 小时';
  }

  String _formatTime(DateTime d) =>
      '${d.month}/${d.day} ${d.hour.toString().padLeft(2, '0')}:${d.minute.toString().padLeft(2, '0')}';

  void _showPermissionGuide(BuildContext context, AppPalette palette) {
    showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('通知与后台权限'),
        content: const Text(
          '1. 在系统设置中允许本应用发送通知\n'
          '2. Android 12+ 允许“闹钟和提醒”权限，保证上课提醒准时\n'
          '3. 将本应用加入电池优化白名单，避免后台刷新被系统杀死\n\n'
          '后台刷新最小周期为 15 分钟，不同厂商的省电策略可能进一步延迟。',
        ),
        actions: [
          TextButton(
            onPressed: () {
              Navigator.pop(context);
              NotificationService.instance.requestPermissions();
            },
            child: const Text('申请通知权限'),
          ),
          TextButton(
            onPressed: () {
              Navigator.pop(context);
              NotificationService.instance.openBatterySettings();
            },
            child: const Text('电池优化设置'),
          ),
          TextButton(onPressed: () => Navigator.pop(context), child: const Text('关闭')),
        ],
      ),
    );
  }

  Future<void> _confirmLogout(BuildContext context, AppPalette palette) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('退出登录？'),
        content: const Text('将清除保存的登录 Cookie，本机课表缓存会保留。'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('取消')),
          TextButton(
            onPressed: () => Navigator.pop(context, true),
            style: TextButton.styleFrom(foregroundColor: palette.danger),
            child: const Text('退出登录'),
          ),
        ],
      ),
    );
    if (ok == true) {
      await controller.logout();
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('已退出登录')));
      }
    }
  }

  Future<void> _editProxy(BuildContext context, AppPalette palette) async {
    final controller = TextEditingController(text: AppSettings.instance.proxyUrl);
    final value = await showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('代理地址'),
        content: TextField(
          controller: controller,
          decoration: const InputDecoration(hintText: 'http://127.0.0.1:10808'),
          keyboardType: TextInputType.url,
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: const Text('取消')),
          TextButton(
            onPressed: () => Navigator.pop(context, controller.text.trim()),
            child: const Text('保存'),
          ),
        ],
      ),
    );
    if (value != null && value.isNotEmpty) {
      await AppSettings.instance.setProxy(url: value);
    }
    controller.dispose();
  }

  void _showAbout(BuildContext context, AppPalette palette) {
    showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('潍坊学院课程表'),
        content: const Text(
          '手机版 v1.1.0\n\n'
          '数据来源：潍坊学院课程表 H5\n'
          '仅在本机保存登录态与课表缓存\n'
          'Cookie 存入系统安全存储，学号不落盘\n\n'
          'Flutter 3.50.3 · Dart 3.14.3',
        ),
        actions: [TextButton(onPressed: () => Navigator.pop(context), child: const Text('知道了'))],
      ),
    );
  }
}

class _Section extends StatelessWidget {
  const _Section({required this.title, required this.palette, required this.children});

  final String title;
  final AppPalette palette;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(6, 0, 0, 6),
            child: Text(
              title,
              style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: palette.textMuted, letterSpacing: 0.3),
            ),
          ),
          GlassPanel(
            radius: GlassTokens.radiusCard,
            blur: false,
            padding: EdgeInsets.zero,
            child: Column(children: children),
          ),
        ],
      ),
    );
  }
}