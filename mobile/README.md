# 潍坊学院课程表 · 手机版

Flutter 重写的 Android 课程表应用，复用桌面版 `parser.py / changes.py / exporter.py / fetcher.py` 的业务规则，登录态与课表缓存只保存在手机本地。

## 环境位置

| 组件 | 路径 / 版本 |
| --- | --- |
| Flutter | `E:\flutter`（3.50.3 stable，Dart 3.14.3） |
| JDK | `E:\jdk17`（Temurin 17.0.21.1） |
| Android SDK | `E:\Android\Sdk`（platform-tools、android-37.0、build-tools 37.0.0；另含 35/36） |
| Gradle 缓存 | `E:\gradle-home` |
| 用户环境变量备份 | `E:\env_backup.txt` |

已写入用户环境变量：`JAVA_HOME`、`ANDROID_HOME`、`ANDROID_SDK_ROOT`、`GRADLE_USER_HOME`，并把 `E:\flutter\bin`、`E:\jdk17\bin`、`platform-tools`、`cmdline-tools\latest\bin` 追加到 PATH（原值已备份）。

## 运行与打包

```bat
REM Windows 下 Dart AOT 无法读取中文路径：镜像到 ASCII 目录构建
REM 最省事：直接双击 build_apk.bat（自动镜像、构建并复制 APK）

cd /d E:\课程表\mobile
flutter pub get
flutter test                      REM 单测在中文路径下可以正常运行
REM 构建请用脚本，或手动镜像到 E:\wfu_build_src2 后执行 flutter build apk --release
```

`build_apk.bat` 会把源码镜像到 `E:\wfu_build_src2`（ASCII），构建完成后把 `app-release.apk` 复制回 `E:\课程表\mobile\release\wfu_timetable.apk`。源码始终以 `E:\课程表\mobile` 为准。

本地预览 UI（不需要登录，读取桌面版 `data\schedule.json` 的副本）：

```bat
flutter run --dart-define=MOCK=true
```

打包产物已复制到 `E:\课程表\mobile\release\wfu_timetable.apk`（约 54.1 MB，版本 1.2.3，minSdk 24 / targetSdk 36）。当前使用 **debug 签名**，仅用于自己安装，不能上架应用商店。上一版实色风格保留为 `release\wfu_timetable_v1_flat.apk`。

> 路径说明：工程位于含中文的 `E:\课程表`，`android/gradle.properties` 已设置 `android.overridePathCheck=true`、UTF-8 编码，并关闭 Kotlin 增量编译以规避 Windows 下的缓存写入问题。

> 兼容说明：AGP 9 不再接受 `proguard-android.txt`。工程通过 `pubspec.yaml` 的 `dependency_overrides` 指向 `third_party/flutter_inappwebview_android`（仅把该默认 ProGuard 配置改为 `proguard-android-optimize.txt`），请勿删除该目录。

## 视觉效果与性能

1.1.0 起手机版改为 iOS 26 风格的“液态玻璃”界面，业务逻辑未改动。视觉参数集中在 `lib\ui\glass\glass_tokens.dart`，页面只负责摆放。

- 两档效果（设置 → 视觉效果）：
  - **完整**：白色玻璃背景 + 实时高斯模糊，静态无动画；默认档位。
  - **关闭**：回到原来的实色主题，旧截图与旧版观感一致。
- 观感取向：亮色是干净的白色玻璃；暗色改为“墨色玻璃”——背景压到近黑并加两团静态弱光（主色 9%、青绿 5%），面板填充仅 8.5%/4.5%，靠描边、顶部高光和轮廓外的投影分层，避免整屏糊成均匀中灰。不使用流光、呼吸/脉冲等装饰动画；课程卡片沿用实色底 + 细边框 + 左侧色条，暗色下额外加同色外发光和顶部高光。悬浮表头、底部导航、下一节课卡片和底部面板使用真正的背景模糊。
- 底部导航：透明悬浮胶囊，只在按钮外保留一圈长条圆角边框，选中项用白色半透明滑块标示，不遮挡背后的内容。
- 控件：普通玻璃按钮在暗色下是深一档的玻璃片（白 8%），关闭玻璃档时改用实色 `surfaceAlt`，不会再出现白底白字的胶囊。
- 自动降级：旧版本存过“精简”档的会落到“关闭”；系统开启“移除动画”或高对比度时也会自动按“关闭”渲染。选择会持久化，可随时手动改回。
- 性能策略：每屏真正使用 `BackdropFilter` 的只有悬浮表头、底部导航、下一节课卡片和底部面板（≤6 个）；课表网格里的课程卡片、设置分组等用渐变、边框和高光“模拟玻璃”，不叠加模糊；背景与内容之间用 `RepaintBoundary` 隔离，背景不随页面滚动。
- 兼容：已启用 Android edge-to-edge，状态栏 / 手势区透明并按明暗主题切换图标颜色，内容不会被系统栏遮挡。
- 课表交互：只显示周一~周五，等宽压缩在一屏内，左侧只显示上课 / 下课时间（不再显示 1~10 的节次序号）；在课表区域左右滑动切换上一周 / 下一周，点表头“第 N 周”可直接选周，点课程卡片查看详情。
- 周末课程：不占课表列，统一列在“变动”页顶部的“周末课程”里（可点开详情）；课程日期一过就自动消失，跨天时界面每分钟自动刷新。

## 安装到手机

1. 把 `release\wfu_timetable.apk` 传到手机（数据线 / 微信文件传输均可）。
2. 在手机上打开 APK，按提示允许“安装未知应用”。
3. 安装完成后打开 App，点“登录课程表”。

## 应用内更新

- **检查**：启动后静默检查一次（每天最多一次，可在 设置 → 更新 关闭）；也可以手动点“检查更新”。
- **更新源**：本仓库的 GitHub Releases，接口为 `https://api.github.com/repos/guo060528/wfu-timetable/releases/latest`。
- **下载与安装**：APK 下载到应用缓存 `updates/`，经 `FileProvider` 交给系统安装器。首次安装会要求允许“安装未知应用”（`REQUEST_INSTALL_PACKAGES`），允许后回到 App 点“安装”即可。
- **版本比较**：`tag_name` 去掉 `v` 前缀后与 `BuildConfig` 的版本名按数字段比较；`1.2` 与 `1.2.0` 视为同一版本。

发布新版本：

1. 改 `pubspec.yaml` 的 `version`（例如 `1.2.0+3`），用 `build_apk.bat` 构建。
2. 新建 Release，tag 用 `v1.2.0`；上传 APK，资产名建议带 `universal`（有多个 APK 时优先选它）。
3. Release 正文就是 App 内展示的更新说明。

**要不要加速镜像？** 版本检查只请求几 KB 的 JSON，通常不需要；真正慢的是 APK 下载（GitHub 资产域名在国内常只有几十 KB/s 或断流）。因此默认直连、不内置任何第三方代理；需要时在 设置 → 更新 → 下载镜像 填一个前缀（例如 `https://ghfast.top/`），下载会优先走该前缀、失败再回退直连。镜像只影响下载地址，检查仍走 `api.github.com`；系统安装器会校验签名，第三方镜像无法把更新包换成别的签名版本。

## 首次登录

1. 应用内打开学校课程表 H5，用户自己完成扫码或统一身份认证，程序不接触账号密码。
2. 程序每 2 秒读取一次 `e.wfu.edu.cn` 的 Cookie（含 HttpOnly 的 `sessionid` 与父域 `.wfu.edu.cn`），并用这批 Cookie 请求 `queryUser` 与 `getNowTermWeek`。
3. 两个接口都返回 `0x000000` 才判定成功，随后关闭登录页并把 Cookie 存入系统安全存储。
4. 5 分钟未完成会自动关闭登录页。日常刷新直接用 dio 带 Cookie 请求，不再打开 WebView。

Cookie 名称为 `CTTICKET`、`APPCTTICKET`、`sessionid`、`md5`、`lang`。学号字段 `XH` 在解析时按白名单丢弃，不会进入日志、通知、缓存或 ICS。

## 后台刷新、通知与省电

- 后台刷新由 `workmanager` 执行，Android 最小周期 15 分钟；应用内可选 30 分钟 / 1 小时 / 3 小时 / 6 小时。
- 系统省电策略、厂商后台限制可能让任务晚于设定时间，甚至暂不执行，这是 Android 的正常行为。
- 建议在系统设置中：
  1. 应用信息 → 电池 → 选择“无限制 / 不优化”；
  2. 应用信息 → 通知 → 允许通知；
  3. Android 12+ 的“闹钟和提醒”权限允许，保证上课提醒准时；
  4. 在最近任务里给本应用加锁（部分国产 ROM）。
- 设置页“通知与省电设置”提供跳转引导，权限不会在启动时一次性全部申请。

变动通知标题为“课程表有变动”，正文最多 3 条，超出显示“等共 N 条”；点击通知打开 App 并跳到最早变动所在周。首次运行或学期变化只建立基线，不发通知。上课提醒默认关闭，开启后每次刷新重排，同一节课只提醒一次。

桌面小组件：长按桌面 → 小组件 → 潍坊学院课程表 → 今日课程。

## 节次时间

每节 50 分钟、课间 10 分钟：上午 08:00 / 10:10，下午 14:00 / 16:10，晚上 19:00 / 20:00。应用内 1~10 节以该固定时间表为准，接口多出的节次继续使用接口时间。

## 数据与安全

- Cookie：`flutter_secure_storage`（Android Keystore）。
- 课表缓存、基线快照、变动记录：应用私有目录的 JSON。
- 日志脱敏：Cookie 值、学号、deviceId 不写入日志/通知/ICS；设置页可清除变动日志。
- 导出 ICS：`TZID=Asia/Shanghai`、`UID=KBID+日期`、描述含教师与节次、75 字节折行，通过系统分享面板导出。

## 测试与截图

```bat
flutter test test\core_test.dart
flutter test test\screenshot_test.dart --update-goldens
flutter test test\glass_screenshot_test.dart --update-goldens   REM 玻璃风格两档 × 明暗 × 五个页面
```

- 核心逻辑与 Python 黄金数据逐条对齐：`test\golden\golden.json`（由 `tool\gen_golden.py` 只读生成）。
- 截图：`test\screenshots\light.png`、`dark.png`、`empty.png`、`today.png`、`changes.png`。
- 玻璃风格截图：`test\screenshots\glass\`，文件名 `full|off_{light|dark}_{timetable|today|changes|settings|detail}.png`。

## 常见问题

**登录后仍提示失效？**
先退出登录再重新登录；确认系统时间准确。设置里可打开“登录诊断”，它只显示 Cookie 名称、HTTP 状态与接口 code，不显示 Cookie 值。

**刷新提示网络错误？**
检查是否能直接访问 `e.wfu.edu.cn`。如需代理，在设置 → 高级里打开代理并填写地址（默认 `http://127.0.0.1:10808`，仅对 App 请求生效）。

**后台不刷新 / 通知不准？**
按上面的省电白名单设置；上课提醒需要“闹钟和提醒”权限。部分 ROM 会限制后台网络，打开 App 后会立即补一次刷新。

**周次或节次不对？**
节次接口失败时会回退到桌面版默认时间表（1~10 节）；周次以 `getNowTermWeek` 返回为准。

**构建时 Gradle 下载慢？**
工程已配置阿里云 Maven 镜像，Gradle 发行版使用腾讯云镜像；仍失败时可给当前命令设置 `HTTP_PROXY/HTTPS_PROXY` 后重试。