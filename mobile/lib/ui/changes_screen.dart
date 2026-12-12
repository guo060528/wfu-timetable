import 'package:flutter/material.dart';

import '../core/models.dart';
import '../core/theme.dart';
import '../state/app_controller.dart';

class ChangesScreen extends StatelessWidget {
  const ChangesScreen({super.key, required this.controller, this.nowOverride});

  final AppController controller;
  final DateTime? nowOverride;

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: controller,
      builder: (context, _) {
        final palette = Theme.of(context).brightness == Brightness.dark ? darkPalette : lightPalette;
        final items = controller.changes.take(50).toList();
        return Column(
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(18, 10, 18, 8),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Text('变动记录', style: TextStyle(fontSize: 23, fontWeight: FontWeight.w700, color: palette.text)),
                  const Spacer(),
                  Text('最近 ${items.length} 条', style: TextStyle(fontSize: 11, color: palette.textMuted)),
                ],
              ),
            ),
            Expanded(
              child: items.isEmpty
                  ? Center(
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Icon(Icons.inbox_outlined, size: 44, color: palette.textMuted),
                          const SizedBox(height: 10),
                          Text('还没有变动记录', style: TextStyle(fontSize: 14, color: palette.text)),
                          const SizedBox(height: 4),
                          Text('课程调整后会出现在这里', style: TextStyle(fontSize: 11, color: palette.textMuted)),
                        ],
                      ),
                    )
                  : ListView.separated(
                      padding: const EdgeInsets.fromLTRB(14, 4, 14, 20),
                      itemCount: items.length,
                      separatorBuilder: (_, __) => const SizedBox(height: 8),
                      itemBuilder: (context, index) => _ChangeTile(
                        change: items[index],
                        palette: palette,
                        now: nowOverride ?? DateTime.now(),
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
  const _ChangeTile({required this.change, required this.palette, required this.now});

  final Change change;
  final AppPalette palette;
  final DateTime now;

  @override
  Widget build(BuildContext context) {
    final (label, fg, bg) = switch (change.kind) {
      'added' => ('新增', palette.success, palette.success.withValues(alpha: 0.12)),
      'removed' => ('删除', palette.danger, palette.dangerSoft),
      _ => ('修改', palette.warning, palette.warning.withValues(alpha: 0.14)),
    };
    return Container(
      padding: const EdgeInsets.fromLTRB(12, 10, 12, 10),
      decoration: BoxDecoration(
        color: palette.surface,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: palette.border),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            margin: const EdgeInsets.only(top: 1),
            padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
            decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(5)),
            child: Text(label, style: TextStyle(fontSize: 10, fontWeight: FontWeight.w600, color: fg)),
          ),
          const SizedBox(width: 9),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(change.text, style: TextStyle(fontSize: 12.5, color: palette.text, height: 1.35)),
                const SizedBox(height: 4),
                Text(
                  [
                    if (change.timestamp != null) _relative(change.timestamp!),
                    if (change.week != null) '第 ${change.week} 周起',
                  ].join(' · '),
                  style: TextStyle(fontSize: 10, color: palette.textMuted),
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