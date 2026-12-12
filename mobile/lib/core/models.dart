/// 与桌面版 parser.py 对应的数据模型。
library;

const String okCode = '0x000000';

const Map<int, String> weekdayCn = {
  1: '周一',
  2: '周二',
  3: '周三',
  4: '周四',
  5: '周五',
  6: '周六',
  7: '周日',
};

class Week {
  const Week({required this.value, required this.name, required this.start, required this.end});

  final int value;
  final String name;
  final DateTime start;
  final DateTime end;

  Map<String, dynamic> toJson() => {
        'value': value,
        'name': name,
        'start': _isoDate(start),
        'end': _isoDate(end),
      };
}

class WeekInfo {
  const WeekInfo({required this.thisWeek, required this.weeks});

  final int? thisWeek;
  final List<Week> weeks;

  Map<int, Week> byValue() => {for (final w in weeks) w.value: w};

  DateTime? startFor(int value) => byValue()[value]?.start;

  int? currentWeek([DateTime? today]) {
    final map = byValue();
    if (thisWeek != null && map.containsKey(thisWeek)) return thisWeek;
    final day = _dateOnly(today ?? DateTime.now());
    for (final w in weeks) {
      if (!day.isBefore(_dateOnly(w.start)) && !day.isAfter(_dateOnly(w.end))) {
        return w.value;
      }
    }
    return null;
  }
}

class Period {
  const Period({required this.index, required this.start, required this.end, this.label = ''});

  final int index;
  final String start;
  final String end;
  final String label;

  Map<String, dynamic> toJson() => {'start': start, 'end': end};
}

class CoursePattern {
  const CoursePattern({
    required this.kbid,
    required this.title,
    required this.weekday,
    required this.startPeriod,
    required this.endPeriod,
    required this.weekMask,
    this.kch = '',
    this.kxh = '',
    this.xnxqdm = '',
    this.teacher = '',
    this.room = '',
    this.roomCode = '',
  });

  final String kbid;
  final String title;
  final int weekday;
  final int startPeriod;
  final int endPeriod;
  final String weekMask;
  final String kch;
  final String kxh;
  final String xnxqdm;
  final String teacher;
  final String room;
  final String roomCode;

  List<int> activeWeeks([int? maxWeek]) {
    var limit = weekMask.length;
    if (maxWeek != null && maxWeek < limit) limit = maxWeek;
    final out = <int>[];
    for (var i = 0; i < limit; i++) {
      if (weekMask[i] == '1') out.add(i + 1);
    }
    return out;
  }

  Map<String, dynamic> toJson() => {
        'kbid': kbid,
        'kch': kch,
        'kxh': kxh,
        'xnxqdm': xnxqdm,
        'title': title,
        'teacher': teacher,
        'room': room,
        'room_code': roomCode,
        'weekday': weekday,
        'start_period': startPeriod,
        'end_period': endPeriod,
        'week_mask': weekMask,
      };

  static CoursePattern fromJson(Map<String, dynamic> json) => CoursePattern(
        kbid: _text(json['kbid']),
        title: _text(json['title']),
        weekday: _toInt(json['weekday']) ?? 0,
        startPeriod: _toInt(json['start_period']) ?? 0,
        endPeriod: _toInt(json['end_period']) ?? 0,
        weekMask: _text(json['week_mask']),
        kch: _text(json['kch']),
        kxh: _text(json['kxh']),
        xnxqdm: _text(json['xnxqdm']),
        teacher: _text(json['teacher']),
        room: _text(json['room']),
        roomCode: _text(json['room_code']),
      );
}

class CourseInstance {
  const CourseInstance({
    required this.instanceId,
    required this.kbid,
    required this.kch,
    required this.title,
    required this.teacher,
    required this.room,
    required this.weekday,
    required this.startPeriod,
    required this.endPeriod,
    required this.startTime,
    required this.endTime,
    required this.date,
    required this.week,
  });

  final String instanceId;
  final String kbid;
  final String kch;
  final String title;
  final String teacher;
  final String room;
  final int weekday;
  final int startPeriod;
  final int endPeriod;
  final String startTime;
  final String endTime;
  final DateTime date;
  final int week;

  Map<String, dynamic> toJson() => {
        'id': instanceId,
        'kbid': kbid,
        'kch': kch,
        'title': title,
        'teacher': teacher,
        'room': room,
        'weekday': weekday,
        'start_period': startPeriod,
        'end_period': endPeriod,
        'start_time': startTime,
        'end_time': endTime,
        'date': _isoDate(date),
        'week': week,
      };

  static CourseInstance fromJson(Map<String, dynamic> json) => CourseInstance(
        instanceId: _text(json['id'] ?? json['instance_id']),
        kbid: _text(json['kbid']),
        kch: _text(json['kch']),
        title: _text(json['title']),
        teacher: _text(json['teacher']),
        room: _text(json['room']),
        weekday: _toInt(json['weekday']) ?? 0,
        startPeriod: _toInt(json['start_period']) ?? 0,
        endPeriod: _toInt(json['end_period']) ?? 0,
        startTime: _text(json['start_time']),
        endTime: _text(json['end_time']),
        date: parseDate(json['date']) ?? DateTime(1970),
        week: _toInt(json['week']) ?? 0,
      );
}

class ScheduleData {
  ScheduleData({
    required this.weekInfo,
    required this.periods,
    required this.patterns,
    required this.instances,
    required this.term,
    this.warnings = const [],
  });

  final WeekInfo weekInfo;
  final Map<int, Period> periods;
  final List<CoursePattern> patterns;
  final List<CourseInstance> instances;
  final String term;
  final List<String> warnings;

  List<CourseInstance> forWeek(int week) => instances.where((i) => i.week == week).toList();

  Map<String, dynamic> toScheduleJson({String? updatedAt, int? thisWeekOverride}) => {
        'schema': 1,
        'updated_at': updatedAt ?? DateTime.now().toIso8601String(),
        'term': term,
        'this_week': thisWeekOverride ?? weekInfo.thisWeek,
        'weeks': weekInfo.weeks.map((w) => w.toJson()).toList(),
        'periods': {for (final e in periods.entries) '${e.key}': e.value.toJson()},
        'courses': instances.map((i) => i.toJson()).toList(),
      };

  Map<String, dynamic> toSnapshotJson({String? updatedAt, List<String>? extraWarnings}) => {
        'schema': 1,
        'updated_at': updatedAt ?? DateTime.now().toIso8601String(),
        'term': term,
        'this_week': weekInfo.thisWeek,
        'weeks': weekInfo.weeks.map((w) => w.toJson()).toList(),
        'periods': {for (final e in periods.entries) '${e.key}': e.value.toJson()},
        'patterns': patterns.map((p) => p.toJson()).toList(),
        'warnings': extraWarnings ?? warnings,
      };
}

class Change {
  const Change({
    required this.kind,
    required this.kbid,
    required this.title,
    required this.text,
    this.week,
    this.fields = const [],
    this.timestamp,
  });

  final String kind; // added / removed / modified
  final String kbid;
  final String title;
  final String text;
  final int? week;
  final List<String> fields;
  final DateTime? timestamp;

  Map<String, dynamic> toJson() => {
        'type': kind,
        'kbid': kbid,
        'title': title,
        'text': text,
        'week': week,
        if (timestamp != null) 'ts': timestamp!.toIso8601String(),
      };

  static Change fromStored(Map<String, dynamic> json) => Change(
        kind: _text(json['type'] ?? json['kind']),
        kbid: _text(json['kbid']),
        title: _text(json['title']),
        text: _text(json['text']),
        week: _toInt(json['week']),
        timestamp: json['ts'] is String ? DateTime.tryParse(json['ts'] as String) : null,
      );
}

// ---- helpers -------------------------------------------------------------

DateTime _dateOnly(DateTime d) => DateTime(d.year, d.month, d.day);

String _isoDate(DateTime d) =>
    '${d.year.toString().padLeft(4, '0')}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';

DateTime? parseDate(Object? value) {
  if (value is DateTime) return _dateOnly(value);
  if (value is! String) return null;
  final text = value.trim();
  if (text.length < 10) return null;
  try {
    return DateTime.parse(text.substring(0, 10));
  } catch (_) {
    return null;
  }
}

int? _toInt(Object? value) {
  if (value is bool) return null;
  if (value is int) return value;
  if (value is num) return value.toInt();
  return int.tryParse('$value'.trim());
}

String _text(Object? value) => value == null ? '' : '$value'.trim();

String pad2(int n) => n.toString().padLeft(2, '0');

String formatHm(DateTime d) => '${pad2(d.hour)}:${pad2(d.minute)}';

int? toMinutes(String hhmm) {
  final parts = hhmm.split(':');
  if (parts.length < 2) return null;
  final h = int.tryParse(parts[0]);
  final m = int.tryParse(parts[1]);
  if (h == null || m == null || h < 0 || h > 23 || m < 0 || m > 59) return null;
  return h * 60 + m;
}