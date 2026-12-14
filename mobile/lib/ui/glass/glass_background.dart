import 'package:flutter/material.dart';

import 'glass_tokens.dart';

/// 全局玻璃背景：干净的白色（暗色为中性深灰）底，只保留一层极轻的顶部光晕。
///
/// 不再绘制彩色光斑，也没有漂移动画，画面更安静，玻璃面板只靠边框和
/// 半透明白色填充产生层次。
class GlassBackground extends StatelessWidget {
  const GlassBackground({super.key, this.child});

  final Widget? child;

  @override
  Widget build(BuildContext context) {
    final tokens = GlassTokens.of(context);
    return RepaintBoundary(
      child: CustomPaint(
        painter: _BackgroundPainter(tokens: tokens),
        child: SizedBox.expand(child: child),
      ),
    );
  }
}

class _BackgroundPainter extends CustomPainter {
  _BackgroundPainter({required this.tokens});

  final GlassTokens tokens;

  @override
  void paint(Canvas canvas, Size size) {
    final rect = Offset.zero & size;
    canvas.drawRect(
      rect,
      Paint()
        ..shader = LinearGradient(
          begin: Alignment.topCenter,
          end: Alignment.bottomCenter,
          colors: [tokens.backgroundTop, tokens.backgroundBottom],
        ).createShader(rect),
    );

    // 顶部一层柔和的白色光晕，保持一点玻璃的通透感，但不产生流动的彩光。
    final glowCenter = Offset(size.width * 0.5, -size.height * 0.18);
    final radius = size.width * 0.95;
    canvas.drawCircle(
      glowCenter,
      radius,
      Paint()
        ..shader = RadialGradient(
          colors: [
            Colors.white.withValues(alpha: tokens.dark ? 0.07 : 0.55),
            Colors.white.withValues(alpha: 0),
          ],
        ).createShader(Rect.fromCircle(center: glowCenter, radius: radius)),
    );
  }

  @override
  bool shouldRepaint(covariant _BackgroundPainter old) =>
      old.tokens.dark != tokens.dark || old.tokens.level != tokens.level;
}
