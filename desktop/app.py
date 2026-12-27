"""Windows desktop entry point."""
import tomllib
import os
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QThread, Signal, Qt, QStandardPaths, QRectF, QPointF
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QLinearGradient, QFont
from PySide6.QtWidgets import (
    QApplication, QWidget, QLabel, QLineEdit, QComboBox, QPushButton, QHBoxLayout,
    QVBoxLayout, QProgressBar, QFileDialog, QMessageBox, QFrame, QPlainTextEdit, QListWidget
)
from engine import download, Problem, Cancelled, inspect_source
from sites import parse, split_input, BILI

with Path(__file__).with_name("pyproject.toml").open("rb") as metadata:
    VERSION = tomllib.load(metadata)["project"]["version"].replace("rc", "-rc.")

ROOT = Path(__file__).resolve().parent
STYLE = """
QWidget { color:#182944; font-size:14px; }
QPlainTextEdit, QListWidget { background:#fbfcff; border:1px solid #ced9e8; border-radius:9px; padding:6px 9px; selection-background-color:#3264da; }
QPlainTextEdit:focus { border-color:#3264da; background:white; }
QListWidget { background:white; padding:4px; color:#64738b; }
QListWidget::item { padding:6px 9px; border-radius:5px; }
QListWidget::item:selected { background:#dfebff; color:#16479b; }
QLabel#version { color:#2255c2; background:#e1ebff; font-size:14px; font-weight:700; border-radius:8px; padding:6px; }
QWidget#window { background:#f4f7fc; }
QLabel#heading { font-size:24px; font-weight:700; }
QLabel#hint { color:#5b6c84; font-size:13px; }
QLabel#field { color:#293e5b; font-size:14px; font-weight:600; }
QLabel#percent { color:#245bdc; font-weight:700; }
QFrame#form { background:white; border:1px solid #dee6f1; border-radius:16px; }
QLineEdit, QComboBox { background:#fbfcff; border:1px solid #ced9e8; border-radius:8px;
    padding:0 12px; min-height:40px; selection-background-color:#3264da; }
QLineEdit:focus, QComboBox:focus { border:1px solid #386ce9; background:white; }
QComboBox::drop-down { width:30px; border:none; }
QComboBox QAbstractItemView { background:white; padding:4px; selection-background-color:#265ce2; }
QPushButton { background:white; color:#294573; border:1px solid #ccd9ed; border-radius:8px;
    font-weight:600; min-height:40px; padding:0 18px; }
QPushButton:hover { background:#eef4ff; border-color:#8aaafa; }
QPushButton:pressed { background:#e1ebff; }
QPushButton#primary { background:#285de0; border:1px solid #285de0; color:white;
    min-height:44px; font-size:15px; padding:0 38px; border-radius:10px; }
QPushButton#primary:hover { background:#184bc9; }
QPushButton#primary:pressed { background:#163f9e; }
QPushButton#primary:disabled, QPushButton:disabled { background:#e7edf6; color:#93a1b6; border-color:#e4eaf6; }
QProgressBar { background:#dae4f3; border:0; border-radius:4px; min-height:8px; max-height:8px; }
QProgressBar::chunk { background:#2e63e8; border-radius:4px; }
"""


def logo(size):
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 64, size / 64)
    gradient = QLinearGradient(0, 0, 52, 64)
    gradient.setColorAt(0, QColor("#4281ff"))
    gradient.setColorAt(1, QColor("#1947cb"))
    p.setBrush(gradient)
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(QRectF(1,1,62,62),16,16)
    p.setPen(QPen(QColor("white"),5,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
    p.drawLine(32,14,32,38)
    p.drawPolyline([QPointF(21,28),QPointF(32,39),QPointF(43,28)])
    p.setPen(QPen(QColor("#95f6ec"),5,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
    p.drawPolyline([QPointF(15,43),QPointF(15,49),QPointF(49,49),QPointF(49,43)])
    p.end()
    return pix


class Choice(QComboBox):
    def paintEvent(self,event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor("#536d96"),1.7,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
        x, y = self.width()-21, self.height()/2
        p.drawPolyline([QPointF(x-5,y-2),QPointF(x,y+3),QPointF(x+5,y-2)])
        p.end()


class Job(QThread):
    progress = Signal(int,str)
    login = Signal()
    success = Signal(str,int)
    failed = Signal(str)

    def __init__(self, *args):
        super().__init__()
        self.args = args
        self.ready = threading.Event()

    def check(self):
        if self.isInterruptionRequested():
            raise Cancelled("已取消下载。")

    def confirm(self):
        self.ready.clear()
        self.login.emit()
        while not self.ready.wait(.2):
            self.check()
        self.check()

    def run(self):
        try:
            path, height = download(*self.args, self.progress.emit, self.check, self.confirm)
            self.success.emit(str(path), height)
        except Problem as exc:
            self.failed.emit(str(exc))
        except OSError:
            self.failed.emit("文件读写失败，请检查保存目录权限、可用空间或文件名长度。")
        except Exception:
            self.failed.emit("处理失败，请确认链接有效，再换一种下载方式试试。")


def row(*items, gap=12):
    layout = QHBoxLayout()
    layout.setSpacing(gap)
    for item in items:
        if item is None:
            layout.addStretch()
        elif isinstance(item,QVBoxLayout):
            layout.addLayout(item,1)
        else:
            layout.addWidget(item,1 if isinstance(item,QLineEdit) else 0)
    return layout


def label(text, style="field"):
    widget = QLabel(text)
    widget.setObjectName(style)
    widget.setTextFormat(Qt.PlainText)
    return widget


class TextBox(QPlainTextEdit):
    def setText(self, text):
        self.setPlainText(text)


class Scan(Job):
    done = Signal(object)

    def run(self):
        try:
            self.done.emit(inspect_source(self.args[0],self.check))
        except Problem as exc:
            self.failed.emit(str(exc))
        except Exception:
            self.failed.emit("未能检测画质，请检查网址或直接下载。")


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("window")
        self.setWindowTitle(f"视频下载助手 {VERSION}")
        self.setWindowIcon(QIcon(logo(128)))
        self.setMinimumWidth(660)
        self.resize(740,730)
        self.setStyleSheet(STYLE)
        self.job = self.result_path = self.detected = None
        self.closing = self.stopping = False
        self.pending = []
        self.files = {}
        self.current = -1
        self.scan_busy = False
        base = QVBoxLayout(self)
        base.setContentsMargins(25,21,25,22)
        base.setSpacing(13)
        icon = QLabel()
        icon.setPixmap(logo(100).scaled(50,50,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        header = QVBoxLayout()
        header.setSpacing(2)
        header.addWidget(label("视频下载助手","heading"))
        header.addWidget(label("YouTube   /   哔哩哔哩   /   抖音","hint"))
        version = label(f"  {VERSION}  ","version")
        base.addLayout(row(icon,header,version))
        card = QFrame()
        card.setObjectName("form")
        base.addWidget(card)
        form = QVBoxLayout(card)
        form.setContentsMargins(19,16,19,15)
        form.setSpacing(9)
        self.count = label("支持多个链接","hint")
        form.addLayout(row(label("视频链接或分享文字"),None,self.count))
        self.url = TextBox()
        self.url.setAccessibleName("视频链接或分享文字")
        self.url.setPlaceholderText("粘贴链接、抖音分享文案或 BV 号\n批量下载时可一次粘贴多条链接")
        self.url.setFixedHeight(90)
        self.paste = QPushButton("粘贴")
        self.paste.clicked.connect(self.paste_url)
        self.inspect = QPushButton("检测画质 / 分 P")
        self.inspect.clicked.connect(self.scan)
        actions = QVBoxLayout()
        actions.setSpacing(6)
        actions.addWidget(self.paste)
        actions.addWidget(self.inspect)
        top = QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(self.url,1)
        top.addLayout(actions)
        form.addLayout(top)
        self.mode = Choice()
        self.quality = Choice()
        self.parts = Choice()
        self.parts.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.parts.setMinimumContentsLength(8)
        self.parts.setAccessibleName("选择分 P")
        self.parts.hide()
        self.parts.currentIndexChanged.connect(self.part_changed)
        form.addWidget(self.parts)
        for title,value in [("自动 · 免登录优先","auto"),("仅免登录 · 不开浏览器","direct"),("浏览器辅助 · ego lite","browser")]:
            self.mode.addItem(title,value)
        self.populate()
        columns = []
        for title,control in [("下载方式",self.mode),("画质上限",self.quality)]:
            column = QVBoxLayout()
            column.setSpacing(6)
            column.addWidget(label(title))
            control.setAccessibleName(title)
            column.addWidget(control)
            columns.append(column)
        form.addLayout(row(*columns,gap=16))
        self.help = label("","hint")
        self.help.setWordWrap(True)
        self.mode.currentIndexChanged.connect(self.help_text)
        self.help_text()
        form.addWidget(self.help)
        self.directory = QLineEdit(str(Path(QStandardPaths.writableLocation(QStandardPaths.DesktopLocation))))
        self.directory.setReadOnly(True)
        self.directory.setAccessibleName("保存目录")
        self.directory.setFocusPolicy(Qt.NoFocus)
        self.browse = QPushButton("更改")
        self.browse.clicked.connect(self.choose)
        form.addLayout(row(label("保存到"),self.directory,self.browse))
        self.summary = label("0 项","hint")
        base.addLayout(row(label("下载队列"),None,self.summary))
        self.list = QListWidget()
        self.list.setAccessibleName("下载队列")
        self.list.setMinimumHeight(90)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.itemDoubleClicked.connect(self.open_item)
        self.list.setTextElideMode(Qt.ElideRight)
        base.addWidget(self.list,1)
        self.status = label("准备就绪","hint")
        self.status.setWordWrap(True)
        self.percent = label("0%","percent")
        barline = row(self.status,self.percent)
        barline.setStretch(0,1)
        base.addLayout(barline)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setRange(0,100)
        self.bar.setValue(0)
        base.addWidget(self.bar)
        self.folder = QPushButton("打开文件夹")
        self.folder.clicked.connect(self.open_folder)
        self.play = QPushButton("播放视频")
        self.play.hide()
        self.play.clicked.connect(self.open_file)
        self.retry = QPushButton("重试失败项")
        self.retry.hide()
        self.retry.clicked.connect(self.retry_failed)
        self.cancel = QPushButton("取消")
        self.cancel.hide()
        self.cancel.clicked.connect(self.stop)
        self.start = QPushButton("开始下载")
        self.start.setObjectName("primary")
        self.start.clicked.connect(self.begin)
        base.addLayout(row(self.folder,self.play,None,self.retry,self.cancel,self.start,gap=8))
        self.url.textChanged.connect(self.reset)
        self.url.setFocus()
        self.reset()

    def help_text(self):
        self.help.setText({
            "auto":"先尝试免登录下载，只有平台需要验证或解析失败时才调用 ego lite。",
            "direct":"全程不打开浏览器。需要登录时会标记失败并继续下一项。",
            "browser":"使用 ego lite 已有的播放状态。验证时请回到助手点击继续下载。"
        }[self.mode.currentData()])

    def populate(self, sizes=()):
        chosen = self.quality.currentData()
        self.quality.clear()
        self.quality.addItem("自动 · 最高可用",0)
        for n in sorted(set(sizes)|{2160,1440,1080,720,480,360},reverse=True):
            self.quality.addItem(f"{n}p"+("   ·   已检测" if n in sizes else ""),n)
        target = chosen if chosen is not None else 1080
        self.quality.setCurrentIndex(max(0,self.quality.findData(target)))

    def paste_url(self):
        text = QApplication.clipboard().text().strip()
        if text:
            self.url.setText(text)
        else:
            self.status.setText("剪贴板里没有文字，请先复制视频链接。")

    def choose(self):
        path = QFileDialog.getExistingDirectory(self,"选择保存文件夹",self.directory.text())
        if path:
            self.directory.setText(str(Path(path)))
            self.directory.setToolTip(path)

    def open_folder(self):
        try:
            os.startfile(self.directory.text())
        except OSError:
            self.status.setText("无法打开文件夹，请重新选择保存目录。")

    def open_file(self):
        try:
            os.startfile(self.result_path)
        except OSError:
            self.status.setText("无法播放，请检查文件或默认播放器。")

    def open_item(self,item):
        path = self.files.get(self.list.row(item))
        if path:
            self.result_path = path
            self.open_file()
        elif item.toolTip():
            self.status.setText(item.toolTip())

    def reset(self):
        self.detected = None
        self.parts.hide()
        self.parts.clear()
        self.populate()
        self.preview()

    def inputs(self):
        if self.detected and self.detected.site==BILI and self.parts.currentData():
            return [self.detected.with_part(self.parts.currentData()).url]
        return split_input(self.url.toPlainText())

    def part_changed(self):
        self.preview()
        if self.detected and self.parts.currentData():
            self.populate()
            self.status.setText("已切换分 P。点击检测可查看该集画质，也可以直接下载。")

    def preview(self):
        self.items = []
        self.failed_items = []
        self.files.clear()
        self.result_path = None
        self.list.clear()
        self.retry.hide()
        self.play.hide()
        self.update_progress(0,"准备就绪")
        try:
            self.items = self.inputs()
        except Problem:
            pass
        count = len(self.items)
        self.count.setText(f"已识别 {count} 条" if count else "支持多个链接")
        self.summary.setText(f"{count} 项")
        self.inspect.setEnabled(count==1 and not self.job)
        if not count:
            self.list.addItem("粘贴链接后，任务会显示在这里。")
        for index,raw in enumerate(self.items):
            try:
                s = parse(raw)
                name = (s.key or "视频链接")+("   P"+str(s.part) if s.site==BILI else "")
                self.list.addItem(f"{index+1:02d}    {s.site}    ·    {name}     等待下载")
            except Problem:
                self.list.addItem(f"{index+1:02d}    请检查网址")

    def scan(self):
        if self.job or len(self.items)!=1:
            return
        self.scan_busy=True
        self.job=Scan(self.items[0])
        self.job.done.connect(self.set_scan)
        self.job.failed.connect(self.status.setText)
        self.job.finished.connect(self.finish)
        self.toggle(True)
        self.update_progress(0,"正在检测公开画质与分 P，不会打开浏览器…")
        self.job.start()

    def set_scan(self,result):
        self.detected,parts,sizes,note = result
        self.populate(sizes)
        if parts:
            self.parts.blockSignals(True)
            self.parts.clear()
            for item in parts:
                self.parts.addItem(f"P{item['page']}   ·   {item['part']}",item["page"])
            self.parts.setCurrentIndex(self.parts.findData(self.detected.part))
            self.parts.blockSignals(False)
            self.parts.setVisible(len(parts)>1)
        self.preview()
        titles = "、".join(str(v)+"p" for v in sizes)
        self.status.setText(("公开档位  "+titles+"。 " if titles else "")+note)

    def update_progress(self,value,text):
        self.bar.setValue(value)
        self.status.setText(text)
        self.percent.setText(str(value)+"%")

    def begin(self):
        if self.job:
            if self.start.isEnabled() and not self.scan_busy:
                self.start.setEnabled(False)
                self.start.setText("下载中…")
                self.status.setText("正在确认播放状态…")
                self.job.ready.set()
            return
        if not self.items:
            self.status.setText("请先粘贴以 https:// 或 http:// 开头的视频链接，或输入 BV 号。")
            self.url.setFocus()
            return
        self.preview()
        self.pending=list(enumerate(self.items))
        self.stopping=False
        self.next_item()

    def retry_failed(self):
        if not self.failed_items or self.job:
            return
        self.pending,self.failed_items = self.failed_items,[]
        self.stopping=False
        self.next_item()

    def next_item(self):
        self.current,url = self.pending.pop(0)
        self.summary.setText(f"第 {self.current+1} 项 / 共 {len(self.items)} 项")
        self.set_line("正在处理第 "+str(self.current+1)+" 项…")
        self.update_progress(0,"正在准备下载…")
        self.job = Job(url,Path(self.directory.text()),self.mode.currentData(),self.quality.currentData())
        self.job.progress.connect(self.update_progress)
        self.job.login.connect(self.ask_user)
        self.job.failed.connect(self.failure)
        self.job.success.connect(self.complete)
        self.job.finished.connect(self.finish)
        self.toggle(True)
        self.job.start()

    def set_line(self, message, color="#2559c2"):
        item=self.list.item(self.current)
        item.setText(f"{self.current+1:02d}    {message}")
        item.setForeground(QColor(color))
        item.setToolTip(message)
        self.list.scrollToItem(item)

    def failure(self,message):
        self.failed_items.append((self.current,self.items[self.current]))
        self.status.setText(message)
        try:
            site = parse(self.items[self.current]).site
        except Problem:
            site = "链接"
        self.set_line(f"{site}   ·   {message}","#ad3d34")

    def toggle(self,busy):
        for w in [self.url,self.paste,self.browse,self.mode,self.quality,self.parts,self.start]:
            w.setEnabled(not busy)
        self.inspect.setEnabled(not busy and len(self.items)==1)
        self.start.setText(("检测中…" if self.scan_busy else "下载中…") if busy else "开始下载")
        self.cancel.setVisible(busy)
        self.cancel.setEnabled(busy)
        self.retry.setVisible(not busy and bool(self.failed_items))

    def ask_user(self):
        if not self.stopping:
            self.status.setText("请在 ego lite 完成登录或验证，确认视频能播放，再点“继续下载”。")
            self.start.setText("继续下载")
            self.start.setEnabled(True)
            QApplication.alert(self)

    def complete(self,path,height):
        self.result_path = path
        self.files[self.current]=path
        size = Path(path).stat().st_size/1048576
        self.update_progress(100,f"下载完成  ·  {height}p  ·  {size:.1f} MB")
        self.set_line(f"已完成   {height}p   ·   {Path(path).name}","#14715c")
        self.play.setToolTip(path)
        self.play.show()

    def finish(self):
        self.job.deleteLater()
        self.job = None
        if self.pending and not self.stopping:
            self.next_item()
            return
        if self.stopping:
            self.failed_items.extend(self.pending)
            self.pending=[]
        if not self.scan_busy:
            self.summary.setText(f"完成 {len(self.files)} / {len(self.items)}")
            if len(self.items)>1:
                self.status.setText(("队列已取消" if self.stopping else "队列处理完毕")
                                    +f"  ·  成功 {len(self.files)} 项，未完成 {len(self.failed_items)} 项")
        self.scan_busy=False
        self.stopping=False
        self.toggle(False)
        if self.closing:
            self.close()

    def stop(self):
        if self.job:
            self.stopping=True
            self.cancel.setEnabled(False)
            self.start.setEnabled(False)
            self.status.setText("正在取消，请稍候…")
            self.job.requestInterruption()

    def closeEvent(self,event):
        if self.job:
            event.ignore()
            if not self.closing and QMessageBox.question(self,"取消下载","取消当前下载并关闭窗口？") == QMessageBox.Yes:
                self.closing = True
                self.stop()
        else:
            event.accept()


def create():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setFont(QFont("Microsoft YaHei UI",10))
    return app


if __name__ == "__main__":
    app = create()
    window = Window()
    window.show()
    sys.exit(app.exec())
