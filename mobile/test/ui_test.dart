import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:wfu_timetable/core/models.dart';
import 'package:wfu_timetable/core/theme.dart';
import 'package:wfu_timetable/data/app_settings.dart';
import 'package:wfu_timetable/data/repository.dart';
import 'package:wfu_timetable/state/app_controller.dart';
import 'package:wfu_timetable/ui/glass/glass_tokens.dart';
import 'package:wfu_timetable/ui/home_shell.dart';

AppController _controller() {
  final doc = jsonDecode(File('assets/mock/schedule.json').readAsStringSync()) as Map<String, dynamic>;
  final c = AppController();
  c.data = Repository.scheduleFromDocument(doc, const []);
  c.selectedWeek = 15;
  c.lastUpdated = DateTime(2026, 12, 11, 14, 44);
  c.changes = [
    const Change(kind: 'added', kbid: 'k', title: '测试课程', text: '新增 测试课程 周一1-2节', week: 15),
  ];
  return c;
}

/// 在第 15 周周六（2026-12-12）加一节周末课。
AppController _controllerWithWeekend() {
  final c = _controller();
  final base = c.data!;
  c.data = ScheduleData(
    weekInfo: base.weekInfo,
    periods: base.periods,
    patterns: base.patterns,
    term: base.term,
    instances: [
      ...base.instances,
      CourseInstance(
        instanceId: 'W-2026-12-12',
        kbid: 'WEEKEND01',
        kch: '',
        title: '周末实验',
        teacher: '王老师',
        room: '7201',
        weekday: 6,
        startPeriod: 1,
        endPeriod: 2,
        startTime: '08:00',
        endTime: '09:50',
        date: DateTime(2026, 12, 12),
        week: 15,
      ),
    ],
  );
  return c;
}

void main() {
  testWidgets('底部四个标签可切换', (tester) async {
    await tester.binding.setSurfaceSize(const Size(390, 844));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    await tester.pumpWidget(GlassScope(
      level: VisualLevel.full,
      animate: false,
      child: MaterialApp(
        theme: buildTheme(lightPalette),
        home: HomeShell(controller: _controller()),
      ),
    ));
    await tester.pumpAndSettle();

    expect(find.text('第 15 周'), findsOneWidget);

    await tester.tap(find.byIcon(Icons.wb_sunny_outlined));
    await tester.pumpAndSettle();
    expect(find.text('今天'), findsWidgets);

    await tester.tap(find.byIcon(Icons.notifications_none));
    await tester.pumpAndSettle();
    expect(find.text('变动记录'), findsOneWidget);
    expect(find.text('新增 测试课程 周一1-2节'), findsOneWidget);

    await tester.tap(find.byIcon(Icons.settings_outlined));
    await tester.pumpAndSettle();
    expect(find.text('设置'), findsWidgets);
    expect(find.text('刷新间隔'), findsOneWidget);
    expect(find.text('导出 ICS'), findsOneWidget);
  });

  testWidgets('课表左右滑动切换周次', (tester) async {
    await tester.binding.setSurfaceSize(const Size(390, 844));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    await tester.pumpWidget(GlassScope(
      level: VisualLevel.full,
      animate: false,
      child: MaterialApp(
        theme: buildTheme(lightPalette),
        home: HomeShell(controller: _controller()),
      ),
    ));
    await tester.pumpAndSettle();
    expect(find.text('第 15 周'), findsOneWidget);

    // 在课表网格上向左滑：下一周。
    await tester.drag(find.byType(PageView), const Offset(-320, 0));
    await tester.pumpAndSettle();
    expect(find.text('第 16 周'), findsOneWidget);

    // 向右滑回到上一周。
    await tester.drag(find.byType(PageView), const Offset(320, 0));
    await tester.pumpAndSettle();
    expect(find.text('第 15 周'), findsOneWidget);
  });

  testWidgets('周末课程显示在变动页', (tester) async {
    await tester.binding.setSurfaceSize(const Size(390, 844));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    // 周五：本周末的课显示在“周末课程”里。
    await tester.pumpWidget(GlassScope(
      level: VisualLevel.full,
      animate: false,
      child: MaterialApp(
        theme: buildTheme(lightPalette),
        home: HomeShell(
          controller: _controllerWithWeekend(),
          nowOverride: DateTime(2026, 12, 11, 10, 30),
        ),
      ),
    ));
    await tester.pumpAndSettle();
    await tester.tap(find.byIcon(Icons.notifications_none));
    await tester.pumpAndSettle();
    expect(find.text('周末课程'), findsOneWidget);
    expect(find.text('周末实验'), findsOneWidget);

    // 点开可以看详情。
    await tester.tap(find.text('周末实验'));
    await tester.pumpAndSettle();
    expect(find.text('教师'), findsOneWidget);
  });

  testWidgets('周末过后周末课程自动消失', (tester) async {
    await tester.binding.setSurfaceSize(const Size(390, 844));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    // 下周一：周末已过。
    await tester.pumpWidget(GlassScope(
      level: VisualLevel.full,
      animate: false,
      child: MaterialApp(
        theme: buildTheme(lightPalette),
        home: HomeShell(
          controller: _controllerWithWeekend(),
          nowOverride: DateTime(2026, 12, 14, 10),
        ),
      ),
    ));
    await tester.pumpAndSettle();
    await tester.tap(find.byIcon(Icons.notifications_none));
    await tester.pumpAndSettle();
    expect(find.text('周末课程'), findsNothing);
    expect(find.text('周末实验'), findsNothing);
  });
}