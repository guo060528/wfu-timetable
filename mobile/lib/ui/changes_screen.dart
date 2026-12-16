import 'dart:async';

import 'package:flutter/material.dart';

import '../core/models.dart';
import '../core/theme.dart';
import '../state/app_controller.dart';
import 'glass/glass_button.dart';
import 'glass/glass_panel.dart';
import 'glass/glass_tokens.dart';
import 'timetable_screen.dart';

class ChangesScreen extends StatefulWidget {
  const ChangesScreen({super.key, required this.controller, this.nowOverride});

  final AppController controller;
  final DateTime? nowOverride;

  @override
  State<ChangesScreen> createState() => _ChangesScreenState();
}

class _ChangesScreenState extends State<ChangesScreen> {
  Timer? _timer;

  @override
  void initState() {
    super.initState();
    // 周末课程按日期过滤，跨天要自动消失；顺便刷新“x 分钟前”。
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
    final controller = widget.controller;
    return AnimatedBuilder(
      animation: controller,
      builder: (context, _) {
        final tokens = GlassTokens.of(context);
        final now = _now;
        final weekend = controller.upcomingWeekendCourses(now: now);
        final items = controller.changes.take(50).toList();
        return Column(
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 12, 20, 8),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Text('变动记录', style: TextStyle(fontSize: 25, fontWeight: FontWeight.w800, color: tokens.text)),
                  const Spacer(),
                  if (items.isNotEmpty)
                    Text('最近 ${items.length} 条', style: TextStyle(fontSize: 11, color: tokens.textMuted)),
                ],
              ),
            ),
            Expanded(
              child: weekend.isEmpty && items.isEmpty
                  ? _empty(tokens)
                  : ListView(
                      padding: const EdgeInsets.fromLTRB(14, 4, 14, 24),
                      children: [
                        if (weekend.isNotEmpty) ...[
                          _SectionLabel(
                            label: '周末课程',
                            trailing: '共 ${weekend.length} 节 · 上完自动消失',
                            tokens: tokens,
                          ),
                          for (var i = 0; i < weekend.length; i++)
                            Padding(
                              padding: const EdgeInsets.only(bottom: 8),
                              child: GlassEntrance(
                                index: i,
                                child: _WeekendCourseTile(
                                  course: weekend[i],
                                  tokens: tokens,
                                  onTap: () => showCourseDetail(
                                    context,
                                    controller: controller,
                                    course: weekend[i],
                                  ),
                                ),
                              ),
                            ),
                          if (items.isNotEmpty) ...[
                            const SizedBox(height: 10),
                            _SectionLabel(
                              label: '变动记录',
                              trailing: '最近 ${items.length} 条',
                              tokens: tokens,
                            ),
                          ] else
                            Padding(
                              padding: const EdgeInsets.fromLTRB(4, 8, 4, 0),
                              child: Text(
                                '暂无变动记录',
                                style: TextStyle(fontSize: 11.5, color: tokens.textMuted),
                              ),
                            ),
                        ],
                        if (items.isNotEmpty)
                          for (var i = 0; i < items.length; i++)
                            Padding(
                              padding: const EdgeInsets.only(bottom: 8),
                              child: GlassEntrance(
                                index: weekend.isEmpty ? i : i + weekend.length,
                                child: _ChangeTile(
                                  change: items[i],
                                  tokens: tokens,
                                  now: now,
                                ),
                              ),
                            ),
                      ],
                    ),
            ),
          ],
        );
      },
    );
  }

  Widget _empty(GlassTokens tokens) {
    return Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(
            width: 96,
            height: 96,
            alignment: Alignment.center,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              gradient: LinearGradient(
                begin: Alignment.topCenter,
                end: Alignment.bottomCenter,
                colors: [tokens.panelTop, tokens.panelBottom],
              ),
              border: Border.all(color: tokens.borderTop.withValues(alpha: 0.6)),
              boxShadow: tokens.panelShadow(),
            ),
            child: Icon(Icons.inbox_outlined, size: 38, color: tokens.textMuted),
          ),
          const SizedBox(height: 14),
          Text('还没有变动记录', style: TextStyle(fontSize: 14, color: tokens.text)),
          const SizedBox(height: 4),
          Text('课程调整后会出现在这里', style: TextStyle(fontSize: 11, color: tokens.textMuted)),
        ],
      ),
    );
  }
}

class _SectionLabel extends StatelessWidget {
  const _SectionLabel({required this.label, required this.trailing, required this.tokens});

  final String label;
  final String trailing;
  final GlassTokens tokens;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(4, 2, 4, 8),
      child: Row(
        children: [
          Text(label, style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w700, color: tokens.text)),
          const Spacer(),
          Text(trailing, style: TextStyle(fontSize: 10, color: tokens.textMuted)),
        ],
      ),
    );
  }
}

/// 周末课程卡片：手机课表不显示周末列，这些课只在“变动”页出现。
class _WeekendCourseTile extends StatelessWidget {
  const _WeekendCourseTile({required this.course, required this.tokens, required this.onTap});

  final CourseInstance course;
  final GlassTokens tokens;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final cc = courseGlassColors(course.title, dark: tokens.dark, glass: tokens.enabled);
    final day = weekdayCn[course.weekday] ?? '';
    final date = '${course.date.month}/${course.date.day}';
    return GlassPanel(
      radius: 16,
      blur: false,
      tint: cc.accent.withValues(alpha: tokens.enabled ? 0.07 : 0),
      padding: EdgeInsets.zero,
      child: InkWell(
        borderRadius: BorderRadius.circular(16),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(12, 10, 12, 10),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Padding(
                padding: const EdgeInsets.only(top: 1),
                child: GlassTag(label: day, color: cc.accent),
              ),
              const SizedBox(width: 9),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      course.title.isEmpty ? '未命名课程' : course.title,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600, color: tokens.text, height: 1.3),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      [
                        '$date · 第${course.startPeriod}-${course.endPeriod}节',
                        '${course.startTime}-${course.endTime}',
                        if (course.room.isNotEmpty) course.room,
                        if (course.teacher.isNotEmpty) course.teacher,
                      ].join(' · '),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(fontSize: 10, color: tokens.textMuted),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _ChangeTile extends StatelessWidget {
  const _ChangeTile({required this.change, required this.tokens, required this.now});

  final Change change;
  final GlassTokens tokens;
  final DateTime now;

  @override
  Widget build(BuildContext context) {
    final palette = tokens.palette;
    final (label, color) = switch (change.kind) {
      'added' => ('新增', palette.success),
      'removed' => ('删除', palette.danger),
      _ => ('修改', const Color(0xFF4F7CFF)),
    };
    return GlassPanel(
      radius: 16,
      blur: false,
      tint: color.withValues(alpha: tokens.enabled ? 0.07 : 0),
      padding: const EdgeInsets.fromLTRB(12, 10, 12, 10),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.only(top: 1),
            child: GlassTag(label: label, color: color),
          ),
          const SizedBox(width: 9),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(change.text, style: TextStyle(fontSize: 12.5, color: tokens.text, height: 1.35)),
                const SizedBox(height: 4),
                Text(
                  [
                    if (change.timestamp != null) _relative(change.timestamp!),
                    if (change.week != null) '第 ${change.week} 周起',
                  ].join(' · '),
                  style: TextStyle(fontSize: 10, color: tokens.textMuted),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  String _relative(DateTime ts) {
    final diff = now.difference(ts);
    if (diff.inMinutes < 1) return '刚刚';
    if (diff.inMinutes < 60) return '${diff.inMinutes} 分钟前';
    if (diff.inHours < 24) return '${diff.inHours} 小时前';
    if (diff.inDays < 7) return '${diff.inDays} 天前';
    return '${ts.month}/${ts.day} ${ts.hour.toString().padLeft(2, '0')}:${ts.minute.toString().padLeft(2, '0')}';
  }
}
