import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../state/app_controller.dart';
import 'changes_screen.dart';
import 'glass/glass_background.dart';
import 'glass/glass_nav_bar.dart';
import 'login_screen.dart';
import 'settings_screen.dart';
import 'timetable_screen.dart';
import 'today_screen.dart';

class HomeShell extends StatefulWidget {
  const HomeShell({super.key, required this.controller, this.nowOverride});

  final AppController controller;

  /// 仅用于截图/测试固定“现在”，不影响运行时。
  final DateTime? nowOverride;

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell>
    with SingleTickerProviderStateMixin {
  int _index = 0;
  late final AnimationController _pageFade = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 220),
    value: 1,
  );

  static const _items = [
    GlassNavItem(
      icon: Icons.grid_view_outlined,
      selectedIcon: Icons.grid_view,
      label: '课表',
    ),
    GlassNavItem(
      icon: Icons.wb_sunny_outlined,
      selectedIcon: Icons.wb_sunny,
      label: '今天',
    ),
    GlassNavItem(
      icon: Icons.notifications_none,
      selectedIcon: Icons.notifications,
      label: '变动',
    ),
    GlassNavItem(
      icon: Icons.settings_outlined,
      selectedIcon: Icons.settings,
      label: '设置',
    ),
  ];

  @override
  void initState() {
    super.initState();
    widget.controller.requestedTab.addListener(_onTabRequest);
  }

  @override
  void dispose() {
    widget.controller.requestedTab.removeListener(_onTabRequest);
    _pageFade.dispose();
    super.dispose();
  }

  void _onTabRequest() {
    if (!mounted) return;
    _select(widget.controller.requestedTab.value);
  }

  void _select(int index) {
    if (index == _index) return;
    setState(() => _index = index);
    _pageFade.forward(from: 0);
  }

  Future<void> _openLogin() async {
    final ok = await Navigator.of(context).push<bool>(
      MaterialPageRoute(
        fullscreenDialog: true,
        builder: (_) => LoginScreen(controller: widget.controller),
      ),
    );
    if (!mounted) return;
    if (ok == true) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('登录成功，已同步课表')));
    }
  }

  @override
  Widget build(BuildContext context) {
    final controller = widget.controller;
    final dark = Theme.of(context).brightness == Brightness.dark;
    final overlay = SystemUiOverlayStyle(
      statusBarColor: Colors.transparent,
      statusBarIconBrightness: dark ? Brightness.light : Brightness.dark,
      statusBarBrightness: dark ? Brightness.dark : Brightness.light,
      systemNavigationBarColor: Colors.transparent,
      systemNavigationBarDividerColor: Colors.transparent,
      systemNavigationBarIconBrightness:
          dark ? Brightness.light : Brightness.dark,
      systemNavigationBarContrastEnforced: false,
      systemStatusBarContrastEnforced: false,
    );

    return AnnotatedRegion<SystemUiOverlayStyle>(
      value: overlay,
      child: Stack(
        children: [
          const Positioned.fill(child: GlassBackground()),
          Scaffold(
            backgroundColor: Colors.transparent,
            extendBody: true,
            body: SafeArea(
              bottom: false,
              child: Padding(
                padding: const EdgeInsets.only(bottom: 78),
                child: FadeTransition(
                  opacity: CurvedAnimation(
                    parent: _pageFade,
                    curve: Curves.easeOut,
                  ),
                  child: ScaleTransition(
                    scale: Tween<double>(begin: 0.98, end: 1).animate(
                      CurvedAnimation(
                        parent: _pageFade,
                        curve: Curves.easeOutCubic,
                      ),
                    ),
                    child: IndexedStack(
                      index: _index,
                      children: [
                        TimetableScreen(
                          controller: controller,
                          onLogin: _openLogin,
                          nowOverride: widget.nowOverride,
                        ),
                        TodayScreen(controller: controller),
                        ChangesScreen(controller: controller),
                        SettingsScreen(
                          controller: controller,
                          onLogin: _openLogin,
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
            bottomNavigationBar: GlassNavBar(
              index: _index,
              items: _items,
              onSelected: _select,
            ),
          ),
        ],
      ),
    );
  }
}
