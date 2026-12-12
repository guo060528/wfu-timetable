import 'dart:async';

import 'package:flutter/material.dart';

import '../../core/layout.dart';
import '../../core/models.dart';
import '../../core/theme.dart';

class TimetableGrid extends StatefulWidget {
  const TimetableGrid({
    super.key,
    required this.data,
    required this.week,
    required this.palette,
    required this.onTapCourse,
    this.changedKbids = const {},
    this.nowOverride,
  });

  final ScheduleData data;
  final int week;
  final AppPalette palette;
  final ValueChanged<CourseInstance> onTapCourse;
  final Set<String> changedKbids;
  final DateTime? nowOverride;

  @override
  State<TimetableGrid> createState() => _TimetableGridState();
}

class _TimetableGridState extends State<TimetableGrid> {
  Timer? _timer;

  @override
  void initState() {
    super.initState();
    _timer = Timer.periodic(const Duration(minutes: 1), (_) {
      if (mounted) setState(() {});
    });
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  DateTime get _now => widget.nowOverride ?? DateTime.now();

  @override
  Widget build(BuildContext context) {
    final instances = widget.data.instances.where((i) => i.week == widget.week).toList();
    final weekStart = widget.data.weekInfo.byValue()[widget.week]?.start;
    final now = _now;
    final today = DateTime(now.year, now.month, now.day);
    final todayInWeek = weekStart != null &&
        !today.isBefore(weekStart) &&
        !today.isAfter(weekStart.add(const Duration(days: 6)));
    final todayWeekday = todayInWeek ? today.weekday : null;
    final weekdays = const [1, 2, 3, 4, 5, 6, 7];
    final narrowWeekend = !instances.any((i) => i.weekday > 5);
    final periodCount = widget.data.periods.isEmpty ? 10 : widget.data.periods.length;

    return LayoutBuilder(builder: (context, constraints) {
      final metrics = computeMobileMetrics(
        screenWidth: constraints.maxWidth,
        bodyHeight: constraints.maxHeight,
        weekdays: weekdays,
        periodCount: periodCount,
        narrowWeekend: narrowWeekend,
      );
      final cards = layoutCards(instances, weekdays, metrics);
      final painter = _GridPainter(
        metrics: metrics,
        weekdays: weekdays,
        cards: cards,
        periods: widget.data.periods,
        weekStart: weekStart,
        todayWeekday: todayWeekday,
        now: now,
        palette: widget.palette,
        changedKbids: widget.changedKbids,
      );

      return SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        physics: const BouncingScrollPhysics(),
        child: GestureDetector(
          behavior: HitTestBehavior.opaque,
          onTapUp: (details) {
            final pos = details.localPosition;
            for (final card in cards.reversed) {
              if (card.rect.contains(pos.dx, pos.dy)) {
                widget.onTapCourse(card.instance);
                return;
              }
            }
          },
          child: CustomPaint(
            size: Size(metrics.contentWidth, metrics.contentHeight),
            painter: painter,
          ),
        ),
      );
    });
  }
}

class _GridPainter extends CustomPainter {
  _GridPainter({
    required this.metrics,
    required this.weekdays,
    required this.cards,
    required this.periods,
    required this.weekStart,
    required this.todayWeekday,
    required this.now,
    required this.palette,
    required this.changedKbids,
  });

  final GridMetrics metrics;
  final List<int> weekdays;
  final List<PlacedCard> cards;
  final Map<int, Period> periods;
  final DateTime? weekStart;
  final int? todayWeekday;
  final DateTime now;
  final AppPalette palette;
  final Set<String> changedKbids;

  @override
  void paint(Canvas canvas, Size size) {
    final outer = Offset.zero & size;

    // 背景卡片
    final bgPath = Path()
      ..addRRect(RRect.fromRectAndRadius(outer, const Radius.circular(12)));
    canvas.save();
    canvas.clipPath(bgPath);
    canvas.drawRect(outer, Paint()..color = palette.surface);

    // 今日整列淡底
    if (todayWeekday != null && weekdays.contains(todayWeekday)) {
      final column = weekdays.indexOf(todayWeekday!);
      final tint = palette.accent.withValues(alpha: palette.isDark ? 0.09 : 0.07);
      canvas.drawRect(
        Rect.fromLTWH(
          metrics.columnX(column),
          metrics.top,
          metrics.columnWidths[column],
          size.height - metrics.top - metrics.padding,
        ),
        Paint()..color = tint,
      );
    }

    _paintHeaders(canvas);
    _paintRows(canvas, size);
    _paintTimeline(canvas, size);
    _paintCards(canvas);

    if (cards.isEmpty) _paintEmpty(canvas, size);
    canvas.restore();

    // 边框
    canvas.drawRRect(
      RRect.fromRectAndRadius(outer.deflate(0.5), const Radius.circular(12)),
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1
        ..color = palette.border,
    );
  }

  void _paintHeaders(Canvas canvas) {
    for (var i = 0; i < weekdays.length; i++) {
      final weekday = weekdays[i];
      final rect = metrics.headerRect(i);
      final isToday = weekday == todayWeekday;
      if (isToday) {
        final pill = RRect.fromRectAndRadius(
          Rect.fromLTWH(rect.x + 2, rect.y + 2, rect.width - 4, rect.height - 4),
          const Radius.circular(9),
        );
        canvas.drawRRect(pill, Paint()..color = palette.accent);
      }
      final day = weekdayCn[weekday] ?? '';
      final dateText = weekStart == null
          ? ''
          : '${_two((weekStart!.add(Duration(days: weekday - 1)).month))}/'
              '${_two(weekStart!.add(Duration(days: weekday - 1)).day)}';
      _text(
        canvas,
        day,
        Offset(rect.x, rect.y + 5),
        width: rect.width,
        align: TextAlign.center,
        style: TextStyle(
          fontSize: 10.5,
          height: 1.1,
          color: isToday ? palette.accentText : palette.textMuted,
          fontWeight: FontWeight.w500,
        ),
      );
      _text(
        canvas,
        dateText,
        Offset(rect.x, rect.y + 23),
        width: rect.width,
        align: TextAlign.center,
        style: TextStyle(
          fontSize: 11.5,
          height: 1.1,
          color: isToday ? palette.accentText : palette.text,
          fontWeight: FontWeight.w600,
        ),
      );
    }
  }

  void _paintRows(Canvas canvas, Size size) {
    final keys = periods.keys.toList()..sort();
    for (final index in keys) {
      final row = index - 1;
      if (row < 0 || row >= metrics.rowHeights.length) continue;
      final y = metrics.rowY(row);
      final height = metrics.rowHeights[row];
      final period = periods[index]!;
      _text(
        canvas,
        '$index',
        Offset(metrics.padding + 5, y + height / 2 - 13),
        width: 20,
        style: TextStyle(
          fontSize: 11.5,
          fontWeight: FontWeight.w600,
          color: palette.text,
          height: 1.0,
        ),
      );
      _text(
        canvas,
        period.start,
        Offset(metrics.padding + 25, y + height / 2 - 15),
        width: metrics.leftWidth - 28,
        style: TextStyle(fontSize: 8.4, color: palette.textMuted, height: 1.1),
      );
      _text(
        canvas,
        period.end,
        Offset(metrics.padding + 25, y + height / 2 - 2),
        width: metrics.leftWidth - 28,
        style: TextStyle(fontSize: 8.4, color: palette.textMuted, height: 1.1),
      );

      final lineY = y + height;
      final sectionBreak = index == 4 || index == 8;
      canvas.drawLine(
        Offset(metrics.padding, lineY),
        Offset(size.width - metrics.padding, lineY),
        Paint()
          ..strokeWidth = sectionBreak ? 1.3 : 0.8
          ..color = sectionBreak ? palette.border : palette.gridLine,
      );
    }
  }

  void _paintTimeline(Canvas canvas, Size size) {
    if (todayWeekday == null || !weekdays.contains(todayWeekday)) return;
    final y = timeLineY(metrics, periods, now);
    if (y == null) return;
    final column = weekdays.indexOf(todayWeekday!);
    final x = metrics.columnX(column);
    final width = metrics.columnWidths[column];
    final paint = Paint()
      ..color = palette.accent
      ..strokeWidth = 1.4;
    canvas.drawLine(Offset(x + 4, y), Offset(x + width - 4, y), paint);
    canvas.drawCircle(Offset(x + 4, y), 2.8, Paint()..color = palette.accent);
  }

  void _paintCards(Canvas canvas) {
    final today = DateTime(now.year, now.month, now.day);
    for (final card in cards) {
      final item = card.instance;
      final rect = Rect.fromLTWH(card.rect.x, card.rect.y, card.rect.width, card.rect.height);
      final (fill, ink) = courseColors(item.title, dark: palette.isDark);
      final ongoing = todayWeekday != null && isOngoing(item, today, now);
      final radius = RRect.fromRectAndRadius(rect, const Radius.circular(7));

      canvas.drawRRect(radius, Paint()..color = fill);
      canvas.drawRRect(
        radius,
        Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = 0.8
          ..color = ink.withValues(alpha: 0.20),
      );

      canvas.save();
      canvas.clipRRect(radius);
      canvas.drawRect(
        Rect.fromLTWH(rect.left, rect.top, 3.0, rect.height),
        Paint()..color = ink,
      );
      canvas.restore();

      if (ongoing) {
        canvas.drawRRect(
          RRect.fromRectAndRadius(rect.deflate(1), const Radius.circular(7)),
          Paint()
            ..style = PaintingStyle.stroke
            ..strokeWidth = 1.6
            ..color = palette.accent,
        );
      }

      final textLeft = rect.left + 8;
      final textWidth = rect.width - 14;
      if (textWidth <= 8) continue;
      _text(
        canvas,
        item.title.isEmpty ? '未命名课程' : item.title,
        Offset(textLeft, rect.top + 4),
        width: textWidth,
        style: TextStyle(
          fontSize: rect.width >= 62 ? 9.8 : 9.0,
          height: 1.15,
          fontWeight: FontWeight.w600,
          color: ink,
        ),
        maxLines: 2,
      );
      if (rect.height >= 48 && item.room.isNotEmpty) {
        _text(
          canvas,
          item.room,
          Offset(textLeft, rect.top + 4 + (rect.height >= 70 ? 26 : 22)),
          width: textWidth,
          style: TextStyle(fontSize: 9.2, height: 1.1, color: ink.withValues(alpha: 0.72)),
        );
      }
      if (rect.height >= 72 && item.teacher.isNotEmpty) {
        _text(
          canvas,
          item.teacher,
          Offset(textLeft, rect.top + 44),
          width: textWidth,
          style: TextStyle(fontSize: 9.2, height: 1.1, color: ink.withValues(alpha: 0.62)),
        );
      }

      if (changedKbids.contains(item.kbid)) {
        final dot = Offset(rect.right - 6, rect.top + 6);
        canvas.drawCircle(dot, 4.6, Paint()..color = palette.surface);
        canvas.drawCircle(dot, 3.2, Paint()..color = palette.danger);
      }

      if (ongoing && rect.width >= 48 && rect.height >= 46) {
        final pillRect = RRect.fromRectAndRadius(
          Rect.fromLTWH(rect.right - 44, rect.bottom - 17, 38, 13),
          const Radius.circular(6.5),
        );
        canvas.drawRRect(pillRect, Paint()..color = palette.accent);
        _text(
          canvas,
          '进行中',
          Offset(pillRect.left, pillRect.top + 1.5),
          width: pillRect.width,
          align: TextAlign.center,
          style: TextStyle(
            fontSize: 8.0,
            height: 1.0,
            fontWeight: FontWeight.w600,
            color: palette.accentText,
          ),
        );
      }
    }
  }

  void _paintEmpty(Canvas canvas, Size size) {
    final centerX = (metrics.left + size.width - metrics.padding) / 2;
    final centerY = (metrics.top + size.height - metrics.padding) / 2 - 20;
    _text(
      canvas,
      '本周没有课，好好休息 ☕',
      Offset(centerX - 120, centerY),
      width: 240,
      align: TextAlign.center,
      style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: palette.text),
    );
    _text(
      canvas,
      '可以点右上角刷新，或切换到其他周看看',
      Offset(centerX - 130, centerY + 24),
      width: 260,
      align: TextAlign.center,
      style: TextStyle(fontSize: 11, color: palette.textMuted),
    );
  }

  void _text(
    Canvas canvas,
    String text,
    Offset offset, {
    required double width,
    TextStyle? style,
    TextAlign align = TextAlign.left,
    int maxLines = 1,
  }) {
    final effectiveStyle = (style ?? const TextStyle()).copyWith(
      fontFamily: 'Microsoft YaHei',
      fontFamilyFallback: const ['Segoe UI Emoji', 'Noto Sans SC'],
    );
    final painter = TextPainter(
      text: TextSpan(text: text, style: effectiveStyle),
      textDirection: TextDirection.ltr,
      textAlign: TextAlign.left,
      maxLines: maxLines,
      ellipsis: '…',
    )..layout(maxWidth: width);
    // Flutter 3.50 的 TextPainter 宽度等于文本自身宽度，TextAlign 不会在
    // maxWidth 内居中；这里按目标宽度手动计算偏移，避免列头文字整体偏左。
    var dx = offset.dx;
    if (align == TextAlign.center) {
      dx += (width - painter.width) / 2;
    } else if (align == TextAlign.right) {
      dx += width - painter.width;
    }
    painter.paint(canvas, Offset(dx, offset.dy));
  }

  String _two(int n) => n.toString().padLeft(2, '0');

  @override
  bool shouldRepaint(covariant _GridPainter old) =>
      old.cards != cards ||
      old.now.minute != now.minute ||
      old.palette.name != palette.name ||
      old.changedKbids != changedKbids ||
      old.todayWeekday != todayWeekday;
}