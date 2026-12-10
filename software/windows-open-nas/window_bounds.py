"""Keep MyNas windows usable inside the current desktop work area."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QSize, QTimer, Qt
from PySide6.QtWidgets import QApplication, QScrollArea, QTabWidget, QWidget
from shiboken6 import isValid


_MARGIN = 8


def clamp_frame_to_available(frame: QRect, available: QRect,
                             titlebar_height: int = 32,
                             grab_width: int = 160) -> QRect:
    """Keep the full frame inside the work area, including negative screens."""
    if not available.isValid() or not frame.isValid():
        return QRect(frame)
    width = min(frame.width(), available.width())
    height = min(frame.height(), available.height())
    left = min(max(frame.left(), available.left()),
               available.right() - width + 1)
    top = min(max(frame.top(), available.top()),
              available.bottom() - height + 1)
    return QRect(left, top, width, height)


def select_screen_index(frame: QRect, screen_rects, preferred_index=None) -> int | None:
    """Choose the screen with the most overlap; otherwise choose the nearest."""
    rects = [QRect(rect) for rect in screen_rects]
    if not rects:
        return None
    center = frame.center()
    overlaps = [max(0, frame.intersected(rect).width()) *
                max(0, frame.intersected(rect).height()) for rect in rects]
    largest = max(overlaps)
    if largest:
        return overlaps.index(largest)
    if preferred_index is not None and 0 <= preferred_index < len(rects):
        # When a monitor disappears, retain the prior affinity only if it is
        # as close as any remaining screen; otherwise use the nearest screen.
        distances = [((rect.center().x() - center.x()) ** 2 +
                      (rect.center().y() - center.y()) ** 2) for rect in rects]
        if distances[preferred_index] == min(distances):
            return preferred_index
    return min(range(len(rects)), key=lambda i: (
        (rects[i].center().x() - center.x()) ** 2 +
        (rects[i].center().y() - center.y()) ** 2))


def _excluded_window(widget: QWidget) -> bool:
    return widget.windowType() in (
        Qt.WindowType.ToolTip, Qt.WindowType.Popup,
        Qt.WindowType.SplashScreen, Qt.WindowType.Desktop,
        Qt.WindowType.SubWindow,
    )


class WindowBoundsGuard(QObject):
    """Application event filter that adapts ordinary windows to screen changes."""

    def __init__(self, app: QApplication, screen_provider=None):
        super().__init__(app)
        self.app = app
        self._screen_provider = screen_provider or app.screens
        self._screen_connections = set()
        app.installEventFilter(self)
        if screen_provider is None:
            app.screenAdded.connect(self._screen_changed)
            app.screenRemoved.connect(self._screen_changed)
        for screen in self._screens():
            self._watch_screen(screen)

    def _screens(self):
        return list(self._screen_provider())

    def _watch_screen(self, screen):
        if not hasattr(screen, 'availableGeometryChanged'):
            return
        key = id(screen)
        if key in self._screen_connections:
            return
        self._screen_connections.add(key)
        screen.availableGeometryChanged.connect(self._screen_changed)
        screen.geometryChanged.connect(self._screen_changed)

    def _screen_changed(self, *_args):
        for screen in self._screens():
            self._watch_screen(screen)
        for widget in self.app.topLevelWidgets():
            if widget.isVisible():
                self._schedule(widget)

    def eventFilter(self, watched, event):
        release_types = {QEvent.Type.MouseButtonRelease}
        native_release = getattr(QEvent.Type, 'NonClientAreaMouseButtonRelease', None)
        if native_release is not None:
            release_types.add(native_release)
        if (event.type() in release_types and
                event.button() == Qt.MouseButton.LeftButton):
            for widget in self.app.topLevelWidgets():
                if widget.isVisible():
                    self._schedule(widget)
            return False
        if isinstance(watched, QWidget) and watched.isWindow():
            if event.type() in (QEvent.Type.Show, QEvent.Type.Move,
                                QEvent.Type.Resize, QEvent.Type.WindowStateChange,
                                QEvent.Type.ScreenChangeInternal):
                if (event.type() == QEvent.Type.Move and
                        self.app.mouseButtons() & Qt.MouseButton.LeftButton):
                    self._schedule(watched)
                    return False
                self._schedule(watched)
        return False

    def _schedule(self, widget):
        timer = getattr(widget, '_mynas_bounds_timer', None)
        if timer is None:
            timer = QTimer(widget)
            timer.setSingleShot(True)
            timer.timeout.connect(lambda w=widget: self._apply_pending(w))
            widget._mynas_bounds_timer = timer
        delay = 160 if widget.isVisible() else 0
        if widget.isVisible() and getattr(widget, '_mynas_bounds_first_show', True):
            delay = 0
            widget._mynas_bounds_first_show = False
        timer.start(delay)

    def _apply_pending(self, widget):
        if not widget or not isValid(widget):
            return
        if not widget.isVisible() or not widget.isWindow():
            return
        if _excluded_window(widget):
            return
        state = widget.windowState()
        if state & (Qt.WindowState.WindowMaximized | Qt.WindowState.WindowFullScreen |
                    Qt.WindowState.WindowMinimized):
            self._restore_original_maximum(widget)
            return
        if self.app.mouseButtons() & Qt.MouseButton.LeftButton:
            # Native title-bar drags can produce screenChanged without a
            # client Move or forwarded release event. Retry only for this
            # active window while held; this timer stops when it is released,
            # hidden, or destroyed.
            self._schedule(widget)
            return
        if getattr(widget, '_mynas_bounds_adjusting', False):
            return
        widget._mynas_bounds_adjusting = True
        try:
            screen = self._screen_for(widget)
            if screen is None:
                return
            available = QRect(screen.availableGeometry())
            if not available.isValid() or not available.width() or not available.height():
                available = QRect(screen.geometry())
            if not available.isValid():
                return
            if not hasattr(widget, '_mynas_bounds_original_min'):
                widget._mynas_bounds_original_min = QSize(widget.minimumSize())
                widget._mynas_bounds_original_max = QSize(widget.maximumSize())
            original_min = widget._mynas_bounds_original_min
            original_max = widget._mynas_bounds_original_max
            frame = widget.frameGeometry()
            extra_w = max(0, frame.width() - widget.width())
            extra_h = max(0, frame.height() - widget.height())
            max_w = max(1, available.width() - 2 * _MARGIN - extra_w)
            max_h = max(1, available.height() - 2 * _MARGIN - extra_h)
            cap_w = min(max_w, original_max.width())
            cap_h = min(max_h, original_max.height())
            widget.setMaximumSize(max(1, cap_w), max(1, cap_h))
            widget.setMinimumSize(min(original_min.width(), cap_w),
                                  min(original_min.height(), cap_h))
            width = min(max(1, widget.width()), cap_w)
            height = min(max(1, widget.height()), cap_h)
            if widget.size() != QSize(width, height):
                widget.resize(width, height)
            frame = widget.frameGeometry()
            bounded = clamp_frame_to_available(frame, available.adjusted(
                _MARGIN, _MARGIN, -_MARGIN, -_MARGIN))
            delta = bounded.topLeft() - frame.topLeft()
            if delta != QPoint(0, 0):
                widget.move(widget.pos() + delta)
            handle = widget.windowHandle()
            if handle is not None and not getattr(widget, '_mynas_bounds_screen_connected', False):
                handle.screenChanged.connect(lambda *_args, w=widget: self._schedule(w))
                widget._mynas_bounds_screen_connected = True
        finally:
            widget._mynas_bounds_adjusting = False

    @staticmethod
    def _restore_original_maximum(widget):
        original_max = getattr(widget, '_mynas_bounds_original_max', None)
        if original_max is None:
            return
        widget.setMaximumSize(original_max)

    def _screen_for(self, widget):
        screens = self._screens()
        if not screens:
            return None
        frame = widget.frameGeometry()
        rects = [screen.geometry() for screen in screens]
        preferred = screens.index(widget.screen()) if widget.screen() in screens else None
        index = select_screen_index(frame, rects, preferred)
        if index is None:
            return None
        return screens[index]


def install_window_bounds_guard(app=None):
    """Install one app-wide guard, covering windows and modal dialogs alike."""
    app = app or QApplication.instance()
    if app is None:
        return None
    guard = getattr(app, '_mynas_window_bounds_guard', None)
    if guard is None:
        guard = WindowBoundsGuard(app)
        app._mynas_window_bounds_guard = guard
    return guard


def add_scroll_tab(tabs: QTabWidget, page: QWidget, title: str) -> int:
    """Put a tab's content in a scroll viewport while keeping the tab bar visible."""
    scroll = QScrollArea(tabs)
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QScrollArea.Shape.NoFrame)
    page.setMinimumSize(0, 0)
    scroll.setWidget(page)
    return tabs.addTab(scroll, title)
