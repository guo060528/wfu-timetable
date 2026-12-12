/// ICS 导出，规则对齐桌面版 exporter.py：
/// CRLF、UTF-8、Asia/Shanghai、UID=KBID+日期、75 字节折行。
library;

import 'dart:convert';

import 'models.dart';

const String icsTzid = 'Asia/Shanghai';
const String icsProdid = '-//WFU Timetable//CN';

String _escapeIcsText(String value) {
  var text = value.replaceAll('\\', '\\\\');
  text = text.replaceAll(';', '\\;');
  text = text.replaceAll(',', '\\,');
  text = text.replaceAll('\r\n', '\n').replaceAll('\r', '\n').replaceAll('\n', '\\n');
  return text;
}

String _foldLine(String line) {
  if (utf8.encode(line).length <= 75) return line;
  final parts = <String>[];
  final current = <String>[];
  var size = 0;
  for (final rune in line.runes) {
    final char = String.fromCharCode(rune);
    final charSize = utf8.encode(char).length;
    if (size + charSize > 75) {
      parts.add(current.join());
      current
        ..clear()
        ..add(' ')
        ..add(char);
      size = 1 + charSize;
    } else {
      current.add(char);
      size += charSize;
    }
  }
  parts.add(current.join());
  return parts.join('\r\n');
}

String? _icsDateTime(DateTime day, String hhmm) {
  final parts = hhmm.split(':');
  if (parts.length < 2) return null;
  final hour = int.tryParse(parts[0]);
  final minute = int.tryParse(parts[1]);
  if (hour == null || minute == null || hour < 0 || hour > 23 || minute < 0 || minute > 59) {
    return null;
  }
  return '${day.year.toString().padLeft(4, '0')}${pad2(day.month)}${pad2(day.day)}'
      'T${pad2(hour)}${pad2(minute)}00';
}

String _utcStamp(DateTime? now) {
  final current = (now ?? DateTime.now()).toUtc();
  return '${current.year.toString().padLeft(4, '0')}${pad2(current.month)}${pad2(current.day)}'
      'T${pad2(current.hour)}${pad2(current.minute)}${pad2(current.second)}Z';
}

String buildIcs(List<CourseInstance> instances, {DateTime? now}) {
  final stamp = _utcStamp(now);
  final lines = <String>[
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:$icsProdid',
    'CALSCALE:GREGORIAN',
    'METHOD:PUBLISH',
    'X-WR-CALNAME:潍坊学院课程表',
    'X-WR-TIMEZONE:$icsTzid',
    'BEGIN:VTIMEZONE',
    'TZID:$icsTzid',
    'BEGIN:STANDARD',
    'DTSTART:19700101T000000',
    'TZOFFSETFROM:+0800',
    'TZOFFSETTO:+0800',
    'TZNAME:CST',
    'END:STANDARD',
    'END:VTIMEZONE',
  ];

  final uidCounts = <String, int>{};
  final ordered = [...instances]..sort((a, b) {
      var c = a.date.compareTo(b.date);
      if (c != 0) return c;
      c = a.startTime.compareTo(b.startTime);
      if (c != 0) return c;
      c = a.title.compareTo(b.title);
      if (c != 0) return c;
      return a.kbid.compareTo(b.kbid);
    });

  for (final instance in ordered) {
    final start = _icsDateTime(instance.date, instance.startTime);
    final end = _icsDateTime(instance.date, instance.endTime);
    if (start == null || end == null) continue;

    final dayText = '${instance.date.year.toString().padLeft(4, '0')}'
        '${pad2(instance.date.month)}${pad2(instance.date.day)}';
    final baseUid = '${instance.kbid}-$dayText@wfu-timetable';
    final count = (uidCounts[baseUid] ?? 0) + 1;
    uidCounts[baseUid] = count;
    final uid = count > 1 ? '${instance.kbid}-$dayText-$count@wfu-timetable' : baseUid;

    final descriptionParts = <String>[];
    if (instance.teacher.isNotEmpty) descriptionParts.add('教师：${instance.teacher}');
    descriptionParts.add('节次：第${instance.startPeriod}-${instance.endPeriod}节');
    descriptionParts.add('周次：第${instance.week}周');
    if (instance.kch.isNotEmpty) descriptionParts.add('课程代码：${instance.kch}');
    final description = descriptionParts.join('\n');

    lines.addAll([
      'BEGIN:VEVENT',
      'UID:$uid',
      'DTSTAMP:$stamp',
      'DTSTART;TZID=$icsTzid:$start',
      'DTEND;TZID=$icsTzid:$end',
      'SUMMARY:${_escapeIcsText(instance.title.isEmpty ? '未命名课程' : instance.title)}',
    ]);
    if (instance.room.isNotEmpty) lines.add('LOCATION:${_escapeIcsText(instance.room)}');
    lines.add('DESCRIPTION:${_escapeIcsText(description)}');
    lines.add('END:VEVENT');
  }

  lines.add('END:VCALENDAR');
  return lines.map(_foldLine).join('\r\n') + '\r\n';
}