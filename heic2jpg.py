"""KDL HEIC-2-JPG Converter - desktop app.

Run:      python heic2jpg.py [files or folders] [--convert]
Requires: pip install -r requirements.txt
Build:    run build.bat (creates dist\\KDL HEIC-2-JPG Converter.exe)
"""
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from string import Template

from PIL import Image
from pillow_heif import register_heif_opener
from PySide6.QtCore import (
    QAbstractListModel, QEvent, QLockFile, QModelIndex, QObject, QRect, QRectF, QRunnable,
    QSettings, QSize, Qt, QThreadPool, QTimer, Signal,
)
from PySide6.QtGui import (
    QAction, QColor, QFont, QFontDatabase, QFontMetrics, QGuiApplication, QIcon, QImage,
    QKeySequence, QPainter, QPainterPath, QPalette, QPen, QPixmap,
)
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QFileDialog, QFrame, QHBoxLayout, QLabel, QListView, QMainWindow, QMenu, QMessageBox,
    QProgressBar, QPushButton, QSlider, QStackedWidget, QStyle, QStyledItemDelegate,
    QSystemTrayIcon, QToolButton, QToolTip, QVBoxLayout, QWidget,
)

register_heif_opener()

APP_NAME = "KDL HEIC-2-JPG Converter"
SERVER_NAME = "KDL-HEIC2JPG-Converter"
HEIC_EXTS = {".heic", ".heif"}
IS_FROZEN = getattr(sys, "frozen", False)

# Glyphs from Segoe Fluent Icons (Windows 11) / Segoe MDL2 Assets (Windows 10)
ICON = {
    "add_file": "\uE8E5", "add_folder": "\uE8F4", "settings": "\uE713", "clear": "\uE74D",
    "remove": "\uE711", "folder": "\uE838", "photo": "\uE91B", "broken": "\uE7BA",
    "ok": "\uE73E", "error": "\uE783", "skipped": "\uE946", "working": "\uE895",
    "queued": "\uE823", "done": "\uE930", "warning": "\uE7BA", "info": "\uE946", "scan": "\uE721",
}
ICON_FONT = "Segoe Fluent Icons"
STATUS_TEXT = {"pending": "Not converted yet", "queued": "Waiting", "working": "Converting", "ok": "Converted",
               "skipped": "Skipped", "error": "Failed"}

# Colours taken from the KDL logo (navy + cream). Text colours meet 4.5:1 contrast.
THEMES = {
    "dark": dict(
        bg="#0d1824", surface="#14273a", surface2="#1b3249", hover="#25405c", border="#22394f",
        border_strong="#3a5672", text="#eef0f3", text_dim="#a9b6c5", text_mute="#8d9caf",
        accent="#f2eedf", accent_hover="#ffffff", accent_text="#13283d", link="#f2eedf",
        selection="#21466b", focus="#8fbfeb", ok="#55d692", err="#ff8080", warn="#f2c45f",
        busy="#8fbfeb", disabled_bg="#22384e", disabled_text="#7f90a3"),
    "light": dict(
        bg="#f3f1e9", surface="#ffffff", surface2="#ebe8de", hover="#dfe7f0", border="#dcd7c9",
        border_strong="#b9b3a2", text="#13283d", text_dim="#4a5a6d", text_mute="#5b6a7c",
        accent="#1b4a72", accent_hover="#245d8e", accent_text="#f7f4ea", link="#1b4a72",
        selection="#d6e4f2", focus="#1b4a72", ok="#1a7f48", err="#c23a3a", warn="#9a6400",
        busy="#1b4a72", disabled_bg="#d9d5c9", disabled_text="#6b7480"),
}


# ---------------------------------------------------------------- helpers

def resource(name: str) -> str:
    """Path to a bundled file, both when run as .py and as a PyInstaller .exe."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
    return str(base / name)


def human(n) -> str:
    if n is None:
        return "?"
    if n < 1024 ** 2:
        return f"{n / 1024:,.0f} KB"
    if n < 1024 ** 3:
        return f"{n / 1024 ** 2:,.1f} MB"
    return f"{n / 1024 ** 3:,.2f} GB"


def eta_text(seconds: float) -> str:
    if seconds < 5:
        return "almost done"
    if seconds < 60:
        return f"about {max(5, round(seconds / 5) * 5):.0f} s left"
    return f"about {round(seconds / 60):.0f} min left"


def quality_label(q: int) -> str:
    if q >= 95:
        return "Maximum"
    if q >= 85:
        return "High (recommended)" if q == 92 else "High"
    if q >= 70:
        return "Balanced"
    return "Small files"


def show_in_explorer(path: Path):
    subprocess.Popen(f'explorer /select,"{path}"')


def repolish(*widgets):
    for w in widgets:
        w.style().unpolish(w)
        w.style().polish(w)


def tool_button(glyph: str, tip: str, name: str) -> QToolButton:
    b = QToolButton()
    b.setObjectName(name)
    b.setText(glyph)
    b.setToolTip(tip)
    b.setAccessibleName(tip.split(" (")[0])
    b.setCursor(Qt.PointingHandCursor)
    return b


def link_button(text: str) -> QPushButton:
    b = QPushButton(text)
    b.setObjectName("link")
    b.setCursor(Qt.PointingHandCursor)
    return b


def heading(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("heading")
    return lab


# ---------------------------------------------------------------- conversion

def convert_one(src: Path, dst: Path, fmt: str, quality: int, meta: str, overwrite: bool):
    """Convert one file. Returns (status, message, output size); raises on failure.
    meta: "all" keeps everything, "no_gps" drops the location, "none" drops all metadata."""
    if dst.exists() and not overwrite:
        return "skipped", (f"{dst.name} already exists, so it was left untouched.\n"
                           "Turn on overwriting in Settings to replace existing files."), 0
    dst.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as img:
        extra = {}
        if img.info.get("icc_profile"):  # colour profile: keeps colours right, not personal data
            extra["icc_profile"] = img.info["icc_profile"]
        if meta == "all" and img.info.get("exif"):
            extra["exif"] = img.info["exif"]
        elif meta == "no_gps":
            exif = img.getexif()
            exif.pop(0x8825, None)  # GPSInfo
            if len(exif):
                extra["exif"] = exif.tobytes()
        if fmt == "JPG":
            img.convert("RGB").save(dst, "JPEG", quality=quality, **extra)
        else:
            img.save(dst, "PNG", **extra)
    return "ok", f"Saved to {dst}", dst.stat().st_size


class Signals(QObject):
    started = Signal(int)                      # item id
    converted = Signal(int, str, str, object)  # item id, status, message, output size
    thumb = Signal(int, QImage)
    scan_batch = Signal(int, object)           # scan id, [(src, root, size)]
    scan_done = Signal(int, int)               # scan id, files found


class ConvertJob(QRunnable):
    def __init__(self, item_id, src, dst, opts, cancel, signals):
        super().__init__()
        self.args = (item_id, src, dst, opts, cancel, signals)

    def run(self):
        item_id, src, dst, opts, cancel, signals = self.args
        if cancel.is_set():
            signals.converted.emit(item_id, "pending", "", 0)
            return
        signals.started.emit(item_id)
        try:
            status, msg, size = convert_one(src, dst, **opts)
        except Exception as e:  # show any decode/write error on the row
            status, msg, size = "error", f"Could not convert this file:\n{e}", 0
        signals.converted.emit(item_id, status, msg, size)


class ThumbJob(QRunnable):
    def __init__(self, item_id, src, signals):
        super().__init__()
        self.item_id, self.src, self.signals = item_id, src, signals

    def run(self):
        try:
            with Image.open(self.src) as im:
                im.thumbnail((96, 96))
                im = im.convert("RGBA")
                q = QImage(im.tobytes("raw", "RGBA"), im.width, im.height, im.width * 4,
                           QImage.Format_RGBA8888).copy()
        except Exception:
            q = QImage()
        self.signals.thumb.emit(self.item_id, q)


class ScanJob(QRunnable):
    """Finds HEIC files in the background so big folders never freeze the window."""

    def __init__(self, scan_id, paths, signals):
        super().__init__()
        self.scan_id, self.paths, self.signals = scan_id, paths, signals

    def run(self):
        batch, total = [], 0

        def add(path: Path, root: Path):
            nonlocal batch, total
            try:
                size = path.stat().st_size
            except OSError:
                size = None
            batch.append((path, root, size))
            total += 1
            if len(batch) >= 250:
                self.signals.scan_batch.emit(self.scan_id, batch)
                batch = []

        for p in self.paths:
            if p.is_dir():
                for dirpath, dirnames, files in os.walk(p):
                    dirnames.sort(key=str.lower)
                    for f in sorted(files, key=str.lower):
                        if os.path.splitext(f)[1].lower() in HEIC_EXTS:
                            add(Path(dirpath) / f, p)
            elif p.is_file() and p.suffix.lower() in HEIC_EXTS:
                add(p, p.parent)
        if batch:
            self.signals.scan_batch.emit(self.scan_id, batch)
        self.signals.scan_done.emit(self.scan_id, total)


# ---------------------------------------------------------------- Windows integration

class TaskbarProgress:
    """Green progress bar on the app's taskbar button (Windows ITaskbarList3 via ctypes)."""
    NONE, NORMAL, ERROR = 0, 2, 4

    def __init__(self, widget):
        self.widget, self.obj = widget, None
        if sys.platform != "win32":
            return
        try:
            import ctypes
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("a", ctypes.c_ulong), ("b", ctypes.c_ushort),
                            ("c", ctypes.c_ushort), ("d", ctypes.c_ubyte * 8)]

            ole32 = ctypes.OleDLL("ole32")
            clsid, iid, obj = GUID(), GUID(), ctypes.c_void_p()
            ole32.CLSIDFromString("{56FDF344-FD6D-11d0-958A-006097C9A090}", ctypes.byref(clsid))
            ole32.CLSIDFromString("{ea1afb91-9e28-4b86-90e9-9e9f8a5eefaf}", ctypes.byref(iid))
            ole32.CoCreateInstance(ctypes.byref(clsid), None, 1, ctypes.byref(iid), ctypes.byref(obj))
            vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            fn = ctypes.WINFUNCTYPE
            fn(ctypes.HRESULT, ctypes.c_void_p)(vtbl[3])(obj)  # HrInit
            self._value = fn(ctypes.HRESULT, ctypes.c_void_p, wintypes.HWND,
                             ctypes.c_ulonglong, ctypes.c_ulonglong)(vtbl[9])
            self._state = fn(ctypes.HRESULT, ctypes.c_void_p, wintypes.HWND, ctypes.c_int)(vtbl[10])
            self.obj = obj
        except Exception:
            self.obj = None

    def set(self, done: int, total: int, state: int = NORMAL):
        if self.obj:
            try:
                hwnd = int(self.widget.winId())
                self._state(self.obj, hwnd, state)
                self._value(self.obj, hwnd, done, max(total, 1))
            except Exception:
                pass

    def clear(self):
        if self.obj:
            try:
                self._state(self.obj, int(self.widget.winId()), self.NONE)
            except Exception:
                pass


CTX_KEYS = [r"Software\Classes\SystemFileAssociations\.heic\shell\KDLHeic2Jpg",
            r"Software\Classes\SystemFileAssociations\.heif\shell\KDLHeic2Jpg",
            r"Software\Classes\Directory\shell\KDLHeic2Jpg"]


def context_menu_command():
    """The command currently registered for the Explorer menu, or None."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CTX_KEYS[0] + r"\command") as k:
            return winreg.QueryValueEx(k, "")[0]
    except OSError:
        return None


def set_context_menu(enabled: bool):
    import winreg
    exe = sys.executable
    for key in CTX_KEYS:
        if enabled:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as k:
                winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "Convert to JPG with KDL")
                winreg.SetValueEx(k, "Icon", 0, winreg.REG_SZ, f"{exe},0")
                winreg.SetValueEx(k, "MultiSelectModel", 0, winreg.REG_SZ, "Player")
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key + r"\command") as k:
                winreg.SetValueEx(k, "", 0, winreg.REG_SZ, f'"{exe}" --convert "%1"')
        else:
            for sub in (key + r"\command", key):
                try:
                    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, sub)
                except OSError:
                    pass


# ---------------------------------------------------------------- list model

class FileItem:
    __slots__ = ("id", "src", "root", "folder", "size", "status", "dst", "msg", "out_size",
                 "thumb", "thumb_state")

    def __init__(self, item_id, src: Path, root: Path, size):
        self.id, self.src, self.root, self.size = item_id, src, root, size
        try:
            rel = str(src.parent.relative_to(root.parent))
        except ValueError:
            rel = str(src.parent)
        self.folder = "" if rel in ("", ".") else rel.rstrip("\\") + "\\"
        self.status, self.dst, self.msg, self.out_size = "pending", None, "", None
        self.thumb, self.thumb_state = None, 0  # 0 none, 1 loading, 2 ready, 3 failed


class FileModel(QAbstractListModel):
    def __init__(self):
        super().__init__()
        self.items: list[FileItem] = []
        self.rows: dict[int, int] = {}

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.items)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        item = self.items[index.row()]
        if role == Qt.UserRole:
            return item
        if role in (Qt.DisplayRole, Qt.AccessibleTextRole):
            return f"{item.src.name}, {STATUS_TEXT[item.status]}"
        return None

    def add(self, items):
        if not items:
            return
        n = len(self.items)
        self.beginInsertRows(QModelIndex(), n, n + len(items) - 1)
        for i, it in enumerate(items):
            self.rows[it.id] = n + i
        self.items.extend(items)
        self.endInsertRows()

    def remove(self, items):
        ids = {it.id for it in items}
        rows = sorted((self.rows[i] for i in ids if i in self.rows), reverse=True)
        if len(rows) > 50:
            self.beginResetModel()
            self.items = [it for it in self.items if it.id not in ids]
            self.endResetModel()
        else:
            for r in rows:
                self.beginRemoveRows(QModelIndex(), r, r)
                del self.items[r]
                self.endRemoveRows()
        self.rows = {it.id: i for i, it in enumerate(self.items)}

    def clear(self):
        self.beginResetModel()
        self.items, self.rows = [], {}
        self.endResetModel()

    def changed(self, item):
        r = self.rows.get(item.id)
        if r is not None:
            idx = self.index(r)
            self.dataChanged.emit(idx, idx)


class RowDelegate(QStyledItemDelegate):
    """Paints each row (number, thumbnail, path, sizes, buttons, status) and handles its clicks."""
    ROW_H = 56
    BUTTONS = ("remove", "folder", "status")

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.hover = (-1, None)
        self.spin = 0

    def sizeHint(self, option, index):
        return QSize(300, self.ROW_H)

    @staticmethod
    def parts(rect: QRect) -> dict:
        r = rect.adjusted(0, 0, -10, -8)
        card = QRect(r.left() + 54, r.top(), r.width() - 54, r.height())
        status = QRect(card.right() - 38, card.top(), 32, card.height())
        folder = QRect(status.left() - 34, card.top(), 32, card.height())
        remove = QRect(folder.left() - 34, card.top(), 32, card.height())
        size = QRect(remove.left() - 196, card.top(), 178, card.height())
        thumb = QRect(card.left() + 8, card.center().y() - 16, 32, 32)
        text = QRect(thumb.right() + 12, card.top(), size.left() - thumb.right() - 32, card.height())
        return dict(index=QRect(r.left(), r.top(), 48, r.height()), card=card, thumb=thumb,
                    text=text, size=size, remove=remove, folder=folder, status=status)

    def hit(self, pos, rect, item):
        for name, r in self.parts(rect).items():
            if name in ("card", "index") or not r.contains(pos):
                continue
            if name == "folder" and item.status != "ok":
                return None
            if name == "status" and item.status in ("pending", "queued", "working"):
                return None
            if name == "remove" and item.status in ("queued", "working"):
                return None
            return name
        return None

    def paint(self, p, opt, index):
        item = index.data(Qt.UserRole)
        if item is None:
            return
        t = self.win.theme
        P = self.parts(opt.rect)
        p.save()
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        selected = bool(opt.state & QStyle.State_Selected)
        hovered = self.hover[0] == index.row()
        focused = (bool(opt.state & QStyle.State_HasFocus) and self.win.view.hasFocus()
                   and self.win.keyboard_nav)

        p.setPen(QPen(QColor(t["border"]), 1))
        p.setBrush(QColor(t["surface"]))
        p.drawRoundedRect(QRectF(P["index"]).adjusted(0.5, 0.5, -0.5, -0.5), 7, 7)
        bg = t["selection"] if selected else (t["surface2"] if hovered else t["surface"])
        p.setPen(QPen(QColor(t["focus"]), 2) if focused else QPen(QColor(t["border"]), 1))
        p.setBrush(QColor(bg))
        p.drawRoundedRect(QRectF(P["card"]).adjusted(1, 1, -1, -1), 7, 7)

        font = QFont(opt.font)
        fm = QFontMetrics(font)
        p.setFont(font)
        p.setPen(QColor(t["text_mute"]))
        p.drawText(P["index"], Qt.AlignCenter, f"{index.row() + 1:,}")

        # thumbnail (loaded lazily, only for rows that are actually painted)
        tr = P["thumb"]
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(tr), 5, 5)
        if item.thumb is not None:
            pm = item.thumb
            side = min(pm.width(), pm.height())
            p.save()
            p.setClipPath(clip)
            p.drawPixmap(tr, pm, QRect((pm.width() - side) // 2, (pm.height() - side) // 2, side, side))
            p.restore()
        else:
            p.fillPath(clip, QColor(t["surface2"] if not hovered else t["hover"]))
            glyph = ICON["broken"] if item.thumb_state == 3 else ICON["photo"]
            self.glyph(p, tr, glyph, t["text_mute"], size=10)
            if item.thumb_state == 0:
                self.win.request_thumb(item)

        # "folder\" dimmed + file name bold
        tx = P["text"]
        folder = item.folder
        max_fw = int(tx.width() * 0.5)
        if fm.horizontalAdvance(folder) > max_fw:
            folder = fm.elidedText(folder, Qt.ElideMiddle, max_fw)
        fw = fm.horizontalAdvance(folder)
        p.setPen(QColor(t["text_dim"]))
        p.drawText(QRect(tx.left(), tx.top(), fw + 2, tx.height()), Qt.AlignVCenter | Qt.AlignLeft, folder)
        bold = QFont(font)
        bold.setWeight(QFont.DemiBold)
        p.setFont(bold)
        p.setPen(QColor(t["text"]))
        name = QFontMetrics(bold).elidedText(item.src.name, Qt.ElideMiddle, max(10, tx.width() - fw))
        p.drawText(QRect(tx.left() + fw, tx.top(), tx.width() - fw, tx.height()),
                   Qt.AlignVCenter | Qt.AlignLeft, name)

        # separators + sizes ("1.5 MB  →  812 KB" once converted)
        p.setFont(font)
        cy = P["card"].center().y()
        p.setPen(QPen(QColor(t["border_strong"] if hovered else t["border"]), 1))
        for x in (P["size"].left() - 10, P["remove"].left() - 6):
            p.drawLine(x, cy - 11, x, cy + 11)
        sr = P["size"]
        if item.status == "ok" and item.out_size:
            after = human(item.out_size)
            p.setPen(QColor(t["ok"] if item.size and item.out_size < item.size else t["text"]))
            p.drawText(sr, Qt.AlignVCenter | Qt.AlignRight, after)
            p.setPen(QColor(t["text_dim"]))
            p.drawText(sr.adjusted(0, 0, -fm.horizontalAdvance(after), 0),
                       Qt.AlignVCenter | Qt.AlignRight, f"{human(item.size)}  →  ")
        else:
            p.setPen(QColor(t["text_dim"]))
            p.drawText(sr, Qt.AlignVCenter | Qt.AlignRight, human(item.size))

        # buttons + status
        part = self.hover[1] if hovered else None
        working = item.status == "working"
        busy = item.status in ("queued", "working")
        self.glyph(p, P["remove"], ICON["remove"], t["disabled_text"] if busy else t["text_dim"],
                   hover=part == "remove")
        if item.status == "ok":
            self.glyph(p, P["folder"], ICON["folder"], t["text_dim"], hover=part == "folder")
        colors = {"ok": t["ok"], "error": t["err"], "skipped": t["warn"], "working": t["busy"],
                  "queued": t["text_mute"]}
        if item.status in colors:
            self.glyph(p, P["status"], ICON[item.status], colors[item.status],
                       hover=part == "status", angle=self.spin if working else 0)
        p.restore()

    def glyph(self, p, r, glyph, color, hover=False, angle=0, size=11.0):
        if hover:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(self.win.theme["hover"]))
            p.drawRoundedRect(QRectF(r.center().x() - 14, r.center().y() - 14, 29, 29), 6, 6)
        p.save()
        f = QFont(ICON_FONT)
        f.setPointSizeF(size)
        p.setFont(f)
        p.setPen(QColor(color))
        if angle:
            c = QRectF(r).center()
            p.translate(c)
            p.rotate(angle)
            p.translate(-c)
        p.drawText(QRectF(r), Qt.AlignCenter, glyph)
        p.restore()

    def editorEvent(self, event, model, opt, index):
        item = index.data(Qt.UserRole)
        et = event.type()
        if item is None or et not in (QEvent.MouseMove, QEvent.MouseButtonPress,
                                      QEvent.MouseButtonRelease, QEvent.MouseButtonDblClick):
            return False
        part = self.hit(event.position().toPoint(), opt.rect, item)
        if et == QEvent.MouseMove:
            new = (index.row(), part)
            if new != self.hover:
                self.hover = new
                self.win.view.viewport().update()
                self.win.view.viewport().setCursor(
                    Qt.PointingHandCursor if part in self.BUTTONS else Qt.ArrowCursor)
            return False
        if part not in self.BUTTONS or event.button() != Qt.LeftButton:
            return False
        if et == QEvent.MouseButtonRelease:
            if part == "remove":
                QTimer.singleShot(0, lambda: self.win.remove_items([item]))
            elif part == "folder" and item.dst:
                show_in_explorer(item.dst)
            elif part == "status":
                self.win.show_details(item)
        return True  # buttons don't change the selection

    def helpEvent(self, event, view, opt, index):
        item = index.data(Qt.UserRole)
        if event.type() != QEvent.ToolTip or item is None:
            return super().helpEvent(event, view, opt, index)
        part = self.hit(event.pos(), opt.rect, item)
        if part == "remove":
            tip = "Remove from the list (Del)"
        elif part == "folder":
            tip = f"Show {item.dst.name} in Explorer"
        elif part == "status":
            tip = f"{STATUS_TEXT[item.status]} - click for details"
        elif part == "size" and item.out_size:
            change = item.out_size / item.size - 1 if item.size else 0
            tip = f"Original {human(item.size)}, converted {human(item.out_size)}" + (
                f" ({-change:.0%} smaller)" if change < 0 else f" ({change:.0%} larger)" if change > 0 else "")
        else:
            tip = str(item.src)
        QToolTip.showText(event.globalPos(), tip, view)
        return True


# ---------------------------------------------------------------- styling

QSS = Template("""
QWidget { color: $text; font-family: "Segoe UI Variable Text", "Segoe UI"; font-size: 10pt; }
QMainWindow, QDialog { background: $bg; }
QToolTip { background: $surface2; color: $text; border: 1px solid $border_strong; padding: 5px 7px; }
QMenu { background: $surface; border: 1px solid $border_strong; padding: 4px; }
QMenu::item { padding: 6px 26px 6px 14px; border-radius: 4px; }
QMenu::item:selected { background: $selection; }
QMenu::item:disabled { color: $disabled_text; }
QMenu::separator { height: 1px; background: $border; margin: 4px 6px; }

#dropZone { border: 1px dashed $border_strong; border-radius: 12px; }
#dropZone[dragging="true"] { border: 2px dashed $focus; background: $surface; }
QListView { background: transparent; border: none; outline: none; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 0; }
QScrollBar::handle:vertical { background: $border_strong; border-radius: 4px; min-height: 30px; margin: 0 2px; }
QScrollBar::handle:vertical:hover { background: $text_mute; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }

#emptyTitle { font-size: 15pt; font-weight: 600; }
#emptySub { color: $text_dim; }

#banner { background: $surface; border: 1px solid $border; border-radius: 10px; }
#banner[kind="ok"] { border-left: 4px solid $ok; }
#banner[kind="warn"] { border-left: 4px solid $warn; }
#banner[kind="info"] { border-left: 4px solid $busy; }
#banner QLabel { background: transparent; }
#bannerIcon { font-family: "ICONFONT"; font-size: 14pt; }
#bannerIcon[kind="ok"] { color: $ok; }
#bannerIcon[kind="warn"] { color: $warn; }
#bannerIcon[kind="info"] { color: $busy; }
#bannerText { font-weight: 600; }
QPushButton#link { background: transparent; border: none; color: $link; font-weight: 600;
    padding: 5px 9px; border-radius: 6px; }
QPushButton#link:hover { background: $hover; }
QPushButton#link:focus { border: 2px solid $focus; }

#toolbar, #panel { background: $surface; border: 1px solid $border; border-radius: 12px; }
#panel QLabel { background: transparent; }
#heading { color: $text_dim; font-size: 9pt; font-weight: 600; }
#value { color: $text; font-size: 9pt; }
#summary { color: $text_dim; }
#progressText { color: $text_dim; font-size: 9pt; }
QProgressBar { background: $surface2; border: none; border-radius: 3px; max-height: 6px; min-height: 6px; }
QProgressBar::chunk { background: $busy; border-radius: 3px; }

QToolButton#toolBtn { font-family: "ICONFONT"; font-size: 15pt; color: $text; background: transparent;
    border: 2px solid transparent; border-radius: 8px; min-width: 42px; min-height: 40px; }
QToolButton#toolBtn:hover { background: $hover; }
QToolButton#toolBtn:focus { border-color: $focus; }
QToolButton#toolBtn:disabled { color: $disabled_text; }
QToolButton#rowBtn { font-family: "ICONFONT"; font-size: 10pt; color: $text_dim; background: transparent;
    border: 2px solid transparent; border-radius: 6px; min-width: 28px; min-height: 28px; }
QToolButton#rowBtn:hover { background: $hover; color: $text; }
QToolButton#rowBtn:focus { border-color: $focus; }

QPushButton { background: $surface2; color: $text; border: 1px solid $border_strong; border-radius: 8px;
    padding: 8px 18px; }
QPushButton:hover { background: $hover; }
QPushButton:focus { border: 2px solid $focus; }
QPushButton#primary { background: $accent; color: $accent_text; font-weight: 700; font-size: 10.5pt;
    border: 2px solid $accent; border-radius: 8px; padding: 11px; }
QPushButton#primary:hover { background: $accent_hover; border-color: $accent_hover; }
QPushButton#primary:focus { border-color: $focus; }
QPushButton#primary[stop="true"] { background: $surface2; color: $text; border: 2px solid $border_strong; }
QPushButton#primary[stop="true"]:hover { background: $hover; }
QPushButton#primary:disabled { background: $disabled_bg; color: $disabled_text; border-color: $disabled_bg; }

QComboBox { background: $surface2; border: 1px solid $border; border-radius: 6px; padding: 6px 10px; }
QComboBox:hover { border-color: $border_strong; }
QComboBox:focus { border: 2px solid $focus; }
QComboBox:disabled { color: $disabled_text; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox::down-arrow { image: url(ARROW_SVG); width: 10px; height: 10px; }
QComboBox QAbstractItemView { background: $surface; border: 1px solid $border_strong;
    selection-background-color: $selection; selection-color: $text; outline: none; padding: 2px; }
QSlider { min-height: 24px; }
QSlider::groove:horizontal { height: 4px; background: $border_strong; border-radius: 2px; }
QSlider::sub-page:horizontal { background: $accent; border-radius: 2px; }
QSlider::handle:horizontal { background: $accent; border: 3px solid $surface; width: 12px; height: 12px;
    margin: -7px 0; border-radius: 9px; }
QSlider::handle:horizontal:focus { border-color: $focus; }
QSlider::sub-page:horizontal:disabled, QSlider::handle:horizontal:disabled { background: $disabled_text; }

QCheckBox { spacing: 10px; background: transparent; }
QCheckBox::indicator { width: 18px; height: 18px; border: 1px solid $border_strong; border-radius: 4px;
    background: $surface2; }
QCheckBox::indicator:hover, QCheckBox::indicator:focus { border: 2px solid $focus; }
QCheckBox::indicator:checked { background: $accent; border-color: $accent; image: url(CHECK_SVG); }
QCheckBox::indicator:disabled { background: $disabled_bg; border-color: $disabled_bg; }
QCheckBox:disabled { color: $disabled_text; }
#note { color: $text_dim; font-size: 9pt; }
""")


def write_ui_icons(name: str, t: dict) -> dict:
    """Write the two small SVG icons the stylesheet needs (per theme) to a temp folder."""
    folder = Path(tempfile.gettempdir()) / "kdl_heic2jpg_ui"
    folder.mkdir(exist_ok=True)
    svgs = {
        "CHECK_SVG": f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><path d="M3.5 8.5l3 3 6-7"'
                     f' fill="none" stroke="{t["accent_text"]}" stroke-width="2" stroke-linecap="round"'
                     f' stroke-linejoin="round"/></svg>',
        "ARROW_SVG": f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><path d="M1.5 3.5l3.5 3.5 3.5-3.5"'
                     f' fill="none" stroke="{t["text_dim"]}" stroke-width="1.5" stroke-linecap="round"'
                     f' stroke-linejoin="round"/></svg>',
    }
    paths = {}
    for key, svg in svgs.items():
        f = folder / f"{key.lower()}_{name}.svg"
        f.write_text(svg, encoding="utf-8")
        paths[key] = f.as_posix()
    return paths


def apply_theme(app: QApplication, name: str) -> dict:
    t = THEMES[name]
    pal = QPalette()
    for role, key in ((QPalette.Window, "bg"), (QPalette.WindowText, "text"), (QPalette.Base, "surface2"),
                      (QPalette.AlternateBase, "surface"), (QPalette.Text, "text"),
                      (QPalette.Button, "surface2"), (QPalette.ButtonText, "text"),
                      (QPalette.Highlight, "selection"), (QPalette.HighlightedText, "text"),
                      (QPalette.ToolTipBase, "surface2"), (QPalette.ToolTipText, "text"),
                      (QPalette.PlaceholderText, "text_mute")):
        pal.setColor(role, QColor(t[key]))
    app.setPalette(pal)
    qss = QSS.substitute(t).replace("ICONFONT", ICON_FONT)
    for key, path in write_ui_icons(name, t).items():
        qss = qss.replace(key, path)
    app.setStyleSheet(qss)
    return t


def system_prefers_dark() -> bool:
    hints = QGuiApplication.styleHints()
    if hasattr(hints, "colorScheme") and hints.colorScheme() != Qt.ColorScheme.Unknown:
        return hints.colorScheme() == Qt.ColorScheme.Dark
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except OSError:
        return True


# ---------------------------------------------------------------- dialogs

class SettingsDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win, s = win, win.settings
        self.setWindowTitle("Settings")
        self.setMinimumWidth(500)
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 22, 24, 20)
        v.setSpacing(8)

        v.addWidget(heading("APPEARANCE"))
        self.theme = QComboBox()
        self.theme.setAccessibleName("Appearance")
        for label, key in (("Follow Windows", "system"), ("Dark", "dark"), ("Light", "light")):
            self.theme.addItem(label, key)
        self.theme.setCurrentIndex(max(0, self.theme.findData(s.value("theme", "system", type=str))))
        v.addWidget(self.theme)

        v.addSpacing(12)
        v.addWidget(heading("EXISTING FILES"))
        self.overwrite = QCheckBox("Overwrite files that already exist (otherwise they are skipped)")
        self.overwrite.setChecked(s.value("overwrite", False, type=bool))
        v.addWidget(self.overwrite)

        v.addSpacing(12)
        v.addWidget(heading("WINDOWS EXPLORER"))
        self.ctx = QCheckBox('Add "Convert to JPG with KDL" to the right-click menu')
        self.ctx.setChecked(context_menu_command() is not None)
        self.ctx.setEnabled(IS_FROZEN and sys.platform == "win32")
        v.addWidget(self.ctx)
        note = QLabel("Appears when you right-click HEIC photos or folders. On Windows 11 it is under "
                      "\"Show more options\"." if IS_FROZEN else
                      "Available in the built .exe version of the app.")
        note.setObjectName("note")
        note.setWordWrap(True)
        v.addWidget(note)

        v.addSpacing(12)
        v.addWidget(heading("KEYBOARD SHORTCUTS"))
        keys = QLabel("Ctrl+O  add photos  ·  Ctrl+Shift+O  add folder  ·  Del  remove selected\n"
                      "Ctrl+Enter  convert all  ·  Esc  stop  ·  Ctrl+,  settings")
        keys.setObjectName("note")
        v.addWidget(keys)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        v.addSpacing(10)
        v.addWidget(buttons)

    def accept(self):
        s = self.win.settings
        s.setValue("overwrite", self.overwrite.isChecked())
        if s.value("theme", "system", type=str) != self.theme.currentData():
            s.setValue("theme", self.theme.currentData())
            self.win.update_theme()
        if self.ctx.isEnabled() and self.ctx.isChecked() != (context_menu_command() is not None):
            try:
                set_context_menu(self.ctx.isChecked())
            except OSError as e:
                QMessageBox.warning(self, "Settings", f"Could not change the Explorer menu:\n{e}")
        super().accept()


class Banner(QFrame):
    """Message strip above the list: scanning, finished, stopped, warnings."""

    def __init__(self, win):
        super().__init__()
        self.setObjectName("banner")
        h = QHBoxLayout(self)
        h.setContentsMargins(14, 8, 8, 8)
        h.setSpacing(6)
        self.icon = QLabel()
        self.icon.setObjectName("bannerIcon")
        self.text = QLabel()
        self.text.setObjectName("bannerText")
        self.text.setWordWrap(True)
        self.open_btn = link_button("Open folder")
        self.retry_btn = link_button("Retry failed")
        self.clear_btn = link_button("Clear converted")
        self.close_btn = tool_button(ICON["remove"], "Dismiss", "rowBtn")
        self.open_btn.clicked.connect(win.open_output_folder)
        self.retry_btn.clicked.connect(lambda: win.convert_all(only_failed=True))
        self.clear_btn.clicked.connect(win.clear_converted)
        self.close_btn.clicked.connect(self.dismiss)
        self.last_result = None
        h.addWidget(self.icon)
        h.addSpacing(4)
        h.addWidget(self.text, 1)
        for w in (self.open_btn, self.retry_btn, self.clear_btn, self.close_btn):
            h.addWidget(w)
        self.hide()

    def dismiss(self):
        self.last_result = None
        self.hide()

    def restore(self):
        if self.last_result:
            self.show_msg(*self.last_result)
        else:
            self.hide()

    def show_msg(self, kind: str, text: str, actions=(), closable=True):
        glyph = {"ok": ICON["done"], "warn": ICON["warning"], "info": ICON["scan"]}[kind]
        self.icon.setText(glyph)
        self.text.setText(text)
        for w in (self, self.icon):
            w.setProperty("kind", kind)
        repolish(self, self.icon)
        self.open_btn.setVisible("open" in actions)
        self.retry_btn.setVisible("retry" in actions)
        self.clear_btn.setVisible("clear" in actions)
        self.close_btn.setVisible(closable)
        self.show()


# ---------------------------------------------------------------- main window

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setAcceptDrops(True)
        self.setMinimumSize(960, 600)
        self.settings = QSettings("KDL", "HEIC-2-JPG Converter")
        self.theme = THEMES["dark"]
        self._theming = False

        self.model = FileModel()
        self.by_id: dict[int, FileItem] = {}
        self.known: set[str] = set()
        self.next_id = 0
        self.busy = False
        self.cancel = threading.Event()
        self.run = {}
        self.scans: dict[int, list] = {}  # scan id -> [found, added, paths]
        self.next_scan = 0
        self.auto_convert = False
        self.last_output_dirs: set[Path] = set()

        # a few photos at a time: fast, keeps memory use low with big 48 MP photos, and lets Stop work
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(max(2, min(6, (os.cpu_count() or 4) - 1)))
        self.thumb_pool = QThreadPool(self)
        self.thumb_pool.setMaxThreadCount(2)
        self.scan_pool = QThreadPool(self)
        self.scan_pool.setMaxThreadCount(1)
        self.signals = Signals()
        self.signals.started.connect(self.on_started)
        self.signals.converted.connect(self.on_converted)
        self.signals.thumb.connect(self.on_thumb)
        self.signals.scan_batch.connect(self.on_scan_batch)
        self.signals.scan_done.connect(self.on_scan_done)
        self.taskbar = None
        self.tray = None
        self.keyboard_nav = False

        self.build_ui()
        self.build_actions()
        self.spinner = QTimer(self)
        self.spinner.setInterval(70)
        self.spinner.timeout.connect(self.tick_spinner)

        geometry = self.settings.value("geometry")
        if geometry is None or not self.restoreGeometry(geometry):
            self.resize(1180, 720)
        self.update_theme()
        hints = QGuiApplication.styleHints()
        if hasattr(hints, "colorSchemeChanged"):
            hints.colorSchemeChanged.connect(lambda *_: self.on_system_theme())
        self.refresh()

    # ---------------------------------------------------------------- UI
    def build_ui(self):
        central = QWidget()
        root = QHBoxLayout(central)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(18)
        self.setCentralWidget(central)

        # left: banner + empty state / list
        self.drop_zone = QFrame()
        self.drop_zone.setObjectName("dropZone")
        dz = QVBoxLayout(self.drop_zone)
        dz.setContentsMargins(10, 10, 2, 2)
        dz.setSpacing(10)
        self.banner = Banner(self)
        dz.addWidget(self.banner)

        self.stack = QStackedWidget()
        self.stack.addWidget(self.build_empty_state())
        self.view = QListView()
        self.view.setAccessibleName("Photo queue")
        self.view.setModel(self.model)
        self.delegate = RowDelegate(self)
        self.view.setItemDelegate(self.delegate)
        self.view.setUniformItemSizes(True)
        self.view.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.view.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.view.verticalScrollBar().setSingleStep(24)
        self.view.setMouseTracking(True)
        self.view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self.list_menu)
        self.view.viewport().installEventFilter(self)
        self.view.installEventFilter(self)
        self.view.doubleClicked.connect(lambda idx: self.show_details(idx.data(Qt.UserRole)))
        self.stack.addWidget(self.view)
        dz.addWidget(self.stack, 1)
        root.addWidget(self.drop_zone, 1)

        # right: toolbar + options
        side = QWidget()
        side.setFixedWidth(280)
        right = QVBoxLayout(side)
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(14)

        toolbar = QFrame()
        toolbar.setObjectName("toolbar")
        tb = QHBoxLayout(toolbar)
        tb.setContentsMargins(12, 8, 12, 8)
        self.add_files_btn = tool_button(ICON["add_file"], "Add photos (Ctrl+O)", "toolBtn")
        self.add_folder_btn = tool_button(ICON["add_folder"], "Add a folder, including subfolders (Ctrl+Shift+O)", "toolBtn")
        self.settings_btn = tool_button(ICON["settings"], "Settings (Ctrl+,)", "toolBtn")
        self.clear_btn = tool_button(ICON["clear"], "Clear all", "toolBtn")
        self.add_files_btn.clicked.connect(self.add_files_dialog)
        self.add_folder_btn.clicked.connect(self.add_folder_dialog)
        self.settings_btn.clicked.connect(self.open_settings)
        self.clear_btn.clicked.connect(self.clear_all)
        for b in (self.add_files_btn, self.add_folder_btn, self.settings_btn, self.clear_btn):
            tb.addWidget(b)
        right.addWidget(toolbar)

        panel = QFrame()
        panel.setObjectName("panel")
        pv = QVBoxLayout(panel)
        pv.setContentsMargins(22, 20, 22, 20)
        pv.setSpacing(6)

        pv.addWidget(heading("FORMAT"))
        self.format = QComboBox()
        self.format.setAccessibleName("Output format")
        self.format.addItem("JPG", "JPG")
        self.format.addItem("PNG (lossless, larger)", "PNG")
        self.format.setCurrentIndex(max(0, self.format.findData(self.settings.value("format", "JPG", type=str))))
        pv.addWidget(self.format)
        pv.addSpacing(10)

        qrow = QHBoxLayout()
        qrow.addWidget(heading("QUALITY"))
        qrow.addStretch()
        self.quality_value = QLabel()
        self.quality_value.setObjectName("value")
        qrow.addWidget(self.quality_value)
        pv.addLayout(qrow)
        self.quality = QSlider(Qt.Horizontal)
        self.quality.setAccessibleName("JPG quality")
        self.quality.setRange(40, 100)
        self.quality.setPageStep(5)
        self.quality.setValue(self.settings.value("quality", 92, type=int))
        pv.addWidget(self.quality)
        pv.addSpacing(10)

        pv.addWidget(heading("METADATA"))
        self.meta = QComboBox()
        self.meta.setAccessibleName("Metadata")
        self.meta.setToolTip("Metadata is the date, camera details and GPS location stored in the photo.")
        for label, key in (("Keep all (date, camera, location)", "all"),
                           ("Keep, but remove location", "no_gps"),
                           ("Remove all metadata", "none")):
            self.meta.addItem(label, key)
        self.meta.setCurrentIndex(max(0, self.meta.findData(self.settings.value("meta", "all", type=str))))
        pv.addWidget(self.meta)
        pv.addSpacing(10)

        pv.addWidget(heading("SAVE TO"))
        self.save_to = QComboBox()
        self.save_to.setAccessibleName("Save converted photos to")
        self.save_to.activated.connect(self.on_save_to)
        self.reload_save_to()
        pv.addWidget(self.save_to)

        pv.addStretch()
        self.summary = QLabel()
        self.summary.setObjectName("summary")
        self.summary.setAlignment(Qt.AlignCenter)
        self.summary.setWordWrap(True)
        pv.addWidget(self.summary)
        pv.addSpacing(4)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setAccessibleName("Conversion progress")
        self.progress_text = QLabel()
        self.progress_text.setObjectName("progressText")
        self.progress_text.setAlignment(Qt.AlignCenter)
        pv.addWidget(self.progress)
        pv.addWidget(self.progress_text)
        self.progress.hide()
        self.progress_text.hide()
        pv.addSpacing(4)
        self.convert_btn = QPushButton()
        self.convert_btn.setObjectName("primary")
        self.convert_btn.setCursor(Qt.PointingHandCursor)
        self.convert_btn.clicked.connect(lambda: self.stop() if self.busy else self.convert_all())
        pv.addWidget(self.convert_btn)
        right.addWidget(panel, 1)
        root.addWidget(side)

        self.format.currentIndexChanged.connect(self.on_options_changed)
        self.quality.valueChanged.connect(self.on_options_changed)
        self.meta.currentIndexChanged.connect(self.on_options_changed)
        self.on_options_changed()

    def build_empty_state(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.addStretch()
        logo = QLabel()
        logo.setPixmap(QIcon(resource("app.ico")).pixmap(96, 96))
        logo.setAlignment(Qt.AlignCenter)
        title = QLabel("Drop HEIC photos or folders here")
        title.setObjectName("emptyTitle")
        title.setAlignment(Qt.AlignCenter)
        sub = QLabel("Subfolders are included. Your original photos are never changed.")
        sub.setObjectName("emptySub")
        sub.setAlignment(Qt.AlignCenter)
        buttons = QHBoxLayout()
        buttons.addStretch()
        add_files = QPushButton("Add photos")
        add_folder = QPushButton("Add folder")
        add_files.setToolTip("Ctrl+O")
        add_folder.setToolTip("Ctrl+Shift+O")
        add_files.clicked.connect(self.add_files_dialog)
        add_folder.clicked.connect(self.add_folder_dialog)
        for b in (add_files, add_folder):
            b.setCursor(Qt.PointingHandCursor)
            buttons.addWidget(b)
        buttons.addStretch()
        v.addWidget(logo)
        v.addSpacing(14)
        v.addWidget(title)
        v.addWidget(sub)
        v.addSpacing(18)
        v.addLayout(buttons)
        v.addStretch()
        return w

    def build_actions(self):
        def act(keys, fn):
            a = QAction(self)
            a.setShortcuts([QKeySequence(k) for k in keys])
            a.triggered.connect(fn)
            self.addAction(a)
            return a
        act(["Ctrl+O"], self.add_files_dialog)
        act(["Ctrl+Shift+O"], self.add_folder_dialog)
        act(["Ctrl+,"], self.open_settings)
        act(["Delete"], lambda: self.remove_items(self.selected_items()))
        act(["Ctrl+Return", "Ctrl+Enter"], lambda: None if self.busy else self.convert_all())
        act(["Escape"], lambda: self.stop() if self.busy else None)

    # ---------------------------------------------------------------- theme
    def update_theme(self):
        if self._theming:
            return
        self._theming = True
        choice = self.settings.value("theme", "system", type=str)
        hints = QGuiApplication.styleHints()
        if hasattr(hints, "setColorScheme"):  # also gives the title bar the right colour
            hints.setColorScheme({"dark": Qt.ColorScheme.Dark, "light": Qt.ColorScheme.Light}
                                 .get(choice, Qt.ColorScheme.Unknown))
        name = choice if choice in THEMES else ("dark" if system_prefers_dark() else "light")
        self.theme = apply_theme(QApplication.instance(), name)
        self.view.viewport().update()
        self._theming = False

    def on_system_theme(self):
        if self.settings.value("theme", "system", type=str) == "system":
            self.update_theme()

    # ---------------------------------------------------------------- options
    def on_options_changed(self, *_):
        fmt = self.format.currentData()
        self.quality_value.setText(f"{self.quality.value()}% · {quality_label(self.quality.value())}"
                                   if fmt == "JPG" else "Lossless")
        self.quality.setEnabled(fmt == "JPG" and not self.busy)
        self.settings.setValue("format", fmt)
        self.settings.setValue("quality", self.quality.value())
        self.settings.setValue("meta", self.meta.currentData())

    def reload_save_to(self):
        cb = self.save_to
        cb.blockSignals(True)
        cb.clear()
        cb.addItem("Next to the originals", "same")
        out = self.settings.value("out_dir", "", type=str)
        if out:
            shown = QFontMetrics(cb.font()).elidedText(out, Qt.ElideMiddle, 200)
            cb.addItem(shown, "custom")
            cb.setItemData(1, out, Qt.ToolTipRole)
        cb.addItem("Choose a folder…", "choose")
        custom = self.settings.value("out_mode", "same", type=str) == "custom" and out
        cb.setCurrentIndex(1 if custom else 0)
        cb.setToolTip(out if custom else "Each converted photo is saved in the same folder as its original.")
        cb.blockSignals(False)

    def on_save_to(self, i):
        choice = self.save_to.itemData(i)
        if choice == "choose":
            d = QFileDialog.getExistingDirectory(self, "Save converted photos to",
                                                 self.settings.value("out_dir", "", type=str))
            if d:
                self.settings.setValue("out_dir", str(Path(d)))
                self.settings.setValue("out_mode", "custom")
        else:
            self.settings.setValue("out_mode", choice)
        self.reload_save_to()

    def open_settings(self):
        if not self.busy:
            SettingsDialog(self).exec()

    # ---------------------------------------------------------------- adding files
    def add_files_dialog(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Add HEIC photos", self.settings.value("last_dir", "", type=str),
            "HEIC photos (*.heic *.heif)")
        if files:
            self.settings.setValue("last_dir", str(Path(files[0]).parent))
            self.add_paths([Path(f) for f in files])

    def add_folder_dialog(self):
        d = QFileDialog.getExistingDirectory(self, "Add folder", self.settings.value("last_dir", "", type=str))
        if d:
            self.settings.setValue("last_dir", d)
            self.add_paths([Path(d)])

    def add_paths(self, paths, auto_convert=False):
        paths = [Path(p) for p in paths]
        if not paths:
            return
        self.auto_convert = self.auto_convert or auto_convert
        scan_id = self.next_scan
        self.next_scan += 1
        self.scans[scan_id] = [0, 0, paths]
        self.scan_pool.start(ScanJob(scan_id, paths, self.signals))
        self.show_scanning()
        self.refresh()

    def show_scanning(self):
        found = sum(s[0] for s in self.scans.values())
        self.banner.show_msg("info", f"Looking for HEIC photos… {found:,} found", closable=False)

    def on_scan_batch(self, scan_id, batch):
        new = []
        for src, root, size in batch:
            key = os.path.normcase(os.path.abspath(src))
            if key in self.known:
                continue
            self.known.add(key)
            item = FileItem(self.next_id, src, root, size)
            self.next_id += 1
            self.by_id[item.id] = item
            new.append(item)
        self.model.add(new)
        if scan_id in self.scans:
            self.scans[scan_id][0] += len(batch)
            self.scans[scan_id][1] += len(new)
        self.show_scanning()
        self.refresh()

    def on_scan_done(self, scan_id, total):
        found, added, paths = self.scans.pop(scan_id, [0, 0, []])
        if self.scans:
            self.show_scanning()
            return
        if total == 0:
            where = paths[0].name if len(paths) == 1 else "the items you added"
            self.banner.show_msg("warn", f"No HEIC photos found in {where}.")
        elif added == 0:
            self.banner.show_msg("info", "Those photos are already in the list.")
        else:
            self.banner.restore()
        self.refresh()
        if self.auto_convert and not self.busy:
            self.auto_convert = False
            self.convert_all()

    # ---------------------------------------------------------------- removing files
    def selected_items(self):
        return [i.data(Qt.UserRole) for i in self.view.selectionModel().selectedIndexes()]

    def remove_items(self, items):
        items = [it for it in items if it and it.status not in ("queued", "working")]
        if not items:
            return
        self.model.remove(items)
        for it in items:
            self.by_id.pop(it.id, None)
            self.known.discard(os.path.normcase(os.path.abspath(it.src)))
        self.refresh()

    def clear_all(self):
        n = len(self.model.items)
        if self.busy or not n:
            return
        if QMessageBox.question(self, "Clear all", f"Remove all {n:,} photos from the list?\n\n"
                                "Your files are not deleted.") != QMessageBox.Yes:
            return
        self.model.clear()
        self.by_id.clear()
        self.known.clear()
        self.banner.dismiss()
        self.refresh()

    def clear_converted(self):
        self.remove_items([it for it in self.model.items if it.status == "ok"])
        self.banner.clear_btn.hide()
        if self.banner.last_result:
            kind, text, actions = self.banner.last_result
            self.banner.last_result = (kind, text, [a for a in actions if a != "clear"])

    def list_menu(self, pos):
        idx = self.view.indexAt(pos)
        if idx.isValid() and not self.view.selectionModel().isSelected(idx):
            self.view.setCurrentIndex(idx)
        item = idx.data(Qt.UserRole) if idx.isValid() else None
        sel = self.selected_items()
        m = QMenu(self)
        a_remove = m.addAction("Remove from list\tDel")
        a_remove.setEnabled(bool(sel) and not all(it.status in ("queued", "working") for it in sel))
        a_show = m.addAction("Show converted photo in Explorer")
        a_show.setEnabled(bool(item and item.status == "ok"))
        a_orig = m.addAction("Show original in Explorer")
        a_orig.setEnabled(item is not None)
        a_info = m.addAction("Details…")
        a_info.setEnabled(item is not None)
        m.addSeparator()
        a_conv = m.addAction("Clear converted")
        a_conv.setEnabled(any(it.status == "ok" for it in self.model.items) and not self.busy)
        a_all = m.addAction("Clear all…")
        a_all.setEnabled(not self.busy)
        chosen = m.exec(self.view.viewport().mapToGlobal(pos))
        if chosen == a_remove:
            self.remove_items(sel)
        elif chosen == a_show:
            show_in_explorer(item.dst)
        elif chosen == a_orig:
            show_in_explorer(item.src)
        elif chosen == a_info:
            self.show_details(item)
        elif chosen == a_conv:
            self.clear_converted()
        elif chosen == a_all:
            self.clear_all()

    def show_details(self, item):
        if item is None:
            return
        box = QMessageBox(self)
        box.setWindowTitle(STATUS_TEXT[item.status])
        box.setIcon(QMessageBox.Warning if item.status == "error" else QMessageBox.Information)
        lines = [f"<b>{item.src.name}</b>", str(item.src.parent), ""]
        lines.append(item.msg.replace("\n", "<br>") if item.msg else STATUS_TEXT[item.status] + ".")
        if item.status == "ok" and item.out_size and item.size:
            lines.append(f"<br>{human(item.size)} → {human(item.out_size)}")
        box.setText("<br>".join(lines))
        show = box.addButton("Show in Explorer", QMessageBox.ActionRole) if item.status == "ok" else None
        box.addButton(QMessageBox.Close)
        box.exec()
        if show is not None and box.clickedButton() == show:
            show_in_explorer(item.dst)

    # ---------------------------------------------------------------- thumbnails
    def request_thumb(self, item):
        item.thumb_state = 1
        self.thumb_pool.start(ThumbJob(item.id, item.src, self.signals))

    def on_thumb(self, item_id, image):
        item = self.by_id.get(item_id)
        if item is None:
            return
        if image.isNull():
            item.thumb_state = 3
        else:
            item.thumb, item.thumb_state = QPixmap.fromImage(image), 2
        self.model.changed(item)

    # ---------------------------------------------------------------- converting
    def dst_for(self, item, ext: str) -> Path:
        out_dir = self.settings.value("out_dir", "", type=str)
        if self.settings.value("out_mode", "same", type=str) == "custom" and out_dir:
            return Path(out_dir) / item.src.relative_to(item.root).parent / (item.src.stem + ext)
        return item.src.with_suffix(ext)

    def convert_all(self, only_failed=False):
        if self.busy:
            return
        if self.scans:  # still adding files: convert when the scan is done
            self.auto_convert = True
            return
        todo = [it for it in self.model.items
                if (it.status == "error" if only_failed else it.status != "ok")]
        if not todo:
            self.banner.show_msg("info", "Everything in the list is already converted.")
            return
        fmt = self.format.currentData()
        opts = dict(fmt=fmt, quality=self.quality.value(), meta=self.meta.currentData(),
                    overwrite=self.settings.value("overwrite", False, type=bool))
        ext = ".jpg" if fmt == "JPG" else ".png"
        self.cancel = threading.Event()
        self.run = dict(total=len(todo), done=0, ok=0, skipped=0, error=0, pending=0,
                        start=time.monotonic(), saved=0)
        self.last_output_dirs = set()
        self.banner.dismiss()
        self.set_busy(True)
        for it in todo:
            it.dst = self.dst_for(it, ext)
            it.status, it.msg, it.out_size = "queued", "", None
            self.pool.start(ConvertJob(it.id, it.src, it.dst, opts, self.cancel, self.signals))
        self.view.viewport().update()
        self.update_progress()

    def stop(self):
        if self.busy and not self.cancel.is_set():
            self.cancel.set()
            self.convert_btn.setText("STOPPING…")
            self.convert_btn.setEnabled(False)

    def on_started(self, item_id):
        item = self.by_id.get(item_id)
        if item:
            item.status = "working"
            self.model.changed(item)

    def on_converted(self, item_id, status, msg, out_size):
        r = self.run
        r["done"] += 1
        r[status] = r.get(status, 0) + 1
        item = self.by_id.get(item_id)
        if item:
            item.status, item.msg, item.out_size = status, msg, out_size or None
            if status == "ok":
                self.last_output_dirs.add(item.dst.parent)
                if item.size:
                    r["saved"] += item.size - out_size
            self.model.changed(item)
        self.update_progress()
        if r["done"] >= r["total"]:
            self.finish()

    def update_progress(self):
        r = self.run
        self.progress.setMaximum(r["total"])
        self.progress.setValue(r["done"])
        text = f"{r['done']:,} / {r['total']:,}"
        if self.cancel.is_set():
            text += " · stopping"
        elif r["done"] >= 3:
            elapsed = time.monotonic() - r["start"]
            text += " · " + eta_text(elapsed / r["done"] * (r["total"] - r["done"]))
        self.progress_text.setText(text)
        if self.taskbar is None:
            self.taskbar = TaskbarProgress(self)
        self.taskbar.set(r["done"], r["total"], TaskbarProgress.ERROR if r["error"] else TaskbarProgress.NORMAL)
        self.refresh_summary()

    def finish(self):
        r = self.run
        stopped = self.cancel.is_set()
        self.set_busy(False)
        self.taskbar.clear()
        parts = [f"{r['ok']:,} converted"]
        if r["skipped"]:
            parts.append(f"{r['skipped']:,} skipped")
        if r["error"]:
            parts.append(f"{r['error']:,} failed")
        if stopped:
            parts.append(f"{r['pending']:,} not started")
        text = ("Stopped: " if stopped else "Done: ") + " · ".join(parts)
        if r["ok"] and r["saved"] > 0:
            text += f"  ·  {human(r['saved'])} smaller in total"
        actions = []
        if r["ok"]:
            actions += ["open", "clear"]
        if r["error"]:
            actions.append("retry")
        self.banner.last_result = ("warn" if (r["error"] or stopped) else "ok", text, actions)
        self.banner.show_msg(*self.banner.last_result)
        self.notify(text)
        self.refresh()
        if self.auto_convert and not stopped:
            self.auto_convert = False
            QTimer.singleShot(0, self.convert_all)

    def notify(self, text):
        if self.isActiveWindow():
            return
        QApplication.alert(self, 0)
        if QSystemTrayIcon.isSystemTrayAvailable():
            if self.tray is None:
                self.tray = QSystemTrayIcon(self.windowIcon(), self)
                self.tray.messageClicked.connect(self.bring_to_front)
            self.tray.show()
            self.tray.showMessage(APP_NAME, text, self.windowIcon(), 6000)
            QTimer.singleShot(8000, self.tray.hide)

    def open_output_folder(self):
        dirs = [str(d) for d in self.last_output_dirs]
        if not dirs:
            return
        try:
            folder = os.path.commonpath(dirs)
        except ValueError:  # different drives
            folder = dirs[0]
        os.startfile(folder)

    def set_busy(self, busy: bool):
        self.busy = busy
        for w in (self.clear_btn, self.settings_btn, self.format, self.meta, self.save_to):
            w.setEnabled(not busy)
        self.convert_btn.setProperty("stop", busy)
        repolish(self.convert_btn)
        self.progress.setVisible(busy)
        self.progress_text.setVisible(busy)
        if busy:
            self.spinner.start()
        else:
            self.spinner.stop()
        self.on_options_changed()
        self.refresh()

    def tick_spinner(self):
        self.delegate.spin = (self.delegate.spin + 30) % 360
        self.view.viewport().update()

    # ---------------------------------------------------------------- state
    def refresh(self):
        n = len(self.model.items)
        self.stack.setCurrentIndex(1 if n else 0)
        self.clear_btn.setEnabled(n > 0 and not self.busy)
        if self.busy:
            if not self.cancel.is_set():
                self.convert_btn.setText("■   STOP")
                self.convert_btn.setToolTip("Stop after the photos being converted now (Esc)")
                self.convert_btn.setEnabled(True)
        else:
            pending = sum(1 for it in self.model.items if it.status != "ok")
            self.convert_btn.setText("▷   CONVERT ALL")
            self.convert_btn.setToolTip("Convert all photos in the list (Ctrl+Enter)")
            self.convert_btn.setEnabled(pending > 0 and not self.scans)
        self.refresh_summary()

    def refresh_summary(self):
        items = self.model.items
        n = len(items)
        total = sum(it.size or 0 for it in items)
        lines = [f"{n:,} photo{'s' if n != 1 else ''} in the list" + (f" · {human(total)}" if n else "")]
        counts = {}
        for it in items:
            counts[it.status] = counts.get(it.status, 0) + 1
        details = [f"{counts[k]:,} {label}" for k, label in
                   (("ok", "converted"), ("skipped", "skipped"), ("error", "failed")) if counts.get(k)]
        if details:
            lines.append(" · ".join(details))
        self.summary.setText("\n".join(lines))

    def bring_to_front(self):
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()

    def receive(self, server: QLocalServer):
        """Paths sent by a second copy of the app (e.g. Explorer's right-click menu)."""
        while server.hasPendingConnections():
            sock = server.nextPendingConnection()
            data = sock.readAll().data()
            while sock.waitForReadyRead(300):
                data += sock.readAll().data()
            sock.deleteLater()
            lines = data.decode("utf-8", "replace").splitlines()
            if not lines:
                continue
            paths = [Path(p) for p in lines[1:] if p]
            if paths:
                self.add_paths(paths, auto_convert=lines[0] == "convert")
            self.bring_to_front()

    # ---------------------------------------------------------------- events
    def eventFilter(self, obj, event):
        et = event.type()
        if obj is self.view.viewport() and et == QEvent.Leave:
            self.delegate.hover = (-1, None)
            self.view.viewport().update()
        elif obj is self.view.viewport() and et == QEvent.MouseButtonPress:
            self.keyboard_nav = False
        elif obj is self.view and (et == QEvent.KeyPress or (
                et == QEvent.FocusIn and event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason))):
            self.keyboard_nav = True
            self.view.viewport().update()
        return super().eventFilter(obj, event)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self.drop_zone.setProperty("dragging", True)
            repolish(self.drop_zone)

    def dragLeaveEvent(self, e):
        self.drop_zone.setProperty("dragging", False)
        repolish(self.drop_zone)

    def dropEvent(self, e):
        self.dragLeaveEvent(e)
        paths = [Path(u.toLocalFile()) for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.add_paths(paths)

    def closeEvent(self, e):
        if self.busy and QMessageBox.question(
                self, "Quit", "Photos are still being converted. Stop and quit?") != QMessageBox.Yes:
            e.ignore()
            return
        self.cancel.set()
        self.settings.setValue("geometry", self.saveGeometry())
        if self.tray:
            self.tray.hide()
        e.accept()


# ---------------------------------------------------------------- start-up

def make_app() -> QApplication:
    global ICON_FONT
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setWindowIcon(QIcon(resource("app.ico")))
    app.setStyle("Fusion")
    if "Segoe Fluent Icons" not in set(QFontDatabase.families()):
        ICON_FONT = "Segoe MDL2 Assets"
    return app


def forward_to_running(paths, auto_convert) -> bool:
    """Hand the paths to an already open window. Returns False if there is none."""
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.AllowSetForegroundWindow(-1)  # let it come to the front
    msg = ("convert" if auto_convert else "open") + "\n" + "\n".join(str(Path(p).resolve()) for p in paths)
    deadline = time.monotonic() + 4
    while time.monotonic() < deadline:
        sock = QLocalSocket()
        sock.connectToServer(SERVER_NAME)
        if sock.waitForConnected(300):
            sock.write(msg.encode("utf-8"))
            sock.waitForBytesWritten(2000)
            sock.disconnectFromServer()
            return True
        time.sleep(0.15)
    return False


def close_splash():
    try:
        import pyi_splash  # only exists in the PyInstaller build
        pyi_splash.close()
    except ImportError:
        pass


def main():
    args = sys.argv[1:]
    paths = [a for a in args if not a.startswith("--")]
    auto_convert = "--convert" in args
    if sys.platform == "win32":
        import ctypes  # own taskbar entry and icon, also when started as "python heic2jpg.py"
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("KDL.HEIC2JPG.Converter")
    app = make_app()

    # one window only: a second launch (e.g. right-click on 20 photos) sends its files to the first
    lock = QLockFile(os.path.join(tempfile.gettempdir(), "kdl-heic2jpg.lock"))
    if not lock.tryLock(0):
        close_splash()
        if forward_to_running(paths, auto_convert):
            return 0
    server = QLocalServer()
    QLocalServer.removeServer(SERVER_NAME)
    server.listen(SERVER_NAME)

    win = MainWindow()
    server.newConnection.connect(lambda: win.receive(server))
    win.show()
    close_splash()
    if IS_FROZEN:  # keep the Explorer menu pointing at this exe if the app was moved
        cmd = context_menu_command()
        if cmd and sys.executable not in cmd:
            try:
                set_context_menu(True)
            except OSError:
                pass
    if paths:
        win.add_paths([Path(p) for p in paths], auto_convert=auto_convert)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
