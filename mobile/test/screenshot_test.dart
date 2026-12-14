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
import 'package:wfu_timetable/ui/changes_screen.dart';
import 'package:wfu_timetable/ui/glass/glass_background.dart';
import 'package:wfu_timetable/ui/glass/glass_tokens.dart';
import 'package:wfu_timetable/ui/timetable_screen.dart';
import 'package:wfu_timetable/ui/today_screen.dart';

AppController _mockController({int week = 15}) {
  final scheduleDoc =
      jsonDecode(File('assets/mock/schedule.json').readAsStringSync()) as Map<String, dynamic>;
  final changesDoc =
      jsonDecode(File('assets/mock/changes.json').readAsStringSync()) as Map<String, dynamic>;
  final controller = AppController();
  controller.data = Repository.scheduleFromDocument(scheduleDoc, const []);
  controller.selectedWeek = week;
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

Widget _app(Widget child, {required bool dark}) {
  return GlassScope(
    level: VisualLevel.full,
    animate: false,
    child: MaterialApp(
      debugShowCheckedModeBanner: false,
      theme: buildTheme(lightPalette),
      darkTheme: buildTheme(darkPalette),
      themeMode: dark ? ThemeMode.dark : ThemeMode.light,
      home: Stack(
        children: [
          const Positioned.fill(child: GlassBackground()),
          Scaffold(
            backgroundColor: Colors.transparent,
            body: SafeArea(child: child),
          ),
        ],
      ),
    ),
  );
}

void main() {
  setUpAll(() async {
    await _loadFonts();
  });

  Future<void> size(WidgetTester tester) async {
    await tester.binding.setSurfaceSize(const Size(390, 844));
    addTearDown(() => tester.binding.setSurfaceSize(null));
  }

  testWidgets('亮色课表', (tester) async {
    await size(tester);
    final controller = _mockController();
    await tester.pumpWidget(_app(
      TimetableScreen(
        controller: controller,
        onLogin: () {},
        nowOverride: DateTime(2026, 12, 11, 10, 30),
      ),
      dark: false,
    ));
    await tester.pumpAndSettle();
    await expectLater(find.byType(TimetableScreen), matchesGoldenFile('screenshots/light.png'));
  });

  testWidgets('暗色课表', (tester) async {
    await size(tester);
    final controller = _mockController();
    await tester.pumpWidget(_app(
      TimetableScreen(
        controller: controller,
        onLogin: () {},
        nowOverride: DateTime(2026, 12, 11, 10, 30),
      ),
      dark: true,
    ));
    await tester.pumpAndSettle();
    await expectLater(find.byType(TimetableScreen), matchesGoldenFile('screenshots/dark.png'));
  });

  testWidgets('空周状态', (tester) async {
    await size(tester);
    final controller = _mockController(week: 20);
    await tester.pumpWidget(_app(
      TimetableScreen(
        controller: controller,
        onLogin: () {},
        nowOverride: DateTime(2026, 12, 11, 10, 30),
      ),
      dark: false,
    ));
    await tester.pumpAndSettle();
    await expectLater(find.byType(TimetableScreen), matchesGoldenFile('screenshots/empty.png'));
  });

  testWidgets('今天页', (tester) async {
    await size(tester);
    final controller = _mockController();
    await tester.pumpWidget(_app(
      TodayScreen(controller: controller, nowOverride: DateTime(2026, 12, 11, 10, 30)),
      dark: false,
    ));
    await tester.pumpAndSettle();
    await expectLater(find.byType(TodayScreen), matchesGoldenFile('screenshots/today.png'));
  });

  testWidgets('变动页', (tester) async {
    await size(tester);
    final controller = _mockController();
    await tester.pumpWidget(_app(
      ChangesScreen(controller: controller, nowOverride: DateTime(2026, 12, 11, 15, 0)),
      dark: false,
    ));
    await tester.pumpAndSettle();
    await expectLater(find.byType(ChangesScreen), matchesGoldenFile('screenshots/changes.png'));
  });
}