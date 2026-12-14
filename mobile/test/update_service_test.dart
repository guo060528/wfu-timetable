import 'package:flutter_test/flutter_test.dart';
import 'package:wfu_timetable/services/update_service.dart';

void main() {
  group('版本比较', () {
    test('去掉 v 前缀与构建号', () {
      expect(normalizeVersion('v1.2.3'), '1.2.3');
      expect(normalizeVersion('V2.0'), '2.0');
      expect(normalizeVersion('1.2.3+4'), '1.2.3');
      expect(normalizeVersion('v1.2.3-beta.1'), '1.2.3');
      expect(normalizeVersion(' 1.0 '), '1.0');
    });

    test('按数字段比较，缺失段补 0', () {
      expect(compareVersions('1.2.0', '1.1.9'), greaterThan(0));
      expect(compareVersions('1.2', '1.2.0'), 0);
      expect(compareVersions('0.9', '1.0'), lessThan(0));
      expect(compareVersions('1.10.0', '1.9.9'), greaterThan(0));
      expect(compareVersions('v2.0.1', '2.0.0'), greaterThan(0));
    });

    test('isNewer 忽略非数字后缀', () {
      expect(isNewer('1.1.1', '1.1.0'), isTrue);
      expect(isNewer('1.1.0', '1.1.0'), isFalse);
      expect(isNewer('1.1.0', '1.2.0'), isFalse);
    });
  });

  group('Release 解析', () {
    Map<String, dynamic> release({
      String tag = 'v1.2.0',
      List<Map<String, dynamic>>? assets,
    }) {
      return {
        'tag_name': tag,
        'body': '更新说明',
        'published_at': '2026-12-01T10:00:00Z',
        'html_url': 'https://github.com/guo060528/wfu-timetable/releases/tag/v1.2.0',
        'assets': assets ??
            [
              {
                'name': 'app-arm64-v8a-release.apk',
                'browser_download_url': 'https://example.com/arm64.apk',
                'size': 100,
              },
              {
                'name': 'app-universal-release.apk',
                'browser_download_url': 'https://example.com/universal.apk',
                'size': 200,
              },
              {
                'name': 'notes.txt',
                'browser_download_url': 'https://example.com/notes.txt',
                'size': 10,
              },
            ],
      };
    }

    test('优先选择 universal APK，忽略非 APK 资产', () {
      final info = UpdateInfo.fromRelease(release());
      expect(info, isNotNull);
      expect(info!.version, '1.2.0');
      expect(info.apkName, 'app-universal-release.apk');
      expect(info.apkUrl, 'https://example.com/universal.apk');
      expect(info.size, 200);
      expect(info.notes, '更新说明');
    });

    test('只有一个 APK 时直接使用', () {
      final info = UpdateInfo.fromRelease(
        release(assets: [
          {
            'name': 'wfu.apk',
            'browser_download_url': 'https://example.com/wfu.apk',
            'size': 300,
          },
        ]),
      );
      expect(info!.apkName, 'wfu.apk');
    });

    test('没有 APK 或 tag 为空时返回 null', () {
      expect(
        UpdateInfo.fromRelease(release(assets: [
          {
            'name': 'notes.txt',
            'browser_download_url': 'https://example.com/notes.txt',
            'size': 1,
          },
        ])),
        isNull,
      );
      expect(UpdateInfo.fromRelease(release(tag: '')), isNull);
    });
  });

  group('下载地址候选', () {
    const direct = 'https://github.com/o/r/releases/download/v1/app.apk';

    test('未配置镜像时只走直连', () {
      expect(downloadCandidates(direct, ''), [direct]);
      expect(downloadCandidates(direct, '   '), [direct]);
    });

    test('配置镜像后镜像优先、直连兜底', () {
      expect(downloadCandidates(direct, 'https://ghfast.top'), [
        'https://ghfast.top/$direct',
        direct,
      ]);
      expect(downloadCandidates(direct, 'https://ghfast.top/'), [
        'https://ghfast.top/$direct',
        direct,
      ]);
    });
  });
}
