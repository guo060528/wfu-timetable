import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';
import 'package:workmanager/workmanager.dart';

import '../data/api_client.dart';
import '../data/app_settings.dart';
import '../data/repository.dart';
import 'notification_service.dart';
import 'widget_service.dart';

const String backgroundTaskName = 'wfu.refresh';
const String backgroundTaskUnique = 'wfu-periodic-refresh';

@pragma('vm:entry-point')
void callbackDispatcher() {
  Workmanager().executeTask((task, inputData) async {
    WidgetsFlutterBinding.ensureInitialized();
    try {
      if (task == backgroundTaskName) await runBackgroundRefresh();
      return true;
    } catch (_) {
      return false;
    }
  });
}

Future<void> runBackgroundRefresh() async {
  await AppSettings.instance.load();
  final repo = Repository();
  final api = WfuApi();
  final previous = await repo.load();
  final cookies = await api.store.loadCookies();
  if (cookies.isEmpty) return;

  final result = await api.refresh();
  if (!result.ok || result.data == null) return;

  final fresh = result.data!;
  final detected = repo.detectChanges(previous, fresh);
  final all = [...detected, ...previous.changes].take(200).toList();
  await repo.saveRefresh(
    data: fresh,
    changes: detected,
    allChanges: all,
    fetchedAt: result.fetchedAt ?? DateTime.now(),
  );
  await NotificationService.instance.init();
  if (detected.isNotEmpty) {
    await NotificationService.instance.showChanges(detected);
  }
  await NotificationService.instance.scheduleReminders(fresh.instances);
  await WidgetService.update(fresh);
}

class BackgroundScheduler {
  static Future<void> ensure() async {
    if (kIsWeb) return;
    try {
      await Workmanager().initialize(callbackDispatcher);
      final configured = AppSettings.instance.refreshIntervalMinutes;
      final minutes = configured < 15 ? 15 : configured;
      await Workmanager().registerPeriodicTask(
        backgroundTaskUnique,
        backgroundTaskName,
        frequency: Duration(minutes: minutes),
        constraints: Constraints(networkType: NetworkType.connected),
        existingWorkPolicy: ExistingPeriodicWorkPolicy.update,
      );
    } catch (_) {
      // 后台任务不可用时不影响前台刷新。
    }
  }
}