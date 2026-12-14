import 'dart:async';

import 'package:flutter/material.dart';

import '../core/layout.dart';
import '../core/models.dart';
import '../core/theme.dart';
import '../state/app_controller.dart';
import 'glass/glass_panel.dart';
import 'glass/glass_tokens.dart';

class TodayScreen extends StatefulWidget {
  const TodayScreen({super.key, required this.controller, this.nowOverride});

  final AppController controller;
  final DateTime? nowOverride;

  @override
  State<TodayScreen> createState() => _TodayScreenState();
}

class _TodayScreenState extends State<TodayScreen> {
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

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: widget.controller,
      builder: (context, _) {
        final tokens = GlassTokens.of(context);
        final now = widget.nowOverride ?? DateTime.now();
        final courses = widget.controller.coursesOn(now);
        final week = widget.controller.currentWeek;
        final next = _nextCourse(courses, now);
        final done = courses.where((c) => _endMinutes(c) != null && nowMinutes(now) >= _endMinutes(c)!).length;

        return Column(
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 12, 20, 4),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          '今天',
                          style: TextStyle(fontSize: 27, fontWeight: FontWeight.w800, color: tokens.text, height: 1.1),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          '${weekdayCn[now.weekday]} · ${now.month}月${now.day}日 · 第 $week 周',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(fontSize: 12, color: tokens.textMuted),
                        ),
                      ],
                    ),
                  ),
                  if (courses.isNotEmpty)
                    GlassPanel(
                      radius: GlassTokens.radiusPill,
                      highlight: false,
                      padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 5),
                      child: Text(
                        '${courses.length} 节 · 已结束 $done',
                        style: TextStyle(fontSize: 10.5, color: tokens.accentInk, fontWeight: FontWeight.w600),
                      ),
                    ),
                ],
              ),
            ),
            if (next != null)
              Padding(
                padding: const EdgeInsets.fromLTRB(14, 10, 14, 4),
                child: _NextCard(next: next, now: now),
              ),
            Expanded(
              child: courses.isEmpty
                  ? _empty(tokens)
                  : ListView.separated(
                      padding: const EdgeInsets.fromLTRB(14, 10, 14, 24),
                      itemCount: courses.length,
                      separatorBuilder: (_, __) => const SizedBox(height: 10),
                      itemBuilder: (context, index) => GlassEntrance(
                        index: index,
                        child: _CourseTile(
                          course: courses[index],
                          now: now,
                          tokens: tokens,
                        ),
                      ),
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
            width: 104,
            height: 104,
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
            child: const Text('☕', style: TextStyle(fontSize: 40)),
          ),
          const SizedBox(height: 16),
          Text('今天没有课，好好休息', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600, color: tokens.text)),
          const SizedBox(height: 5),
          Text('享受属于自己的一天', style: TextStyle(fontSize: 11.5, color: tokens.textMuted)),
        ],
      ),
    );
  }

  CourseInstance? _nextCourse(List<CourseInstance> courses, DateTime now) {
    final minute = nowMinutes(now);
    for (final course in courses) {
      final start = toMinutes(course.startTime);
      if (start != null && start > minute) return course;
    }
    return null;
  }

  int? _endMinutes(CourseInstance c) => toMinutes(c.endTime);
}

class _NextCard extends StatelessWidget {
  const _NextCard({required this.next, required this.now});

  final CourseInstance next;
  final DateTime now;

  @override
  Widget build(BuildContext context) {
    final tokens = GlassTokens.of(context);
    final palette = tokens.palette;
    final cc = courseGlassColors(next.title, dark: tokens.dark, glass: tokens.enabled);
    final start = toMinutes(next.startTime);
    final minutes = start == null ? null : (start - nowMinutes(now)).ceil();

    return GlassPanel(
      radius: 22,
      blur: true,
      padding: const EdgeInsets.fromLTRB(16, 13, 16, 13),
      child: Row(
        children: [
          Container(
            width: 44,
            height: 44,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              color: palette.accent.withValues(alpha: tokens.enabled ? 0.12 : 0.15),
              border: Border.all(color: palette.accent.withValues(alpha: 0.28)),
            ),
            child: Icon(Icons.notifications_active_outlined, size: 21, color: tokens.accentInk),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  minutes == null ? '下一节' : '下一节 · $minutes 分钟后',
                  style: TextStyle(fontSize: 10.5, color: tokens.accentInk, fontWeight: FontWeight.w700, letterSpacing: 0.2),
                ),
                const SizedBox(height: 3),
                Text(
                  next.title.isEmpty ? '未命名课程' : next.title,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700, color: tokens.text),
                ),
                const SizedBox(height: 2),
                Text(
                  [next.startTime, if (next.room.isNotEmpty) next.room].join(' · '),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(fontSize: 11.5, color: tokens.textMuted),
                ),
              ],
            ),
          ),
          Container(
            width: 3,
            height: 42,
            decoration: BoxDecoration(color: cc.accent, borderRadius: BorderRadius.circular(2)),
          ),
        ],
      ),
    );
  }
}

class _CourseTile extends StatelessWidget {
  const _CourseTile({required this.course, required this.now, required this.tokens});

  final CourseInstance course;
  final DateTime now;
  final GlassTokens tokens;

  @override
  Widget build(BuildContext context) {
    final start = toMinutes(course.startTime);
    final end = toMinutes(course.endTime);
    final minute = nowMinutes(now);
    final ongoing = start != null && end != null && minute >= start && minute < end;
    final finished = end != null && minute >= end;
    final cc = courseGlassColors(course.title, dark: tokens.dark, glass: tokens.enabled);
    final palette = tokens.palette;

    return Opacity(
      opacity: finished ? 0.56 : 1,
      child: GlassPanel(
        radius: 18,
        blur: false,
        tint: cc.accent.withValues(alpha: tokens.enabled ? 0.05 : 0),
        padding: const EdgeInsets.fromLTRB(12, 11, 12, 11),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            SizedBox(
              width: 50,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    course.startTime,
                    style: TextStyle(
                      fontSize: 13.5,
                      fontWeight: FontWeight.w700,
                      color: finished ? tokens.textMuted : tokens.text,
                    ),
                  ),
                  Text(
                    course.endTime,
                    style: TextStyle(fontSize: 10, color: tokens.textMuted),
                  ),
                ],
              ),
            ),
            Container(
              width: 4,
              height: 42,
              margin: const EdgeInsets.only(right: 10),
              decoration: BoxDecoration(
                color: finished ? tokens.textMuted.withValues(alpha: 0.4) : cc.accent,
                borderRadius: BorderRadius.circular(2),
              ),
            ),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          course.title,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(
                            fontSize: 13.5,
                            fontWeight: FontWeight.w600,
                            color: finished ? tokens.textMuted : tokens.text,
                          ),
                        ),
                      ),
                      if (ongoing)
                        Container(
                          margin: const EdgeInsets.only(left: 6),
                          padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
                          decoration: BoxDecoration(
                            color: palette.accent.withValues(alpha: 0.20),
                            borderRadius: BorderRadius.circular(GlassTokens.radiusPill),
                            border: Border.all(color: palette.accent.withValues(alpha: 0.5)),
                          ),
                          child: Text('进行中', style: TextStyle(fontSize: 9, color: tokens.accentInk, fontWeight: FontWeight.w600)),
                        )
                      else if (finished)
                        Text('已结束', style: TextStyle(fontSize: 9.5, color: tokens.textMuted)),
                    ],
                  ),
                  const SizedBox(height: 4),
                  Text(
                    [
                      '第${course.startPeriod}-${course.endPeriod}节',
                      if (course.room.isNotEmpty) course.room,
                      if (course.teacher.isNotEmpty) course.teacher,
                    ].join(' · '),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(fontSize: 11, color: tokens.textMuted),
                  ),
                  if (ongoing) ...[
                    const SizedBox(height: 6),
                    ClipRRect(
                      borderRadius: BorderRadius.circular(3),
                      child: LinearProgressIndicator(
                        minHeight: 3,
                        value: ((minute - start) / (end - start)).clamp(0.0, 1.0),
                        backgroundColor: cc.fill,
                        color: cc.accent,
                      ),
                    ),
                  ],
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
