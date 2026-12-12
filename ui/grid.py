"""自绘课表网格。

布局全部来自 ui.layout 的纯函数；这里只负责 QPainter 绘制与鼠标交互。
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from PySide6.QtCore import Property, QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QGuiApplication,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from parser import WEEKDAY_CN, ScheduleData

from .layout import (
    PlacedCard,
    Rect,
    compute_metrics,
    current_period,
    is_ongoing,
    layout_cards,
    time_line_y,
    visible_weekdays,
)
from .theme import CARD_RADIUS, Palette, build_qss, course_colors

SECTION_BREAKS = {4, 8}


class CardTooltip(QWidget):
    """自绘圆角悬浮详情，避免 QToolTip 在 Windows 上的方角与闪烁。"""

    def __init__(self, palette: Palette) -> None:
        super().__init__(
            None,
            Qt.WindowType.ToolTip
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 12, 12, 12)
        outer.setSpacing(0)

        self._card = QFrame(self)
        self._card.setObjectName("CardTooltip")
        self._shadow = QGraphicsDropShadowEffect(self._card)
        self._shadow.setBlurRadius(18)
        self._shadow.setOffset(0, 3)
        self._shadow.setColor(QColor(0, 0, 0, 70))
        self._card.setGraphicsEffect(self._shadow)
        outer.addWidget(self._card)

        layout = QVBoxLayout(self._card)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(3)
        self._title = QLabel("", self._card)
        self._title.setObjectName("TooltipTitle")
        self._meta = QLabel("", self._card)
        self._meta.setObjectName("TooltipText")
        self._meta.setWordWrap(True)
        self._meta.setMaximumWidth(310)
        self._change = QLabel("", self._card)
        self._change.setObjectName("TooltipChange")
        self._change.setWordWrap(True)
        self._change.setMaximumWidth(310)
        layout.addWidget(self._title)
        layout.addWidget(self._meta)
        layout.addWidget(self._change)

        self.set_palette(palette)
        self.hide()

    def set_palette(self, palette: Palette) -> None:
        self.setStyleSheet(build_qss(palette))
        self._shadow.setColor(
            QColor(0, 0, 0, 110 if palette.name == "dark" else 55)
        )

    def show_card(
        self,
        title: str,
        meta_lines: list[str],
        change: str,
        global_pos: QPoint,
    ) -> None:
        self._title.setText(title)
        self._meta.setText("\n".join(line for line in meta_lines if line))
        if change:
            self._change.setText(f"变动：{change}")
            self._change.show()
        else:
            self._change.clear()
            self._change.hide()

        self.adjustSize()
        screen = QGuiApplication.screenAt(global_pos) or QGuiApplication.primaryScreen()
        if screen is None:
            self.move(global_pos + QPoint(16, 18))
            self.show()
            return
        area = screen.availableGeometry()
        width, height = self.width(), self.height()
        x = global_pos.x() + 16
        y = global_pos.y() + 18
        if x + width > area.right() - 6:
            x = global_pos.x() - width - 12
        if y + height > area.bottom() - 6:
            y = global_pos.y() - height - 12
        x = max(area.left() + 6, min(x, area.right() - width - 6))
        y = max(area.top() + 6, min(y, area.bottom() - height - 6))
        self.move(x, y)
        self.show()
        self.raise_()

    def hide_tip(self) -> None:
        self.hide()


class TimetableGrid(QWidget):
    def __init__(
        self,
        data: ScheduleData | None = None,
        week: int | None = None,
        now: datetime | None = None,
        palette: Palette | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._data = data
        self._week = week
        self._fixed_now = now
        self._palette = palette
        self._changed: dict[str, str] = {}
        self._hovered: PlacedCard | None = None
        self._tooltip: CardTooltip | None = None
        self._paint_opacity = 1.0
        self.setMouseTracking(True)
        self.setMinimumSize(720, 420)
        self.setSizePolicy(
            self.sizePolicy().horizontalPolicy(),
            self.sizePolicy().verticalPolicy(),
        )
        self._minute_timer = QTimer(self)
        self._minute_timer.setInterval(30_000)
        self._minute_timer.timeout.connect(self._on_clock_tick)
        self._minute_timer.start()

    # ---- setters ---------------------------------------------------------

    def set_data(self, data: ScheduleData | None) -> None:
        self._data = data
        if data is not None and self._week is None:
            self._week = data.week_info.current_week()
        self._hovered = None
        self._hide_tooltip()
        self.update()

    def set_week(self, week: int | None) -> None:
        self._week = week
        self._hovered = None
        self._hide_tooltip()
        self.update()

    def set_now(self, now: datetime | None) -> None:
        """注入假当前时间；传 None 恢复使用系统时间。"""
        self._fixed_now = now
        self.update()

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        if self._tooltip is not None:
            self._tooltip.set_palette(palette)
        self.update()

    def set_changed(self, changes: dict[str, str] | None) -> None:
        self._changed = dict(changes or {})
        self.update()

    def _now(self) -> datetime:
        return self._fixed_now or datetime.now()

    def _on_clock_tick(self) -> None:
        if self._fixed_now is None:
            self.update()

    def _get_paint_opacity(self) -> float:
        return self._paint_opacity

    def _set_paint_opacity(self, value: float) -> None:
        self._paint_opacity = max(0.0, min(1.0, float(value)))
        self.update()

    # 自定义属性，避免 QGraphicsOpacityEffect 与父窗口阴影叠加时出现绘制偏移
    paintOpacity = Property(float, _get_paint_opacity, _set_paint_opacity)

    # ---- helpers ---------------------------------------------------------

    def _palette_or_default(self) -> Palette:
        if self._palette is None:
            from .theme import LIGHT

            return LIGHT
        return self._palette

    def _periods(self) -> dict[int, Any]:
        if self._data is None:
            return {}
        return self._data.periods

    def _current_week(self) -> int | None:
        if self._data is None:
            return None
        return self._data.week_info.current_week(self._now().date())

    def _week_start(self) -> date | None:
        if self._data is None or self._week is None:
            return None
        info = self._data.week_info.by_value().get(self._week)
        return info.start if info else None

    def _today_visible(self) -> tuple[bool, int | None]:
        start = self._week_start()
        if start is None:
            return False, None
        today = self._now().date()
        end = start + timedelta(days=6)
        if start <= today <= end:
            return True, today.isoweekday()
        return False, None

    def _cards(self) -> tuple[tuple[int, ...], Any, tuple[PlacedCard, ...]]:
        palette = self._palette_or_default()
        del palette
        data = self._data
        week = self._week
        if data is None or week is None:
            return (), None, ()
        instances = [item for item in data.instances if item.week == week]
        today_visible, today_weekday = self._today_visible()
        weekdays = visible_weekdays(instances, today_weekday if today_visible else None)
        metrics = compute_metrics(
            float(self.width()),
            float(self.height()),
            weekdays,
            max(1, len(data.periods)),
        )
        cards = layout_cards(instances, weekdays, metrics)
        return weekdays, metrics, cards

    # ---- painting --------------------------------------------------------

    def paintEvent(self, event) -> None:  # noqa: ANN001
        del event
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        p.setOpacity(self._paint_opacity)
        self._paint(p)

    def _paint(self, p: QPainter) -> None:
        palette = self._palette_or_default()
        outer = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        clip = QPainterPath()
        clip.addRoundedRect(outer, CARD_RADIUS, CARD_RADIUS)
        p.save()
        p.setClipPath(clip)
        p.fillPath(clip, QColor(palette.surface))

        weekdays, metrics, cards = self._cards()
        if metrics is None or self._data is None or self._week is None:
            self._paint_placeholder(p, palette, outer)
            p.restore()
            self._paint_border(p, palette, outer)
            return

        now = self._now()
        today_visible, today_weekday = self._today_visible()

        # 今日整列淡底
        if today_visible and today_weekday in weekdays:
            column = weekdays.index(today_weekday)
            tint = QColor(palette.accent)
            tint.setAlpha(16 if palette.name == "light" else 22)
            p.fillRect(
                QRectF(
                    metrics.column_x(column),
                    metrics.top,
                    metrics.column_widths[column],
                    outer.height() - metrics.top - metrics.padding,
                ),
                tint,
            )

        self._paint_headers(p, palette, weekdays, metrics, today_weekday if today_visible else None)
        self._paint_rows(p, palette, metrics)
        self._paint_timeline(p, palette, metrics, weekdays, today_weekday, now, today_visible)
        self._paint_cards(p, palette, cards, now, today_visible)

        if not cards:
            self._paint_empty(p, palette, metrics, outer)

        p.restore()
        self._paint_border(p, palette, outer)

    def _paint_border(self, p: QPainter, palette: Palette, outer: QRectF) -> None:
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(palette.grid_line), 1))
        p.drawRoundedRect(outer, CARD_RADIUS, CARD_RADIUS)

    def _paint_headers(
        self,
        p: QPainter,
        palette: Palette,
        weekdays: tuple[int, ...],
        metrics: Any,
        today_weekday: int | None,
    ) -> None:
        start = self._week_start()
        p.setPen(QColor(palette.text_muted))
        day_font = QFont(self.font())
        day_font.setPointSizeF(9.5)
        date_font = QFont(self.font())
        date_font.setPointSizeF(11.0)
        date_font.setWeight(QFont.Weight.DemiBold)

        for index, weekday in enumerate(weekdays):
            rect = metrics.header_rect(index)
            is_today = weekday == today_weekday
            if is_today:
                pill = QRectF(
                    rect.x + 4,
                    rect.y + 3,
                    rect.width - 8,
                    rect.height - 6,
                )
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(palette.accent))
                p.drawRoundedRect(pill, 10, 10)

            day = WEEKDAY_CN.get(weekday, "")
            date_text = ""
            if start is not None:
                current = start + timedelta(days=weekday - 1)
                date_text = f"{current.month:02d}/{current.day:02d}"

            if is_today:
                p.setPen(QColor(palette.accent_text))
            else:
                p.setPen(QColor(palette.text_muted))
            p.setFont(day_font)
            p.drawText(
                QRectF(rect.x, rect.y + 6, rect.width, 16),
                Qt.AlignmentFlag.AlignCenter,
                day,
            )
            p.setPen(QColor(palette.accent_text if is_today else palette.text))
            p.setFont(date_font)
            p.drawText(
                QRectF(rect.x, rect.y + 23, rect.width, 20),
                Qt.AlignmentFlag.AlignCenter,
                date_text,
            )

    def _paint_rows(self, p: QPainter, palette: Palette, metrics: Any) -> None:
        periods = self._periods()
        number_font = QFont(self.font())
        number_font.setPointSizeF(10.5)
        number_font.setWeight(QFont.Weight.DemiBold)
        time_font = QFont(self.font())
        time_font.setPointSizeF(8.2)

        for period_index in sorted(periods):
            row = period_index - 1
            if row < 0 or row >= len(metrics.row_heights):
                continue
            y = metrics.row_y(row)
            height = metrics.row_heights[row]
            period = periods[period_index]
            start = getattr(period, "start", "")
            end = getattr(period, "end", "")

            p.setFont(number_font)
            p.setPen(QColor(palette.text))
            p.drawText(
                QRectF(metrics.padding + 7, y, 22, height),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                str(period_index),
            )
            p.setFont(time_font)
            p.setPen(QColor(palette.text_muted))
            p.drawText(
                QRectF(metrics.padding + 28, y, metrics.left_width - 34, height),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                f"{start}\n{end}",
            )

            line_y = y + height
            if period_index in SECTION_BREAKS:
                p.setPen(QPen(QColor(palette.border), 1.4))
            else:
                p.setPen(QPen(QColor(palette.grid_line), 1.0))
            p.drawLine(
                QPointF(metrics.padding, line_y),
                QPointF(self.width() - metrics.padding, line_y),
            )

    def _paint_cards(
        self,
        p: QPainter,
        palette: Palette,
        cards: tuple[PlacedCard, ...],
        now: datetime,
        today_visible: bool,
    ) -> None:
        dark = palette.name == "dark"
        today = now.date()
        for card in cards:
            item = card.instance
            rect = QRectF(card.rect.x, card.rect.y, card.rect.width, card.rect.height)
            fill, ink = course_colors(getattr(item, "title", ""), dark)
            ongoing = today_visible and is_ongoing(item, today, now)
            hovered = self._hovered is not None and self._hovered.rect == card.rect

            path = QPainterPath()
            path.addRoundedRect(rect, 8, 8)

            # 很轻的假阴影（多层半透明，避免 QGraphicsEffect 拖慢网格）
            for offset, alpha in ((2.5, 9), (4.5, 6), (6.5, 3)):
                shadow = QColor(palette.shadow)
                shadow.setAlpha(alpha)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(shadow)
                p.drawRoundedRect(rect.adjusted(0, offset, 0, offset), 8, 8)

            p.fillPath(path, QColor(fill))
            border = QColor(ink)
            border.setAlpha(46)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(border, 1.0))
            p.drawPath(path)

            p.save()
            p.setClipPath(path)
            p.fillRect(
                QRectF(rect.x(), rect.y(), 4.0, rect.height()),
                QColor(ink),
            )
            p.restore()

            if ongoing:
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(QColor(palette.accent), 1.8))
                p.drawRoundedRect(rect.adjusted(0.8, 0.8, -0.8, -0.8), 8, 8)

            self._paint_card_text(p, palette, card, rect, ink, ongoing, hovered)

    def _paint_card_text(
        self,
        p: QPainter,
        palette: Palette,
        card: PlacedCard,
        rect: QRectF,
        ink: str,
        ongoing: bool,
        hovered: bool,
    ) -> None:
        item = card.instance
        text_width = rect.width() - 18
        if text_width <= 12:
            return
        title_font = QFont(self.font())
        title_font.setPointSizeF(10.0 if rect.width() >= 104 else 9.2)
        title_font.setWeight(QFont.Weight.DemiBold)
        small_font = QFont(self.font())
        small_font.setPointSizeF(8.8)
        ink_color = QColor(ink)
        muted = QColor(ink)
        muted.setAlpha(170)

        fm_title = QFontMetricsF(title_font)
        title = fm_title.elidedText(
            getattr(item, "title", "") or "未命名课程",
            Qt.TextElideMode.ElideRight,
            text_width,
        )
        p.setFont(title_font)
        p.setPen(ink_color)
        p.drawText(
            QRectF(rect.x() + 11, rect.y() + 6, text_width, 20),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            title,
        )

        height = rect.height()
        room = getattr(item, "room", "") or ""
        teacher = getattr(item, "teacher", "") or ""

        if height >= 52 and room:
            fm = QFontMetricsF(small_font)
            room_text = fm.elidedText(room, Qt.TextElideMode.ElideRight, text_width)
            p.setFont(small_font)
            p.setPen(muted)
            p.drawText(
                QRectF(rect.x() + 11, rect.y() + 27, text_width, 17),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                room_text,
            )

        if height >= 72 and teacher:
            fm = QFontMetricsF(small_font)
            teacher_text = fm.elidedText(teacher, Qt.TextElideMode.ElideRight, text_width)
            p.setFont(small_font)
            p.setPen(muted)
            p.drawText(
                QRectF(rect.x() + 11, rect.y() + 45, text_width, 17),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                teacher_text,
            )

        kbid = str(getattr(item, "kbid", ""))
        if kbid in self._changed:
            dot = QRectF(rect.right() - 11, rect.y() + 6, 6, 6)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(palette.surface))
            p.drawEllipse(dot.adjusted(-1.6, -1.6, 1.6, 1.6))
            p.setBrush(QColor(palette.danger))
            p.drawEllipse(dot)

        if ongoing and rect.width() >= 54 and height >= 58:
            pill_font = QFont(self.font())
            pill_font.setPointSizeF(7.2)
            pill_font.setWeight(QFont.Weight.DemiBold)
            fm = QFontMetricsF(pill_font)
            label = "进行中"
            pill_width = fm.horizontalAdvance(label) + 10
            pill = QRectF(
                rect.right() - pill_width - 5,
                rect.bottom() - 18,
                pill_width,
                13,
            )
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(palette.accent))
            p.drawRoundedRect(pill, 7, 7)
            p.setFont(pill_font)
            p.setPen(QColor(palette.accent_text))
            p.drawText(pill, Qt.AlignmentFlag.AlignCenter, label)

        if hovered:
            border = QColor(ink)
            border.setAlpha(120)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(border, 1.2))
            p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 8, 8)

    def _paint_timeline(
        self,
        p: QPainter,
        palette: Palette,
        metrics: Any,
        weekdays: tuple[int, ...],
        today_weekday: int | None,
        now: datetime,
        today_visible: bool,
    ) -> None:
        if not today_visible or today_weekday not in weekdays:
            return
        y = time_line_y(metrics, self._periods(), now)
        if y is None:
            return
        column = weekdays.index(today_weekday)
        x = metrics.column_x(column)
        width = metrics.column_widths[column]
        color = QColor(palette.accent)
        p.setPen(QPen(color, 1.6))
        p.drawLine(QPointF(x + 5, y), QPointF(x + width - 5, y))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawEllipse(QPointF(x + 5, y), 3.2, 3.2)

    def _paint_empty(
        self,
        p: QPainter,
        palette: Palette,
        metrics: Any,
        outer: QRectF,
    ) -> None:
        center_x = (metrics.left + outer.width() - metrics.padding) / 2
        center_y = (metrics.top + outer.height() - metrics.padding) / 2 - 12

        bubble = QRectF(center_x - 38, center_y - 62, 76, 76)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(palette.accent_soft))
        p.drawEllipse(bubble)

        pen = QPen(QColor(palette.accent), 2.0)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        card = QRectF(center_x - 17, center_y - 45, 34, 32)
        p.drawRoundedRect(card, 5, 5)
        p.drawLine(
            QPointF(card.left(), card.top() + 9),
            QPointF(card.right(), card.top() + 9),
        )
        p.drawLine(
            QPointF(card.left() + 10, card.top() - 5),
            QPointF(card.left() + 10, card.top() + 3),
        )
        p.drawLine(
            QPointF(card.left() + 24, card.top() - 5),
            QPointF(card.left() + 24, card.top() + 3),
        )
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(palette.accent))
        for row in range(2):
            for col in range(2):
                p.drawEllipse(
                    QPointF(card.left() + 9 + col * 15, card.top() + 16 + row * 9),
                    1.8,
                    1.8,
                )

        title_font = QFont(self.font())
        title_font.setPointSizeF(13.0)
        title_font.setWeight(QFont.Weight.DemiBold)
        p.setFont(title_font)
        p.setPen(QColor(palette.text))
        p.drawText(
            QRectF(metrics.left, center_y + 30, outer.width() - metrics.left - metrics.padding, 26),
            Qt.AlignmentFlag.AlignCenter,
            "本周没有课，好好休息",
        )
        sub_font = QFont(self.font())
        sub_font.setPointSizeF(9.5)
        p.setFont(sub_font)
        p.setPen(QColor(palette.text_muted))
        p.drawText(
            QRectF(metrics.left, center_y + 58, outer.width() - metrics.left - metrics.padding, 20),
            Qt.AlignmentFlag.AlignCenter,
            "可以点上方刷新，或切换到其他周看看",
        )

    def _paint_placeholder(self, p: QPainter, palette: Palette, outer: QRectF) -> None:
        font = QFont(self.font())
        font.setPointSizeF(12.0)
        p.setFont(font)
        p.setPen(QColor(palette.text_muted))
        p.drawText(outer, Qt.AlignmentFlag.AlignCenter, "暂无课表数据")

    # ---- interaction -----------------------------------------------------

    def _card_at(self, point: QPointF) -> PlacedCard | None:
        weekdays, metrics, cards = self._cards()
        del weekdays, metrics
        for card in reversed(cards):
            if card.rect.contains(point.x(), point.y()):
                return card
        return None

    def _tooltip_parts(self, card: PlacedCard) -> tuple[str, list[str], str]:
        item = card.instance
        title = getattr(item, "title", "") or "未命名课程"

        contact: list[str] = []
        if getattr(item, "teacher", ""):
            contact.append(f"教师：{item.teacher}")
        if getattr(item, "room", ""):
            contact.append(f"教室：{item.room}")

        day = WEEKDAY_CN.get(int(getattr(item, "weekday")), "")
        time_line = (
            f"{day} 第{item.start_period}-{item.end_period}节 · "
            f"{getattr(item, 'start_time', '')}-{getattr(item, 'end_time', '')}"
        )
        week_line = f"第 {getattr(item, 'week', '')} 周 · {getattr(item, 'date', '')}"
        change = self._changed.get(str(getattr(item, "kbid", "")), "")
        return title, ["　".join(contact), time_line, week_line], change

    def _ensure_tooltip(self) -> CardTooltip:
        if self._tooltip is None:
            self._tooltip = CardTooltip(self._palette_or_default())
        return self._tooltip

    def _hide_tooltip(self) -> None:
        if self._tooltip is not None:
            self._tooltip.hide_tip()

    def mouseMoveEvent(self, event) -> None:  # noqa: ANN001
        card = self._card_at(QPointF(event.position()))
        if card is not self._hovered:
            self._hovered = card
            self.update()
            if card is None:
                self._hide_tooltip()
            else:
                title, meta, change = self._tooltip_parts(card)
                self._ensure_tooltip().show_card(
                    title,
                    meta,
                    change,
                    event.globalPosition().toPoint(),
                )
        self.setCursor(
            Qt.CursorShape.PointingHandCursor
            if card is not None
            else Qt.CursorShape.ArrowCursor
        )
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: ANN001
        self._hide_tooltip()
        super().mousePressEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: ANN001
        self._hovered = None
        self._hide_tooltip()
        self.update()
        super().leaveEvent(event)

    def hideEvent(self, event) -> None:  # noqa: ANN001
        self._hide_tooltip()
        super().hideEvent(event)

    def sizeHint(self):  # noqa: ANN201
        from PySide6.QtCore import QSize

        return QSize(1000, 620)
