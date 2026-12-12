/// 变动检测，行为对齐桌面版 changes.py。
library;

import 'models.dart';

const Map<String, String> fieldLabels = {
  'title': '课程名',
  'teacher': '教师',
  'room': '教室',
  'weekday': '星期',
  'start_period': '开始节次',
  'end_period': '结束节次',
  'week_mask': '周次',
};

class _Norm {
  _Norm(Map<String, dynamic> raw)
      : kbid = _text(_pick(raw, 'kbid', 'KBID')),
        kch = _text(_pick(raw, 'kch', 'KCH')),
        kxh = _text(_pick(raw, 'kxh', 'KXH')),
        xnxqdm = _text(_pick(raw, 'xnxqdm', 'XNXQDM')),
        title = _text(_pick(raw, 'title', 'KCM')),
        teacher = _text(_pick(raw, 'teacher', 'SKLS')),
        room = _text(_pick(raw, 'room', 'JSMC')),
        roomCode = _text(_pick(raw, 'room_code', 'JASH')),
        weekday = _toInt(_pick(raw, 'weekday', 'SKXQ')),
        startPeriod = _toInt(_pick(raw, 'start_period', 'KSJC')),
        endPeriod = _toInt(_pick(raw, 'end_period', 'JSJC')),
        weekMask = _text(_pick(raw, 'week_mask', 'SKZC'));

  final String kbid;
  final String kch;
  final String kxh;
  final String xnxqdm;
  final String title;
  final String teacher;
  final String room;
  final String roomCode;
  final int? weekday;
  final int? startPeriod;
  final int? endPeriod;
  final String weekMask;
}

Map<String, dynamic> _rawOf(Object pattern) {
  if (pattern is CoursePattern) return pattern.toJson();
  if (pattern is Map<String, dynamic>) return pattern;
  if (pattern is Map) return pattern.cast<String, dynamic>();
  throw ArgumentError('无法识别的课程模板类型：${pattern.runtimeType}');
}

_Norm _normalise(Object pattern) => _Norm(_rawOf(pattern));

Map<String, _Norm> _index(Iterable<Object> patterns) {
  final result = <String, _Norm>{};
  for (final p in patterns) {
    final item = _normalise(p);
    if (item.kbid.isNotEmpty) result[item.kbid] = item;
  }
  return result;
}

int _comparePattern(_Norm a, _Norm b) {
  var c = (a.weekday ?? 99).compareTo(b.weekday ?? 99);
  if (c != 0) return c;
  c = (a.startPeriod ?? 99).compareTo(b.startPeriod ?? 99);
  if (c != 0) return c;
  c = a.title.compareTo(b.title);
  if (c != 0) return c;
  return a.kbid.compareTo(b.kbid);
}

String formatWeeks(String mask, [int? maxWeek]) {
  final limit = maxWeek == null ? mask.length : (maxWeek < mask.length ? maxWeek : mask.length);
  final weeks = <int>[];
  for (var i = 0; i < limit; i++) {
    if (mask[i] == '1') weeks.add(i + 1);
  }
  if (weeks.isEmpty) return '无';

  final ranges = <String>[];
  var start = weeks.first;
  var previous = weeks.first;
  for (final week in weeks.skip(1)) {
    if (week == previous + 1) {
      previous = week;
      continue;
    }
    ranges.add(start == previous ? '$start' : '$start-$previous');
    start = week;
    previous = week;
  }
  ranges.add(start == previous ? '$start' : '$start-$previous');
  return '${ranges.join('、')}周';
}

int? earliestWeek(String mask, [int? maxWeek]) {
  final limit = maxWeek == null ? mask.length : (maxWeek < mask.length ? maxWeek : mask.length);
  for (var i = 0; i < limit; i++) {
    if (mask[i] == '1') return i + 1;
  }
  return null;
}

String _slot(_Norm p) {
  final weekday = weekdayCn[p.weekday] ?? '周?';
  return '$weekday${p.startPeriod}-${p.endPeriod}节';
}

String _addedText(_Norm p) {
  var text = '新增 ${p.title} ${_slot(p)}';
  if (p.room.isNotEmpty) text += ' 教室 ${p.room}';
  return text;
}

String _removedText(_Norm p) => '删除 ${p.title} ${_slot(p)}';

({String text, List<String> fields})? _modifiedText(_Norm oldP, _Norm newP, int? maxWeek) {
  final title = newP.title.isNotEmpty ? newP.title : oldP.title;
  final oldSlot = _slot(oldP);
  final newSlot = _slot(newP);

  final slotChanged = oldP.weekday != newP.weekday ||
      oldP.startPeriod != newP.startPeriod ||
      oldP.endPeriod != newP.endPeriod;
  final baseSlot = slotChanged ? '$oldSlot → $newSlot' : newSlot;

  final clauses = <String>[];
  final fields = <String>[];

  if (oldP.title != newP.title) {
    clauses.add('课程名 ${oldP.title.isEmpty ? '未填' : oldP.title} → ${newP.title.isEmpty ? '未填' : newP.title}');
    fields.add('title');
  }
  if (oldP.room != newP.room) {
    clauses.add('教室 ${oldP.room.isEmpty ? '未填' : oldP.room} → ${newP.room.isEmpty ? '未填' : newP.room}');
    fields.add('room');
  }
  if (oldP.teacher != newP.teacher) {
    clauses.add('教师 ${oldP.teacher.isEmpty ? '未填' : oldP.teacher} → ${newP.teacher.isEmpty ? '未填' : newP.teacher}');
    fields.add('teacher');
  }
  if (slotChanged) {
    for (final field in ['weekday', 'start_period', 'end_period']) {
      final differs = switch (field) {
        'weekday' => oldP.weekday != newP.weekday,
        'start_period' => oldP.startPeriod != newP.startPeriod,
        _ => oldP.endPeriod != newP.endPeriod,
      };
      if (differs) fields.add(field);
    }
  }
  if (oldP.weekMask != newP.weekMask) {
    clauses.add('周次 ${formatWeeks(oldP.weekMask, maxWeek)} → ${formatWeeks(newP.weekMask, maxWeek)}');
    fields.add('week_mask');
  }

  if (clauses.isEmpty && !slotChanged) return null;

  var text = '$title $baseSlot';
  if (clauses.isNotEmpty) text += ' ${clauses.join('；')}';
  return (text: text, fields: fields);
}

List<Change> diffPatterns(List<Object>? oldPatterns, List<Object> newPatterns, [int? maxWeek]) {
  if (oldPatterns == null) return [];

  final oldMap = _index(oldPatterns);
  final newMap = _index(newPatterns);
  final changes = <Change>[];

  final added = newMap.keys.where((k) => !oldMap.containsKey(k)).toList()
    ..sort((a, b) => _comparePattern(newMap[a]!, newMap[b]!));
  for (final kbid in added) {
    final p = newMap[kbid]!;
    changes.add(Change(
      kind: 'added',
      kbid: kbid,
      title: p.title,
      text: _addedText(p),
      week: earliestWeek(p.weekMask, maxWeek),
    ));
  }

  final removed = oldMap.keys.where((k) => !newMap.containsKey(k)).toList()
    ..sort((a, b) => _comparePattern(oldMap[a]!, oldMap[b]!));
  for (final kbid in removed) {
    final p = oldMap[kbid]!;
    changes.add(Change(
      kind: 'removed',
      kbid: kbid,
      title: p.title,
      text: _removedText(p),
      week: earliestWeek(p.weekMask, maxWeek),
    ));
  }

  final common = oldMap.keys.where(newMap.containsKey).toList()
    ..sort((a, b) => _comparePattern(newMap[a]!, newMap[b]!));
  for (final kbid in common) {
    final result = _modifiedText(oldMap[kbid]!, newMap[kbid]!, maxWeek);
    if (result == null) continue;
    changes.add(Change(
      kind: 'modified',
      kbid: kbid,
      title: newMap[kbid]!.title.isNotEmpty ? newMap[kbid]!.title : oldMap[kbid]!.title,
      text: result.text,
      week: earliestWeek(newMap[kbid]!.weekMask, maxWeek),
      fields: result.fields,
    ));
  }

  return changes;
}

String? _pick(Map<String, dynamic> map, String lower, String upper) {
  if (map.containsKey(lower) && map[lower] != null) return '${map[lower]}';
  if (map.containsKey(upper) && map[upper] != null) return '${map[upper]}';
  return null;
}

int? _toInt(Object? value) {
  if (value is bool) return null;
  if (value is int) return value;
  if (value is num) return value.toInt();
  return int.tryParse('$value'.trim());
}

String _text(Object? value) => value == null ? '' : '$value'.trim();