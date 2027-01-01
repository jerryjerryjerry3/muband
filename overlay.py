import os
import signal as os_signal
import stat
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QLibraryInfo, QPointF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QPushButton,
                               QVBoxLayout, QWidget)

BACKGROUND, TEXT, MUTED, LINE = "#191919", "#efefef", "#9c9c9c", "#3987e5"
BADGE_COLORS = {"BUY": "#0aac23", "SELL": "#f18a59", "ERROR": "#dc3c3d"}
CHART_MINUTES = 60


class PriceChart(QWidget):
    """The last hour of prices, with the mean as a dashed line."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(70)
        self.prices, self.mu = [], None

    def paintEvent(self, event):
        if len(self.prices) < 2:
            return
        shown = self.prices + ([self.mu] if self.mu is not None else [])
        low, high = min(shown), max(shown)
        spread = (high - low) or 1
        right, bottom = self.width() - 8, self.height() - 8

        def y(value):
            return bottom - (value - low) / spread * (bottom - 8)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.mu is not None:
            painter.setPen(QPen(QColor(MUTED), 1, Qt.PenStyle.DashLine))
            painter.drawLine(QPointF(0, y(self.mu)), QPointF(right, y(self.mu)))

        step = right / (len(self.prices) - 1)
        points = [QPointF(i * step, y(p)) for i, p in enumerate(self.prices)]
        painter.setPen(QPen(QColor(LINE), 2))
        painter.drawPolyline(QPolygonF(points))
        painter.setBrush(QColor(LINE))
        painter.setPen(QPen(QColor(BACKGROUND), 2))
        painter.drawEllipse(points[-1], 5, 5)


class Overlay(QWidget):
    """Small window that floats above other apps. Drag it anywhere."""
    updated = Signal(dict)      # lets the bot's thread update the window safely

    def __init__(self, ticker):
        super().__init__()
        self.setWindowTitle(f"{ticker} tracker")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.WindowStaysOnTopHint
                            | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.setFixedWidth(270)
        self.setStyleSheet(f"background: {BACKGROUND}; color: {TEXT}; font-size: 12px;")

        name = QLabel(ticker)
        name.setStyleSheet("font-size: 14px; font-weight: 600;")
        self.badge = QLabel()
        close = QPushButton("×")
        close.setFixedSize(20, 20)
        close.setStyleSheet(f"border: none; color: {MUTED}; font-size: 16px;")
        close.clicked.connect(QApplication.quit)
        self.price = QLabel("–")
        self.price.setStyleSheet("font-size: 28px; font-weight: 600;")
        self.stats = QLabel()
        self.chart = PriceChart()
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setStyleSheet(f"color: {MUTED}; font-size: 11px;")

        top = QHBoxLayout()
        top.addWidget(name)
        top.addStretch()
        top.addWidget(self.badge)
        top.addWidget(close)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 10, 12)
        layout.addLayout(top)
        for widget in (self.price, self.stats, self.chart, self.status):
            layout.addWidget(widget)

        self.updated.connect(self.refresh)
        self.refresh({"badge": "LOADING", "status": "Getting prices..."})

    def refresh(self, info):
        badge = info["badge"]
        color = BADGE_COLORS.get(badge)
        style = f"background: {color}; color: #000000;" if color else f"color: {MUTED};"
        self.badge.setText(badge)
        self.badge.setStyleSheet(style + "font-weight: 700; padding: 2px 8px; border-radius: 4px;")
        self.status.setText(info["status"])

        if info.get("prices") is not None:
            result = info["result"]
            mu, z = result.get("mu"), result.get("z")
            self.price.setText(f"${result['price']:.2f}")
            if z is not None:
                self.stats.setText(f"z {z:+.2f}   ·   mean (dashed) ${mu:.2f}")
            else:
                self.stats.setText("No reliable pull to a mean")
            self.chart.prices = [float(p) for p in info["prices"][-CHART_MINUTES:]]
            self.chart.mu = mu if z is not None else None
            self.chart.update()

        if badge in ("BUY", "SELL"):
            QApplication.beep()
        self.adjustSize()

    def mousePressEvent(self, event):
        self.windowHandle().startSystemMove()


def unhide_qt_plugins():
    """macOS sometimes marks these files hidden. Qt skips hidden files and then crashes."""
    if sys.platform != "darwin":
        return
    folder = Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath))
    for path in [folder, *folder.rglob("*")]:
        flags = path.stat().st_flags
        if flags & stat.UF_HIDDEN:
            os.chflags(path, flags & ~stat.UF_HIDDEN)


def run_overlay(ticker, bot):
    """Show the window and run bot(show) in the background until it is closed."""
    unhide_qt_plugins()         # must happen before Qt starts
    app = QApplication([])
    os_signal.signal(os_signal.SIGINT, os_signal.SIG_DFL)     # let Ctrl+C work
    window = Overlay(ticker)
    screen = app.primaryScreen().availableGeometry()
    window.move(screen.right() - window.width() - 20, screen.top() + 20)
    window.show()

    def work():
        try:
            bot(window.updated.emit)
        except Exception as error:
            window.updated.emit({"badge": "ERROR", "status": f"Stopped: {type(error).__name__}"})
            raise

    threading.Thread(target=work, daemon=True).start()
    app.exec()
