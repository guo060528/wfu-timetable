import 'package:flutter/material.dart';

import 'glass_tokens.dart';

/// 胶囊玻璃按钮。prominent 用于主操作（登录、刷新等）。
class GlassButton extends StatelessWidget {
  const GlassButton({
    super.key,
    required this.label,
    this.icon,
    this.onPressed,
    this.prominent = false,
    this.tint,
    this.dense = false,
  });

  final String label;
  final IconData? icon;
  final VoidCallback? onPressed;
  final bool prominent;
  final Color? tint;
  final bool dense;

  @override
  Widget build(BuildContext context) {
    final tokens = GlassTokens.of(context);
    final enabled = onPressed != null;
    final accent = tokens.dark
        ? tokens.palette.accent
        : const Color(0xFF3A5BD9);
    final fill = prominent
        ? accent.withValues(alpha: tokens.enabled ? 0.92 : 1)
        : (tint ?? Colors.white).withValues(
            alpha: tokens.enabled ? (tokens.dark ? 0.14 : 0.34) : 1,
          );
    final fg = prominent
        ? Colors.white
        : (tint != null ? tokens.text : tokens.text);

    final content = Row(
      mainAxisSize: MainAxisSize.min,
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        if (icon != null) ...[
          Icon(icon, size: dense ? 15 : 17, color: fg),
          const SizedBox(width: 6),
        ],
        Text(
          label,
          style: TextStyle(
            fontSize: dense ? 11.5 : 13,
            fontWeight: FontWeight.w600,
            color: fg,
          ),
        ),
      ],
    );

    final radius = BorderRadius.circular(GlassTokens.radiusPill);
    return Opacity(
      opacity: enabled ? 1 : 0.5,
      child: Material(
        color: Colors.transparent,
        borderRadius: radius,
        child: InkWell(
          onTap: onPressed,
          borderRadius: radius,
          child: Container(
            padding: EdgeInsets.symmetric(
              horizontal: dense ? 12 : 18,
              vertical: dense ? 7 : 11,
            ),
            decoration: BoxDecoration(
              color: fill,
              borderRadius: radius,
              border: Border.all(
                color: prominent
                    ? Colors.white.withValues(alpha: 0.35)
                    : tokens.enabled && !tokens.dark
                        ? Colors.white.withValues(alpha: 0.65)
                        : tokens.borderTop.withValues(alpha: 0.3),
              ),
              gradient: prominent
                  ? LinearGradient(
                      begin: Alignment.topCenter,
                      end: Alignment.bottomCenter,
                      colors: [
                        Color.alphaBlend(Colors.white.withValues(alpha: 0.18), accent),
                        accent,
                      ],
                    )
                  : null,
              boxShadow: tokens.enabled
                  ? [
                      BoxShadow(
                        color: Colors.black.withValues(alpha: 0.08),
                        blurRadius: 12,
                        offset: const Offset(0, 4),
                      ),
                    ]
                  : null,
            ),
            child: content,
          ),
        ),
      ),
    );
  }
}

class GlassIconButton extends StatelessWidget {
  const GlassIconButton({
    super.key,
    required this.icon,
    required this.onPressed,
    this.tooltip,
    this.size = 38,
    this.tint,
  });

  final IconData icon;
  final VoidCallback? onPressed;
  final String? tooltip;
  final double size;
  final Color? tint;

  @override
  Widget build(BuildContext context) {
    final tokens = GlassTokens.of(context);
    final button = Material(
      color: Colors.transparent,
      shape: const CircleBorder(),
      child: InkWell(
        customBorder: const CircleBorder(),
        onTap: onPressed,
        child: Container(
          width: size,
          height: size,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            color: (tint ?? Colors.white).withValues(
              alpha: tokens.enabled ? (tokens.dark ? 0.12 : 0.32) : 0,
            ),
            border: Border.all(
              color: tokens.enabled
                  ? Colors.white.withValues(alpha: tokens.dark ? 0.28 : 0.6)
                  : Colors.transparent,
            ),
          ),
          child: Icon(
            icon,
            size: size * 0.5,
            color: tint ?? tokens.text,
          ),
        ),
      ),
    );
    return SizedBox(
      width: size,
      height: size,
      child: tooltip == null ? button : Tooltip(message: tooltip!, child: button),
    );
  }
}

/// 变动页的彩色小胶囊（新增 / 删除 / 修改）。
class GlassTag extends StatelessWidget {
  const GlassTag({super.key, required this.label, required this.color});

  final String label;
  final Color color;

  @override
  Widget build(BuildContext context) {
    final tokens = GlassTokens.of(context);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2.5),
      decoration: BoxDecoration(
        color: color.withValues(alpha: tokens.enabled ? 0.16 : 0.12),
        borderRadius: BorderRadius.circular(GlassTokens.radiusPill),
        border: Border.all(color: color.withValues(alpha: 0.32)),
      ),
      child: Text(
        label,
        style: TextStyle(
          fontSize: 10,
          fontWeight: FontWeight.w600,
          color: color,
        ),
      ),
    );
  }
}
