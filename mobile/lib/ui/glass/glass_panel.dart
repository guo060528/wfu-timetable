import 'package:flutter/material.dart';

import 'glass_tokens.dart';

/// 所有卡片、顶栏、底栏、弹层共用的玻璃面板。
///
/// [blur] 打开时使用真正的 BackdropFilter；列表卡片请保持 false，
/// 用半透明填充 + 渐变 + 高光模拟，避免同屏过多模糊层。
class GlassPanel extends StatelessWidget {
  const GlassPanel({
    super.key,
    required this.child,
    this.padding,
    this.margin,
    this.radius,
    this.blur = false,
    this.sigma,
    this.tint,
    this.highlight = true,
    this.filled = true,
  });

  final Widget child;
  final EdgeInsetsGeometry? padding;
  final EdgeInsetsGeometry? margin;
  final double? radius;
  final bool blur;
  final double? sigma;
  final Color? tint;
  final bool highlight;
  final bool filled;

  @override
  Widget build(BuildContext context) {
    final tokens = GlassTokens.of(context);
    final r = radius ?? (tokens.enabled ? GlassTokens.radiusCard : 12);
    final borderRadius = BorderRadius.circular(r);

    if (!tokens.enabled) {
      return Container(
        margin: margin,
        decoration: BoxDecoration(
          color: tokens.palette.surface,
          borderRadius: borderRadius,
          border: Border.all(color: tokens.palette.border),
        ),
        child: ClipRRect(
          borderRadius: borderRadius,
          child: Padding(padding: padding ?? EdgeInsets.zero, child: child),
        ),
      );
    }

    final surface = Stack(
      children: [
        if (filled)
          Positioned.fill(
            child: DecoratedBox(
              decoration: BoxDecoration(
                gradient: LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  colors: [tokens.panelTop, tokens.panelBottom],
                ),
              ),
            ),
          ),
        if (tint != null)
          Positioned.fill(
            child: DecoratedBox(
              decoration: BoxDecoration(color: tint),
            ),
          ),
        Padding(padding: padding ?? EdgeInsets.zero, child: child),
      ],
    );

    Widget body = surface;
    if (tokens.blurEnabled && blur) {
      body = BackdropFilter(
        filter: sigma == null
            ? tokens.backdropFilter
            : tokens.backdropFilterAt(sigma!),
        child: surface,
      );
    }
    body = ClipRRect(borderRadius: borderRadius, child: body);
    body = Stack(
      children: [
        body,
        Positioned.fill(
          child: IgnorePointer(
            child: CustomPaint(
              painter: _GlassEdgePainter(
                tokens: tokens,
                highlight: highlight,
                radius: r,
              ),
            ),
          ),
        ),
      ],
    );

    // 投影单独画在面板轮廓之外：直接给面板加 BoxShadow 会被 BackdropFilter
    // 模糊进面板内部，令玻璃面发暗；裁掉轮廓内的部分就能两全。
    return Container(
      margin: margin,
      child: CustomPaint(
        painter: tokens.enabled
            ? _OuterShadowPainter(tokens: tokens, radius: r)
            : null,
        child: body,
      ),
    );
  }
}

/// 只绘制在圆角轮廓之外的投影。
class _OuterShadowPainter extends CustomPainter {
  const _OuterShadowPainter({required this.tokens, required this.radius});

  final GlassTokens tokens;
  final double radius;

  @override
  void paint(Canvas canvas, Size size) {
    if (size.isEmpty) return;
    final rect = Offset.zero & size;
    final rrect = RRect.fromRectAndRadius(rect, Radius.circular(radius));
    final outside = Path.combine(
      PathOperation.difference,
      Path()..addRect(rect.inflate(48)),
      Path()..addRRect(rrect),
    );
    canvas.save();
    canvas.clipPath(outside);
    canvas.drawRRect(
      rrect.shift(const Offset(0, 6)),
      Paint()
        ..color = tokens.shadow
        ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 12),
    );
    canvas.restore();
  }

  @override
  bool shouldRepaint(covariant _OuterShadowPainter old) =>
      old.tokens.dark != tokens.dark ||
      old.tokens.level != tokens.level ||
      old.radius != radius;
}

class _GlassEdgePainter extends CustomPainter {
  _GlassEdgePainter({
    required this.tokens,
    required this.highlight,
    required this.radius,
  });

  final GlassTokens tokens;
  final bool highlight;
  final double radius;

  @override
  void paint(Canvas canvas, Size size) {
    final rect = Offset.zero & size;
    final rrect = RRect.fromRectAndRadius(
      rect.deflate(0.5),
      Radius.circular(radius),
    );
    final borderPaint = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1
      ..shader = LinearGradient(
        begin: Alignment.topLeft,
        end: Alignment.bottomRight,
        colors: [tokens.borderTop, tokens.borderBottom],
      ).createShader(rect);
    canvas.drawRRect(rrect, borderPaint);

    if (!highlight || size.width < 48) return;
    // 顶部内侧高光：只占中间 60%，两端渐隐。
    final lineRect = Rect.fromLTWH(
      size.width * 0.2,
      1.1,
      size.width * 0.6,
      1.4,
    );
    canvas.drawRect(
      lineRect,
      Paint()
        ..shader = LinearGradient(
          colors: [
            tokens.specular.withValues(alpha: 0),
            tokens.specular,
            tokens.specular.withValues(alpha: 0),
          ],
          stops: const [0, 0.5, 1],
        ).createShader(lineRect),
    );
  }

  @override
  bool shouldRepaint(covariant _GlassEdgePainter old) =>
      old.tokens.dark != tokens.dark ||
      old.tokens.level != tokens.level ||
      old.highlight != highlight;
}

/// 列表项错峰淡入：每项延迟 30ms，最多 8 项。
class GlassEntrance extends StatelessWidget {
  const GlassEntrance({super.key, required this.index, required this.child});

  final int index;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    final step = index.clamp(0, 7) * 0.03;
    final total = 0.24 + step;
    return TweenAnimationBuilder<double>(
      tween: Tween(begin: 0, end: 1),
      duration: Duration(milliseconds: (total * 1000).round()),
      curve: Interval(step / total, 1, curve: Curves.easeOutCubic),
      builder: (context, value, child) => Opacity(
        opacity: 0.15 + 0.85 * value,
        child: Transform.translate(
          offset: Offset(0, (1 - value) * 8),
          child: child,
        ),
      ),
      child: child,
    );
  }
}

/// 从下方弹出的玻璃面板（日程详情、周次选择）。
Future<T?> showGlassSheet<T>({
  required BuildContext context,
  required WidgetBuilder builder,
  bool isScrollControlled = false,
  bool dismissible = true,
}) {
  final dark = Theme.of(context).brightness == Brightness.dark;
  return showModalBottomSheet<T>(
    context: context,
    isScrollControlled: isScrollControlled,
    isDismissible: dismissible,
    enableDrag: dismissible,
    backgroundColor: Colors.transparent,
    barrierColor: Colors.black.withValues(alpha: dark ? 0.28 : 0.12),
    sheetAnimationStyle: const AnimationStyle(
      duration: Duration(milliseconds: 280),
      reverseDuration: Duration(milliseconds: 180),
    ),
    builder: (context) => GlassSheetFrame(child: builder(context)),
  );
}

class GlassSheetFrame extends StatelessWidget {
  const GlassSheetFrame({super.key, required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    final tokens = GlassTokens.of(context);
    final bottomInset = MediaQuery.viewPaddingOf(context).bottom;
    return Padding(
      padding: EdgeInsets.fromLTRB(10, 0, 10, 10 + bottomInset * 0.4),
      child: ConstrainedBox(
        constraints: BoxConstraints(
          maxHeight: MediaQuery.sizeOf(context).height * 0.86,
        ),
        child: GlassPanel(
          radius: GlassTokens.radiusSheet,
          blur: true,
          sigma: tokens.sheetSigma,
          // 暗色弹层压一层很薄的深色，避免模糊后的内容把面板顶成浅灰板；
          // 亮色保持原来的白色提亮。
          tint: tokens.dark
              ? Colors.black.withValues(alpha: 0.30)
              : Colors.white.withValues(alpha: 0.30),
          padding: EdgeInsets.zero,
          child: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(18, 10, 18, 18),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Center(
                  child: Container(
                    width: 42,
                    height: 5,
                    margin: const EdgeInsets.only(bottom: 12),
                    decoration: BoxDecoration(
                      color: tokens.text.withValues(alpha: 0.22),
                      borderRadius: BorderRadius.circular(3),
                    ),
                  ),
                ),
                child,
              ],
            ),
          ),
        ),
      ),
    );
  }
}
