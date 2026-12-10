"""Shared Qt design tokens, scalable icons and dashboard chart."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

STYLE = """
QDialog#nasShell { background: #f0f4f8; }
QWidget { font-family: 'Segoe UI'; font-size: 13px; color: #24364b; }
QFrame#sidebar { background: #14283f; border: none; }
QFrame#sidebar QLabel { background: transparent; border: none; }
QLabel#brand { color: #f8fafc; font-size: 21px; font-weight: 700; }
QLabel#sidebarSection { color: #91a6bd; font-size: 10px; font-weight: 700; }
QLabel#sidebarFooter { color: #a2b5c8; font-size: 11px; }
QListWidget#sideNavigation { background: transparent; border: none; outline: 0; padding: 0; }
QListWidget#sideNavigation::item { color: #cedbea; padding: 0 10px; margin: 2px 0; border-radius: 7px; }
QListWidget#sideNavigation::item:hover { background: #243e57; color: white; }
QListWidget#sideNavigation::item:selected { background: #254e65; color: white; font-weight: 600; border-left: 3px solid #49dbc0; }
QFrame#workspaceHeader { background: #ffffff; border-bottom: 1px solid #dce5ee; }
QLabel#workspaceTitle { font-size: 15px; font-weight: 650; color: #24364b; }
QLabel#connectionBadge { background: #edf2f7; border-radius: 12px; color: #52667d; padding: 6px 10px; font-size: 12px; font-weight: 600; }
QLabel#connectionBadge[online="true"] { background: #dcf7ed; color: #087958; }
QTabWidget#mainTabs::pane { border: none; background: #f0f4f8; }
QWidget#centerPage { background: #f0f4f8; }
QLabel#pageTitle { font-size: 26px; font-weight: 700; color: #14283f; }
QLabel#muted { color: #63778d; }
QLabel#sectionTitle { font-size: 15px; font-weight: 650; color: #1b344e; }
QFrame#surface, QFrame#metric, QFrame#emptyState { background: #ffffff; border: 1px solid #dce5ed; border-radius: 12px; }
QFrame#surface QLabel, QFrame#metric QLabel, QFrame#emptyState QLabel { background: transparent; border: none; }
QLabel#metricLabel { color: #5b7085; font-size: 12px; font-weight: 600; }
QLabel#metricValue { color: #102b42; font-size: 24px; font-weight: 700; }
QLabel#metricHint { color: #657b90; font-size: 11px; }
QLabel#emptyTitle { font-size: 18px; font-weight: 650; color: #1b344e; }
QLabel#tip { background: #e6f1f8; color: #365d73; padding: 9px 12px; border: 1px solid #cde1ec; border-radius: 8px; }
QPushButton, QToolButton { background: #ffffff; border: 1px solid #cdd9e4; border-radius: 7px; padding: 6px 11px; min-height: 18px; color: #29445c; font-weight: 550; }
QPushButton:hover, QToolButton:hover { background: #edf5fb; border-color: #8baac1; }
QPushButton:pressed, QToolButton:pressed { background: #d9eaf3; }
QPushButton:focus, QToolButton:focus { border-color: #168a83; }
QPushButton:disabled, QToolButton:disabled { background: #f1f4f7; color: #9aa9b7; border-color: #e2e9ef; }
QPushButton[variant="primary"], QPushButton#connectNas { background: #087e79; color: white; border: 1px solid #087e79; font-weight: 650; }
QPushButton[variant="primary"]:hover, QPushButton#connectNas:hover { background: #076b67; }
QPushButton[variant="primary"]:disabled, QPushButton#connectNas:disabled { background: #d4e4e4; color: #8ca3a4; border-color: #d4e4e4; }
QPushButton[variant="danger"] { color: #a43c45; }
QPushButton[variant="danger"]:disabled { color: #aebac5; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox { background: white; color: #24364b; border: 1px solid #ccd9e3; border-radius: 6px; padding: 6px 8px; min-height: 18px; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus { border-color: #168a83; }
QComboBox QAbstractItemView { background: white; color: #24364b; selection-background-color: #dbeeea; selection-color: #153b40; outline: 0; }
QTableWidget, QTableView, QTreeWidget, QListView { background: white; alternate-background-color: #f8fafc; border: 1px solid #dce5ed; border-radius: 8px; gridline-color: #e8eef4; selection-background-color: #deefee; selection-color: #16394b; outline: 0; }
QHeaderView::section { background: #edf3f8; color: #536c82; border: none; border-bottom: 1px solid #dce5ed; padding: 9px 8px; font-size: 12px; font-weight: 650; }
QTableWidget::item { padding: 5px; border-bottom: 1px solid #eef2f6; }
QTextEdit, QTextBrowser, QPlainTextEdit { background: #ffffff; color: #29445c; border: 1px solid #dce5ed; border-radius: 8px; padding: 7px; }
QGroupBox { background: white; border: 1px solid #dce5ed; border-radius: 10px; margin-top: 14px; padding: 11px 9px 9px 9px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; color: #24364b; }
QProgressBar { border: none; border-radius: 4px; background: #e5edf3; min-height: 8px; max-height: 8px; text-align: center; }
QProgressBar::chunk { background: #168f88; border-radius: 4px; }
QScrollBar:vertical { width: 10px; background: #f0f4f8; }
QScrollBar::handle:vertical { background: #c5d2df; min-height: 24px; border-radius: 5px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QLabel#desktopNotice { background: #e9f2fb; color: #254963; border: 1px solid #cddfec; border-radius: 7px; padding: 9px 12px; }
"""

def label(text, role='muted', wrap=False):
    w = QLabel(text)
    w.setObjectName(role)
    w.setWordWrap(wrap)
    return w

def surface(role='surface'):
    frame = QFrame()
    frame.setObjectName(role)
    box = QVBoxLayout(frame)
    box.setContentsMargins(14, 13, 14, 13)
    box.setSpacing(8)
    return frame, box

def button(text, callback, variant='secondary'):
    w = QPushButton(text)
    w.setAutoDefault(False)
    w.setProperty('variant', variant)
    w.clicked.connect(callback)
    return w

def icon(kind, color='#6b839a', size=22):
    pix = QPixmap(size*2, size*2)
    pix.setDevicePixelRatio(2)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size/24, size/24)
    pen = QPen(QColor(color), 1.7)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    def line(x,y,a,b):
        p.drawLine(QPointF(x,y), QPointF(a,b))
    def rect(x,y,w,h,r=2):
        p.drawRoundedRect(QRectF(x,y,w,h),r,r)
    def circle(x,y,r):
        p.drawEllipse(QPointF(x,y),r,r)
    def poly(points):
        p.drawPolyline(QPolygonF([QPointF(*point) for point in points]))
    if kind == 'dashboard':
        for x,y in ((3,3),(13,3),(3,13),(13,13)):
            rect(x,y,8,8,1.5)
    elif kind in ('drive','server'):
        for y in (4,13):
            rect(3,y,18,7); circle(7,y+3.5,.6); line(11,y+3.5,17,y+3.5)
    elif kind == 'sync':
        p.drawArc(QRectF(4,4,16,16),30*16,160*16)
        p.drawArc(QRectF(4,4,16,16),210*16,160*16)
        poly([(20,4),(20,9),(15,9)]); poly([(4,20),(4,15),(9,15)])
    elif kind == 'folder':
        poly([(3,8),(3,5),(10,5),(13,8),(21,8),(21,20),(3,20),(3,8)])
    elif kind == 'backup':
        rect(4,7,16,13); rect(3,3,18,4,1)
        line(9,12,15,12)
    elif kind == 'network':
        circle(12,5,2.3); circle(5,18,2.3); circle(19,18,2.3)
        line(12,7.5,12,12); line(5,12,19,12); line(5,12,5,15.5); line(19,12,19,15.5)
    elif kind == 'settings':
        circle(12,12,5.6); circle(12,12,2.2)
        for x,y,a,b in [(12,2,12,5),(12,19,12,22),(2,12,5,12),(19,12,22,12),(5,5,7,7),(17,17,19,19),(5,19,7,17),(17,7,19,5)]:
            line(x,y,a,b)
    elif kind == 'speed':
        p.drawArc(QRectF(3,4,18,18),0,180*16); line(12,13,17,8); circle(12,13,1.1); line(4,15,20,15)
    elif kind == 'activity':
        poly([(2,12),(6,12),(9,5),(13,19),(16,12),(22,12)])
    elif kind == 'plus':
        line(12,5,12,19); line(5,12,19,12)
    else:
        circle(12,12,8)
    p.end()
    return QIcon(pix)

class ThroughputChart(QWidget):
    """Actual completed-sync averages only; an empty state until there are samples."""
    def __init__(self):
        super().__init__()
        self.samples = []
        self.setMinimumHeight(125)
        self.setAccessibleName('Tốc độ đồng bộ trung bình theo lần chạy')
    def set_samples(self, samples):
        if self.samples != samples:
            self.samples = list(samples)[-12:]
            self.update()
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w,h = self.width(),self.height()
        p.setPen(QColor('#71859b'))
        if not self.samples:
            p.drawText(QRectF(0,0,w,h),Qt.AlignmentFlag.AlignCenter,'Chưa có dữ liệu đồng bộ')
            p.end()
            return
        left,right,top,bottom = 52,w-12,12,h-24
        peak = max(1,max(self.samples))
        for f in (0,.5,1):
            y = bottom-(bottom-top)*f
            p.setPen(QPen(QColor('#e4ebf2'),1))
            p.drawLine(QPointF(left,y),QPointF(right,y))
            p.setPen(QColor('#71859b'))
            p.drawText(QRectF(0,y-9,left-4,18),Qt.AlignmentFlag.AlignRight, f'{peak*f/1048576:.2f}')
        pts = [QPointF(left+(right-left)*i/max(1,len(self.samples)-1), bottom-(bottom-top)*v/peak) for i,v in enumerate(self.samples)]
        p.setPen(QPen(QColor('#087e79'),2.3))
        if len(pts)>1:
            p.drawPolyline(QPolygonF(pts))
        p.setBrush(QColor('#087e79'))
        for pt in pts:
            p.drawEllipse(pt,3,3)
        p.setPen(QColor('#71859b'))
        p.drawText(QRectF(left,bottom+4,right-left,18),Qt.AlignmentFlag.AlignCenter,'Lần đồng bộ gần nhất · MiB/s')
        p.end()
