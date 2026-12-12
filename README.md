# 潍坊学院课程表托盘应用

定时刷新潍坊学院课程表，课程发生变化时通过系统通知提醒。托盘与界面使用 PySide6，
日常刷新用 `requests`，登录用 Playwright 复用持久化浏览器目录。

> 已完成：配置、解析、SKZC 展开、变动检测、JSON/ICS、日志脱敏、requests 抓取、
> Playwright 登录、PySide6 主窗口与课表网格、今日弹窗、变动抽屉、设置、系统托盘、
> 单实例、定时刷新、通知与上课提醒。

## 安装

要求 Python 3.11+（开发机为 3.12）。

```bat
python -m pip install -r requirements.txt
```

开发/测试另装：

```bat
python -m pip install -r requirements-dev.txt
```

`PySide6>=6.5` 是硬性要求：主题跟随系统依赖 `QStyleHints.colorScheme()`。
默认登录内核使用系统 Edge（`browser_channel = "msedge"`），因此通常不需要执行
`playwright install chromium`。只有回退到内置 Chromium 时才需要：

```bat
python -m playwright install chromium
```

## 日常运行

```bat
python main.py
```

启动后会先读取本地 `data/schedule.json` 立即显示，再在后台刷新，不会白屏。
主窗口关闭按钮只隐藏到托盘，只有托盘菜单的“退出”才会结束进程。再次运行
`python main.py` 不会启动第二个实例，而是唤起已运行的主窗口。

启动时如果没有有效 `data/session.json`，会自动打开登录窗口并显示“登录已失效”
横幅；登录成功后自动刷新一次。之后 `AUTH_REQUIRED` 每个失效周期只自动弹一次
登录窗，也可以点横幅或托盘“重新登录”手动触发。

### 界面与托盘

- **主窗口**：周一至周五固定显示，周末有课才出现；今天整列高亮，当前时间线和
  “进行中”标签随系统时间更新。点击左上角“第 N 周”或箭头选择周次，菜单顶部有
  “回到本周”；也可以用鼠标滚轮在课表上切换（上滚上一周、下滚下一周），
  键盘左右方向键同样有效。点击“变动记录”打开右侧抽屉。
- **今日弹窗**：左键单击托盘图标弹出，显示今日课程时间轴、已结束置灰、
  底部“下一节”提示和课表/刷新/设置按钮；点击外部自动关闭。
- **变动抽屉**：读取 `data/changes.log` 最近 50 条，新增/删除/修改三色标签。
  带周次的条目可点击，主窗口会跳到对应周；有变动的课程卡片右上角显示红点。
- **托盘菜单**：立即刷新、打开课表、刷新间隔（30/60/180/360 分钟）、
  主题（自动/亮/暗）、开机自启、重新登录、打开数据文件夹、退出。
- **通知**：课程变动气泡最多列 3 条，超出显示“等共 N 条”，点击打开主窗口并跳到
  最早变动所在周。首次运行或学期变化只建立基线，不会把全部课程当新增通知。
- **上课提醒**：默认关闭，在设置里开启并选择提前分钟数；同一节课只提醒一次。

## 首次登录

通常直接在应用里完成即可（启动后自动弹出登录窗口）。也可以手动运行：

```bat
python -m pip install -r requirements.txt
python -m fetcher --login
```

登录窗口出现后：

1. 程序用 **独立 profile**（`data/profile`）启动系统 Edge，打开课程表 H5 页面；
   不会读取或修改你日常 Edge 的配置，也不要求关闭正在运行的 Edge。
2. 如果页面要求扫码或统一身份认证，请**手动完成**。程序不会自动填写账号、密码、
   验证码，也不会点击登录按钮。
3. 程序每 2 秒轮询一次 `queryUser`。检测到有效 Cookie 后自动关闭窗口，保存到
   `data/session.json`，之后刷新只走 `requests`。
4. 默认 5 分钟未完成会**自动关闭窗口**并返回 `TIMEOUT: 登录超时…`。可修改
   `config.json` 的 `login_timeout_seconds`，然后重新运行 `--login`。
5. 如果登录成功后仍有问题，先检查登录窗口是否被关闭得太早；程序只在
   `queryUser` 确认成功后才关闭。

已登录时可直接探测接口：

```bat
python -m fetcher --probe
```

探测只输出脱敏统计（周次数量、节次数量、`week=0` 与当前周的条数/KBID 数量、
字段是否存在、掩码长度等），不打印 Cookie、学号、课程标题或完整响应。

### 登录成功是怎么判定的

1. **主路径**：登录页所在的 Playwright context 直接用 `context.request` 发
   `queryUser`，共享浏览器的 Cookie 与 UA，不再自己拼 requests。
2. 请求会优先使用**浏览器当前实际发出的 `deviceId`**（在登录页网络请求里观察得到，
   只记录是否匹配，不写日志），而不是只依赖 `config.json` 里上次抓包的值；没有观察到
   时才回退到 `session.json` / `config.json` 的值。
3. `queryUser` 不再只认 `code == "0x000000"`：同时接受常见成功码、非空 `data`、
   明确的成功 msg。
4. **备用条件**：页面停留在课程表 H5 路由、`CTTICKET`/`APPCTTICKET`/`sessionid`
   三个 Cookie 都在、且用同一 context 请求 `getNowTermWeek` 返回
   `code == "0x000000"`。两者满足其一即判定登录成功。
5. 判定成功后，再用 `requests`（`trust_env=False`，Cookie 按域名/路径恢复，并使用
   同一个浏览器 `deviceId`）请求一次 `getNowTermWeek`；只有这一步也成功才写
   `data/session.json`。失败会写明是 Cookie 缺失、Cookie 域名/路径不匹配、登录态问题，
   还是参数/响应问题。登录成功时，`session.json` 会一并记下这个 `deviceId`，之后
   requests 刷新优先使用它。

注意：学校登录 Cookie 可能是**会话 Cookie**，浏览器关闭后会消失。因此程序检测到
成功会立即保存；如果验证失败并关闭了窗口，通常需要重新登录一次。

### 登录诊断

```bat
python -m fetcher --login --debug
```

每 2 秒输出一行脱敏诊断，同时写入 `data/app.log`：

- 当前页面 URL 的 host + path（不含 query/hash）
- context 里的 Cookie 名称、总数；wfu 域名下的名称；缺失的必需 Cookie；必需 Cookie 的
  域名/path/HttpOnly/Secure/expires 标记（不含值）
- 浏览器自己发出的接口请求：`rid`、方法、参数名列表、`deviceId` 是否与配置一致
  （不记录参数值）
- `queryUser` 的 HTTP 状态、`code`、脱敏后的 `msg`、响应长度、`data` 结构
  （只列字段名/列表长度，不含值）、请求携带的 Cookie 名称
- 备用 `getNowTermWeek` 的状态与 `code`
- 最终的 `page_on_schedule / required_cookies / query_user / now_week` 判定结果
- requests 复核的阶段、发送的 Cookie 名称和失败原因

诊断只输出名称和状态，不输出 Cookie 值、学号或完整响应。把这段输出贴出来即可定位
是 Cookie 没拿到、域名/路径不匹配，还是 queryUser 参数/成功码问题。

其他命令：

```bat
python -m fetcher --refresh          REM 用已保存登录态刷新一次
python -m fetcher --headless-login   REM 用 data/profile 无头刷新 Cookie
python -m fetcher --check-browser    REM 只检查 msedge / chromium 能否启动
```

## 抓取状态（UI 只依赖这个枚举）

`fetcher.FetchStatus` 只有四个值：

| 状态 | 含义 | UI 建议 |
|---|---|---|
| `OK` | 三个接口成功，已解析并展开 | 正常显示数据 |
| `AUTH_REQUIRED` | 没有 Cookie、Cookie 过期、401/403、被重定向到登录页 | 显示“需要登录”横幅，触发重新登录 |
| `NETWORK_ERROR` | 超时、连接失败、5xx | 显示上次数据 + “网络异常” |
| `BAD_RESPONSE` | 200 但 JSON 损坏、结构变化、非鉴权 4xx | 显示上次数据 + “接口异常”，写日志 |

`refresh_with_recovery()` 会把“无头刷新失败 + 可见登录超时”统一映射为
`AUTH_REQUIRED`，消息为“登录超时”。UI 不需要判断响应内容。

登录流程本身另有 `LoginStatus`（`SUCCESS / TIMEOUT / CANCELLED / FAILED /
BROWSER_ERROR`），只用于登录窗口的返回值，不参与数据状态判断。

## 浏览器启动失败排查

先跑：

```bat
python -m fetcher --check-browser
```

- 输出 `SUCCESS: 浏览器启动成功：msedge`：Edge 正常，直接 `--login`。
- 输出 `BROWSER_ERROR`：按提示逐项检查：
  1. 确认已安装 Microsoft Edge（Win11 默认自带）。可检查
     `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe` 是否存在。
  2. 确认 Playwright Python 包已安装：
     `python -m playwright --version`。
  3. 如果公司策略/安全软件阻止用独立 profile 启动 Edge，改用内置 Chromium：
     ```bat
     python -m playwright install chromium
     ```
     然后把 `config.json` 的 `browser_channel` 改为 `"chromium"`，再跑
     `--check-browser`。
  4. 查看 `data/app.log` 中已脱敏的启动错误；日志不会包含 Cookie。
- 不需要关闭正在运行的日常 Edge；程序用的是 `data/profile`，与日常配置隔离。
- `--check-browser` 使用无头模式，只验证可启动性，不进行登录。

## 配置项（config.json）

| 键 | 默认值 | 说明 |
|---|---|---|
| `refresh_interval_minutes` | `60` | 刷新间隔，托盘菜单提供 30/60/180/360 分钟 |
| `use_proxy` | `false` | 访问学校接口是否走代理 |
| `proxy_url` | `http://127.0.0.1:10808` | 代理地址；`use_proxy=false` 时忽略 |
| `request_timeout` | `{"connect": 8, "read": 20}` | 连接/读取超时（秒） |
| `max_retries` | `1` | 网络错误重试次数（登录失效不重试） |
| `period_times` | 1~10 节时间表 | 节次接口失败时的回退时间 |
| `theme` | `auto` | `auto` / `light` / `dark` |
| `autostart` | `false` | 开机自启 |
| `reminder_enabled` | `false` | 上课前提醒开关 |
| `reminder_minutes` | `10` | 提前几分钟提醒 |
| `browser_channel` | `msedge` | 登录浏览器内核，回退 `chromium` |
| `auto_open_login` | `true` | 登录失效时自动弹登录窗口（每个失效周期只弹一次） |
| `login_timeout_seconds` | `300` | 登录窗口最长等待秒数，超时自动关闭并返回 TIMEOUT |
| `device_id` | 抓包值 | 学校接口公共表单参数，不是账号凭证 |

配置文件损坏时会回退默认值并在日志里记一条警告，不会导致程序无法启动。

## 数据目录

| 路径 | 内容 |
|---|---|
| `data/session.json` | 登录 Cookie 和浏览器当前 `deviceId`（公共表单参数，仅本机） |
| `data/profile/` | Playwright 持久化浏览器目录（仅本机） |
| `data/schedule.json` | 展开后的课程实例，不含学号 |
| `data/snapshot.json` | 脱敏周模板、周次表、节次表，用于变动比对 |
| `data/schedule.ics` | 可导入日历的事件，UID = KBID + 日期 |
| `data/changes.log` | 变动记录，JSONL，每行一条 |
| `data/app.log` | 轮转日志（1MB × 3），已脱敏 |

## 安全说明（重要）

- **`data/session.json` 目前是明文保存的 Cookie**。任何能读取该文件的人都能在 Cookie
  有效期内冒用你的登录态。请勿把 `data/` 目录、截图或日志发给他人，也不要提交到
  代码仓库。共用电脑上建议用系统账户权限保护该目录。
- Cookie、学号 `XH`、`deviceId` 不会写入代码、日志、通知、ICS 或 README 示例；
  解析层只按白名单读取字段，学号在进入内存模型前就被丢弃。`deviceId` 只以明文存在
  `config.json` 和本机 `session.json` 中，用于公共表单参数，不是账号凭证。
- 日志用统一脱敏器处理 `CTTICKET`、`APPCTTICKET`、`sessionid`、`deviceId`、`XH`
  以及 `Cookie`/`Authorization` 头。
- 后续可选：用 Windows DPAPI（`CryptProtectData`，绑定当前用户）加密
  `session.json`。当前版本不做，避免调试和跨环境测试复杂化。

## 界面预览

不需要登录即可查看界面（截图写入 `data/screenshots/`）：

```bat
python -m ui.demo --gallery          REM mock 数据，亮/暗/空状态/弹窗/抽屉/设置/托盘
python -m ui.demo --real --gallery   REM 只读 data/schedule.json，不联网
python -m ui.demo --icon             REM 重新生成 assets/app.ico
```

## 运行测试

```bat
python -m pytest -q
```

测试全部使用 mock 数据，学号一律为 `XXX`，不访问学校接口。当前共 116 项测试，
覆盖 SKZC 展开、日期、变动、ICS、日志脱敏、配置、fetcher 的鉴权/超时/坏 JSON/
`text/html` 包裹 JSON/节次回退/登录轮询，以及“queryUser 失败但 getNowTermWeek
成功”的备用登录分支、requests 复核失败不落盘、debug 日志不泄露 Cookie 值；
新增纯布局、刷新流水线（成功/登录失效/网络错误/互斥/首次基线）、变动通知文案、
自启命令构造、上课提醒与“下一节”文案等测试。

无窗口冒烟测试（mock fetcher，QT_QPA_PLATFORM=offscreen）：

```bat
python tests/smoke_main.py
```

## 打包

正式分发默认使用 `--onedir`（启动快、体积可控）：

```bat
python -m PyInstaller --noconfirm --clean --onedir --windowed ^
  --name WfuTimetable ^
  --icon assets\app.ico ^
  --add-data "assets;assets" ^
  --exclude-module PySide6.QtWebEngineCore ^
  --exclude-module PySide6.QtWebEngineWidgets ^
  --exclude-module PySide6.QtWebEngineQuick ^
  --exclude-module PySide6.QtWebChannel ^
  --exclude-module PySide6.QtWebSockets ^
  main.py
```

产物：`dist\WfuTimetable\WfuTimetable.exe`，整个目录约 246 MB。
`--onefile` 作为可选，把上面的 `--onedir` 换成 `--onefile` 即可，体积相近但
每次启动会先解压，速度更慢。

打包说明：

- `data/` 和 `config.json` 放在 **exe 同目录**，不要放进 PyInstaller 的
  `_MEIPASS` 临时目录，否则登录态和课表会在每次启动时丢失。
- Playwright 默认调用系统 Edge，**不打包浏览器本体**；但 Playwright 的
  Node driver（`node.exe`）会随包，登录功能不依赖用户额外安装 Node。
- 已排除 QtWebEngine，主窗口与托盘只用 QtWidgets。`assets/app.ico` 通过
  `--add-data` 一并放入。
- 开发态自启写 `pythonw.exe main.py`，打包态自动写 exe 路径，不需要改配置。
- 首次运行：双击 `dist\WfuTimetable\WfuTimetable.exe`，按提示完成登录。

## 目录结构

```
main.py              应用入口：单实例、托盘、定时器、登录与通知
controller.py        刷新流水线、QThread worker、本地课表读取
notifier.py          变动/提醒通知文案与气泡
reminder.py          “下一节”、上课提醒的纯函数
autostart.py         开机自启命令构造与注册表读写
config.py            配置读写与校验
paths.py             路径与原子写入
parser.py            接口解析、SKZC 展开、日期计算
fetcher.py           requests 抓取、状态枚举、Playwright 登录
changes.py           KBID 变动检测与文案
exporter.py          schedule.json / snapshot.json / schedule.ics / changes.log
logging_setup.py     日志轮转与脱敏
ui/                  PySide6 界面（主题、布局、网格、主窗口、弹窗、抽屉、设置、托盘）
tests/               单元测试（mock）与 offscreen 冒烟脚本
assets/app.ico       代码生成的多尺寸应用图标
```
