import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../../core/layout.dart';
import '../../core/models.dart';
import '../../core/theme.dart';
import '../glass/glass_tokens.dart';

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
    final tokens = GlassTokens.of(context);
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

      return TweenAnimationBuilder<double>(
        tween: Tween(begin: 0, end: 1),
        duration: const Duration(milliseconds: 260),
        curve: Curves.easeOutCubic,
        builder: (context, value, child) {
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
            tokens: tokens,
            entrance: value,
          );
          return Opacity(
            opacity: 0.45 + 0.55 * value,
            child: SingleChildScrollView(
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
            ),
          );
        },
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
    required this.tokens,
    required this.entrance,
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
  final GlassTokens tokens;
  final double entrance;

  static const double _gridRadius = 20;

  @override
  void paint(Canvas canvas, Size size) {
    final outer = Offset.zero & size;
    final radius = tokens.enabled ? _gridRadius : 12.0;

    // 背景卡片
    final bgPath = Path()
      ..addRRect(RRect.fromRectAndRadius(outer, Radius.circular(radius)));
    canvas.save();
    canvas.clipPath(bgPath);
    if (tokens.enabled) {
      canvas.drawRect(
        outer,
        Paint()
          ..shader = LinearGradient(
            begin: Alignment.topCenter,
            end: Alignment.bottomCenter,
            colors: [
              tokens.gridFill,
              tokens.gridFill.withValues(alpha: tokens.gridFill.a * 0.6),
            ],
          ).createShader(outer),
      );
    } else {
      canvas.drawRect(outer, Paint()..color = palette.surface);
    }

    // 今日整列玻璃提亮
    if (todayWeekday != null && weekdays.contains(todayWeekday)) {
      final column = weekdays.indexOf(todayWeekday!);
      canvas.drawRect(
        Rect.fromLTWH(
          metrics.columnX(column),
          metrics.top,
          metrics.columnWidths[column],
          size.height - metrics.top - metrics.padding,
        ),
        Paint()..color = tokens.todayColumn,
      );
    }

    _paintHeaders(canvas);
    _paintRows(canvas, size);
    _paintTimeline(canvas, size);
    _paintCards(canvas);

    if (cards.isEmpty) _paintEmpty(canvas, size);
    canvas.restore();

    // 边框
    if (tokens.enabled) {
      canvas.drawRRect(
        RRect.fromRectAndRadius(outer.deflate(0.5), Radius.circular(radius)),
        Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = 1
          ..shader = LinearGradient(
            begin: Alignment.topLeft,
            end: Alignment.bottomRight,
            colors: [
              Colors.white.withValues(alpha: tokens.dark ? 0.3 : 0.75),
              Colors.white.withValues(alpha: tokens.dark ? 0.06 : 0.2),
            ],
          ).createShader(outer),
      );
    } else {
      canvas.drawRRect(
        RRect.fromRectAndRadius(outer.deflate(0.5), const Radius.circular(12)),
        Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = 1
          ..color = palette.border,
      );
    }
  }

  void _paintHeaders(Canvas canvas) {
    for (var i = 0; i < weekdays.length; i++) {
      final weekday = weekdays[i];
      final rect = metrics.headerRect(i);
      final isToday = weekday == todayWeekday;
      if (isToday) {
        final pill = RRect.fromRectAndRadius(
          Rect.fromLTWH(rect.x + 2, rect.y + 2, rect.width - 4, rect.height - 4),
          Radius.circular(tokens.enabled ? 11 : 9),
        );
        if (tokens.enabled) {
          canvas.drawRRect(
            pill,
            Paint()..color = palette.accent.withValues(alpha: 0.10),
          );
          canvas.drawRRect(
            pill,
            Paint()
              ..style = PaintingStyle.stroke
              ..strokeWidth = 1
              ..color = palette.accent.withValues(alpha: 0.30),
          );
        } else {
          canvas.drawRRect(pill, Paint()..color = palette.accent);
        }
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
          // 玻璃胶囊上 accent 文字对比度不足，改用正文色；关闭档为实色 accent 底，用反色。
          color: isToday
              ? (tokens.enabled ? tokens.text : palette.accentText)
              : tokens.textMuted,
          fontWeight: isToday ? FontWeight.w700 : FontWeight.w600,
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
          color: isToday && !tokens.enabled ? palette.accentText : tokens.text,
          fontWeight: FontWeight.w700,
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
          color: tokens.text,
          height: 1.0,
        ),
      );
      _text(
        canvas,
        period.start,
        Offset(metrics.padding + 25, y + height / 2 - 15),
        width: metrics.leftWidth - 28,
        style: TextStyle(fontSize: 8.4, color: tokens.textMuted, height: 1.1),
      );
      _text(
        canvas,
        period.end,
        Offset(metrics.padding + 25, y + height / 2 - 2),
        width: metrics.leftWidth - 28,
        style: TextStyle(fontSize: 8.4, color: tokens.textMuted, height: 1.1),
      );

      final lineY = y + height;
      final sectionBreak = index == 4 || index == 8;
      canvas.drawLine(
        Offset(metrics.padding, lineY),
        Offset(size.width - metrics.padding, lineY),
        Paint()
          ..strokeWidth = sectionBreak ? 1.2 : 0.8
          ..color = sectionBreak
              ? (tokens.enabled
                  ? tokens.gridLine.withValues(alpha: math.min(1, tokens.gridLine.a * 1.8))
                  : palette.border)
              : tokens.gridLine,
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
    final start = Offset(x + 4, y);
    final end = Offset(x + width - 4, y);

    if (tokens.enabled) {
      canvas.drawCircle(
        start,
        3.2,
        Paint()..color = palette.accent.withValues(alpha: 0.18),
      );
    }
    canvas.drawLine(
      start,
      end,
      Paint()
        ..color = palette.accent
        ..strokeWidth = 1.4,
    );
    canvas.drawCircle(start, 2.8, Paint()..color = palette.accent);
  }

  void _paintCards(Canvas canvas) {
    final today = DateTime(now.year, now.month, now.day);
    for (final card in cards) {
      final item = card.instance;
      final rect = Rect.fromLTWH(card.rect.x, card.rect.y, card.rect.width, card.rect.height);
      // 课程卡片在“完整”档也沿用“关闭”档的样式：实色浅底 + 细边框 +
      // 左侧色条，两档观感一致。
      final cc = courseGlassColors(item.title, dark: tokens.dark, glass: false);
      final ongoing = todayWeekday != null && isOngoing(item, today, now);
      const r = 7.0;
      final radius = RRect.fromRectAndRadius(rect, const Radius.circular(r));

      // 暗色玻璃：先铺一层同色外发光，卡片才会从深色格线上浮起来；
      // 亮色档保持原来的实色卡片，避免发花。
      final glassCard = tokens.enabled && tokens.dark;
      if (glassCard) {
        canvas.drawRRect(
          RRect.fromRectAndRadius(rect.inflate(1.5), const Radius.circular(r + 1.5)),
          Paint()
            ..color = cc.accent.withValues(alpha: 0.10)
            ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 8),
        );
      }

      canvas.drawRRect(radius, Paint()..color = cc.fill);
      if (glassCard) {
        canvas.save();
        canvas.clipRRect(radius);
        final top = Rect.fromLTWH(rect.left, rect.top, rect.width, 26);
        canvas.drawRect(
          top,
          Paint()
            ..shader = LinearGradient(
              begin: Alignment.topCenter,
              end: Alignment.bottomCenter,
              colors: [
                Colors.white.withValues(alpha: 0.10),
                Colors.white.withValues(alpha: 0),
              ],
            ).createShader(top),
        );
        canvas.restore();
      }
      canvas.drawRRect(
        radius,
        Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = 0.8
          ..color = cc.border,
      );

      canvas.save();
      canvas.clipRRect(radius);
      canvas.drawRect(
        Rect.fromLTWH(rect.left, rect.top, 3.0, rect.height),
        Paint()..color = cc.accent,
      );
      canvas.restore();

      if (ongoing) {
        canvas.drawRRect(
          RRect.fromRectAndRadius(rect.deflate(1), const Radius.circular(r)),
          Paint()
            ..style = PaintingStyle.stroke
            ..strokeWidth = 1.4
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
          fontWeight: FontWeight.w700,
          color: cc.ink,
        ),
        maxLines: 2,
      );
      if (rect.height >= 48 && item.room.isNotEmpty) {
        _text(
          canvas,
          item.room,
          Offset(textLeft, rect.top + 4 + (rect.height >= 70 ? 26 : 22)),
          width: textWidth,
          style: TextStyle(fontSize: 9.2, height: 1.1, color: cc.ink.withValues(alpha: 0.80)),
        );
      }
      if (rect.height >= 72 && item.teacher.isNotEmpty) {
        _text(
          canvas,
          item.teacher,
          Offset(textLeft, rect.top + 44),
          width: textWidth,
          style: TextStyle(fontSize: 9.2, height: 1.1, color: cc.ink.withValues(alpha: 0.72)),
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
            fontWeight: FontWeight.w700,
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
      style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: tokens.text),
    );
    _text(
      canvas,
      '可以点右上角刷新，或切换到其他周看看',
      Offset(centerX - 130, centerY + 24),
      width: 260,
      align: TextAlign.center,
      style: TextStyle(fontSize: 11, color: tokens.textMuted),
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
      old.todayWeekday != todayWeekday ||
      old.tokens.level != tokens.level ||
      old.tokens.dark != tokens.dark ||
      old.entrance != entrance;
}
