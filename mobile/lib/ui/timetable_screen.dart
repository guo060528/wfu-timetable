import 'package:flutter/material.dart';

import '../core/models.dart';
import '../core/theme.dart';
import '../state/app_controller.dart';
import 'glass/glass_button.dart';
import 'glass/glass_panel.dart';
import 'glass/glass_tokens.dart';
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
        final tokens = GlassTokens.of(context);
        final week = controller.selectedWeek;
        final (start, end) = controller.weekRange(week);
        final data = controller.data;
        return Column(
          children: [
            if (controller.refreshing)
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 22),
                child: ClipRRect(
                  borderRadius: BorderRadius.circular(2),
                  child: SizedBox(
                    height: 2,
                    child: LinearProgressIndicator(
                      minHeight: 2,
                      backgroundColor: tokens.palette.accent.withValues(alpha: 0.15),
                      color: tokens.palette.accent,
                    ),
                  ),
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
                tokens: tokens,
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
                tokens: tokens,
                onTap: controller.bannerKind == BannerKind.auth ? widget.onLogin : controller.dismissBanner,
                onClose: controller.dismissBanner,
              ),
            Expanded(
              child: data == null
                  ? _EmptyData(palette: palette, tokens: tokens, onLogin: widget.onLogin)
                  : PageView.builder(
                      controller: _pageController,
                      itemCount: controller.maxWeek,
                      onPageChanged: (index) => controller.setWeek(index + 1),
                      itemBuilder: (context, index) {
                        final pageWeek = index + 1;
                        return Padding(
                          padding: const EdgeInsets.fromLTRB(12, 2, 12, 10),
                          child: TimetableGrid(
                            key: ValueKey('week-$pageWeek'),
                            data: data,
                            week: pageWeek,
                            palette: palette,
                            changedKbids: controller.changedKbids,
                            nowOverride: widget.nowOverride,
                            onTapCourse: (course) => showCourseDetail(
                              context,
                              controller: controller,
                              course: course,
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
    showGlassSheet<void>(
      context: context,
      builder: (context) {
        final tokens = GlassTokens.of(context);
        final palette = tokens.palette;
        return Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '选择周次',
              style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700, color: tokens.text),
            ),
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
                return GlassPanel(
                  radius: 14,
                  highlight: selected,
                  tint: selected
                      ? palette.accent.withValues(alpha: tokens.dark ? 0.22 : 0.12)
                      : null,
                  child: InkWell(
                    borderRadius: BorderRadius.circular(14),
                    onTap: () {
                      controller.setWeek(week);
                      Navigator.pop(context);
                    },
                    child: Center(
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Text(
                            '第 $week 周',
                            style: TextStyle(
                              fontSize: 12,
                              fontWeight: selected ? FontWeight.w700 : FontWeight.w600,
                              color: selected ? palette.accent : tokens.text,
                            ),
                          ),
                          if (isCurrent)
                            Text(
                              '本周',
                              style: TextStyle(
                                fontSize: 9,
                                color: selected ? palette.accent : tokens.textMuted,
                              ),
                            ),
                        ],
                      ),
                    ),
                  ),
                );
              },
            ),
          ],
        );
      },
    );
  }

  static String _md(DateTime d) =>
      '${d.month.toString().padLeft(2, '0')}/${d.day.toString().padLeft(2, '0')}';
}

/// 课程详情玻璃底部面板（测试也直接调用这里）。
Future<void> showCourseDetail(
  BuildContext context, {
  required AppController controller,
  required CourseInstance course,
}) {
  return showGlassSheet<void>(
    context: context,
    builder: (context) => CourseDetailBody(controller: controller, course: course),
  );
}

class CourseDetailBody extends StatelessWidget {
  const CourseDetailBody({
    super.key,
    required this.controller,
    required this.course,
  });

  final AppController controller;
  final CourseInstance course;

  @override
  Widget build(BuildContext context) {
    final tokens = GlassTokens.of(context);
    final weeks = controller.ownWeeksOf(course) ?? const <int>[];
    final day = weekdayCn[course.weekday] ?? '';
    final cc = courseGlassColors(course.title, dark: tokens.dark, glass: tokens.enabled);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Container(
              width: 6,
              height: 38,
              decoration: BoxDecoration(color: cc.accent, borderRadius: BorderRadius.circular(3)),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    course.title.isEmpty ? '未命名课程' : course.title,
                    style: TextStyle(fontSize: 19, fontWeight: FontWeight.w700, color: tokens.text),
                  ),
                  const SizedBox(height: 3),
                  Text(
                    '第 ${course.week} 周 · $day',
                    style: TextStyle(fontSize: 12, color: tokens.textMuted),
                  ),
                ],
              ),
            ),
          ],
        ),
        const SizedBox(height: 18),
        _DetailRow(icon: Icons.person_outline, label: '教师', value: course.teacher.isEmpty ? '未填写' : course.teacher, tokens: tokens),
        _DetailRow(icon: Icons.room_outlined, label: '教室', value: course.room.isEmpty ? '未填写' : course.room, tokens: tokens),
        _DetailRow(
          icon: Icons.schedule,
          label: '节次',
          value: '$day 第 ${course.startPeriod}-${course.endPeriod} 节  ${course.startTime}-${course.endTime}',
          tokens: tokens,
        ),
        _DetailRow(
          icon: Icons.date_range,
          label: '有课周次',
          value: weeks.isEmpty ? '—' : '${_formatWeeks(weeks)}，共 ${weeks.length} 周',
          tokens: tokens,
        ),
        const SizedBox(height: 14),
        GlassPanel(
          radius: 14,
          highlight: false,
          tint: cc.accent.withValues(alpha: tokens.dark ? 0.16 : 0.08),
          padding: const EdgeInsets.all(12),
          child: Text(
            '${_md(course.date)} ${course.startTime} 上课',
            style: TextStyle(fontSize: 12, color: tokens.text, fontWeight: FontWeight.w500),
          ),
        ),
      ],
    );
  }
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

String _md(DateTime d) =>
    '${d.month.toString().padLeft(2, '0')}/${d.day.toString().padLeft(2, '0')}';

class _Header extends StatelessWidget {
  const _Header({
    required this.week,
    required this.range,
    required this.lastUpdated,
    required this.palette,
    required this.tokens,
    required this.onPickWeek,
    required this.onRefresh,
    this.onBackToCurrent,
  });

  final int week;
  final String range;
  final DateTime? lastUpdated;
  final AppPalette palette;
  final GlassTokens tokens;
  final VoidCallback onPickWeek;
  final VoidCallback onRefresh;
  final VoidCallback? onBackToCurrent;

  @override
  Widget build(BuildContext context) {
    final updated = lastUpdated == null
        ? '尚未更新'
        : '上次更新 ${_hhmm(lastUpdated!)}';
    return GlassPanel(
      margin: const EdgeInsets.fromLTRB(12, 8, 12, 8),
      radius: GlassTokens.radiusPanel,
      blur: true,
      padding: const EdgeInsets.fromLTRB(16, 10, 10, 10),
      child: Row(
        children: [
          Expanded(
            child: InkWell(
              borderRadius: BorderRadius.circular(12),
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
                          style: TextStyle(fontSize: 22, fontWeight: FontWeight.w700, color: tokens.text, height: 1.1),
                        ),
                        const SizedBox(width: 2),
                        Icon(Icons.arrow_drop_down, size: 22, color: tokens.textMuted),
                      ],
                    ),
                    const SizedBox(height: 3),
                    Text(
                      '$range · $updated',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(fontSize: 10.5, color: tokens.textMuted),
                    ),
                  ],
                ),
              ),
            ),
          ),
          if (onBackToCurrent != null) ...[
            GlassButton(
              label: '回到本周',
              dense: true,
              onPressed: onBackToCurrent,
            ),
            const SizedBox(width: 6),
          ],
          GlassIconButton(
            icon: Icons.refresh,
            tooltip: '刷新',
            size: 36,
            onPressed: onRefresh,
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
    required this.tokens,
    required this.onTap,
    required this.onClose,
  });

  final String message;
  final BannerKind kind;
  final AppPalette palette;
  final GlassTokens tokens;
  final VoidCallback onTap;
  final VoidCallback onClose;

  @override
  Widget build(BuildContext context) {
    final (fg, icon) = switch (kind) {
      BannerKind.auth => (palette.danger, Icons.lock_outline),
      BannerKind.network => (palette.warning, Icons.wifi_off),
      _ => (tokens.textMuted, Icons.error_outline),
    };
    return GlassPanel(
      margin: const EdgeInsets.fromLTRB(12, 0, 12, 8),
      radius: 18,
      tint: fg.withValues(alpha: tokens.enabled ? 0.10 : 0),
      padding: const EdgeInsets.fromLTRB(14, 9, 6, 9),
      child: Row(
        children: [
          Icon(icon, size: 16, color: fg),
          const SizedBox(width: 8),
          Expanded(
            child: Text(message, style: TextStyle(fontSize: 12, color: tokens.text)),
          ),
          InkWell(
            borderRadius: BorderRadius.circular(20),
            onTap: onClose,
            child: Padding(
              padding: const EdgeInsets.all(6),
              child: Icon(Icons.close, size: 15, color: tokens.textMuted),
            ),
          ),
        ],
      ),
    );
  }
}

class _EmptyData extends StatelessWidget {
  const _EmptyData({required this.palette, required this.tokens, required this.onLogin});

  final AppPalette palette;
  final GlassTokens tokens;
  final VoidCallback onLogin;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Container(
              width: 92,
              height: 92,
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
              child: Icon(Icons.calendar_month_outlined, size: 40, color: palette.accent),
            ),
            const SizedBox(height: 16),
            Text('还没有课表数据', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600, color: tokens.text)),
            const SizedBox(height: 6),
            Text(
              '登录后即可自动同步本学期课程',
              style: TextStyle(fontSize: 12, color: tokens.textMuted),
            ),
            const SizedBox(height: 18),
            GlassButton(
              label: '登录课程表',
              icon: Icons.login,
              prominent: true,
              onPressed: onLogin,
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
    required this.tokens,
  });

  final IconData icon;
  final String label;
  final String value;
  final GlassTokens tokens;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: 17, color: tokens.textMuted),
          const SizedBox(width: 10),
          SizedBox(
            width: 62,
            child: Text(label, style: TextStyle(fontSize: 12.5, color: tokens.textMuted)),
          ),
          Expanded(
            child: Text(value, style: TextStyle(fontSize: 12.5, color: tokens.text, height: 1.35)),
          ),
        ],
      ),
    );
  }
}
