"""自绘小部件：图标按钮、标题栏拖动区、应用小图标。"""

from __future__ import annotations

import math

from PySide6.QtCore import (
    QEasingCurve,
    QPointF,
    Property,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)
from PySide6.QtWidgets import QAbstractButton, QFrame, QHBoxLayout, QLabel, QWidget

try:
    from PySide6.QtGui import QEnterEvent
except ImportError:  # pragma: no cover
    QEnterEvent = None  # type: ignore

from .theme import Palette


class GlyphButton(QAbstractButton):
    """用 QPainter 画线型图标，避免依赖平台字体里的符号。"""

    def __init__(
        self,
        kind: str,
        palette: Palette,
        size: int = 32,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._kind = kind
        self._palette = palette
        self._hover = False
        self._angle = 0
        self._busy = False
        self._backdrop = "bg"
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(size, size)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

        self._chevron_angle = 0.0
        self._chevron_anim = QPropertyAnimation(self, b"chevronAngle", self)
        self._chevron_anim.setDuration(150)
        self._chevron_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def set_expanded(self, expanded: bool) -> None:
        """下拉箭头在展开时旋转 180°，收起时转回。"""
        target = 180.0 if expanded else 0.0
        if abs(self._chevron_angle - target) < 0.1:
            return
        self._chevron_anim.stop()
        self._chevron_anim.setStartValue(self._chevron_angle)
        self._chevron_anim.setEndValue(target)
        self._chevron_anim.start()

    def _get_chevron_angle(self) -> float:
        return self._chevron_angle

    def _set_chevron_angle(self, value: float) -> None:
        self._chevron_angle = float(value)
        self.update()

    chevronAngle = Property(float, _get_chevron_angle, _set_chevron_angle)

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self.update()

    def set_backdrop(self, kind: str) -> None:
        """按钮底色跟随所在容器：bg（窗口背景）或 surface（白色卡片）。"""
        self._backdrop = "surface" if kind == "surface" else "bg"
        self.update()

    def _backdrop_color(self) -> QColor:
        palette = self._palette
        return QColor(
            palette.surface if self._backdrop == "surface" else palette.bg
        )

    def set_busy(self, busy: bool) -> None:
        if self._busy == busy:
            return
        self._busy = busy
        if busy:
            self._angle = 0
            self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def _tick(self) -> None:
        self._angle = (self._angle + 8) % 360
        self.update()

    def enterEvent(self, event) -> None:  # noqa: ANN001
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: ANN001
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: ANN001
        del event
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        # 每帧先铺满底色，避免 hover 背景在移出后留下残影
        p.fillRect(self.rect(), self._backdrop_color())

        palette = self._palette
        frame = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        close_hover = self._kind == "close" and self._hover
        if self._hover and self.isEnabled():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(palette.danger if close_hover else palette.surface_alt))
            p.drawRoundedRect(frame, 8, 8)

        color = QColor(
            palette.accent_text
            if close_hover
            else (palette.text if self._hover else palette.text_muted)
        )
        pen = QPen(color, 1.7)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)

        cx, cy = self.width() / 2, self.height() / 2
        kind = self._kind
        if kind == "min":
            p.drawLine(QPointF(cx - 6, cy), QPointF(cx + 6, cy))
        elif kind == "close":
            p.drawLine(QPointF(cx - 5.5, cy - 5.5), QPointF(cx + 5.5, cy + 5.5))
            p.drawLine(QPointF(cx + 5.5, cy - 5.5), QPointF(cx - 5.5, cy + 5.5))
        elif kind == "down":
            p.save()
            p.translate(cx, cy)
            if self._chevron_angle:
                p.rotate(self._chevron_angle)
            p.drawLine(QPointF(-4.5, -2), QPointF(0, 2.5))
            p.drawLine(QPointF(0, 2.5), QPointF(4.5, -2))
            p.restore()
        elif kind == "refresh":
            p.save()
            p.translate(cx, cy)
            if self._busy:
                p.rotate(self._angle)
            radius = 7.0
            start = 60.0
            span = -300.0
            p.drawArc(
                QRectF(-radius, -radius, radius * 2, radius * 2),
                int(start * 16),
                int(span * 16),
            )
            angle = math.radians(start)
            px = radius * math.cos(angle)
            py = -radius * math.sin(angle)
            # 顺时针方向的切线，箭头指向刷新方向
            tx = math.sin(angle)
            ty = math.cos(angle)
            nx = -ty
            ny = tx
            tip = QPointF(px + tx * 3.2, py + ty * 3.2)
            base1 = QPointF(px - nx * 2.4, py - ny * 2.4)
            base2 = QPointF(px + nx * 2.4, py + ny * 2.4)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(color)
            p.drawPolygon(QPolygonF([tip, base1, base2]))
            p.restore()
        else:  # 兜底：一个小圆点
            p.setBrush(color)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPointF(cx, cy), 2.2, 2.2)


class DragArea(QWidget):
    """标题栏里的可拖动区域。"""

    def mousePressEvent(self, event) -> None:  # noqa: ANN001
        if event.button() == Qt.MouseButton.LeftButton:
            window = self.window()
            handle = window.windowHandle() if window is not None else None
            if handle is not None:
                handle.startSystemMove()
                event.accept()
                return
        super().mousePressEvent(event)


def make_app_pixmap(palette: Palette, size: int = 44) -> QPixmap:
    """代码生成应用小图标：圆角方块 + 日历。"""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    rect = QRectF(1, 1, size - 2, size - 2)
    gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
    base = QColor(palette.accent)
    gradient.setColorAt(0.0, base.lighter(112))
    gradient.setColorAt(1.0, base)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(gradient)
    p.drawRoundedRect(rect, size * 0.24, size * 0.24)

    pen = QPen(QColor("#FFFFFF"), max(1.2, size * 0.052))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    inset = size * 0.245
    card = QRectF(inset, inset + size * 0.09, size - inset * 2, size - inset * 2 - size * 0.09)
    p.drawRoundedRect(card, size * 0.07, size * 0.07)

    top = card.top() + card.height() * 0.27
    p.drawLine(QPointF(card.left(), top), QPointF(card.right(), top))
    p.drawLine(
        QPointF(card.left() + card.width() * 0.28, card.top() - size * 0.055),
        QPointF(card.left() + card.width() * 0.28, card.top() + size * 0.02),
    )
    p.drawLine(
        QPointF(card.left() + card.width() * 0.72, card.top() - size * 0.055),
        QPointF(card.left() + card.width() * 0.72, card.top() + size * 0.02),
    )

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#FFFFFF"))
    dot = max(1.2, size * 0.042)
    for row in range(2):
        for col in range(3):
            x = card.left() + card.width() * (0.24 + col * 0.26)
            y = card.top() + card.height() * (0.48 + row * 0.24)
            p.drawEllipse(QPointF(x, y), dot, dot)
    p.end()
    return pixmap


def make_app_icon(palette: Palette) -> QIcon:
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(make_app_pixmap(palette, size))
    return icon


def make_tray_pixmap(palette: Palette, state: str = "normal", size: int = 32) -> QPixmap:
    """托盘三态：正常 / 刷新中（旋转点）/ 需登录（红色感叹号）。"""
    pixmap = make_app_pixmap(palette, size)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    if state == "busy":
        center = QPointF(size * 0.79, size * 0.79)
        radius = size * 0.20
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(palette.surface))
        p.drawEllipse(center, radius + size * 0.035, radius + size * 0.035)
        p.setBrush(QColor(palette.accent))
        p.drawEllipse(center, radius, radius)
        pen = QPen(QColor("#FFFFFF"), max(1.2, size * 0.055))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        arc = QRectF(center.x() - radius * 0.52, center.y() - radius * 0.52, radius * 1.04, radius * 1.04)
        p.drawArc(arc, 40 * 16, 250 * 16)
    elif state == "auth":
        center = QPointF(size * 0.79, size * 0.79)
        radius = size * 0.21
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(palette.surface))
        p.drawEllipse(center, radius + size * 0.035, radius + size * 0.035)
        p.setBrush(QColor(palette.danger))
        p.drawEllipse(center, radius, radius)
        pen = QPen(QColor("#FFFFFF"), max(1.6, size * 0.075))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawLine(
            QPointF(center.x(), center.y() - radius * 0.45),
            QPointF(center.x(), center.y() + radius * 0.12),
        )
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(center.x(), center.y() + radius * 0.45), size * 0.035, size * 0.035)
    p.end()
    return pixmap


def make_tray_icon(palette: Palette, state: str = "normal") -> QIcon:
    icon = QIcon()
    for size in (16, 20, 24, 32, 48, 64):
        icon.addPixmap(make_tray_pixmap(palette, state, size))
    return icon


def prepare_rounded_menu(menu) -> None:  # noqa: ANN001
    """让 QMenu 使用无边框半透明窗口，QSS 的 border-radius 才能真正生效。"""
    menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
    menu.setWindowFlags(
        menu.windowFlags()
        | Qt.WindowType.FramelessWindowHint
        | Qt.WindowType.NoDropShadowWindowHint
    )


class Banner(QFrame):
    """主窗口顶部提示条：登录失效 / 网络异常。整条可点击。"""

    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Banner")
        self.setProperty("kind", "network")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 7, 14, 7)
        layout.setSpacing(9)

        self._icon = QLabel("!", self)
        self._icon.setObjectName("BannerIcon")
        self._icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._icon.setFixedSize(18, 18)
        self._icon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        self._text = QLabel("", self)
        self._text.setObjectName("BannerText")
        self._text.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        hint = QLabel("›", self)
        hint.setObjectName("BannerHint")
        hint.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        layout.addWidget(self._icon)
        layout.addWidget(self._text, 1)
        layout.addWidget(hint)
        self.hide()

    def set_message(self, kind: str, text: str) -> None:
        self.setProperty("kind", kind)
        self._text.setText(text)
        self.style().unpolish(self)
        self.style().polish(self)
        self.show()

    def mouseReleaseEvent(self, event) -> None:  # noqa: ANN001
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class TitleBar(QWidget):
    """自绘标题栏：左侧图标 + 标题 + 拖动区，右侧窗口按钮。"""

    def __init__(
        self,
        palette: Palette,
        minimize_button: QAbstractButton,
        close_button: QAbstractButton,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("TitleBar")
        self.setFixedHeight(48)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 8, 12, 0)
        layout.setSpacing(6)

        drag = DragArea(self)
        drag.setCursor(Qt.CursorShape.ArrowCursor)
        drag_layout = QHBoxLayout(drag)
        drag_layout.setContentsMargins(0, 0, 0, 0)
        drag_layout.setSpacing(8)

        icon = QLabel(drag)
        icon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        icon.setPixmap(make_app_pixmap(palette, 22))
        icon.setFixedSize(22, 22)
        drag_layout.addWidget(icon)

        title = QLabel("课程表", drag)
        title.setObjectName("AppTitle")
        title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        drag_layout.addWidget(title)

        layout.addWidget(drag, 1)
        layout.addWidget(minimize_button)
        layout.addWidget(close_button)

        self._icon = icon
        self._palette = palette

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self._icon.setPixmap(make_app_pixmap(palette, 22))
