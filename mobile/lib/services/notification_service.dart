import 'package:flutter/services.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:timezone/data/latest_all.dart' as tzdata;
import 'package:timezone/timezone.dart' as tz;

import '../core/models.dart';
import '../data/app_settings.dart';

class NotificationService {
  NotificationService._();
  static final NotificationService instance = NotificationService._();

  final FlutterLocalNotificationsPlugin _plugin = FlutterLocalNotificationsPlugin();
  bool _inited = false;

  /// 通知点击回调：payload 为 changes:<week> / relogin / course:<id>:<week>。
  void Function(String payload)? onTap;

  static const _settingsChannel = MethodChannel('wfu/settings');

  static const _changesChannel = AndroidNotificationChannel(
    'wfu_changes',
    '课程表变动',
    description: '课程新增、删除、修改提醒',
    importance: Importance.high,
  );
  static const _authChannel = AndroidNotificationChannel(
    'wfu_auth',
    '登录状态',
    description: '登录失效提醒',
    importance: Importance.high,
  );
  static const _reminderChannel = AndroidNotificationChannel(
    'wfu_reminder',
    '上课提醒',
    description: '上课前提醒',
    importance: Importance.high,
  );

  Future<void> init() async {
    if (_inited) return;
    tzdata.initializeTimeZones();
    tz.setLocalLocation(tz.getLocation('Asia/Shanghai'));
    const android = AndroidInitializationSettings('@mipmap/ic_launcher');
    await _plugin.initialize(
      settings: const InitializationSettings(android: android),
      onDidReceiveNotificationResponse: (response) {
        final payload = response.payload;
        if (payload != null && payload.isNotEmpty) onTap?.call(payload);
      },
    );
    final androidPlugin = _plugin.resolvePlatformSpecificImplementation<AndroidFlutterLocalNotificationsPlugin>();
    await androidPlugin?.createNotificationChannel(_changesChannel);
    await androidPlugin?.createNotificationChannel(_authChannel);
    await androidPlugin?.createNotificationChannel(_reminderChannel);
    _inited = true;
  }

  Future<String?> launchPayload() async {
    await init();
    final details = await _plugin.getNotificationAppLaunchDetails();
    if (details?.didNotificationLaunchApp == true) {
      return details?.notificationResponse?.payload;
    }
    return null;
  }

  Future<bool> requestPermissions() async {
    final androidPlugin = _plugin.resolvePlatformSpecificImplementation<AndroidFlutterLocalNotificationsPlugin>();
    final notifications = await androidPlugin?.requestNotificationsPermission() ?? false;
    await androidPlugin?.requestExactAlarmsPermission();
    return notifications;
  }

  Future<void> openBatterySettings() async {
    try {
      await _settingsChannel.invokeMethod('battery');
    } catch (_) {}
  }

  Future<void> openExactAlarmSettings() async {
    try {
      await _settingsChannel.invokeMethod('alarm');
    } catch (_) {}
  }

  Future<void> showAuthExpired() async {
    await init();
    await _plugin.show(
      id: 1002,
      title: '登录已失效',
      body: '点击重新登录课程表',
      notificationDetails: NotificationDetails(
        android: AndroidNotificationDetails(
          _authChannel.id,
          _authChannel.name,
          channelDescription: _authChannel.description,
          importance: _authChannel.importance,
          priority: Priority.high,
        ),
      ),
      payload: 'relogin',
    );
  }

  Future<void> showChanges(List<Change> changes) async {
    if (changes.isEmpty) return;
    await init();
    final body = changes.take(3).map((c) => c.text).join('\n') +
        (changes.length > 3 ? '\n等共 ${changes.length} 条' : '');
    final weeks = changes.map((c) => c.week).whereType<int>().toList()..sort();
    final earliest = weeks.isEmpty ? 1 : weeks.first;
    await _plugin.show(
      id: 1001,
      title: '课程表有变动',
      body: body,
      notificationDetails: NotificationDetails(
        android: AndroidNotificationDetails(
          _changesChannel.id,
          _changesChannel.name,
          channelDescription: _changesChannel.description,
          importance: _changesChannel.importance,
          priority: Priority.high,
          styleInformation: BigTextStyleInformation(body),
        ),
      ),
      payload: 'changes:$earliest',
    );
  }

  /// 每次刷新后重排：只保留未来的课，同一实例只排一次。
  Future<void> scheduleReminders(List<CourseInstance> instances) async {
    await init();
    if (!AppSettings.instance.reminderEnabled) {
      await cancelReminders();
      return;
    }

    final pending = await _plugin.pendingNotificationRequests();
    final scheduledPayloads = pending.map((p) => p.payload ?? '').where((p) => p.startsWith('course:')).toSet();

    final now = DateTime.now();
    final lead = Duration(minutes: AppSettings.instance.reminderMinutes);
    for (final instance in instances) {
      final start = _parseDateTime(instance.date, instance.startTime);
      if (start == null) continue;
      final notifyAt = start.subtract(lead);
      if (!notifyAt.isAfter(now)) continue;
      final payload = 'course:${instance.instanceId}:${instance.week}';
      if (scheduledPayloads.contains(payload)) continue;

      final scheduled = tz.TZDateTime.from(notifyAt, tz.local);
      final details = NotificationDetails(
        android: AndroidNotificationDetails(
          _reminderChannel.id,
          _reminderChannel.name,
          channelDescription: _reminderChannel.description,
          importance: _reminderChannel.importance,
          priority: Priority.high,
        ),
      );
      final id = _stableId(payload);
      try {
        await _plugin.zonedSchedule(
          id: id,
          title: '上课提醒 · ${instance.startTime}',
          body: [
            instance.title,
            if (instance.room.isNotEmpty) instance.room,
            '第${instance.startPeriod}-${instance.endPeriod}节',
          ].join(' · '),
          scheduledDate: scheduled,
          notificationDetails: details,
          androidScheduleMode: AndroidScheduleMode.exactAllowWhileIdle,
          payload: payload,
        );
      } catch (_) {
        try {
          await _plugin.zonedSchedule(
            id: id,
            title: '上课提醒 · ${instance.startTime}',
            body: [instance.title, if (instance.room.isNotEmpty) instance.room].join(' · '),
            scheduledDate: scheduled,
            notificationDetails: details,
            androidScheduleMode: AndroidScheduleMode.inexactAllowWhileIdle,
            payload: payload,
          );
        } catch (_) {}
      }
    }
  }

  Future<void> cancelReminders() async {
    final pending = await _plugin.pendingNotificationRequests();
    for (final item in pending) {
      if ((item.payload ?? '').startsWith('course:')) {
        await _plugin.cancel(id: item.id);
      }
    }
  }

  DateTime? _parseDateTime(DateTime day, String hhmm) {
    final parts = hhmm.split(':');
    if (parts.length < 2) return null;
    final hour = int.tryParse(parts[0]);
    final minute = int.tryParse(parts[1]);
    if (hour == null || minute == null) return null;
    return DateTime(day.year, day.month, day.day, hour, minute);
  }

  int _stableId(String text) {
    var hash = 0x811c9dc5;
    for (final unit in text.codeUnits) {
      hash ^= unit;
      hash = (hash * 0x01000193) & 0x7fffffff;
    }
    return 20000 + (hash % 100000000);
  }
}