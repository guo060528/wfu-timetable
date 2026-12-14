import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'core/theme.dart';
import 'data/app_settings.dart';
import 'services/notification_service.dart';
import 'state/app_controller.dart';
import 'ui/home_shell.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge);
  SystemChrome.setSystemUIOverlayStyle(
    const SystemUiOverlayStyle(
      statusBarColor: Colors.transparent,
      systemNavigationBarColor: Colors.transparent,
      systemNavigationBarDividerColor: Colors.transparent,
    ),
  );
  final controller = AppController();
  await controller.init();

  NotificationService.instance.onTap = controller.handleNotificationPayload;
  final launchPayload = await NotificationService.instance.launchPayload();
  if (launchPayload != null && launchPayload.isNotEmpty) {
    controller.handleNotificationPayload(launchPayload);
  }

  runApp(WfuApp(controller: controller));
}

class WfuApp extends StatelessWidget {
  const WfuApp({super.key, required this.controller});

  final AppController controller;

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: AppSettings.instance.revision,
      builder: (context, _) {
        final mode = AppSettings.instance.themeMode;
        return MaterialApp(
          title: '潍坊学院课程表',
          debugShowCheckedModeBanner: false,
          theme: buildTheme(lightPalette),
          darkTheme: buildTheme(darkPalette),
          themeMode: switch (mode) {
            'light' => ThemeMode.light,
            'dark' => ThemeMode.dark,
            _ => ThemeMode.system,
          },
          scrollBehavior: const MaterialScrollBehavior().copyWith(
            physics: const BouncingScrollPhysics(),
          ),
          home: HomeShell(controller: controller),
        );
      },
    );
  }
}