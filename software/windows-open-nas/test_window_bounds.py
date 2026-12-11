"""Screen placement and small-work-area tests for the shared Qt bounds guard."""
import os
import time
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import unittest
from unittest.mock import patch

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (QApplication, QDialog, QPushButton, QScrollArea,
                               QTextBrowser, QVBoxLayout, QWidget)

from window_bounds import (WindowBoundsGuard, clamp_frame_to_available,
                           select_screen_index, _excluded_window)


class _Screen:
    def __init__(self, geometry, available=None):
        self._geometry = QRect(geometry)
        self._available = QRect(available if available is not None else geometry)

    def geometry(self):
        return QRect(self._geometry)

    def availableGeometry(self):
        return QRect(self._available)


class WindowBoundsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_clamps_full_frame_to_negative_origin_work_area(self):
        work = QRect(-1600, 36, 1600, 860)  # bottom taskbar excluded
        for frame in (QRect(-5000, -3000, 900, 700),
                      QRect(-100, 800, 900, 700),
                      QRect(800, 600, 900, 700)):
            with self.subTest(frame=frame):
                clamped = clamp_frame_to_available(frame, work)
                self.assertTrue(work.contains(clamped), (work, clamped))
                self.assertEqual(clamped.size(), frame.size())

    def test_oversized_frame_shrinks_inside_available_geometry(self):
        work = QRect(2560, 366, 1536, 816)
        frame = QRect(2866, 316, 1236, 872)
        clamped = clamp_frame_to_available(frame, work)
        self.assertTrue(work.contains(clamped), (work, clamped))
        self.assertEqual(clamped.size(), QSize(min(frame.width(), work.width()),
                                               min(frame.height(), work.height())))

    def test_fitting_user_geometry_is_preserved(self):
        work = QRect(-1920, 40, 1920, 1040)
        frame = QRect(-1500, 120, 1100, 760)
        self.assertEqual(clamp_frame_to_available(frame, work), frame)

    def test_selects_monitor_with_largest_overlap_not_primary(self):
        screens = [QRect(0, 0, 1280, 720), QRect(-1536, 0, 1536, 864)]
        frame = QRect(-1200, 100, 1200, 700)
        self.assertEqual(select_screen_index(frame, screens), 1)

    def test_offscreen_window_selects_nearest_remaining_monitor(self):
        screens = [QRect(-1536, 0, 1536, 864), QRect(0, 0, 1280, 720)]
        frame = QRect(4200, 3200, 1000, 800)
        self.assertEqual(select_screen_index(frame, screens), 1)

    def test_dialog_footer_remains_reachable_at_small_logical_work_areas(self):
        areas = [QRect(0, 0, 1280, 720), QRect(0, 0, 1024, 600),
                 QRect(0, 0, 800, 480)]
        for area in areas:
            with self.subTest(work_area=area):
                screens = [_Screen(area)]
                guard = WindowBoundsGuard(self.app, lambda: screens)
                # Isolate the injected screen set from the process-wide guard,
                # if another test already installed it through setup_ui.
                installed = getattr(self.app, '_mynas_window_bounds_guard', None)
                if installed is not None:
                    self.app.removeEventFilter(installed)
                dialog = QDialog()
                dialog.setWindowTitle('Small screen test')
                dialog.setMinimumSize(960, 660)
                layout = QVBoxLayout(dialog)
                scroll = QScrollArea(dialog)
                scroll.setWidgetResizable(True)
                content = QWidget()
                content.setMinimumSize(900, 1000)
                content_layout = QVBoxLayout(content)
                text = QTextBrowser(content)
                text.setPlainText('\n'.join(str(i) for i in range(100)))
                content_layout.addWidget(text)
                scroll.setWidget(content)
                layout.addWidget(scroll, 1)
                footer = QPushButton('Save', dialog)
                layout.addWidget(footer)
                dialog.resize(1220, 872)
                dialog.move(2866, 316)
                dialog.show()
                self.app.processEvents()
                QTest.qWait(180)
                frame = dialog.frameGeometry()
                self.assertTrue(area.contains(frame), (area, frame))
                self.assertTrue(footer.isVisible())
                footer_top_left = footer.mapToGlobal(QPoint(0, 0))
                footer_rect = QRect(footer_top_left, footer.size())
                self.assertTrue(frame.contains(footer_rect), (frame, footer_rect))
                self.assertGreater(scroll.verticalScrollBar().maximum(), 0)
                dialog.close()
                self.app.removeEventFilter(guard)
                guard.deleteLater()
                if installed is not None:
                    self.app.installEventFilter(installed)
                self.app.processEvents()

    def test_removed_monitor_reclamps_after_move_becomes_idle(self):
        screens = [_Screen(QRect(0, 0, 1280, 720)),
                   _Screen(QRect(-1536, 0, 1536, 864))]
        installed = getattr(self.app, '_mynas_window_bounds_guard', None)
        if installed is not None:
            self.app.removeEventFilter(installed)
        guard = WindowBoundsGuard(self.app, lambda: screens)
        window = QWidget()
        window.setMinimumSize(420, 300)
        window.resize(700, 500)
        window.move(-1200, 120)
        window.show()
        self.app.processEvents()
        QTest.qWait(180)
        screens[:] = [_Screen(QRect(0, 0, 1280, 720))]
        window.move(-5000, -3000)
        guard._screen_changed()
        QTest.qWait(220)
        self.assertTrue(screens[0].availableGeometry().contains(window.frameGeometry()))
        window.close()
        self.app.removeEventFilter(guard)
        guard.deleteLater()
        if installed is not None:
            self.app.installEventFilter(installed)
        self.app.processEvents()

    def test_real_main_window_fits_and_all_seven_pages_remain_reachable(self):
        import test_main_window as fixtures
        fixtures.MainWindowTests.setUpClass()
        case = fixtures.MainWindowTests(
            'test_construction_starts_fake_engine_and_applies_initial_state')
        case.setUp()
        installed = getattr(self.app, '_mynas_window_bounds_guard', None)
        if installed is not None:
            self.app.removeEventFilter(installed)
        areas = [QRect(2560, 366, 1536, 816), QRect(0, 0, 1024, 600)]
        screens = [_Screen(area) for area in areas]
        guard = WindowBoundsGuard(self.app, lambda: screens)
        window = case.window
        try:
            for area in areas:
                screens[:] = [_Screen(area)]
                window.resize(1236, 872)
                window.move(area.left() + 306, area.top() - 50)
                window.show()
                # Resize, move, and show each restart the guard's 160 ms
                # single-shot timer. On Windows with Segoe UI the resize
                # cascade can take longer than one fixed timer interval.
                # Wait for the guard to finish applying its deferred clamp.
                deadline = time.monotonic() + 1.5
                while time.monotonic() < deadline:
                    self.app.processEvents()
                    timer = getattr(window, '_mynas_bounds_timer', None)
                    if (area.contains(window.frameGeometry()) and
                            (timer is None or not timer.isActive())):
                        break
                    QTest.qWait(25)
                self.assertTrue(area.contains(window.frameGeometry()),
                                (area, window.frameGeometry()))
                timer = getattr(window, '_mynas_bounds_timer', None)
                self.assertTrue(timer is None or not timer.isActive(),
                                'window bounds timer did not quiesce')
                self.assertTrue(window.connect_button.isVisible())
                self.assertTrue(window.navigation.isVisible())
                self.assertIs(window.content_scroll.widget(), window.tabs)
                self.assertGreater(window.content_scroll.viewport().width(), 0)
                self.assertGreater(window.content_scroll.viewport().height(), 0)
                for row in range(7):
                    window.navigation.setCurrentRow(row)
                    self.app.processEvents()
                    self.assertEqual(window.tabs.currentIndex(), window._nav_order[row])
                self.assertEqual(window.navigation.count(), 7)
            self.assertGreater(window.content_scroll.verticalScrollBar().maximum(), 0)
        finally:
            window.close()
            self.app.removeEventFilter(guard)
            guard.deleteLater()
            if installed is not None:
                self.app.installEventFilter(installed)
            case.doCleanups()
            self.app.processEvents()

    def test_fullscreen_minimized_and_popup_states_are_left_alone(self):
        area = QRect(0, 0, 800, 480)
        guard = WindowBoundsGuard(self.app, lambda: [_Screen(area)])
        installed = getattr(self.app, '_mynas_window_bounds_guard', None)
        if installed is not None:
            self.app.removeEventFilter(installed)
        window = QDialog()
        window.setMinimumSize(260, 180)
        window.resize(900, 700)
        original_maximum = window.maximumSize()
        window.show()
        self.app.processEvents()
        QTest.qWait(180)
        self.assertLess(window.maximumSize().height(), original_maximum.height())
        adapted_minimum = window.minimumSize()
        self.assertLessEqual(adapted_minimum.height(), area.height() - 2 * 8)
        for state in (Qt.WindowState.WindowFullScreen,
                      Qt.WindowState.WindowMaximized,
                      Qt.WindowState.WindowMinimized):
            window.setWindowState(state)
            before = window.geometry()
            guard._apply_pending(window)
            self.assertEqual(window.geometry(), before)
            self.assertEqual(window.maximumSize(), original_maximum)
            self.assertEqual(window.minimumSize(), adapted_minimum)
            window.setWindowState(Qt.WindowState.WindowNoState)
            self.app.processEvents()
            QTest.qWait(180)
        window.move(-5000, -3000)
        with patch.object(QApplication, 'mouseButtons',
                          return_value=Qt.MouseButton.LeftButton):
            before_drag = window.geometry()
            guard._apply_pending(window)
            self.assertEqual(window.geometry(), before_drag)
        QTest.qWait(220)  # released without a forwarded native release event
        self.assertTrue(area.contains(window.frameGeometry()))
        normal = QDialog()
        popup = QWidget(None, Qt.WindowType.ToolTip)
        self.assertFalse(_excluded_window(normal))
        self.assertTrue(_excluded_window(popup))
        window.setWindowState(Qt.WindowState.WindowNoState)
        window.close()
        popup.close()
        normal.close()
        self.app.removeEventFilter(guard)
        guard.deleteLater()
        if installed is not None:
            self.app.installEventFilter(installed)
        self.app.processEvents()


if __name__ == '__main__':
    unittest.main()
