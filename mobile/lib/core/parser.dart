/// 学校接口解析 + SKZC 展开，行为对齐桌面版 parser.py。
library;

import 'dart:convert';

import 'models.dart';

class ParseException implements Exception {
  ParseException(this.message);
  final String message;
  @override
  String toString() => message;
}

class PayloadException extends ParseException {
  PayloadException(super.message);
}

class ApiException extends ParseException {
  ApiException(this.code, [this.msg = '', this.endpoint = ''])
      : super('${endpoint.isEmpty ? '' : '$endpoint: '}接口返回 $code${msg.isEmpty ? '' : '（$msg）'}');
  final String code;
  final String msg;
  final String endpoint;
}

class AuthRequiredException extends ParseException {
  AuthRequiredException(super.message);
}

const List<String> authMessageTokens = [
  '未登录',
  '请登录',
  '请重新登录',
  '重新登录',
  '登录已失效',
  '登录失效',
  '认证信息不存在',
  '认证失败',
  '会话过期',
  '凭证过期',
  'token已过期',
  '令牌过期',
  'USER_KEY_RECYCLED',
];

Map<String, dynamic> parseJsonBody(String text, [String endpoint = '']) {
  var cleaned = text.replaceFirst('﻿', '').trim();
  if (cleaned.isEmpty) throw PayloadException('$endpoint: 响应为空');
  Object? decoded;
  try {
    decoded = jsonDecode(cleaned);
  } catch (_) {
    throw PayloadException('$endpoint: 响应不是合法 JSON');
  }
  if (decoded is! Map) throw PayloadException('$endpoint: 响应顶层不是对象');
  return decoded.cast<String, dynamic>();
}

String safeMsg(Object? value) {
  if (value == null) return '';
  final text = '$value'.replaceAll(RegExp(r'<[^>]+>'), ' ').replaceAll(RegExp(r'\s+'), ' ').trim();
  return text.length > 120 ? text.substring(0, 120) : text;
}

bool isAuthFailurePayload(Map<String, dynamic> payload) {
  final code = '${payload['code'] ?? ''}'.trim();
  if (code == okCode) return false;
  if (code.startsWith('sys_auth_cplus_')) return true;
  if (code == '10013' || code == '0x0000002e') return true;
  if ('${payload['infocode'] ?? ''}'.trim() == '10013') return true;
  final msg = '${payload['msg'] ?? ''}'.trim();
  return authMessageTokens.any(msg.contains);
}

Map<String, dynamic> checkApiResponse(Map<String, dynamic> payload, [String endpoint = '']) {
  final code = '${payload['code'] ?? ''}'.trim();
  if (code == okCode) return payload;
  if (isAuthFailurePayload(payload)) {
    throw AuthRequiredException('$endpoint: 登录已失效，需要重新登录');
  }
  throw ApiException(code.isEmpty ? 'unknown' : code, safeMsg(payload['msg']), endpoint);
}

WeekInfo parseWeekInfo(Map<String, dynamic> payload, [List<String>? warnings]) {
  checkApiResponse(payload, 'getNowTermWeek');
  final data = payload['data'];
  if (data is! Map) throw PayloadException('getNowTermWeek: data 不是对象');
  final rawWeeks = data['weeks'];
  if (rawWeeks is! List) throw PayloadException('getNowTermWeek: weeks 不是数组');

  final weeks = <Week>[];
  final seen = <int>{};
  for (final item in rawWeeks) {
    if (item is! Map) {
      warnings?.add('周次表中存在非对象条目，已跳过');
      continue;
    }
    final value = _toInt(item['value']);
    if (value == null || value <= 0) {
      warnings?.add('周次表中存在非法周序号，已跳过');
      continue;
    }
    if (seen.contains(value)) {
      warnings?.add('周次表中周 $value 重复，已跳过');
      continue;
    }
    final start = parseDate(item['ks'] ?? item['start']);
    final end = parseDate(item['js'] ?? item['end']);
    if (start == null || end == null || end.isBefore(start)) {
      warnings?.add('第 $value 周日期非法，已跳过');
      continue;
    }
    seen.add(value);
    weeks.add(Week(
      value: value,
      name: '${item['name'] ?? ''}'.trim(),
      start: start,
      end: end,
    ));
  }
  if (weeks.isEmpty) throw PayloadException('getNowTermWeek: 没有可用的周次');
  weeks.sort((a, b) => a.value.compareTo(b.value));

  final thisRaw = data['thisWeek'];
  var thisWeek = thisRaw is Map ? _toInt(thisRaw['value']) : null;
  if (thisWeek == null || !seen.contains(thisWeek)) thisWeek = null;
  return WeekInfo(thisWeek: thisWeek, weeks: weeks);
}

Map<int, Period> parsePeriods(Map<String, dynamic> payload, [List<String>? warnings]) {
  checkApiResponse(payload, 'getSchoolCalendarByCode');
  final data = payload['data'];
  if (data == null) return {};
  if (data is! List) throw PayloadException('getSchoolCalendarByCode: data 不是数组');

  final periods = <int, Period>{};
  for (final item in data) {
    if (item is! Map) {
      warnings?.add('节次表中存在非对象条目，已跳过');
      continue;
    }
    final index = _toInt(item['JCDM']);
    final start = _validTime(item['KSSJ']);
    final end = _validTime(item['JSSJ']);
    if (index == null || start == null || end == null) {
      warnings?.add('节次表中存在非法条目，已跳过');
      continue;
    }
    periods[index] = Period(index: index, start: start, end: end, label: '${item['JCMC'] ?? ''}'.trim());
  }
  final keys = periods.keys.toList()..sort();
  return {for (final k in keys) k: periods[k]!};
}

List<CoursePattern> parseCourses(Map<String, dynamic> payload, [List<String>? warnings]) {
  checkApiResponse(payload, 'getCurriculumScheduleByWeek');
  final data = payload['data'];
  if (data == null) return [];
  if (data is! List) throw PayloadException('getCurriculumScheduleByWeek: data 不是数组');

  final patterns = <CoursePattern>[];
  final seen = <String>{};
  for (final item in data) {
    if (item is! Map) {
      warnings?.add('课程表中存在非对象条目，已跳过');
      continue;
    }
    final kbid = '${item['KBID'] ?? item['kbid'] ?? ''}'.trim();
    final title = '${item['KCM'] ?? item['title'] ?? ''}'.trim();
    if (kbid.isEmpty) {
      warnings?.add('课程存在空 KBID，已跳过');
      continue;
    }
    if (title.isEmpty) {
      warnings?.add('课程 $kbid 缺少课程名，已跳过');
      continue;
    }
    if (seen.contains(kbid)) {
      warnings?.add('课程 $kbid 重复，已保留第一条');
      continue;
    }
    final weekday = _toInt(item['SKXQ'] ?? item['weekday']);
    if (weekday == null || weekday < 1 || weekday > 7) {
      warnings?.add('课程 $kbid 星期非法，已跳过');
      continue;
    }
    var startPeriod = _toInt(item['KSJC'] ?? item['start_period']);
    var endPeriod = _toInt(item['JSJC'] ?? item['end_period']);
    if (startPeriod == null ||
        endPeriod == null ||
        startPeriod < 1 ||
        startPeriod > 30 ||
        endPeriod < 1 ||
        endPeriod > 30) {
      warnings?.add('课程 $kbid 节次非法，已跳过');
      continue;
    }
    if (endPeriod < startPeriod) {
      warnings?.add('课程 $kbid 结束节次小于开始节次，已交换');
      final tmp = startPeriod;
      startPeriod = endPeriod;
      endPeriod = tmp;
    }
    final mask = '${item['SKZC'] ?? item['week_mask'] ?? ''}'.trim().replaceAll(RegExp(r'\s+'), '');
    if (mask.isEmpty || !RegExp(r'^[01]+$').hasMatch(mask)) {
      warnings?.add('课程 $kbid 周次掩码非法，已跳过');
      continue;
    }
    seen.add(kbid);
    patterns.add(CoursePattern(
      kbid: kbid,
      title: title,
      weekday: weekday,
      startPeriod: startPeriod,
      endPeriod: endPeriod,
      weekMask: mask,
      kch: '${item['KCH'] ?? item['kch'] ?? ''}'.trim(),
      kxh: '${item['KXH'] ?? item['kxh'] ?? ''}'.trim(),
      xnxqdm: '${item['XNXQDM'] ?? item['xnxqdm'] ?? ''}'.trim(),
      teacher: '${item['SKLS'] ?? item['teacher'] ?? ''}'.trim(),
      room: '${item['JSMC'] ?? item['room'] ?? ''}'.trim(),
      roomCode: '${item['JASH'] ?? item['room_code'] ?? ''}'.trim(),
    ));
  }
  return patterns;
}

/// 合并节次表：fallback 先，接口覆盖。
Map<int, Period> normalizePeriods(Object? mapping) {
  final result = <int, Period>{};
  if (mapping is! Map) return result;
  for (final entry in mapping.entries) {
    final index = _toInt(entry.key);
    if (index == null) continue;
    final value = entry.value;
    String? start;
    String? end;
    if (value is Period) {
      start = value.start;
      end = value.end;
    } else if (value is Map) {
      start = _validTime(value['start'] ?? value['KSSJ']);
      end = _validTime(value['end'] ?? value['JSSJ']);
    } else if (value is List && value.length >= 2) {
      start = _validTime(value[0]);
      end = _validTime(value[1]);
    }
    if (start == null || end == null) continue;
    result[index] = Period(index: index, start: start, end: end);
  }
  final keys = result.keys.toList()..sort();
  return {for (final k in keys) k: result[k]!};
}

List<CourseInstance> expandInstances(
  List<CoursePattern> patterns,
  WeekInfo weekInfo,
  Map<int, Period> periods, {
  Map<int, Period>? fallbackPeriods,
  List<String>? warnings,
}) {
  final merged = <int, Period>{};
  if (fallbackPeriods != null) merged.addAll(normalizePeriods(fallbackPeriods));
  merged.addAll(normalizePeriods(periods));

  final instances = <CourseInstance>[];
  final idCounts = <String, int>{};

  for (final pattern in patterns) {
    for (final week in weekInfo.weeks) {
      final index = week.value - 1;
      if (index < 0 || index >= pattern.weekMask.length) continue;
      if (pattern.weekMask[index] != '1') continue;

      final day = week.start.add(Duration(days: pattern.weekday - 1));
      var startPeriod = pattern.startPeriod;
      var endPeriod = pattern.endPeriod;
      if (endPeriod < startPeriod) {
        final tmp = startPeriod;
        startPeriod = endPeriod;
        endPeriod = tmp;
      }

      final startBound = merged[startPeriod]?.start;
      final endBound = merged[endPeriod]?.end;
      if (startBound == null || endBound == null) {
        warnings?.add(
          '课程 ${pattern.kbid} 第 ${week.value} 周缺少节次 $startPeriod-$endPeriod 的时间，已跳过',
        );
        continue;
      }

      final baseId = '${pattern.kbid}-${_isoDate(day)}';
      final count = (idCounts[baseId] ?? 0) + 1;
      idCounts[baseId] = count;
      final instanceId = count == 1 ? baseId : '$baseId-$count';

      instances.add(CourseInstance(
        instanceId: instanceId,
        kbid: pattern.kbid,
        kch: pattern.kch,
        title: pattern.title,
        teacher: pattern.teacher,
        room: pattern.room,
        weekday: pattern.weekday,
        startPeriod: startPeriod,
        endPeriod: endPeriod,
        startTime: startBound,
        endTime: endBound,
        date: day,
        week: week.value,
      ));
    }
  }

  instances.sort((a, b) {
    var c = a.date.compareTo(b.date);
    if (c != 0) return c;
    c = a.startTime.compareTo(b.startTime);
    if (c != 0) return c;
    c = a.title.compareTo(b.title);
    if (c != 0) return c;
    return a.kbid.compareTo(b.kbid);
  });
  return instances;
}

String detectTerm(List<CoursePattern> patterns) {
  final counts = <String, int>{};
  for (final p in patterns) {
    if (p.xnxqdm.isNotEmpty) counts[p.xnxqdm] = (counts[p.xnxqdm] ?? 0) + 1;
  }
  if (counts.isEmpty) return '';
  final keys = counts.keys.toList()
    ..sort((a, b) {
      final byCount = counts[b]!.compareTo(counts[a]!);
      return byCount != 0 ? byCount : b.compareTo(a);
    });
  return keys.first;
}

ScheduleData buildSchedule(
  WeekInfo weekInfo,
  Map<int, Period> periods,
  List<CoursePattern> patterns, {
  Map<int, Period>? fallbackPeriods,
  List<String>? warnings,
}) {
  final merged = <int, Period>{};
  if (fallbackPeriods != null) merged.addAll(normalizePeriods(fallbackPeriods));
  merged.addAll(normalizePeriods(periods));
  final instances = expandInstances(patterns, weekInfo, merged, warnings: warnings);
  return ScheduleData(
    weekInfo: weekInfo,
    periods: merged,
    patterns: patterns,
    instances: instances,
    term: detectTerm(patterns),
    warnings: warnings ?? const [],
  );
}

ScheduleData parseSchedule(
  Map<String, dynamic> weekPayload,
  Map<String, dynamic>? periodPayload,
  Map<String, dynamic> coursePayload, {
  Map<int, Period>? fallbackPeriods,
}) {
  final warnings = <String>[];
  final weekInfo = parseWeekInfo(weekPayload, warnings);
  final periods = periodPayload != null ? parsePeriods(periodPayload, warnings) : <int, Period>{};
  final patterns = parseCourses(coursePayload, warnings);
  return buildSchedule(weekInfo, periods, patterns, fallbackPeriods: fallbackPeriods, warnings: warnings);
}

// ---- helpers -------------------------------------------------------------

int? _toInt(Object? value) {
  if (value is bool) return null;
  if (value is int) return value;
  if (value is num) return value.toInt();
  return int.tryParse('$value'.trim());
}

String? _validTime(Object? value) {
  if (value is! String) return null;
  final text = value.trim();
  final match = RegExp(r'^([01]\d|2[0-3]):([0-5]\d)$').firstMatch(text);
  if (match == null) return null;
  return '${match.group(1)}:${match.group(2)}';
}

String _isoDate(DateTime d) =>
    '${d.year.toString().padLeft(4, '0')}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';

/// 桌面版 config.DEFAULT_PERIOD_TIMES 的回退值。
/// 每节 50 分钟、课间 10 分钟：
/// 上午 08:00 / 10:10，下午 14:00 / 16:10，晚上 19:00 / 20:00。
const Map<int, Period> defaultPeriods = {
  1: Period(index: 1, start: '08:00', end: '08:50'),
  2: Period(index: 2, start: '09:00', end: '09:50'),
  3: Period(index: 3, start: '10:10', end: '11:00'),
  4: Period(index: 4, start: '11:10', end: '12:00'),
  5: Period(index: 5, start: '14:00', end: '14:50'),
  6: Period(index: 6, start: '15:00', end: '15:50'),
  7: Period(index: 7, start: '16:10', end: '17:00'),
  8: Period(index: 8, start: '17:10', end: '18:00'),
  9: Period(index: 9, start: '19:00', end: '19:50'),
  10: Period(index: 10, start: '20:00', end: '20:50'),
};