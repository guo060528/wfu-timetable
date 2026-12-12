import 'dart:async';

import 'package:flutter/material.dart';

import '../core/layout.dart';
import '../core/models.dart';
import '../core/theme.dart';
import '../state/app_controller.dart';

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
        final palette = Theme.of(context).brightness == Brightness.dark ? darkPalette : lightPalette;
        final now = widget.nowOverride ?? DateTime.now();
        final courses = widget.controller.coursesOn(now);
        final week = widget.controller.currentWeek;
        final next = _nextCourse(courses, now);
        final done = courses.where((c) => _endMinutes(c) != null && nowMinutes(now) >= _endMinutes(c)!).length;

        return Column(
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(18, 10, 18, 4),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('今天', style: TextStyle(fontSize: 23, fontWeight: FontWeight.w700, color: palette.text)),
                        const SizedBox(height: 3),
                        Text(
                          '${now.month} 月 ${now.day} 日 · 第 $week 周 · ${weekdayCn[now.weekday]}',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(fontSize: 11.5, color: palette.textMuted),
                        ),
                      ],
                    ),
                  ),
                  if (courses.isNotEmpty)
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                      decoration: BoxDecoration(
                        color: palette.accentSoft,
                        borderRadius: BorderRadius.circular(20),
                      ),
                      child: Text(
                        '${courses.length} 节课 · 已结束 $done',
                        style: TextStyle(fontSize: 10.5, color: palette.accent),
                      ),
                    ),
                ],
              ),
            ),
            if (next != null)
              Padding(
                padding: const EdgeInsets.fromLTRB(18, 8, 18, 2),
                child: Row(
                  children: [
                    Icon(Icons.notifications_active_outlined, size: 15, color: palette.warning),
                    const SizedBox(width: 6),
                    Text(
                      _nextText(next, now),
                      style: TextStyle(fontSize: 11.5, color: palette.warning),
                    ),
                  ],
                ),
              ),
            Expanded(
              child: courses.isEmpty
                  ? _empty(palette)
                  : ListView.separated(
                      padding: const EdgeInsets.fromLTRB(14, 10, 14, 20),
                      itemCount: courses.length,
                      separatorBuilder: (_, __) => const SizedBox(height: 10),
                      itemBuilder: (context, index) => _CourseTile(
                        course: courses[index],
                        now: now,
                        palette: palette,
                      ),
                    ),
            ),
          ],
        );
      },
    );
  }

  Widget _empty(AppPalette palette) {
    return Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Text('☕', style: TextStyle(fontSize: 34, color: palette.textMuted)),
          const SizedBox(height: 12),
          Text('今天没有课，好好休息', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600, color: palette.text)),
          const SizedBox(height: 5),
          Text('享受属于自己的一天', style: TextStyle(fontSize: 11.5, color: palette.textMuted)),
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

  String _nextText(CourseInstance next, DateTime now) {
    final start = toMinutes(next.startTime);
    if (start == null) return '下一节 ${next.title} ${next.startTime}';
    final minutes = (start - nowMinutes(now)).ceil();
    return '下一节 ${next.title} ${next.startTime} · $minutes 分钟后';
  }

  int? _endMinutes(CourseInstance c) => toMinutes(c.endTime);
}

class _CourseTile extends StatelessWidget {
  const _CourseTile({required this.course, required this.now, required this.palette});

  final CourseInstance course;
  final DateTime now;
  final AppPalette palette;

  @override
  Widget build(BuildContext context) {
    final start = toMinutes(course.startTime);
    final end = toMinutes(course.endTime);
    final minute = nowMinutes(now);
    final ongoing = start != null && end != null && minute >= start && minute < end;
    final finished = end != null && minute >= end;
    final (fill, ink) = courseColors(course.title, dark: palette.isDark);

    return Opacity(
      opacity: finished ? 0.52 : 1,
      child: Container(
        padding: const EdgeInsets.fromLTRB(12, 11, 12, 11),
        decoration: BoxDecoration(
          color: palette.surface,
          borderRadius: BorderRadius.circular(11),
          border: Border.all(
            color: ongoing ? palette.accent : palette.border,
            width: ongoing ? 1.4 : 1,
          ),
        ),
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
                      fontSize: 13,
                      fontWeight: FontWeight.w700,
                      color: finished ? palette.textMuted : palette.text,
                    ),
                  ),
                  Text(
                    course.endTime,
                    style: TextStyle(fontSize: 10, color: palette.textMuted),
                  ),
                ],
              ),
            ),
            Container(
              width: 4,
              height: 42,
              margin: const EdgeInsets.only(right: 10),
              decoration: BoxDecoration(
                color: finished ? palette.border : ink,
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
                            color: finished ? palette.textMuted : palette.text,
                          ),
                        ),
                      ),
                      if (ongoing)
                        Container(
                          margin: const EdgeInsets.only(left: 6),
                          padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 1.5),
                          decoration: BoxDecoration(color: palette.accent, borderRadius: BorderRadius.circular(6)),
                          child: Text('进行中', style: TextStyle(fontSize: 9, color: palette.accentText)),
                        )
                      else if (finished)
                        Text('已结束', style: TextStyle(fontSize: 9.5, color: palette.textMuted)),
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
                    style: TextStyle(fontSize: 11, color: palette.textMuted),
                  ),
                  if (ongoing) ...[
                    const SizedBox(height: 6),
                    ClipRRect(
                      borderRadius: BorderRadius.circular(3),
                      child: LinearProgressIndicator(
                        minHeight: 3,
                        value: ((minute - start) / (end - start)).clamp(0.0, 1.0),
                        backgroundColor: fill,
                        color: ink,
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