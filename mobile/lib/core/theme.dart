/// 配色与课程取色，来源 ui/theme.py。
library;

import 'dart:convert';

import 'package:crypto/crypto.dart';
import 'package:flutter/material.dart';

class AppPalette {
  const AppPalette({
    required this.name,
    required this.bg,
    required this.surface,
    required this.surfaceAlt,
    required this.hover,
    required this.text,
    required this.textMuted,
    required this.border,
    required this.gridLine,
    required this.accent,
    required this.accentSoft,
    required this.accentText,
    required this.danger,
    required this.dangerSoft,
    required this.success,
    required this.warning,
    required this.shadow,
  });

  final String name;
  final Color bg;
  final Color surface;
  final Color surfaceAlt;
  final Color hover;
  final Color text;
  final Color textMuted;
  final Color border;
  final Color gridLine;
  final Color accent;
  final Color accentSoft;
  final Color accentText;
  final Color danger;
  final Color dangerSoft;
  final Color success;
  final Color warning;
  final Color shadow;

  bool get isDark => name == 'dark';
}

const AppPalette lightPalette = AppPalette(
  name: 'light',
  bg: Color(0xFFF5F6FA),
  surface: Color(0xFFFFFFFF),
  surfaceAlt: Color(0xFFEEF0F5),
  hover: Color(0xFFF2F4F9),
  text: Color(0xFF1F2430),
  textMuted: Color(0xFF6B7280),
  border: Color(0xFFE8EAF0),
  gridLine: Color(0xFFEDEFF5),
  accent: Color(0xFF4F7CFF),
  accentSoft: Color(0xFFEDF2FF),
  accentText: Color(0xFFFFFFFF),
  danger: Color(0xFFE5484D),
  dangerSoft: Color(0xFFFDECEC),
  success: Color(0xFF2F9E68),
  warning: Color(0xFFD98A1C),
  shadow: Color(0xFF1F2430),
);

const AppPalette darkPalette = AppPalette(
  name: 'dark',
  bg: Color(0xFF14161C),
  surface: Color(0xFF1E212B),
  surfaceAlt: Color(0xFF262A36),
  hover: Color(0xFF2A2F3D),
  text: Color(0xFFE6E8EF),
  textMuted: Color(0xFF9AA1B2),
  border: Color(0xFF2A2E3A),
  gridLine: Color(0xFF262A36),
  accent: Color(0xFF7C9CFF),
  accentSoft: Color(0xFF232B42),
  accentText: Color(0xFF14161C),
  danger: Color(0xFFFF6B6B),
  dangerSoft: Color(0xFF3A2024),
  success: Color(0xFF4CC38A),
  warning: Color(0xFFF0B37E),
  shadow: Color(0xFF000000),
);

const List<(Color, Color)> courseLight = [
  (Color(0xFFEAF1FF), Color(0xFF2F5BB7)),
  (Color(0xFFE4F6F7), Color(0xFF1F7A80)),
  (Color(0xFFE7F6ED), Color(0xFF25734A)),
  (Color(0xFFF1F7E2), Color(0xFF5B7320)),
  (Color(0xFFFFF2E5), Color(0xFFA65A1E)),
  (Color(0xFFFDECEC), Color(0xFFB03A3A)),
  (Color(0xFFFDECF4), Color(0xFFB04472)),
  (Color(0xFFF1ECFB), Color(0xFF6B4CA8)),
  (Color(0xFFECEEFB), Color(0xFF4453A8)),
  (Color(0xFFEEF1F6), Color(0xFF4C5A6E)),
];

const List<(Color, Color)> courseDark = [
  (Color(0xFF223050), Color(0xFF9DB8FF)),
  (Color(0xFF1A3B42), Color(0xFF7FD4DA)),
  (Color(0xFF1B4030), Color(0xFF7FD3A4)),
  (Color(0xFF333F1C), Color(0xFFBCD77A)),
  (Color(0xFF44301A), Color(0xFFF0B37E)),
  (Color(0xFF432428), Color(0xFFF08A8A)),
  (Color(0xFF432330), Color(0xFFF09AC0)),
  (Color(0xFF332A48), Color(0xFFC3A8F0)),
  (Color(0xFF283153), Color(0xFFA3B0F5)),
  (Color(0xFF2C3240), Color(0xFFAEB9C9)),
];

int courseIndex(String title) {
  final normalized = (title.trim().isEmpty ? '未命名课程' : title.trim()).toLowerCase();
  final digest = md5.convert(utf8.encode(normalized)).bytes;
  return digest[0] % courseLight.length;
}

(Color, Color) courseColors(String title, {bool dark = false}) {
  final palette = dark ? courseDark : courseLight;
  return palette[courseIndex(title)];
}

/// 玻璃版课程取色：同一色相输出填充 / 描边 / 文字色。
class GlassCourseColors {
  const GlassCourseColors({
    required this.fill,
    required this.fillTop,
    required this.border,
    required this.ink,
    required this.accent,
  });

  final Color fill;
  final Color fillTop;
  final Color border;
  final Color ink;
  final Color accent;
}

GlassCourseColors courseGlassColors(
  String title, {
  required bool dark,
  bool glass = true,
}) {
  final (solidFill, hue) = courseColors(title, dark: dark);
  if (!glass) {
    return GlassCourseColors(
      fill: solidFill,
      fillTop: solidFill,
      border: hue.withValues(alpha: dark ? 0.42 : 0.2),
      ink: hue,
      accent: hue,
    );
  }
  // 玻璃版的底色直接用不透明的浅色实底：与“关闭”档保持同样亮度，
  // 同时避免课表格线从半透明卡片里透出来形成一条暗线。
  // 质感交给同一色系的描边、顶部白色高光和左侧色条来表现。
  return GlassCourseColors(
    fill: solidFill,
    fillTop: Colors.white.withValues(alpha: dark ? 0.10 : 0.34),
    border: hue.withValues(alpha: dark ? 0.45 : 0.22),
    ink: hue,
    accent: hue,
  );
}

ThemeData buildTheme(AppPalette p) {
  final scheme = ColorScheme.fromSeed(
    seedColor: p.accent,
    brightness: p.isDark ? Brightness.dark : Brightness.light,
    surface: p.surface,
  ).copyWith(
    primary: p.accent,
    onPrimary: p.accentText,
    error: p.danger,
    surfaceContainerHighest: p.surfaceAlt,
    outline: p.border,
  );
  return ThemeData(
    useMaterial3: true,
    brightness: p.isDark ? Brightness.dark : Brightness.light,
    colorScheme: scheme,
    scaffoldBackgroundColor: p.bg,
    canvasColor: p.bg,
    dividerColor: p.border,
    fontFamily: 'Microsoft YaHei',
    fontFamilyFallback: const ['Microsoft YaHei', 'Noto Sans SC', 'sans-serif'],
    appBarTheme: AppBarTheme(
      backgroundColor: p.bg,
      foregroundColor: p.text,
      elevation: 0,
      surfaceTintColor: Colors.transparent,
    ),
    bottomNavigationBarTheme: BottomNavigationBarThemeData(
      backgroundColor: p.surface,
      selectedItemColor: p.accent,
      unselectedItemColor: p.textMuted,
      type: BottomNavigationBarType.fixed,
    ),
    bottomSheetTheme: BottomSheetThemeData(
      backgroundColor: p.surface,
      modalBackgroundColor: p.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(18)),
      ),
    ),
    snackBarTheme: SnackBarThemeData(
      backgroundColor: p.surfaceAlt,
      contentTextStyle: TextStyle(color: p.text),
      behavior: SnackBarBehavior.floating,
    ),
    switchTheme: SwitchThemeData(
      thumbColor: WidgetStateProperty.resolveWith(
        (states) => states.contains(WidgetState.selected)
            ? Colors.white
            : Colors.white.withValues(alpha: p.isDark ? 0.82 : 0.92),
      ),
      trackColor: WidgetStateProperty.resolveWith(
        (states) => states.contains(WidgetState.selected)
            ? p.accent.withValues(alpha: p.isDark ? 0.55 : 0.45)
            : p.surfaceAlt.withValues(alpha: p.isDark ? 0.9 : 0.75),
      ),
      trackOutlineColor: WidgetStateProperty.all(
        Colors.white.withValues(alpha: p.isDark ? 0.18 : 0.5),
      ),
    ),
    dialogTheme: DialogThemeData(
      backgroundColor: p.surface.withValues(alpha: p.isDark ? 0.96 : 0.98),
      surfaceTintColor: Colors.transparent,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(24)),
    ),
    dividerTheme: DividerThemeData(color: p.border, thickness: 1),
  );
}