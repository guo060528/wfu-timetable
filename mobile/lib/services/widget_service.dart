import 'package:home_widget/home_widget.dart';

import '../core/models.dart';

class WidgetService {
  static Future<void> update(ScheduleData data) async {
    try {
      final now = DateTime.now();
      final today = DateTime(now.year, now.month, now.day);
      final courses = data.instances
          .where((i) => i.date.year == today.year && i.date.month == today.month && i.date.day == today.day)
          .toList()
        ..sort((a, b) => a.startTime.compareTo(b.startTime));
      final body = courses.isEmpty
          ? '今天没有课，好好休息 ☕'
          : courses
              .take(4)
              .map((c) => '${c.startTime}  ${c.title}${c.room.isEmpty ? '' : '  ${c.room}'}')
              .join('\n');
      final subtitle = courses.isEmpty ? '${now.month} 月 ${now.day} 日' : '${now.month} 月 ${now.day} 日 · ${courses.length} 节课';
      await HomeWidget.saveWidgetData<String>('today_title', '今日课程');
      await HomeWidget.saveWidgetData<String>('today_subtitle', subtitle);
      await HomeWidget.saveWidgetData<String>('today_body', body);
      await HomeWidget.updateWidget(androidName: 'TodayWidgetProvider');
    } catch (_) {
      // 小组件更新失败不影响主流程。
    }
  }
}