import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:wfu_timetable/core/changes.dart';
import 'package:wfu_timetable/core/ics.dart';
import 'package:wfu_timetable/core/layout.dart';
import 'package:wfu_timetable/core/models.dart';
import 'package:wfu_timetable/core/parser.dart';
import 'package:wfu_timetable/core/redact.dart';

Map<String, dynamic> _golden() {
  final file = File('test/golden/golden.json');
  return jsonDecode(file.readAsStringSync()) as Map<String, dynamic>;
}

WeekInfo _weekInfo(Map<String, dynamic> golden) {
  return WeekInfo(
    thisWeek: golden['this_week'] as int?,
    weeks: (golden['weeks'] as List)
        .map((raw) => Week(
              value: raw['value'] as int,
              name: raw['name'] as String,
              start: parseDate(raw['start'])!,
              end: parseDate(raw['end'])!,
            ))
        .toList(),
  );
}

ScheduleData _expanded(Map<String, dynamic> golden) {
  final patterns =
      (golden['patterns'] as List).map((raw) => CoursePattern.fromJson(raw as Map<String, dynamic>)).toList();
  final periods = normalizePeriods((golden['periods'] as Map).cast<String, dynamic>());
  return buildSchedule(_weekInfo(golden), periods, patterns);
}

void main() {
  final golden = _golden();

  group('SKZC 展开与日期计算', () {
    test('56 条实例与 Python 黄金数据逐条一致', () {
      final data = _expanded(golden);
      final actual = data.instances.map((i) => i.toJson()).toList();
      expect(actual.length, (golden['instances'] as List).length);
      expect(actual, equals(golden['instances']));
      expect(data.term, golden['term']);
    });

    test('第 15 周周二 = 2026-12-08，通信原理 1-2 节在 7110', () {
      final data = _expanded(golden);
      final checks = golden['checks'] as Map<String, dynamic>;
      final tue = data.instances.firstWhere((i) => i.week == 15 && i.weekday == 2);
      expect(tue.date, DateTime(2026, 12, 8));
      expect(tue.date.toIso8601String().substring(0, 10), checks['week15_tuesday']);
      final comm = data.instances
          .firstWhere((i) => i.week == 15 && i.weekday == 2 && i.startPeriod == 1);
      expect(comm.room, checks['comm_week15_room']);
      expect(comm.startTime, '08:00');
      expect(comm.endTime, '09:50');
    });

    test('固定节次：50 分钟一节 + 10 分钟课间', () {
      expect(defaultPeriods[1]!.start, '08:00');
      expect(defaultPeriods[3]!.start, '10:10');
      expect(defaultPeriods[5]!.start, '14:00');
      expect(defaultPeriods[7]!.start, '16:10');
      expect(defaultPeriods[9]!.start, '19:00');
      for (final pair in [
        (1, 2),
        (3, 4),
        (5, 6),
        (7, 8),
        (9, 10),
      ]) {
        final first = defaultPeriods[pair.$1]!;
        final second = defaultPeriods[pair.$2]!;
        expect(toMinutes(first.end)! - toMinutes(first.start)!, 50);
        expect(toMinutes(second.start)! - toMinutes(first.end)!, 10);
      }
    });

    test('25 位掩码只展开到第 20 周，缺失节次回退默认时间', () {
      const pattern = CoursePattern(
        kbid: 'K1',
        title: '测试课',
        weekday: 3,
        startPeriod: 1,
        endPeriod: 2,
        weekMask: '1111111111111111111111111',
      );
      final weekInfo = WeekInfo(
        thisWeek: 1,
        weeks: List.generate(
          20,
          (i) => Week(
            value: i + 1,
            name: '',
            start: DateTime(2026, 9, 1).add(Duration(days: 7 * i)),
            end: DateTime(2026, 9, 7).add(Duration(days: 7 * i)),
          ),
        ),
      );
      final data = buildSchedule(weekInfo, const {}, [pattern], fallbackPeriods: defaultPeriods);
      expect(data.instances.length, 20);
      expect(data.instances.first.startTime, '08:00');
      expect(data.instances.first.endTime, '09:50');
    });
  });

  group('手机课表布局', () {
    test('周一到周日等宽排进一屏，不横向溢出', () {
      const weekdays = [1, 2, 3, 4, 5, 6, 7];
      final metrics = computeMobileMetrics(
        screenWidth: 366,
        bodyHeight: 620,
        weekdays: weekdays,
        periodCount: 10,
      );
      expect(metrics.columnWidths.length, 7);
      expect(metrics.columnWidths.toSet().length, 1);
      expect(metrics.contentWidth, lessThanOrEqualTo(366 + 0.01));
      // 左侧列去掉节次序号后，时间列不应再占掉大块宽度。
      expect(metrics.leftWidth, lessThanOrEqualTo(48));
    });
  });

  group('变动检测七种场景', () {
    final changesGolden = golden['changes'] as Map<String, dynamic>;
    for (final key in ['added', 'removed', 'title', 'teacher', 'room', 'slot', 'weeks']) {
      test(key, () {
        final expected = (changesGolden[key] as List)
            .map((e) => {
                  'kind': e['kind'],
                  'kbid': e['kbid'],
                  'title': e['title'],
                  'text': e['text'],
                  'week': e['week'],
                  'fields': e['fields'],
                })
            .toList();
        List<Object>? oldPatterns;
        List<Object> newPatterns;
        final base = Map<String, dynamic>.from(
            (golden['patterns'] as List).first as Map<String, dynamic>);
        Map<String, dynamic> mutate(Map<String, dynamic> over) {
          final out = Map<String, dynamic>.from(base);
          out.addAll(over);
          return out;
        }

        switch (key) {
          case 'added':
            oldPatterns = [];
            newPatterns = [base];
          case 'removed':
            oldPatterns = [base];
            newPatterns = [];
          case 'title':
            oldPatterns = [base];
            newPatterns = [mutate({'title': '计算机网络'})];
          case 'teacher':
            oldPatterns = [base];
            newPatterns = [mutate({'teacher': '李四'})];
          case 'room':
            oldPatterns = [base];
            newPatterns = [mutate({'room': '7112'})];
          case 'slot':
            oldPatterns = [base];
            newPatterns = [
              mutate({'weekday': 4, 'start_period': 3, 'end_period': 4})
            ];
          case 'weeks':
            oldPatterns = [base];
            newPatterns = [mutate({'week_mask': '0000000011111111110000000'})];
          default:
            fail('unknown scenario');
        }
        final actual = diffPatterns(oldPatterns, newPatterns, 20)
            .map((c) => {
                  'kind': c.kind,
                  'kbid': c.kbid,
                  'title': c.title,
                  'text': c.text,
                  'week': c.week,
                  'fields': c.fields,
                })
            .toList();
        expect(actual, equals(expected));
      });
    }

    test('周次格式化与基线建立', () {
      final format = golden['format_weeks'] as Map<String, dynamic>;
      final base = (golden['patterns'] as List).first as Map<String, dynamic>;
      expect(formatWeeks(base['week_mask'] as String, 20), format['mask']);
      expect(formatWeeks('1010101010101010101000000', 20), format['mask10']);
      expect(diffPatterns(null, [base]).isEmpty, isTrue);
    });
  });

  group('登录失效判定', () {
    for (final item in golden['auth_cases'] as List) {
      final payload = (item['payload'] as Map).cast<String, dynamic>();
      test('${payload['code']} / ${payload['msg']}', () {
        expect(isAuthFailurePayload(payload), item['is_auth']);
      });
    }

    test('code 0x000000 即使 msg 含登录也视为成功', () {
      expect(isAuthFailurePayload({'code': '0x000000', 'msg': '请登录'}), isFalse);
    });
  });

  group('ICS 生成', () {
    test('与 Python 黄金片段逐字节一致', () {
      final data = _expanded(golden);
      final subset = data.instances.where((i) => i.week <= 2).take(3).toList();
      final ics = buildIcs(subset, now: DateTime.utc(2026, 9, 1));
      expect(ics, golden['ics_sample']);
      expect(ics.contains('\r\n'), isTrue);
      expect(ics.contains('TZID=Asia/Shanghai'), isTrue);
    });

    test('75 字节折行', () {
      final longTitle = '很长的课程名称' * 12;
      final instance = CourseInstance(
        instanceId: 'K-2026-09-01',
        kbid: 'K',
        kch: '',
        title: longTitle,
        teacher: '张老师',
        room: '7110',
        weekday: 1,
        startPeriod: 1,
        endPeriod: 2,
        startTime: '08:00',
        endTime: '09:50',
        date: DateTime(2026, 9, 1),
        week: 1,
      );
      final ics = buildIcs([instance], now: DateTime.utc(2026, 9, 1));
      for (final line in ics.split('\r\n')) {
        expect(utf8.encode(line).length <= 75, isTrue, reason: 'line too long: $line');
      }
    });
  });

  group('脱敏', () {
    test('学号哨兵、Cookie 值、deviceId 不出现在输出中', () {
      const sentinel = '2023012345678';
      const cookie = 'SECRET-TICKET-VALUE-12345';
      const device = '257245f4f8da3f1af81f3673c845cd9b';
      final redactor = Redactor(secrets: [cookie], deviceId: device);
      final text = redactor.redact('学号 $sentinel Cookie=$cookie device=$device');
      expect(text.contains(sentinel), isFalse);
      expect(text.contains(cookie), isFalse);
      expect(text.contains(device), isFalse);
    });
  });
}