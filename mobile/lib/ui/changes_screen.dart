import 'package:flutter/material.dart';

import '../core/models.dart';
import '../state/app_controller.dart';
import 'glass/glass_button.dart';
import 'glass/glass_panel.dart';
import 'glass/glass_tokens.dart';

class ChangesScreen extends StatelessWidget {
  const ChangesScreen({super.key, required this.controller, this.nowOverride});

  final AppController controller;
  final DateTime? nowOverride;

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: controller,
      builder: (context, _) {
        final tokens = GlassTokens.of(context);
        final items = controller.changes.take(50).toList();
        return Column(
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 12, 20, 8),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Text('变动记录', style: TextStyle(fontSize: 25, fontWeight: FontWeight.w800, color: tokens.text)),
                  const Spacer(),
                  Text('最近 ${items.length} 条', style: TextStyle(fontSize: 11, color: tokens.textMuted)),
                ],
              ),
            ),
            Expanded(
              child: items.isEmpty
                  ? Center(
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Container(
                            width: 96,
                            height: 96,
                            alignment: Alignment.center,
                            decoration: BoxDecoration(
                              shape: BoxShape.circle,
                              gradient: LinearGradient(
                                begin: Alignment.topCenter,
                                end: Alignment.bottomCenter,
                                colors: [tokens.panelTop, tokens.panelBottom],
                              ),
                              border: Border.all(color: tokens.borderTop.withValues(alpha: 0.6)),
                              boxShadow: tokens.panelShadow(),
                            ),
                            child: Icon(Icons.inbox_outlined, size: 38, color: tokens.textMuted),
                          ),
                          const SizedBox(height: 14),
                          Text('还没有变动记录', style: TextStyle(fontSize: 14, color: tokens.text)),
                          const SizedBox(height: 4),
                          Text('课程调整后会出现在这里', style: TextStyle(fontSize: 11, color: tokens.textMuted)),
                        ],
                      ),
                    )
                  : ListView.separated(
                      padding: const EdgeInsets.fromLTRB(14, 4, 14, 24),
                      itemCount: items.length,
                      separatorBuilder: (_, __) => const SizedBox(height: 8),
                      itemBuilder: (context, index) => GlassEntrance(
                        index: index,
                        child: _ChangeTile(
                          change: items[index],
                          tokens: tokens,
                          now: nowOverride ?? DateTime.now(),
                        ),
                      ),
                    ),
            ),
          ],
        );
      },
    );
  }
}

class _ChangeTile extends StatelessWidget {
  const _ChangeTile({required this.change, required this.tokens, required this.now});

  final Change change;
  final GlassTokens tokens;
  final DateTime now;

  @override
  Widget build(BuildContext context) {
    final palette = tokens.palette;
    final (label, color) = switch (change.kind) {
      'added' => ('新增', palette.success),
      'removed' => ('删除', palette.danger),
      _ => ('修改', const Color(0xFF4F7CFF)),
    };
    return GlassPanel(
      radius: 16,
      blur: false,
      tint: color.withValues(alpha: tokens.enabled ? 0.07 : 0),
      padding: const EdgeInsets.fromLTRB(12, 10, 12, 10),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.only(top: 1),
            child: GlassTag(label: label, color: color),
          ),
          const SizedBox(width: 9),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(change.text, style: TextStyle(fontSize: 12.5, color: tokens.text, height: 1.35)),
                const SizedBox(height: 4),
                Text(
                  [
                    if (change.timestamp != null) _relative(change.timestamp!),
                    if (change.week != null) '第 ${change.week} 周起',
                  ].join(' · '),
                  style: TextStyle(fontSize: 10, color: tokens.textMuted),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  String _relative(DateTime ts) {
    final diff = now.difference(ts);
    if (diff.inMinutes < 1) return '刚刚';
    if (diff.inMinutes < 60) return '${diff.inMinutes} 分钟前';
    if (diff.inHours < 24) return '${diff.inHours} 小时前';
    if (diff.inDays < 7) return '${diff.inDays} 天前';
    return '${ts.month}/${ts.day} ${ts.hour.toString().padLeft(2, '0')}:${ts.minute.toString().padLeft(2, '0')}';
  }
}
