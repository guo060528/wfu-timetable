"""可独立运行的预览 / gallery。

用法：
    python -m ui.demo                      # mock 数据打开主窗口
    python -m ui.demo --gallery            # 生成亮/暗/空状态截图
    python -m ui.demo --real               # 只读 data/schedule.json，不联网
    python -m ui.demo --real --gallery     # 真实数据截图
"""

from __future__ import annotations

import argparse
import io
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPixmap

import paths
from controller import load_local_schedule
from parser import (
    CoursePattern,
    Period,
    ScheduleData,
    Week,
    WeekInfo,
    build_schedule,
)

from .main_window import MainWindow
from .settings import SettingsDialog
from .theme import DARK, LIGHT, Palette, resolve_theme
from .today_popup import TodayPopup
from .widgets import make_app_pixmap, make_tray_pixmap


# ---------------------------------------------------------------------------
# mock 数据
# ---------------------------------------------------------------------------


def _periods() -> dict[int, Period]:
    times = {
        1: ("08:00", "08:50"),
        2: ("09:00", "09:50"),
        3: ("10:10", "11:00"),
        4: ("11:10", "12:00"),
        5: ("14:40", "15:30"),
        6: ("15:40", "16:30"),
        7: ("16:40", "17:30"),
        8: ("19:00", "19:50"),
        9: ("20:00", "20:50"),
        10: ("21:00", "21:50"),
    }
    return {
        index: Period(index=index, start=start, end=end)
        for index, (start, end) in times.items()
    }


def _mask(weeks: range | tuple[int, ...] | list[int]) -> str:
    active = set(weeks)
    return "".join("1" if index in active else "0" for index in range(1, 21))


def mock_schedule() -> ScheduleData:
    term_start = date(2026, 8, 31)
    weeks = tuple(
        Week(
            value=index,
            name=f"第{index}周",
            start=term_start + timedelta(days=7 * (index - 1)),
            end=term_start + timedelta(days=7 * (index - 1) + 6),
        )
        for index in range(1, 21)
    )
    week_info = WeekInfo(this_week=15, weeks=weeks)
    periods = _periods()
    patterns = [
        CoursePattern(
            kbid="MOCK101", kch="C101", title="数据结构", weekday=1,
            start_period=1, end_period=2, week_mask=_mask(range(1, 19)),
            teacher="陈老师", room="6110",
        ),
        CoursePattern(
            kbid="MOCK102", kch="C102", title="通信原理", weekday=2,
            start_period=1, end_period=2, week_mask=_mask(range(1, 19)),
            teacher="张老师", room="7110",
        ),
        CoursePattern(
            kbid="MOCK103", kch="C103", title="数字电路", weekday=2,
            start_period=3, end_period=4, week_mask=_mask(range(1, 19)),
            teacher="王老师", room="2201",
        ),
        CoursePattern(
            kbid="MOCK104", kch="C104", title="信号与系统", weekday=2,
            start_period=3, end_period=4, week_mask=_mask(range(1, 19)),
            teacher="赵老师", room="2203",
        ),
        CoursePattern(
            kbid="MOCK105", kch="C105", title="大学物理", weekday=3,
            start_period=3, end_period=4, week_mask=_mask(range(1, 17)),
            teacher="刘老师", room="3302",
        ),
        CoursePattern(
            kbid="MOCK106", kch="C106", title="马克思主义基本原理概论", weekday=4,
            start_period=1, end_period=2, week_mask=_mask(range(1, 19)),
            teacher="孙老师", room="5101",
        ),
        CoursePattern(
            kbid="MOCK107", kch="C107", title="大学英语", weekday=4,
            start_period=5, end_period=6, week_mask=_mask(range(1, 19)),
            teacher="周老师", room="4402",
        ),
        CoursePattern(
            kbid="MOCK108", kch="C108", title="体育", weekday=5,
            start_period=7, end_period=8, week_mask=_mask(range(1, 19)),
            teacher="吴老师", room="田径场",
        ),
        CoursePattern(
            kbid="MOCK109", kch="C109", title="电子实验", weekday=3,
            start_period=7, end_period=8, week_mask=_mask(range(9, 16)),
            teacher="郑老师", room="实验楼 B203",
        ),
        CoursePattern(
            kbid="MOCK110", kch="C110", title="高等数学", weekday=2,
            start_period=5, end_period=6, week_mask=_mask(range(1, 19)),
            teacher="李老师", room="3302",
        ),
        CoursePattern(
            kbid="MOCK111", kch="C111", title="程序设计课程设计", weekday=1,
            start_period=5, end_period=7, week_mask=_mask(range(1, 19)),
            teacher="何老师", room="机房 A",
        ),
    ]
    return build_schedule(
        week_info,
        periods,
        patterns,
        fallback_periods={index: (p.start, p.end) for index, p in periods.items()},
    )


# ---------------------------------------------------------------------------
# 真实数据（只读 JSON，不触发网络）
# ---------------------------------------------------------------------------


def load_real_schedule(path: str | Path | None = None) -> ScheduleData | None:
    """只读本地 JSON，不触发任何网络请求。"""
    return load_local_schedule(path)


def mock_change_records() -> list[dict]:
    base = datetime(2026, 12, 8, 9, 12)
    return [
        {
            "ts": base.isoformat(),
            "type": "modified",
            "kbid": "MOCK103",
            "title": "数字电路",
            "text": "数字电路 周二3-4节 教室 2201 → 2203",
            "week": 15,
        },
        {
            "ts": (base - timedelta(hours=2)).isoformat(),
            "type": "added",
            "kbid": "MOCK109",
            "title": "电子实验",
            "text": "新增 电子实验 周三7-8节 教室 实验楼 B203",
            "week": 16,
        },
        {
            "ts": (base - timedelta(days=1, hours=1)).isoformat(),
            "type": "removed",
            "kbid": "MOCK105",
            "title": "大学物理",
            "text": "删除 大学物理 周三3-4节",
            "week": 14,
        },
        {
            "ts": (base - timedelta(days=2)).isoformat(),
            "type": "modified",
            "kbid": "MOCK110",
            "title": "高等数学",
            "text": "高等数学 周二5-6节 教师 李老师 → 王老师",
            "week": 13,
        },
    ]


# ---------------------------------------------------------------------------
# 图标与三态预览
# ---------------------------------------------------------------------------


def export_app_icon(path: str | Path | None = None) -> Path:
    """把代码生成的应用图标写成多尺寸 assets/app.ico。"""
    target = Path(path) if path is not None else paths.APP_DIR / "assets" / "app.ico"
    target.parent.mkdir(parents=True, exist_ok=True)
    from PIL import Image

    from PySide6.QtCore import QBuffer, QIODevice

    pixmap = make_app_pixmap(LIGHT, 256)
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    pixmap.toImage().save(buffer, "PNG")
    image = Image.open(io.BytesIO(bytes(buffer.data())))
    image.save(
        target,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    return target.resolve()


def build_tray_states_image() -> QPixmap:
    pixmap = QPixmap(420, 150)
    pixmap.fill(QColor(LIGHT.bg))
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    font = QFont("Microsoft YaHei UI", 9)
    p.setFont(font)
    states = (("normal", "正常"), ("busy", "刷新中"), ("auth", "需登录"))
    for index, (state, label) in enumerate(states):
        x = 54 + index * 120
        icon = make_tray_pixmap(LIGHT, state, 64)
        p.drawPixmap(x, 28, icon)
        p.setPen(QColor(LIGHT.text))
        p.drawText(
            QRectF(x - 12, 104, 88, 24),
            Qt.AlignmentFlag.AlignCenter,
            label,
        )
    p.end()
    return pixmap


# ---------------------------------------------------------------------------
# CLI / gallery
# ---------------------------------------------------------------------------


def _parse_now(text: str | None) -> datetime | None:
    if not text:
        return None
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    raise argparse.ArgumentTypeError(f"无法解析时间：{text}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="课程表界面预览")
    parser.add_argument("--gallery", action="store_true", help="生成状态截图")
    parser.add_argument("--real", action="store_true", help="读取 data/schedule.json")
    parser.add_argument("--icon", action="store_true", help="只导出 assets/app.ico")
    parser.add_argument(
        "--theme", choices=("auto", "light", "dark"), default="auto"
    )
    parser.add_argument("--week", type=int, default=None)
    parser.add_argument("--now", default="", help="假当前时间，如 '2026-12-08 10:30'")
    return parser


def _make_app():
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QFont, QGuiApplication
    from PySide6.QtWidgets import QApplication

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    app.setApplicationName("WfuTimetable")
    app.setApplicationDisplayName("课程表")
    from .theme import pick_font_family

    font = QFont(pick_font_family())
    font.setPointSize(10)
    app.setFont(font)
    return app


def _snap(window: MainWindow, path: Path, app) -> Path:
    from PySide6.QtTest import QTest

    window.show()
    app.processEvents()
    QTest.qWait(180)
    app.processEvents()
    path.parent.mkdir(parents=True, exist_ok=True)
    window.grab().save(str(path), "PNG")
    return path.resolve()


def _grab_offscreen(widget, app) -> None:
    """不开真实窗口也能完成布局与绘制，用于截图。"""
    from PySide6.QtTest import QTest

    widget.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    widget.show()
    app.processEvents()
    QTest.qWait(80)
    app.processEvents()


def _save_widget(widget, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    widget.grab().save(str(path), "PNG")
    return path.resolve()


def run_gallery(
    data: ScheduleData,
    palette: Palette,
    week: int | None,
    now: datetime | None,
    real: bool,
) -> int:
    from PySide6.QtTest import QTest

    app = _make_app()
    out_dir = paths.DATA_DIR / "screenshots"
    fixed_now = now or (
        datetime.now().replace(microsecond=0)
        if real
        else datetime(2026, 12, 8, 10, 30)
    )
    selected = week or data.week_info.current_week() or 15

    window = MainWindow(data=data, palette=palette, week=selected, now=fixed_now)
    window.resize(1116, 756)
    window.move(-12000, -12000)
    window.set_last_updated(fixed_now - timedelta(minutes=5))

    saved: list[Path] = []
    window.set_theme(LIGHT)
    window.set_now(fixed_now)
    window.set_week(selected, animate=False)
    saved.append(_snap(window, out_dir / (("main_real_light" if real else "main_light") + ".png"), app))

    window.set_theme(DARK)
    saved.append(_snap(window, out_dir / (("main_real_dark" if real else "main_dark") + ".png"), app))

    window.set_theme(LIGHT)
    window.set_now(datetime(2027, 1, 5, 10, 0))
    empty_week = 19 if any(item.value == 19 for item in data.week_info.weeks) else max(
        item.value for item in data.week_info.weeks
    )
    window.set_week(empty_week, animate=False)
    saved.append(_snap(window, out_dir / "empty_light.png", app))

    # 今日课程浮窗（亮/暗）
    popup = TodayPopup(data, LIGHT, fixed_now)
    _grab_offscreen(popup, app)
    saved.append(_save_widget(popup, out_dir / "today_popup_light.png"))
    popup.set_palette(DARK)
    app.processEvents()
    saved.append(_save_widget(popup, out_dir / "today_popup_dark.png"))
    popup.close()

    # 变动抽屉
    window.set_theme(LIGHT)
    window.set_now(fixed_now)
    window.set_week(selected, animate=False)
    records = mock_change_records()
    window.set_change_records(records)
    window.open_changes(records)
    QTest.qWait(260)
    saved.append(_save_widget(window, out_dir / "change_drawer_light.png"))
    window.close_changes()
    QTest.qWait(220)

    # 设置对话框
    from config import Config

    dialog = SettingsDialog(Config(), LIGHT)
    _grab_offscreen(dialog, app)
    saved.append(_save_widget(dialog, out_dir / "settings_light.png"))
    dialog.close()

    # 托盘三态
    states_path = out_dir / "tray_icon_states.png"
    states_path.parent.mkdir(parents=True, exist_ok=True)
    build_tray_states_image().save(str(states_path), "PNG")
    saved.append(states_path.resolve())

    # 登录失效横幅
    window.set_theme(LIGHT)
    window.set_now(fixed_now)
    window.set_week(selected, animate=False)
    window.set_banner("auth")
    saved.append(_snap(window, out_dir / "auth_banner_light.png", app))
    window.clear_banner()

    icon_path = export_app_icon()
    window.close()
    for path in saved:
        print(path)
    print(icon_path)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        now = _parse_now(args.now)
    except argparse.ArgumentTypeError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    if args.icon:
        _make_app()
        print(export_app_icon())
        return 0

    if args.real:
        data = load_real_schedule()
        if data is None:
            print(
                f"未找到可用的真实课表：{paths.SCHEDULE_PATH}\n"
                "请先运行一次正式刷新（批次 C 会由应用落盘），或去掉 --real 使用 mock 数据。",
                file=sys.stderr,
            )
            return 2
    else:
        data = mock_schedule()

    app = _make_app()
    palette = resolve_theme(args.theme)
    week = args.week or data.week_info.current_week() or 15

    if args.gallery:
        return run_gallery(data, palette, week, now, args.real)

    window = MainWindow(data=data, palette=palette, week=week, now=now)
    window.resize(1116, 756)
    window.show_and_raise()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
