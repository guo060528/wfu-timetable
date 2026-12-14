import 'package:flutter/material.dart';

import 'glass_panel.dart';
import 'glass_tokens.dart';

class GlassNavItem {
  const GlassNavItem({
    required this.icon,
    required this.selectedIcon,
    required this.label,
  });

  final IconData icon;
  final IconData selectedIcon;
  final String label;
}

/// 悬浮玻璃胶囊底部导航：只保留一圈长条圆角边框和按钮，内部几乎透明。
class GlassNavBar extends StatelessWidget {
  const GlassNavBar({
    super.key,
    required this.index,
    required this.items,
    required this.onSelected,
  });

  final int index;
  final List<GlassNavItem> items;
  final ValueChanged<int> onSelected;

  @override
  Widget build(BuildContext context) {
    final tokens = GlassTokens.of(context);
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
      child: SafeArea(
        top: false,
        child: GlassPanel(
          blur: true,
          filled: false,
          radius: GlassTokens.radiusPill,
          tint: Colors.white.withValues(alpha: tokens.dark ? 0.05 : 0.14),
          padding: const EdgeInsets.all(6),
          child: SizedBox(
            height: 54,
            child: LayoutBuilder(
              builder: (context, constraints) {
                final width = constraints.maxWidth / items.length;
                // 关闭玻璃档时导航是实色底，白色滑块会看不见，改用 accent 淡色。
                final selectedFill = tokens.enabled
                    ? Colors.white.withValues(alpha: tokens.dark ? 0.10 : 0.42)
                    : tokens.palette.accent.withValues(alpha: tokens.dark ? 0.22 : 0.14);
                final selectedBorder = tokens.enabled
                    ? Colors.white.withValues(alpha: tokens.dark ? 0.16 : 0.55)
                    : tokens.palette.accent.withValues(alpha: tokens.dark ? 0.40 : 0.30);
                return Stack(
                  children: [
                    AnimatedPositioned(
                      duration: const Duration(milliseconds: 250),
                      curve: Curves.easeOutCubic,
                      left: index * width,
                      top: 0,
                      bottom: 0,
                      width: width,
                      child: Container(
                        margin: const EdgeInsets.symmetric(horizontal: 3),
                        decoration: BoxDecoration(
                          borderRadius:
                              BorderRadius.circular(GlassTokens.radiusPill),
                          color: selectedFill,
                          border: Border.all(color: selectedBorder),
                        ),
                      ),
                    ),
                    Row(
                      children: [
                        for (var i = 0; i < items.length; i++)
                          Expanded(
                            child: _NavItemButton(
                              item: items[i],
                              selected: i == index,
                              tokens: tokens,
                              onTap: () => onSelected(i),
                            ),
                          ),
                      ],
                    ),
                  ],
                );
              },
            ),
          ),
        ),
      ),
    );
  }
}

class _NavItemButton extends StatelessWidget {
  const _NavItemButton({
    required this.item,
    required this.selected,
    required this.tokens,
    required this.onTap,
  });

  final GlassNavItem item;
  final bool selected;
  final GlassTokens tokens;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final color = selected ? tokens.text : tokens.textMuted;
    return Semantics(
      button: true,
      selected: selected,
      label: item.label,
      child: GestureDetector(
        behavior: HitTestBehavior.opaque,
        onTap: onTap,
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            AnimatedScale(
              scale: selected ? 1.12 : 1,
              duration: const Duration(milliseconds: 200),
              curve: Curves.easeOutCubic,
              child: Icon(
                selected ? item.selectedIcon : item.icon,
                size: 21,
                color: color,
              ),
            ),
            const SizedBox(height: 2),
            AnimatedDefaultTextStyle(
              duration: const Duration(milliseconds: 200),
              style: TextStyle(
                fontSize: 10,
                height: 1.1,
                fontWeight: selected ? FontWeight.w700 : FontWeight.w500,
                color: color,
                fontFamily: 'Microsoft YaHei',
                fontFamilyFallback: const ['Noto Sans SC', 'sans-serif'],
              ),
              child: Text(item.label),
            ),
          ],
        ),
      ),
    );
  }
}
