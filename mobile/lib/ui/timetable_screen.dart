import 'package:flutter/material.dart';

import '../core/models.dart';
import '../core/theme.dart';
import '../state/app_controller.dart';
import 'widgets/timetable_grid.dart';

class TimetableScreen extends StatefulWidget {
  const TimetableScreen({super.key, required this.controller, required this.onLogin, this.nowOverride});

  final AppController controller;
  final VoidCallback onLogin;
  final DateTime? nowOverride;

  @override
  State<TimetableScreen> createState() => _TimetableScreenState();
}

class _TimetableScreenState extends State<TimetableScreen> {
  late final PageController _pageController;

  @override
  void initState() {
    super.initState();
    _pageController = PageController(initialPage: widget.controller.selectedWeek - 1);
    widget.controller.addListener(_syncPage);
  }

  @override
  void dispose() {
    widget.controller.removeListener(_syncPage);
    _pageController.dispose();
    super.dispose();
  }

  void _syncPage() {
    if (!mounted || !_pageController.hasClients) return;
    final target = widget.controller.selectedWeek - 1;
    final current = _pageController.page?.round();
    if (current != target) {
      _pageController.animateToPage(
        target,
        duration: const Duration(milliseconds: 150),
        curve: Curves.easeOutCubic,
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final controller = widget.controller;
    return AnimatedBuilder(
      animation: controller,
      builder: (context, _) {
        final palette = Theme.of(context).brightness == Brightness.dark ? darkPalette : lightPalette;
        final week = controller.selectedWeek;
        final (start, end) = controller.weekRange(week);
        final data = controller.data;
        return Column(
          children: [
            if (controller.refreshing)
              SizedBox(
                height: 2,
                child: LinearProgressIndicator(
                  minHeight: 2,
                  backgroundColor: Colors.transparent,
                  color: palette.accent,
                ),
              ),
            GestureDetector(
              behavior: HitTestBehavior.opaque,
              onHorizontalDragEnd: (details) {
                final velocity = details.primaryVelocity ?? 0;
                if (velocity > 180) {
                  controller.setWeek(week - 1);
                } else if (velocity < -180) {
                  controller.setWeek(week + 1);
                }
              },
              child: _Header(
                week: week,
                range: '${_md(start)} - ${_md(end)}',
                lastUpdated: controller.lastUpdated,
                palette: palette,
                onPickWeek: () => _showWeekPicker(context, controller),
                onRefresh: () => controller.refresh(),
                onBackToCurrent: week == controller.currentWeek ? null : controller.goToCurrentWeek,
              ),
            ),
            if (controller.bannerMessage != null)
              _Banner(
                message: controller.bannerMessage!,
                kind: controller.bannerKind,
                palette: palette,
                onTap: controller.bannerKind == BannerKind.auth ? widget.onLogin : controller.dismissBanner,
                onClose: controller.dismissBanner,
              ),
            Expanded(
              child: data == null
                  ? _EmptyData(palette: palette, onLogin: widget.onLogin)
                  : PageView.builder(
                      controller: _pageController,
                      itemCount: controller.maxWeek,
                      onPageChanged: (index) => controller.setWeek(index + 1),
                      itemBuilder: (context, index) {
                        final pageWeek = index + 1;
                        final key = ValueKey('week-$pageWeek');
                        return Padding(
                          padding: const EdgeInsets.fromLTRB(8, 2, 8, 8),
                          child: TweenAnimationBuilder<double>(
                            key: key,
                            tween: Tween(begin: 0, end: 1),
                            duration: const Duration(milliseconds: 150),
                            curve: Curves.easeOut,
                            builder: (context, value, child) => Opacity(
                              opacity: value,
                              child: Transform.translate(
                                offset: Offset(0, (1 - value) * 6),
                                child: child,
                              ),
                            ),
                            child: TimetableGrid(
                              data: data,
                              week: pageWeek,
                              palette: palette,
                              changedKbids: controller.changedKbids,
                              nowOverride: widget.nowOverride,
                              onTapCourse: (course) => _showCourse(context, controller, course, palette),
                            ),
                          ),
                        );
                      },
                    ),
            ),
          ],
        );
      },
    );
  }

  void _showWeekPicker(BuildContext context, AppController controller) {
    final palette = Theme.of(context).brightness == Brightness.dark ? darkPalette : lightPalette;
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      builder: (context) {
        return SafeArea(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('选择周次', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: palette.text)),
                const SizedBox(height: 12),
                GridView.builder(
                  shrinkWrap: true,
                  physics: const NeverScrollableScrollPhysics(),
                  gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                    crossAxisCount: 5,
                    mainAxisSpacing: 8,
                    crossAxisSpacing: 8,
                    childAspectRatio: 1.55,
                  ),
                  itemCount: controller.maxWeek,
                  itemBuilder: (context, index) {
                    final week = index + 1;
                    final selected = week == controller.selectedWeek;
                    final isCurrent = week == controller.currentWeek;
                    return InkWell(
                      borderRadius: BorderRadius.circular(9),
                      onTap: () {
                        controller.setWeek(week);
                        Navigator.pop(context);
                      },
                      child: Container(
                        decoration: BoxDecoration(
                          color: selected ? palette.accent : palette.surfaceAlt,
                          borderRadius: BorderRadius.circular(9),
                          border: Border.all(
                            color: selected ? palette.accent : palette.border,
                          ),
                        ),
                        child: Column(
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: [
                            Text(
                              '第 $week 周',
                              style: TextStyle(
                                fontSize: 12,
                                fontWeight: FontWeight.w600,
                                color: selected ? palette.accentText : palette.text,
                              ),
                            ),
                            if (isCurrent)
                              Text(
                                '本周',
                                style: TextStyle(
                                  fontSize: 9,
                                  color: selected ? palette.accentText : palette.accent,
                                ),
                              ),
                          ],
                        ),
                      ),
                    );
                  },
                ),
              ],
            ),
          ),
        );
      },
    );
  }

  void _showCourse(BuildContext context, AppController controller, CourseInstance course, AppPalette palette) {
    final weeks = controller.ownWeeksOf(course) ?? const <int>[];
    final day = weekdayCn[course.weekday] ?? '';
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      sheetAnimationStyle: const AnimationStyle(duration: Duration(milliseconds: 200)),
      builder: (context) {
        final (fill, ink) = courseColors(course.title, dark: palette.isDark);
        return SafeArea(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Container(
                      width: 6,
                      height: 34,
                      decoration: BoxDecoration(color: ink, borderRadius: BorderRadius.circular(3)),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            course.title.isEmpty ? '未命名课程' : course.title,
                            style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700, color: palette.text),
                          ),
                          const SizedBox(height: 2),
                          Text(
                            '第 ${course.week} 周 · $day',
                            style: TextStyle(fontSize: 12, color: palette.textMuted),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 18),
                _DetailRow(icon: Icons.person_outline, label: '教师', value: course.teacher.isEmpty ? '未填写' : course.teacher, palette: palette),
                _DetailRow(icon: Icons.room_outlined, label: '教室', value: course.room.isEmpty ? '未填写' : course.room, palette: palette),
                _DetailRow(
                  icon: Icons.schedule,
                  label: '节次',
                  value: '$day 第 ${course.startPeriod}-${course.endPeriod} 节  ${course.startTime}-${course.endTime}',
                  palette: palette,
                ),
                _DetailRow(
                  icon: Icons.date_range,
                  label: '有课周次',
                  value: weeks.isEmpty ? '—' : '${_formatWeeks(weeks)}共 ${weeks.length} 周',
                  palette: palette,
                ),
                const SizedBox(height: 14),
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(color: fill, borderRadius: BorderRadius.circular(10)),
                  child: Text(
                    '${_md(course.date)} ${course.startTime} 上课',
                    style: TextStyle(fontSize: 12, color: ink, fontWeight: FontWeight.w500),
                  ),
                ),
              ],
            ),
          ),
        );
      },
    );
  }

  String _formatWeeks(List<int> weeks) {
    final sorted = [...weeks]..sort();
    final ranges = <String>[];
    var start = sorted.first;
    var previous = sorted.first;
    for (final w in sorted.skip(1)) {
      if (w == previous + 1) {
        previous = w;
        continue;
      }
      ranges.add(start == previous ? '$start' : '$start-$previous');
      start = w;
      previous = w;
    }
    ranges.add(start == previous ? '$start' : '$start-$previous');
    return '${ranges.join('、')}周';
  }

  static String _md(DateTime d) =>
      '${d.month.toString().padLeft(2, '0')}/${d.day.toString().padLeft(2, '0')}';
}

class _Header extends StatelessWidget {
  const _Header({
    required this.week,
    required this.range,
    required this.lastUpdated,
    required this.palette,
    required this.onPickWeek,
    required this.onRefresh,
    this.onBackToCurrent,
  });

  final int week;
  final String range;
  final DateTime? lastUpdated;
  final AppPalette palette;
  final VoidCallback onPickWeek;
  final VoidCallback onRefresh;
  final VoidCallback? onBackToCurrent;

  @override
  Widget build(BuildContext context) {
    final updated = lastUpdated == null
        ? '尚未更新'
        : '上次更新 ${_hhmm(lastUpdated!)}';
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 8, 8, 6),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            child: InkWell(
              borderRadius: BorderRadius.circular(8),
              onTap: onPickWeek,
              child: Padding(
                padding: const EdgeInsets.symmetric(vertical: 2),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Text(
                          '第 $week 周',
                          style: TextStyle(fontSize: 23, fontWeight: FontWeight.w700, color: palette.text, height: 1.1),
                        ),
                        const Icon(Icons.arrow_drop_down, size: 22),
                      ],
                    ),
                    const SizedBox(height: 3),
                    Text(range, style: TextStyle(fontSize: 11.5, color: palette.textMuted)),
                  ],
                ),
              ),
            ),
          ),
          Column(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              Row(
                children: [
                  if (onBackToCurrent != null)
                    TextButton(
                      onPressed: onBackToCurrent,
                      style: TextButton.styleFrom(
                        visualDensity: VisualDensity.compact,
                        padding: const EdgeInsets.symmetric(horizontal: 8),
                      ),
                      child: const Text('回到本周', style: TextStyle(fontSize: 11.5)),
                    ),
                  IconButton(
                    tooltip: '刷新',
                    onPressed: onRefresh,
                    icon: const Icon(Icons.refresh, size: 21),
                    visualDensity: VisualDensity.compact,
                  ),
                ],
              ),
              Text(updated, style: TextStyle(fontSize: 10, color: palette.textMuted)),
            ],
          ),
        ],
      ),
    );
  }

  static String _hhmm(DateTime d) =>
      '${d.hour.toString().padLeft(2, '0')}:${d.minute.toString().padLeft(2, '0')}';
}

class _Banner extends StatelessWidget {
  const _Banner({
    required this.message,
    required this.kind,
    required this.palette,
    required this.onTap,
    required this.onClose,
  });

  final String message;
  final BannerKind kind;
  final AppPalette palette;
  final VoidCallback onTap;
  final VoidCallback onClose;

  @override
  Widget build(BuildContext context) {
    final (bg, fg, icon) = switch (kind) {
      BannerKind.auth => (palette.dangerSoft, palette.danger, Icons.lock_outline),
      BannerKind.network => (palette.surfaceAlt, palette.warning, Icons.wifi_off),
      _ => (palette.surfaceAlt, palette.textMuted, Icons.error_outline),
    };
    return Padding(
      padding: const EdgeInsets.fromLTRB(12, 0, 12, 6),
      child: Material(
        color: bg,
        borderRadius: BorderRadius.circular(9),
        child: InkWell(
          borderRadius: BorderRadius.circular(9),
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(12, 9, 4, 9),
            child: Row(
              children: [
                Icon(icon, size: 16, color: fg),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(message, style: TextStyle(fontSize: 12, color: fg)),
                ),
                IconButton(
                  onPressed: onClose,
                  icon: Icon(Icons.close, size: 15, color: fg),
                  visualDensity: VisualDensity.compact,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _EmptyData extends StatelessWidget {
  const _EmptyData({required this.palette, required this.onLogin});

  final AppPalette palette;
  final VoidCallback onLogin;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.calendar_month_outlined, size: 52, color: palette.accent),
            const SizedBox(height: 14),
            Text('还没有课表数据', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600, color: palette.text)),
            const SizedBox(height: 6),
            Text(
              '登录后即可自动同步本学期课程',
              style: TextStyle(fontSize: 12, color: palette.textMuted),
            ),
            const SizedBox(height: 18),
            FilledButton.icon(
              onPressed: onLogin,
              icon: const Icon(Icons.login, size: 17),
              label: const Text('登录课程表'),
            ),
          ],
        ),
      ),
    );
  }
}

class _DetailRow extends StatelessWidget {
  const _DetailRow({
    required this.icon,
    required this.label,
    required this.value,
    required this.palette,
  });

  final IconData icon;
  final String label;
  final String value;
  final AppPalette palette;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: 17, color: palette.textMuted),
          const SizedBox(width: 10),
          SizedBox(
            width: 62,
            child: Text(label, style: TextStyle(fontSize: 12.5, color: palette.textMuted)),
          ),
          Expanded(
            child: Text(value, style: TextStyle(fontSize: 12.5, color: palette.text, height: 1.35)),
          ),
        ],
      ),
    );
  }
}