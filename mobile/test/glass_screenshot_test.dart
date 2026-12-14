import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:wfu_timetable/core/models.dart';
import 'package:wfu_timetable/core/theme.dart';
import 'package:wfu_timetable/data/app_settings.dart';
import 'package:wfu_timetable/data/repository.dart';
import 'package:wfu_timetable/state/app_controller.dart';
import 'package:wfu_timetable/ui/glass/glass_background.dart';
import 'package:wfu_timetable/ui/glass/glass_nav_bar.dart';
import 'package:wfu_timetable/ui/glass/glass_tokens.dart';
import 'package:wfu_timetable/ui/home_shell.dart';
import 'package:wfu_timetable/ui/timetable_screen.dart';
import 'package:wfu_timetable/ui/today_screen.dart';

const _themes = [false, true];

final GlobalKey _shotKey = GlobalKey();

const _navItems = [
  GlassNavItem(icon: Icons.grid_view_outlined, selectedIcon: Icons.grid_view, label: '课表'),
  GlassNavItem(icon: Icons.wb_sunny_outlined, selectedIcon: Icons.wb_sunny, label: '今天'),
  GlassNavItem(icon: Icons.notifications_none, selectedIcon: Icons.notifications, label: '变动'),
  GlassNavItem(icon: Icons.settings_outlined, selectedIcon: Icons.settings, label: '设置'),
];

AppController _mockController() {
  final scheduleDoc =
      jsonDecode(File('assets/mock/schedule.json').readAsStringSync()) as Map<String, dynamic>;
  final changesDoc =
      jsonDecode(File('assets/mock/changes.json').readAsStringSync()) as Map<String, dynamic>;
  final controller = AppController();
  controller.data = Repository.scheduleFromDocument(scheduleDoc, const []);
  controller.selectedWeek = 15;
  controller.lastUpdated = DateTime(2026, 12, 11, 14, 44);
  controller.changes = (changesDoc['items'] as List)
      .whereType<Map>()
      .map((m) => Change.fromStored(m.cast<String, dynamic>()))
      .toList();
  controller.changedKbids = {
    '688B67F77DDA496597A0D3BEECF573B1',
    '3028B6508E8E417CACAD7061D814939D',
  };
  return controller;
}

Future<void> _loadFonts() async {
  Future<void> load(String family, String path) async {
    final bytes = File(path).readAsBytesSync();
    final loader = FontLoader(family)..addFont(Future.value(ByteData.sublistView(bytes)));
    await loader.load();
  }

  await load('Microsoft YaHei', 'C:/Windows/Fonts/simhei.ttf');
  await load('Segoe UI Emoji', 'C:/Windows/Fonts/seguiemj.ttf');
  await load('MaterialIcons', 'E:/flutter/bin/cache/artifacts/material_fonts/materialicons-regular.otf');
}

MaterialApp _shotApp(Widget home, {required bool dark}) {
  return MaterialApp(
    debugShowCheckedModeBanner: false,
    theme: buildTheme(lightPalette),
    darkTheme: buildTheme(darkPalette),
    themeMode: dark ? ThemeMode.dark : ThemeMode.light,
    builder: (context, child) => RepaintBoundary(key: _shotKey, child: child!),
    home: home,
  );
}

Widget _shell(AppController controller, {required VisualLevel level, required bool dark}) {
  return GlassScope(
    level: level,
    animate: false,
    child: _shotApp(
      HomeShell(
        controller: controller,
        nowOverride: DateTime(2026, 12, 11, 10, 30),
      ),
      dark: dark,
    ),
  );
}

Widget _todayHost(AppController controller, {required VisualLevel level, required bool dark}) {
  return GlassScope(
    level: level,
    animate: false,
    child: _shotApp(
      Stack(
        children: [
          const Positioned.fill(child: GlassBackground()),
          Scaffold(
            backgroundColor: Colors.transparent,
            extendBody: true,
            body: SafeArea(
              bottom: false,
              child: Padding(
                padding: const EdgeInsets.only(bottom: 78),
                child: TodayScreen(
                  controller: controller,
                  // 09:00 用来覆盖“下一节”大卡片；课表截图用 10:30 覆盖“进行中”。
                  nowOverride: DateTime(2026, 12, 11, 9, 0),
                ),
              ),
            ),
            bottomNavigationBar: const GlassNavBar(
              index: 1,
              items: _navItems,
              onSelected: _noop,
            ),
          ),
        ],
      ),
      dark: dark,
    ),
  );
}

void _noop(int _) {}

void main() {
  setUpAll(() async {
    await _loadFonts();
  });

  Future<void> size(WidgetTester tester) async {
    await tester.binding.setSurfaceSize(const Size(390, 844));
    addTearDown(() => tester.binding.setSurfaceSize(null));
  }

  for (final level in VisualLevel.values) {
    for (final dark in _themes) {
      final theme = dark ? 'dark' : 'light';

      testWidgets('$level 课表 $theme', (tester) async {
        await size(tester);
        final controller = _mockController();
        await tester.pumpWidget(_shell(controller, level: level, dark: dark));
        await tester.pumpAndSettle();
        await expectLater(
          find.byKey(_shotKey),
          matchesGoldenFile('screenshots/glass/${level.name}_${theme}_timetable.png'),
        );
      });

      testWidgets('$level 今天 $theme', (tester) async {
        await size(tester);
        final controller = _mockController();
        await tester.pumpWidget(_todayHost(controller, level: level, dark: dark));
        await tester.pumpAndSettle();
        await expectLater(
          find.byKey(_shotKey),
          matchesGoldenFile('screenshots/glass/${level.name}_${theme}_today.png'),
        );
      });

      testWidgets('$level 变动 $theme', (tester) async {
        await size(tester);
        final controller = _mockController();
        await tester.pumpWidget(_shell(controller, level: level, dark: dark));
        await tester.pumpAndSettle();
        controller.requestedTab.value = 2;
        await tester.pumpAndSettle();
        await expectLater(
          find.byKey(_shotKey),
          matchesGoldenFile('screenshots/glass/${level.name}_${theme}_changes.png'),
        );
      });

      testWidgets('$level 设置 $theme', (tester) async {
        await size(tester);
        final controller = _mockController();
        await tester.pumpWidget(_shell(controller, level: level, dark: dark));
        await tester.pumpAndSettle();
        controller.requestedTab.value = 3;
        await tester.pumpAndSettle();
        await expectLater(
          find.byKey(_shotKey),
          matchesGoldenFile('screenshots/glass/${level.name}_${theme}_settings.png'),
        );
      });

      testWidgets('$level 详情面板 $theme', (tester) async {
        await size(tester);
        final controller = _mockController();
        await tester.pumpWidget(_shell(controller, level: level, dark: dark));
        await tester.pumpAndSettle();
        final course = controller.data!.instances.firstWhere((i) => i.week == 15);
        showCourseDetail(
          tester.element(find.byType(TimetableScreen)),
          controller: controller,
          course: course,
        );
        await tester.pumpAndSettle();
        await expectLater(
          find.byKey(_shotKey),
          matchesGoldenFile('screenshots/glass/${level.name}_${theme}_detail.png'),
        );
      });
    }
  }
}
