/// 课表网格纯布局计算，对应 ui/layout.py，并针对手机做列宽调整。
library;

import 'dart:math' as math;

import 'models.dart';

const double defaultLeftWidth = 58.0;
const double defaultHeaderHeight = 52.0;
const double defaultPadding = 8.0;
const double defaultColumnGap = 4.0;
const double defaultRowGap = 3.0;
const double cardPadding = 3.0;
const double laneGap = 3.0;

class RectF {
  const RectF(this.x, this.y, this.width, this.height);
  final double x;
  final double y;
  final double width;
  final double height;
  double get right => x + width;
  double get bottom => y + height;
  bool contains(double px, double py) => px >= x && px <= right && py >= y && py <= bottom;
}

class GridMetrics {
  const GridMetrics({
    required this.padding,
    required this.leftWidth,
    required this.headerHeight,
    required this.left,
    required this.top,
    required this.columnWidths,
    required this.rowHeights,
    required this.columnGap,
    required this.rowGap,
  });

  final double padding;
  final double leftWidth;
  final double headerHeight;
  final double left;
  final double top;
  final List<double> columnWidths;
  final List<double> rowHeights;
  final double columnGap;
  final double rowGap;

  double columnX(int index) {
    var x = left;
    for (var i = 0; i < index; i++) {
      x += columnWidths[i] + columnGap;
    }
    return x;
  }

  double rowY(int index) {
    var y = top;
    for (var i = 0; i < index; i++) {
      y += rowHeights[i] + rowGap;
    }
    return y;
  }

  RectF columnRect(int index) => RectF(
        columnX(index),
        top,
        columnWidths[index],
        rowHeights.fold<double>(0, (s, h) => s + h) + rowGap * math.max(0, rowHeights.length - 1),
      );

  RectF headerRect(int index) => RectF(columnX(index), padding, columnWidths[index], headerHeight);

  double get contentWidth =>
      left + columnWidths.fold<double>(0, (s, w) => s + w) + columnGap * columnWidths.length + padding;

  double get contentHeight =>
      top + rowHeights.fold<double>(0, (s, h) => s + h) + rowGap * rowHeights.length + padding;
}

class PlacedCard {
  const PlacedCard({required this.instance, required this.rect, required this.lane, required this.laneCount});
  final CourseInstance instance;
  final RectF rect;
  final int lane;
  final int laneCount;
}

/// 手机：周一~周日固定显示，周末列在无课时收窄；5 个工作日恰好一屏。
GridMetrics computeMobileMetrics({
  required double screenWidth,
  required double bodyHeight,
  required List<int> weekdays,
  required int periodCount,
  bool narrowWeekend = true,
}) {
  const padding = defaultPadding;
  const leftWidth = defaultLeftWidth;
  const headerHeight = defaultHeaderHeight;
  const columnGap = defaultColumnGap;
  const rowGap = defaultRowGap;

  final weekdayCount = weekdays.where((d) => d <= 5).length;
  // 周一~周五恰好占满一屏；周末列窄一些并放在横向滚动区。
  final usable = screenWidth - leftWidth - padding * 2 - columnGap * 4;
  final baseWidth = weekdayCount > 0 ? usable / weekdayCount : usable / weekdays.length;
  final widths = [
    for (final day in weekdays) day > 5 && narrowWeekend ? baseWidth * 0.62 : baseWidth,
  ];

  final usableHeight = math.max(1.0, bodyHeight - headerHeight - padding * 2);
  final rowHeight = math.max(
    1.0,
    (usableHeight - rowGap * (periodCount - 1)) / periodCount,
  );

  return GridMetrics(
    padding: padding,
    leftWidth: leftWidth,
    headerHeight: headerHeight,
    left: padding + leftWidth,
    top: padding + headerHeight,
    columnWidths: widths,
    rowHeights: List.filled(periodCount, rowHeight),
    columnGap: columnGap,
    rowGap: rowGap,
  );
}

List<PlacedCard> layoutCards(
  List<CourseInstance> instances,
  List<int> weekdays,
  GridMetrics metrics,
) {
  final dayIndex = {for (var i = 0; i < weekdays.length; i++) weekdays[i]: i};
  final periodCount = metrics.rowHeights.length;

  final grouped = <int, List<CourseInstance>>{};
  for (final item in instances) {
    if (!dayIndex.containsKey(item.weekday)) continue;
    if (item.startPeriod < 1 || item.endPeriod < item.startPeriod || item.endPeriod > periodCount) {
      continue;
    }
    grouped.putIfAbsent(item.weekday, () => []).add(item);
  }

  final placed = <PlacedCard>[];
  for (final entry in grouped.entries) {
    final weekday = entry.key;
    final items = entry.value
      ..sort((a, b) {
        var c = a.startPeriod.compareTo(b.startPeriod);
        if (c != 0) return c;
        c = a.endPeriod.compareTo(b.endPeriod);
        if (c != 0) return c;
        c = a.kbid.compareTo(b.kbid);
        if (c != 0) return c;
        return a.title.compareTo(b.title);
      });

    final laneEnds = <int>[];
    final assigned = <(CourseInstance, int)>[];
    for (final item in items) {
      int? lane;
      for (var i = 0; i < laneEnds.length; i++) {
        if (laneEnds[i] < item.startPeriod) {
          lane = i;
          break;
        }
      }
      if (lane == null) {
        lane = laneEnds.length;
        laneEnds.add(item.endPeriod);
      } else {
        laneEnds[lane] = item.endPeriod;
      }
      assigned.add((item, lane));
    }

    final parent = List<int>.generate(assigned.length, (i) => i);
    int find(int index) {
      while (parent[index] != index) {
        parent[index] = parent[parent[index]];
        index = parent[index];
      }
      return index;
    }

    void union(int a, int b) {
      final ra = find(a);
      final rb = find(b);
      if (ra != rb) parent[rb] = ra;
    }

    for (var i = 0; i < assigned.length; i++) {
      for (var j = i + 1; j < assigned.length; j++) {
        final a = assigned[i].$1;
        final b = assigned[j].$1;
        if (a.startPeriod <= b.endPeriod && b.startPeriod <= a.endPeriod) union(i, j);
      }
    }

    final componentLanes = <int, Set<int>>{};
    for (var i = 0; i < assigned.length; i++) {
      componentLanes.putIfAbsent(find(i), () => {}).add(assigned[i].$2);
    }

    final column = dayIndex[weekday]!;
    final columnWidth = metrics.columnWidths[column];
    for (var i = 0; i < assigned.length; i++) {
      final item = assigned[i].$1;
      final lane = assigned[i].$2;
      final laneCount = math.max(1, componentLanes[find(i)]!.length);
      final laneWidth = math.max(
        1.0,
        (columnWidth - cardPadding * 2 - laneGap * (laneCount - 1)) / laneCount,
      );
      final rowIndex = item.startPeriod - 1;
      final lastRow = item.endPeriod - 1;
      final y = metrics.rowY(rowIndex) + cardPadding;
      final bottom = metrics.rowY(lastRow) + metrics.rowHeights[lastRow] - cardPadding;
      final x = metrics.columnX(column) + cardPadding + lane * (laneWidth + laneGap);
      placed.add(PlacedCard(
        instance: item,
        rect: RectF(x, y, laneWidth, math.max(1.0, bottom - y)),
        lane: lane,
        laneCount: laneCount,
      ));
    }
  }

  placed.sort((a, b) {
    final c = a.instance.weekday.compareTo(b.instance.weekday);
    if (c != 0) return c;
    final s = a.instance.startPeriod.compareTo(b.instance.startPeriod);
    if (s != 0) return s;
    return a.lane.compareTo(b.lane);
  });
  return placed;
}

double nowMinutes(DateTime now) => now.hour * 60 + now.minute + now.second / 60.0;

int? currentPeriod(Map<int, Period> periods, DateTime now) {
  final minute = nowMinutes(now);
  final keys = periods.keys.toList()..sort();
  for (final index in keys) {
    final start = toMinutes(periods[index]!.start);
    final end = toMinutes(periods[index]!.end);
    if (start == null || end == null || end <= start) continue;
    if (minute >= start && minute < end) return index;
  }
  return null;
}

double? timeLineY(GridMetrics metrics, Map<int, Period> periods, DateTime now) {
  final minute = nowMinutes(now);
  final keys = periods.keys.toList()..sort();
  for (final index in keys) {
    final start = toMinutes(periods[index]!.start);
    final end = toMinutes(periods[index]!.end);
    if (start == null || end == null || end <= start) continue;
    if (minute < start || minute > end) continue;
    final row = index - 1;
    if (row < 0 || row >= metrics.rowHeights.length) return null;
    final fraction = (minute - start) / (end - start);
    return metrics.rowY(row) + fraction * metrics.rowHeights[row];
  }
  return null;
}

bool isOngoing(CourseInstance instance, DateTime today, DateTime now) {
  if (instance.date.year != today.year ||
      instance.date.month != today.month ||
      instance.date.day != today.day) {
    return false;
  }
  final start = toMinutes(instance.startTime);
  final end = toMinutes(instance.endTime);
  if (start == null || end == null || end <= start) return false;
  final minute = nowMinutes(now);
  return minute >= start && minute < end;
}