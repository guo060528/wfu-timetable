import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart' show rootBundle;
import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';

import '../core/ics.dart';
import '../core/models.dart';
import '../data/api_client.dart';
import '../data/app_settings.dart';
import '../data/cookie_store.dart';
import '../data/repository.dart';
import '../services/background_service.dart';
import '../services/notification_service.dart';
import '../services/widget_service.dart';

enum BannerKind { none, auth, network, badResponse }

class AppController extends ChangeNotifier {
  AppController({Repository? repository, WfuApi? api, CookieStore? cookieStore})
      : repo = repository ?? Repository(),
        this.api = api ?? WfuApi(cookieStore: cookieStore),
        cookies = cookieStore ?? CookieStore();

  final Repository repo;
  final WfuApi api;
  final CookieStore cookies;

  bool get mockMode => const bool.fromEnvironment('MOCK');

  ScheduleData? data;
  List<Change> changes = [];
  Set<String> changedKbids = {};
  DateTime? lastUpdated;
  String? bannerMessage;
  BannerKind bannerKind = BannerKind.none;
  bool authExpired = false;
  bool refreshing = false;
  bool ready = false;
  int selectedWeek = 1;
  String? diagnostics;
  final ValueNotifier<int> requestedTab = ValueNotifier(0);

  List<CoursePattern>? _snapshotPatterns;
  bool _authNotified = false;
  bool _initialized = false;

  int get currentWeek => data?.weekInfo.currentWeek() ?? data?.weekInfo.thisWeek ?? 1;
  int get maxWeek => data?.weekInfo.weeks.isEmpty == true
      ? 20
      : data!.weekInfo.weeks.map((w) => w.value).reduce((a, b) => a > b ? a : b);

  Future<void> init() async {
    if (_initialized) return;
    _initialized = true;
    await AppSettings.instance.load();
    await NotificationService.instance.init();

    if (mockMode) {
      await _loadMock();
      ready = true;
      notifyListeners();
      return;
    }

    final stored = await repo.load();
    data = stored.schedule;
    changes = stored.changes;
    _snapshotPatterns = stored.snapshotPatterns;
    lastUpdated = stored.lastUpdated;
    selectedWeek = currentWeek;
    ready = true;
    notifyListeners();
    if (data != null) {
      unawaited(WidgetService.update(data!));
    }
    unawaited(BackgroundScheduler.ensure());
    if (data != null) {
      unawaited(refresh(silent: true));
    }
  }

  Future<void> configureBackgroundRefresh() async {
    if (mockMode) return;
    await BackgroundScheduler.ensure();
  }

  void handleNotificationPayload(String payload) {
    if (payload.startsWith('changes:')) {
      final week = int.tryParse(payload.substring('changes:'.length));
      if (week != null) setWeek(week);
      requestedTab.value = 0;
    } else if (payload == 'relogin') {
      requestedTab.value = 0;
    }
  }

  Future<void> _loadMock() async {
    try {
      final scheduleText = await rootBundle.loadString('assets/mock/schedule.json');
      final scheduleDoc = jsonDecode(scheduleText) as Map<String, dynamic>;
      final changesText = await rootBundle.loadString('assets/mock/changes.json');
      final changesDoc = jsonDecode(changesText) as Map<String, dynamic>;
      data = Repository.scheduleFromDocument(scheduleDoc, const []);
      lastUpdated = DateTime.tryParse('${scheduleDoc['updated_at'] ?? ''}');
      selectedWeek = currentWeek;
      changes = (changesDoc['items'] as List? ?? const [])
          .whereType<Map>()
          .map((m) => Change.fromStored(m.cast<String, dynamic>()))
          .toList();
      changedKbids = {'688B67F77DDA496597A0D3BEECF573B1', '3028B6508E8E417CACAD7061D814939D'};
    } catch (e) {
      diagnostics = 'mock 数据加载失败: $e';
    }
  }

  Future<void> refresh({bool silent = false}) async {
    if (mockMode || refreshing) return;
    refreshing = true;
    notifyListeners();
    try {
      final result = await api.refresh();
      if (result.ok && result.data != null) {
        final fresh = result.data!;
        final previous = StoredState(
          schedule: data,
          snapshotPatterns: _snapshotPatterns,
          changes: changes,
          lastUpdated: lastUpdated,
        );
        final detected = repo.detectChanges(previous, fresh);
        final all = <Change>[...detected, ...changes].take(200).toList();
        await repo.saveRefresh(
          data: fresh,
          changes: detected,
          allChanges: all,
          fetchedAt: result.fetchedAt ?? DateTime.now(),
        );
        data = fresh;
        changes = all;
        changedKbids = detected.map((c) => c.kbid).toSet();
        _snapshotPatterns = fresh.patterns;
        lastUpdated = result.fetchedAt ?? DateTime.now();
        bannerMessage = null;
        bannerKind = BannerKind.none;
        authExpired = false;
        _authNotified = false;
        if (detected.isNotEmpty) {
          unawaited(NotificationService.instance.showChanges(detected));
        }
        unawaited(NotificationService.instance.scheduleReminders(fresh.instances));
        unawaited(WidgetService.update(fresh));
      } else if (result.status == FetchStatus.AUTH_REQUIRED) {
        authExpired = true;
        bannerKind = BannerKind.auth;
        bannerMessage = '登录已失效，点击重新登录';
        if (!_authNotified) {
          _authNotified = true;
          unawaited(NotificationService.instance.showAuthExpired());
        }
      } else if (result.status == FetchStatus.NETWORK_ERROR) {
        bannerKind = BannerKind.network;
        bannerMessage = '网络连接失败，继续显示上次数据';
      } else {
        bannerKind = BannerKind.badResponse;
        bannerMessage = '接口异常，继续显示上次数据';
      }
      if (data != null && selectedWeek != currentWeek && !silent) {
        // 保留用户当前浏览的周，不强制跳转。
      }
    } finally {
      refreshing = false;
      notifyListeners();
    }
  }

  Future<void> completeLogin(List<StoredCookie> cookies, {String? deviceId}) async {
    await this.cookies.saveCookies(cookies);
    if (deviceId != null && deviceId.isNotEmpty) {
      await this.cookies.saveDeviceId(deviceId);
    }
    authExpired = false;
    bannerKind = BannerKind.none;
    bannerMessage = null;
    _authNotified = false;
    notifyListeners();
    await refresh();
  }

  Future<void> clearLogs() async {
    await repo.clearLogs();
    changes = [];
    notifyListeners();
  }

  Future<void> logout() async {
    await cookies.clear();
    authExpired = true;
    bannerKind = BannerKind.auth;
    bannerMessage = '已退出登录';
    changedKbids = {};
    notifyListeners();
  }

  void setWeek(int week) {
    final clamped = week.clamp(1, maxWeek);
    if (clamped == selectedWeek) return;
    selectedWeek = clamped;
    notifyListeners();
  }

  void goToCurrentWeek() {
    setWeek(currentWeek);
  }

  void dismissBanner() {
    bannerMessage = null;
    bannerKind = BannerKind.none;
    notifyListeners();
  }

  List<CourseInstance> instancesForWeek(int week) =>
      data?.instances.where((i) => i.week == week).toList() ?? const [];

  /// 还没上完的周末（周六 / 周日）课程。
  /// 手机课表只显示工作日，周末的课放在“变动”页；过了那一天自动消失。
  List<CourseInstance> upcomingWeekendCourses({DateTime? now}) {
    final data = this.data;
    if (data == null) return const [];
    final current = now ?? DateTime.now();
    final today = DateTime(current.year, current.month, current.day);
    final list = data.instances.where((i) {
      if (i.weekday <= 5) return false;
      final date = DateTime(i.date.year, i.date.month, i.date.day);
      return !date.isBefore(today);
    }).toList()
      ..sort((a, b) {
        final byDate = a.date.compareTo(b.date);
        if (byDate != 0) return byDate;
        return a.startTime.compareTo(b.startTime);
      });
    return list;
  }

  (DateTime, DateTime) weekRange(int week) {
    final info = data?.weekInfo.byValue()[week];
    if (info != null) return (info.start, info.end);
    return (DateTime.now(), DateTime.now());
  }

  List<CourseInstance> get todayCourses => coursesOn(DateTime.now());

  List<CourseInstance> coursesOn(DateTime when) {
    final today = DateTime(when.year, when.month, when.day);
    final list = data?.instances
            .where((i) =>
                i.date.year == today.year && i.date.month == today.month && i.date.day == today.day)
            .toList() ??
        [];
    list.sort((a, b) => a.startTime.compareTo(b.startTime));
    return list;
  }

  List<int>? ownWeeksOf(CourseInstance instance) {
    final matches = data?.patterns.where((p) => p.kbid == instance.kbid).toList() ?? const [];
    if (matches.isNotEmpty) return matches.first.activeWeeks(20);
    return data?.instances.where((i) => i.kbid == instance.kbid).map((i) => i.week).toSet().toList();
  }

  Future<String> exportIcs() async {
    final schedule = data;
    if (schedule == null) return '暂无课表数据';
    final ics = buildIcs(schedule.instances);
    final dir = await getTemporaryDirectory();
    final file = File('${dir.path}/wfu_timetable.ics');
    await file.writeAsString(ics, flush: true);
    await SharePlus.instance.share(
      ShareParams(files: [XFile(file.path, mimeType: 'text/calendar')], text: '潍坊学院课程表'),
    );
    return '已生成 ${schedule.instances.length} 条日程';
  }
}

void unawaited(Future<void> future) {
  future.catchError((_) {});
}