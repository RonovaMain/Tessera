"""'Verify and clean up' tab: prove the archive holds identical copies, then (optionally) clear the original."""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QAbstractTableModel, QModelIndex, Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (QAbstractItemView, QCheckBox, QFrame, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
                             QProgressBar, QPushButton, QStackedWidget, QTableView, QVBoxLayout, QWidget)

from .. import APP_NAME
from ..core import verify
from ..core.options import Options
from ..i18n import tr
from .fmt import fmt_size, fmt_time
from .widgets import StatCard, Worker

_STATUS_KEY = {"ok": "vst_ok", "damaged": "vst_bad", "differs": "vst_diff", "none": "vst_none"}
CHECKED = Qt.CheckState.Checked


class VerifyModel(QAbstractTableModel):
    changed = pyqtSignal()
    COLS = ("c_file", "vc_size", "vc_status", "vc_copy")

    def __init__(self):
        super().__init__()
        self.rows: list[verify.VerifyItem] = []

    def set_rows(self, rows):
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.COLS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return tr(self.COLS[section])
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        it, c = self.rows[index.row()], index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            if c == 0:
                return it.src.name
            if c == 1:
                return fmt_size(it.size)
            if c == 2:
                return tr(_STATUS_KEY[it.status])
            return str(it.match or it.suspect or "")
        if role == Qt.ItemDataRole.CheckStateRole and c == 0 and it.match:
            return CHECKED if it.checked else Qt.CheckState.Unchecked
        if role == Qt.ItemDataRole.ToolTipRole:
            other = it.match or it.suspect
            return f"{it.src}\n→ {other}" + (f"\n{it.problem}" if it.problem else "") if other else str(it.src)
        return None

    def flags(self, index):
        f = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        if index.column() == 0 and self.rows[index.row()].match:
            f |= Qt.ItemFlag.ItemIsUserCheckable
        return f

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole):
        if role == Qt.ItemDataRole.CheckStateRole and index.column() == 0:
            self.rows[index.row()].checked = value in (CHECKED, CHECKED.value)
            self.dataChanged.emit(index, index)
            self.changed.emit()
            return True
        return False


class VerifyPage(QWidget):
    def __init__(self, host):
        super().__init__()
        self.h = host
        self.worker: Worker | None = None
        self.items: list[verify.VerifyItem] = []
        self.mode = ""
        self.report: Path | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        lay.addWidget(self.stack)
        self.stack.addWidget(self._build_setup())
        self.stack.addWidget(self._build_results())
        self.stack.addWidget(self._build_progress())
        host._tr.append(self._retranslate)

    # ---------- setup ----------
    def _build_setup(self):
        h = self.h
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        intro = QLabel()
        intro.setObjectName("muted")
        intro.setWordWrap(True)
        h.T(intro, "v_intro")
        v.addWidget(intro)
        f, fv = h.card("c_folders")
        self.e_src = h.path_row("v_src", fv)
        self.e_arc = h.path_row("v_arc", fv)
        v.addWidget(f)
        f, ov = h.card("c_vopts")
        self.k_photos = h.T(QCheckBox(), "photos")
        self.k_videos = h.T(QCheckBox(), "videos")
        self.k_deep = h.T(QCheckBox(), "v_deep")
        self.k_empty = h.T(QCheckBox(), "v_empty")
        for w in (self.k_photos, self.k_videos, self.k_deep, self.k_empty):
            ov.addWidget(w)
        self.c_mode = h.field(ov, "v_mode", h.combo([("trash", "vm_trash"), ("delete", "vm_delete")]))
        v.addWidget(f)
        v.addStretch(1)
        row = QHBoxLayout()
        note = QLabel()
        note.setObjectName("muted")
        h.T(note, "v_note")
        row.addWidget(note, 1)
        go = QPushButton()
        go.setObjectName("primary")
        h.T(go, "v_check")
        go.clicked.connect(self._check)
        row.addWidget(go)
        v.addLayout(row)
        return page

    def load(self, o: Options):
        self.e_src.setText(o.verify_source or o.source)
        self.e_arc.setText(o.verify_archive or o.dest)
        self.k_photos.setChecked(o.include_photos)
        self.k_videos.setChecked(o.include_videos)
        self.k_deep.setChecked(o.verify_deep)
        self.k_empty.setChecked(o.verify_remove_empty)
        self.h.pick(self.c_mode, o.verify_mode)

    def store(self, o: Options):
        o.verify_source, o.verify_archive = self.e_src.text().strip(), self.e_arc.text().strip()
        o.verify_deep, o.verify_remove_empty = self.k_deep.isChecked(), self.k_empty.isChecked()
        o.verify_mode = self.c_mode.currentData()

    def set_paths(self, src: str, arc: str):
        self.e_src.setText(src)
        self.e_arc.setText(arc)
        self.stack.setCurrentIndex(0)

    def _validate(self, src: str, arc: str) -> str:
        if not src or not Path(src).is_dir():
            return tr("e_src")
        if not arc or not Path(arc).is_dir():
            return tr("ve_arc")
        rs, ra = Path(src).resolve(), Path(arc).resolve()
        if rs == ra:
            return tr("e_same")
        if rs.is_relative_to(ra):
            return tr("e_nested")
        if not (self.k_photos.isChecked() or self.k_videos.isChecked()):
            return tr("e_kind")
        return ""

    def _check(self):
        src, arc = self.e_src.text().strip(), self.e_arc.text().strip()
        err = self._validate(src, arc)
        if err:
            QMessageBox.warning(self.h, APP_NAME, err)
            return
        o = Options(source=src, dest=arc, include_photos=self.k_photos.isChecked(),
                    include_videos=self.k_videos.isChecked())
        deep = self.k_deep.isChecked()
        self._run("check", tr("v_p_check"), lambda stop, cb: verify.check(o, stop, cb, deep))

    # ---------- results ----------
    def _build_results(self):
        h = self.h
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        stats = QHBoxLayout()
        self.stat = {}
        for key in ("vs_checked", "vs_safe", "vs_missing", "vs_attn", "vs_size"):
            c = StatCard()
            h.T(c.caption, key)
            stats.addWidget(c)
            self.stat[key] = c
        v.addLayout(stats)
        top = QHBoxLayout()
        self.c_filter = h.combo([("all", "vf_all"), ("ok", "vf_safe"), ("none", "vf_missing"), ("attn", "vf_attn")])
        self.c_filter.currentIndexChanged.connect(self._refilter)
        top.addWidget(self.c_filter)
        top.addStretch(1)
        self.b_all = h.T(QPushButton(), "v_sel_all")
        self.b_none = h.T(QPushButton(), "v_sel_none")
        self.b_all.clicked.connect(lambda: self._select(True))
        self.b_none.clicked.connect(lambda: self._select(False))
        top.addWidget(self.b_all)
        top.addWidget(self.b_none)
        v.addLayout(top)
        self.model = VerifyModel()
        self.model.changed.connect(self._update_remove)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.verticalHeader().setVisible(False)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        hh.setStretchLastSection(True)
        for i, w in enumerate((280, 80, 300)):
            self.table.setColumnWidth(i, w)
        v.addWidget(self.table, 1)
        row = QHBoxLayout()
        back = h.T(QPushButton(), "btn_back")
        back.clicked.connect(lambda: self.stack.setCurrentIndex(0))
        save = h.T(QPushButton(), "v_save")
        save.clicked.connect(self._save_report)
        row.addWidget(back)
        row.addWidget(save)
        row.addStretch(1)
        self.b_remove = QPushButton()
        self.b_remove.setObjectName("primary")
        self.b_remove.clicked.connect(self._remove)
        row.addWidget(self.b_remove)
        v.addLayout(row)
        return page

    @staticmethod
    def _attn(it) -> bool:
        return it.status in ("damaged", "differs")

    def _refilter(self, *_):
        f = self.c_filter.currentData()
        pick = {"all": lambda i: True, "ok": lambda i: i.status == "ok", "none": lambda i: i.status == "none",
                "attn": self._attn}[f]
        self.model.set_rows([i for i in self.items if pick(i)])

    def _selected(self):
        return [i for i in self.items if i.match and i.checked]

    def _update_remove(self):
        sel = self._selected()
        self.b_remove.setText(tr("v_remove", n=f"{len(sel):,}", size=fmt_size(sum(i.size for i in sel))))
        self.b_remove.setEnabled(bool(sel))

    def _fill_results(self):
        it = self.items
        ok = [i for i in it if i.status == "ok"]
        self.stat["vs_checked"].value.setText(f"{len(it):,}")
        self.stat["vs_safe"].value.setText(f"{len(ok):,}")
        self.stat["vs_missing"].value.setText(f"{sum(i.status == 'none' for i in it):,}")
        self.stat["vs_attn"].value.setText(f"{sum(self._attn(i) for i in it):,}")
        self.stat["vs_size"].value.setText(fmt_size(sum(i.size for i in ok)))
        self._refilter()
        self._update_remove()

    def _select(self, on: bool):
        for i in self.items:
            if i.match:
                i.checked = on and i.status == "ok"
        self._refilter()
        self._update_remove()

    def _save_report(self):
        p = verify.save_report(self.items, self.e_arc.text().strip())
        if p:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))

    def _remove(self):
        sel, mode = self._selected(), self.c_mode.currentData()
        n, size = f"{len(sel):,}", fmt_size(sum(i.size for i in sel))
        yes, no = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
        if QMessageBox.question(self.h, APP_NAME, tr("v_ask_trash" if mode == "trash" else "v_ask_del", n=n, size=size),
                                yes | no, no) != yes:
            return
        if mode == "delete" and QMessageBox.question(self.h, APP_NAME, tr("v_ask_del2"), yes | no, no) != yes:
            return
        src, arc, empty = self.e_src.text().strip(), self.e_arc.text().strip(), self.k_empty.isChecked()
        self._run("remove", tr("v_p_remove"),
                  lambda stop, cb: verify.remove(sel, src, arc, mode, empty, stop, cb))

    # ---------- progress / done ----------
    def _build_progress(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.addStretch(1)
        f = QFrame()
        f.setObjectName("card")
        fl = QVBoxLayout(f)
        fl.setContentsMargins(28, 24, 28, 24)
        fl.setSpacing(12)
        self.p_title = QLabel()
        self.p_title.setObjectName("h1")
        self.p_stage = QLabel()
        self.p_bar = QProgressBar()
        self.p_bar.setTextVisible(False)
        self.p_detail = QLabel()
        self.p_detail.setObjectName("muted")
        self.p_cancel = self.h.T(QPushButton(), "btn_cancel")
        self.p_cancel.clicked.connect(self._cancel)
        self.p_summary = QLabel()
        self.p_summary.setWordWrap(True)
        self.p_errors = QLabel()
        self.p_errors.setObjectName("danger")
        self.p_errors.setWordWrap(True)
        self.p_btns = QWidget()
        bl = QHBoxLayout(self.p_btns)
        bl.setContentsMargins(0, 0, 0, 0)
        self.b_report = self.h.T(QPushButton(), "btn_report")
        self.b_report.clicked.connect(lambda: self.report and QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(self.report))))
        again = self.h.T(QPushButton(), "v_again")
        again.setObjectName("primary")
        again.clicked.connect(lambda: self.stack.setCurrentIndex(0))
        bl.addWidget(self.b_report)
        bl.addStretch(1)
        bl.addWidget(again)
        for w in (self.p_title, self.p_stage, self.p_bar, self.p_detail, self.p_summary, self.p_errors, self.p_btns):
            fl.addWidget(w)
        fl.addWidget(self.p_cancel, 0, Qt.AlignmentFlag.AlignRight)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(f, 100)
        row.addStretch(1)
        v.addLayout(row)
        v.addStretch(2)
        return page

    def _pview(self, running: bool):
        for w in (self.p_bar, self.p_stage, self.p_detail, self.p_cancel):
            w.setVisible(running)
        self.p_cancel.setEnabled(True)
        for w in (self.p_summary, self.p_btns):
            w.setVisible(not running)
        self.p_errors.setVisible(False)

    def _run(self, mode: str, title: str, fn):
        self.mode = mode
        self.p_title.setText(title)
        self.p_bar.setRange(0, 0)
        self.p_stage.setText("")
        self.p_detail.setText("")
        self._pview(True)
        self.stack.setCurrentIndex(2)
        self.worker = Worker(fn)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_ok.connect(self._on_finished)
        self.worker.cancelled.connect(lambda: self.stack.setCurrentIndex(0))
        self.worker.failed.connect(self._on_failed)
        self.worker.start()

    def _on_progress(self, stage, done, total, text):
        self.p_stage.setText(tr("st_" + stage))
        if total:
            self.p_bar.setRange(0, total)
            self.p_bar.setValue(done)
            counter = f"{done:,} / {total:,}"
        else:
            self.p_bar.setRange(0, 0)
            counter = f"{done:,}" if done else ""
        self.p_detail.setText(f"{counter}   {Path(text).name if text else ''}".strip())

    def _cancel(self):
        if self.worker:
            self.worker.stop.set()
            self.p_cancel.setEnabled(False)

    def _on_failed(self, msg):
        QMessageBox.critical(self.h, APP_NAME, tr("e_fail", err=msg))
        self.stack.setCurrentIndex(1 if self.items and self.mode == "remove" else 0)

    def _on_finished(self, res):
        if self.mode == "check":
            if not res:
                QMessageBox.information(self.h, APP_NAME, tr("e_none"))
                self.stack.setCurrentIndex(0)
                return
            self.items = res
            self.c_filter.setCurrentIndex(0)
            self._fill_results()
            self.stack.setCurrentIndex(1)
            return
        self.report = res.report
        self._pview(False)
        self.p_title.setText(tr("d_stopped" if res.cancelled else "v_done"))
        self.p_summary.setText(tr("v_done_sum", done=f"{res.done:,}", size=fmt_size(res.bytes),
                                  errors=len(res.errors), time=fmt_time(res.seconds)))
        if res.errors:
            self.p_errors.setText("\n".join(f"{Path(s).name}: {m}" for s, m in res.errors[:5]))
            self.p_errors.setVisible(True)
        self.b_report.setVisible(res.report is not None)
        self.items = []

    def _retranslate(self):
        self.model.layoutChanged.emit()
        self.model.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, self.model.columnCount() - 1)
        self._update_remove()

    def shutdown(self):
        if self.worker and self.worker.isRunning():
            self.worker.stop.set()
            self.worker.wait()
