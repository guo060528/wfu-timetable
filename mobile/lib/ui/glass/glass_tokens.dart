import 'dart:ui';

import 'package:flutter/material.dart';

import '../../core/theme.dart';
import '../../data/app_settings.dart';

/// 测试或局部页面可以覆盖全局视觉档位与动效开关。
class GlassScope extends InheritedWidget {
  const GlassScope({super.key, this.level, this.animate, required super.child});

  final VisualLevel? level;
  final bool? animate;

  @override
  bool updateShouldNotify(GlassScope oldWidget) =>
      oldWidget.level != level || oldWidget.animate != animate;
}

/// 液态玻璃的全部视觉参数：透明度、模糊、圆角、高光都集中在这里。
class GlassTokens {
  const GlassTokens({
    required this.dark,
    required this.level,
    required this.animate,
  });

  final bool dark;
  final VisualLevel level;
  final bool animate;

  static const double radiusPanel = 24;
  static const double radiusCard = 18;
  static const double radiusPill = 999;
  static const double radiusSheet = 28;

  static GlassTokens of(BuildContext context) {
    final scope = context.dependOnInheritedWidgetOfExactType<GlassScope>();
    final media = MediaQuery.maybeOf(context);
    final reduceMotion = media?.disableAnimations ?? false;
    final highContrast = media?.highContrast ?? false;
    var resolved = scope?.level ?? AppSettings.instance.visualLevel;
    // 系统开启“减少动态效果”或“高对比度”时，不再模糊玻璃，直接回到实色档，
    // 保证可读性和性能（精简档已移除）。
    if ((reduceMotion || highContrast) && resolved == VisualLevel.full) {
      resolved = VisualLevel.off;
    }
    final wantsAnimation =
        scope?.animate ?? AppSettings.instance.backgroundAnimation;
    return GlassTokens(
      dark: Theme.of(context).brightness == Brightness.dark,
      level: resolved,
      animate: wantsAnimation &&
          !reduceMotion &&
          resolved == VisualLevel.full,
    );
  }

  AppPalette get palette => dark ? darkPalette : lightPalette;

  /// 关闭档回退到原来的实色主题。
  bool get enabled => level != VisualLevel.off;
  bool get blurEnabled => level == VisualLevel.full;

  double get blurSigma => dark ? 20 : 16;
  double get sheetSigma => dark ? 30 : 24;

  Color get text =>
      enabled ? (dark ? const Color(0xFFF2F4FA) : const Color(0xFF1B2030)) : palette.text;
  Color get textMuted => text.withValues(alpha: 0.6);

  /// 面板填充：顶部略亮，向下轻微变淡。
  ///
  /// 暗色刻意压低到 8.5% / 4.5%：再高就会在深底上叠成均匀中灰，
  /// 顶栏、卡片、弹层全是一个亮度，玻璃反而失去层次。
  Color get panelTop => dark
      ? Colors.white.withValues(alpha: 0.085)
      : Colors.white.withValues(alpha: 0.72);
  Color get panelBottom => dark
      ? Colors.white.withValues(alpha: 0.045)
      : Colors.white.withValues(alpha: 0.50);

  /// 课程卡片等模拟玻璃（不真模糊）的半透明底。
  Color get cardTop => dark
      ? Colors.white.withValues(alpha: 0.13)
      : Colors.white.withValues(alpha: 0.42);
  Color get cardBottom => dark
      ? Colors.white.withValues(alpha: 0.05)
      : Colors.white.withValues(alpha: 0.24);

  /// 亮色背景接近纯白，边框改用冷灰而不是白色，否则轮廓会消失。
  Color get borderTop => dark
      ? Colors.white.withValues(alpha: 0.20)
      : const Color(0xFF7C8AA6).withValues(alpha: 0.30);
  Color get borderBottom => dark
      ? Colors.white.withValues(alpha: 0.04)
      : const Color(0xFF7C8AA6).withValues(alpha: 0.14);

  /// 顶部 1.5px 的内侧高光，只保留极轻的一层。
  Color get specular =>
      Colors.white.withValues(alpha: dark ? 0.26 : 0.92);

  Color get shadow =>
      Colors.black.withValues(alpha: dark ? 0.42 : 0.08);

  /// 暗色玻璃的静态光斑：给 BackdropFilter 提供可模糊的内容，
  /// 否则深色背景是一块纯色，模糊等于没做。
  Color get ambientPrimary => const Color(0xFF7C9CFF);
  Color get ambientSecondary => const Color(0xFF4CC38A);

  Color get gridLine => enabled
      ? (dark
          ? Colors.white.withValues(alpha: 0.07)
          : const Color(0xFF1B2030).withValues(alpha: 0.06))
      : palette.gridLine;

  Color get gridFill => dark
      ? Colors.white.withValues(alpha: 0.04)
      : Colors.white.withValues(alpha: 0.72);

  /// 普通玻璃按钮：暗色下是深一档的玻璃片，不再是白色胶囊。
  Color get controlFill => !enabled
      ? (dark ? palette.surfaceAlt : const Color(0xFFF1F3F8))
      : (dark
          ? Colors.white.withValues(alpha: 0.08)
          : Colors.white.withValues(alpha: 0.34));

  Color get controlBorder => !enabled
      ? palette.border
      : (dark
          ? Colors.white.withValues(alpha: 0.14)
          : Colors.white.withValues(alpha: 0.65));

  Color get todayColumn => dark
      ? palette.accent.withValues(alpha: 0.08)
      : palette.accent.withValues(alpha: 0.045);

  Color get accentSoft => enabled
      ? palette.accent.withValues(alpha: dark ? 0.22 : 0.16)
      : palette.accentSoft;

  /// 小号强调文字：偏向正文色，保证在彩底玻璃上仍有 4.5:1 以上对比度。
  Color get accentInk => enabled
      ? Color.alphaBlend(
          palette.accent.withValues(alpha: dark ? 0.45 : 0.55),
          text,
        )
      : palette.accent;

  List<BoxShadow> panelShadow({double opacity = 1}) => enabled
      ? [
          BoxShadow(
            color: shadow.withValues(alpha: shadow.a * opacity),
            blurRadius: 24,
            offset: const Offset(0, 8),
          ),
        ]
      : const [];

  Color get backgroundTop =>
      enabled ? (dark ? const Color(0xFF151A24) : const Color(0xFFFFFFFF)) : palette.bg;
  Color get backgroundBottom =>
      enabled ? (dark ? const Color(0xFF0C0F15) : const Color(0xFFF4F7FC)) : palette.bg;

  Color get backgroundBase => backgroundTop;

  /// 白色玻璃只保留轻微模糊，不再做额外饱和度增强，避免画面发花。
  ImageFilter get backdropFilter => backdropFilterAt(blurSigma);

  ImageFilter backdropFilterAt(double sigma) => ImageFilter.blur(
        sigmaX: sigma,
        sigmaY: sigma,
        tileMode: TileMode.clamp,
      );
}
