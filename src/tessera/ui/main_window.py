from __future__ import annotations

import shutil
from pathlib import Path

from PyQt6.QtCore import QAbstractTableModel, QModelIndex, QSize, Qt, QUrl
from PyQt6.QtGui import QActionGroup, QDesktopServices, QGuiApplication, QIcon, QPixmap
from PyQt6.QtWidgets import (QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame,
                             QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox,
                             QProgressBar, QPushButton, QRadioButton, QScrollArea, QSpinBox, QStackedWidget,
                             QTableView, QTabWidget, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
                             QWidget)

from .. import APP_NAME, AUTHOR, DONATE_URL, REPO_URL, __version__
from ..core import executor, options, pipeline
from ..core.options import Options, Prefs
from ..i18n import LANG_NAMES, LANGS, month_names, set_language, tr
from ..paths import resource
from .theme import build_qss
from .fmt import fmt_size, fmt_time
from .verify_page import VerifyPage
from .widgets import DropLineEdit, StatCard, Worker, thumb_icon

UR = Qt.ItemDataRole.UserRole


def note_for(p) -> str:
    parts = []
    if p.role == "best":
        parts.append("★ " + tr("n_best"))
    elif p.role == "similar":
        parts.append(tr("n_similar"))
    elif p.role == "duplicate":
        parts.append(tr("n_dup"))
    if p.renamed:
        parts.append(tr("n_renamed"))
    if p.action == "skip":
        parts.append(tr("n_exists"))
    if p.date_source == "mtime":
        parts.append(tr("n_mtime"))
    elif p.date_source == "none":
        parts.append(tr("n_nodate"))
    return " · ".join(parts)


class PlanModel(QAbstractTableModel):
    COLS = ("c_file", "c_type", "c_date", "c_dest", "c_note")

    def __init__(self):
        super().__init__()
        self.rows: list = []
        self.root = ""

    def set_rows(self, rows, root):
        self.beginResetModel()
        self.rows, self.root = rows, root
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
        p, c = self.rows[index.row()], index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            if c == 0:
                return p.src.name
            if c == 1:
                return tr("t_photo" if p.kind == "photo" else "t_video")
            if c == 2:
                return p.date.strftime("%Y-%m-%d %H:%M") if p.date else "—"
            if c == 3:
                try:
                    return str(p.dst.relative_to(self.root))
                except ValueError:
                    return str(p.dst)
            return note_for(p)
        if role == Qt.ItemDataRole.ToolTipRole:
            return f"{p.src}\n→ {p.dst}"
        return None


class MainWindow(QMainWindow):
    def __init__(self, opts: Options, prefs: Prefs):
        super().__init__()
        self.opts, self.prefs = opts, prefs
        self.analysis: pipeline.Analysis | None = None
        self.worker: Worker | None = None
        self.mode = ""
        self.last_result: executor.ExecResult | None = None
        self._tr: list = []
        self.setWindowTitle(APP_NAME)
        self.resize(1080, 780)
        self.setMinimumSize(840, 640)
        icon = resource("assets/icon.png")
        if icon.exists():
            self.setWindowIcon(QIcon(str(icon)))

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(24, 18, 24, 20)
        root.setSpacing(14)
        root.addLayout(self._build_header(icon))
        self.pages = QStackedWidget()
        root.addWidget(self.pages, 1)
        self.stack = QStackedWidget()
        self.pages.addWidget(self.stack)
        self.stack.addWidget(self._build_setup())
        self.stack.addWidget(self._build_review())
        self.stack.addWidget(self._build_progress())
        self.verify = VerifyPage(self)
        self.pages.addWidget(self.verify)

        self._load_into_ui()
        self.verify.load(self.opts)
        self.apply_theme()
        self.retranslate()
        sh = QGuiApplication.styleHints()
        if hasattr(sh, "colorSchemeChanged"):
            sh.colorSchemeChanged.connect(lambda *_: self.apply_theme())

    # ---------- helpers ----------
    def T(self, widget, key, setter="setText"):
        fn = lambda: getattr(widget, setter)(tr(key))
        self._tr.append(fn)
        fn()
        return widget

    def combo(self, items):
        c = QComboBox()
        for data, _ in items:
            c.addItem("", data)

        def fn():
            for i, (_, key) in enumerate(items):
                c.setItemText(i, tr(key))
        self._tr.append(fn)
        fn()
        return c

    @staticmethod
    def pick(c: QComboBox, value):
        c.setCurrentIndex(max(0, c.findData(value)))

    def card(self, key):
        f = QFrame()
        f.setObjectName("card")
        v = QVBoxLayout(f)
        v.setContentsMargins(18, 16, 18, 18)
        v.setSpacing(8)
        h = QLabel()
        h.setObjectName("h2")
        self.T(h, key)
        v.addWidget(h)
        return f, v

    def field(self, lay, key, widget):
        lbl = QLabel()
        lbl.setObjectName("muted")
        self.T(lbl, key)
        lay.addWidget(lbl)
        lay.addWidget(widget)
        return widget

    def path_row(self, key, lay):
        lbl = QLabel()
        lbl.setObjectName("muted")
        self.T(lbl, key)
        lay.addWidget(lbl)
        edit = DropLineEdit()
        row = QHBoxLayout()
        row.addWidget(edit, 1)
        btn = QPushButton()
        self.T(btn, "browse")
        btn.clicked.connect(lambda: self._browse(edit))
        row.addWidget(btn)
        lay.addLayout(row)
        self._tr.append(lambda: edit.setPlaceholderText(tr("ph_dir")))
        return edit

    def _browse(self, edit: QLineEdit):
        d = QFileDialog.getExistingDirectory(self, "", edit.text() or str(Path.home()))
        if d:
            edit.setText(d)

    # ---------- header & menu ----------
    def _build_header(self, icon: Path):
        row = QHBoxLayout()
        logo = QLabel()
        if icon.exists():
            logo.setPixmap(QPixmap(str(icon)).scaled(44, 44, Qt.AspectRatioMode.KeepAspectRatio,
                                                     Qt.TransformationMode.SmoothTransformation))
        row.addWidget(logo)
        col = QVBoxLayout()
        col.setSpacing(0)
        title = QLabel(APP_NAME)
        title.setObjectName("h1")
        tag = QLabel()
        tag.setObjectName("muted")
        self.T(tag, "tagline")
        col.addWidget(title)
        col.addWidget(tag)
        row.addLayout(col)
        row.addSpacing(28)
        self.tab_group = QButtonGroup(self)
        for i, key in enumerate(("tab_sort", "tab_verify")):
            tb = QPushButton()
            tb.setObjectName("tab")
            tb.setCheckable(True)
            tb.setChecked(i == 0)
            self.T(tb, key)
            self.tab_group.addButton(tb, i)
            tb.clicked.connect(lambda _=False, n=i: self.pages.setCurrentIndex(n))
            row.addWidget(tb)
        row.addStretch(1)

        menu = QMenu(self)
        self.act_undo = menu.addAction("")
        self.T(self.act_undo, "m_undo")
        self.act_undo.triggered.connect(lambda: self._undo_last())
        menu.addSeparator()
        lang = menu.addMenu("")
        self.T(lang, "m_lang", "setTitle")
        grp = QActionGroup(self)
        for code in ("auto",) + LANGS:
            a = lang.addAction("")
            a.setCheckable(True)
            a.setChecked(self.prefs.language == code)
            grp.addAction(a)
            if code == "auto":
                self.T(a, "auto")
            else:
                a.setText(LANG_NAMES[code])
            a.triggered.connect(lambda _=False, c=code: self._set_language(c))
        theme = menu.addMenu("")
        self.T(theme, "m_theme", "setTitle")
        tg = QActionGroup(self)
        for code in ("system", "light", "dark"):
            a = theme.addAction("")
            a.setCheckable(True)
            a.setChecked(self.prefs.theme == code)
            tg.addAction(a)
            self.T(a, "th_" + code)
            a.triggered.connect(lambda _=False, c=code: self._set_theme(c))
        menu.addSeparator()
        about = menu.addAction("")
        self.T(about, "m_about")
        about.triggered.connect(self._about)
        btn = QToolButton()
        btn.setText("⋯")
        btn.setMenu(menu)
        btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        row.addWidget(btn)
        return row

    def _set_language(self, code):
        self.prefs.language = code
        set_language(code)
        self.retranslate()

    def _set_theme(self, code):
        self.prefs.theme = code
        self.apply_theme()

    def apply_theme(self):
        t = self.prefs.theme
        dark = QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark if t == "system" else t == "dark"
        QApplication.instance().setStyleSheet(build_qss(dark))

    def retranslate(self):
        for fn in self._tr:
            fn()
        self.model.layoutChanged.emit()
        self.model.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, self.model.columnCount() - 1)
        if self.analysis:
            self._update_review()
            self._fill_similar()

    def _about(self):
        dlg = QDialog(self)
        dlg.setWindowTitle(tr("m_about"))
        dlg.setMinimumWidth(380)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(14)

        title = QLabel(APP_NAME)
        title.setObjectName("h1")
        lay.addWidget(title)

        info = QLabel(tr("about", v=__version__, a=AUTHOR))
        info.setTextFormat(Qt.TextFormat.RichText)
        info.setWordWrap(True)
        lay.addWidget(info)

        def open_url(url: str):
            QDesktopServices.openUrl(QUrl(url))

        links = QHBoxLayout()
        links.setSpacing(10)
        b_git = QPushButton("GitHub")
        b_git.setToolTip(REPO_URL)
        b_git.setCursor(Qt.CursorShape.PointingHandCursor)
        b_git.clicked.connect(lambda: open_url(REPO_URL))
        b_sup = QPushButton("\u2665  " + tr("btn_support"))
        b_sup.setObjectName("primary")
        b_sup.setToolTip(DONATE_URL)
        b_sup.setCursor(Qt.CursorShape.PointingHandCursor)
        b_sup.clicked.connect(lambda: open_url(DONATE_URL))
        links.addWidget(b_git)
        links.addWidget(b_sup)
        links.addStretch(1)
        lay.addLayout(links)

        close = QHBoxLayout()
        close.addStretch(1)
        b_close = QPushButton(tr("btn_about_close"))
        b_close.clicked.connect(dlg.accept)
        close.addWidget(b_close)
        lay.addLayout(close)

        dlg.exec()

    # ---------- page 1: setup ----------
    def _build_setup(self):
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        holder = QWidget()
        body = QVBoxLayout(holder)
        body.setContentsMargins(0, 0, 8, 0)
        body.setSpacing(12)
        scroll.setWidget(holder)
        outer.addWidget(scroll, 1)

        f, v = self.card("c_folders")
        self.e_src = self.path_row("src", v)
        self.e_dst = self.path_row("dst", v)
        body.addWidget(f)

        cols = QHBoxLayout()
        cols.setSpacing(12)
        left, right = QVBoxLayout(), QVBoxLayout()
        left.setSpacing(12)
        right.setSpacing(12)
        cols.addLayout(left, 1)
        cols.addLayout(right, 1)
        body.addLayout(cols)

        f, v = self.card("c_what")
        self.k_photos = self.T(QCheckBox(), "photos")
        self.k_videos = self.T(QCheckBox(), "videos")
        v.addWidget(self.k_photos)
        v.addWidget(self.k_videos)
        self.r_copy = self.T(QRadioButton(), "op_copy")
        self.r_move = self.T(QRadioButton(), "op_move")
        v.addWidget(self.r_copy)
        v.addWidget(self.r_move)
        self.k_verify = self.T(QCheckBox(), "verify_copy")
        v.addWidget(self.k_verify)
        left.addWidget(f)

        f, v = self.card("c_struct")
        self.e_pdir = self.field(v, "photos_dir", QLineEdit())
        self.e_vdir = self.field(v, "videos_dir", QLineEdit())
        self.c_month = self.field(v, "months", self.combo([("num", "mf_num"), ("name", "mf_name"), ("iso", "mf_iso")]))
        self.e_unknown = self.field(v, "unknown_dir", QLineEdit())
        self.k_mtime = self.T(QCheckBox(), "mtime_fb")
        self.k_prefix = self.T(QCheckBox(), "prefix")
        v.addWidget(self.k_mtime)
        v.addWidget(self.k_prefix)
        left.addWidget(f)
        left.addStretch(1)

        f, v = self.card("c_similar")
        self.c_mode = self.field(v, "sim_mode", self.combo([("separate", "sm_sep"), ("report", "sm_rep"), ("off", "sm_off")]))
        self.c_level = self.field(v, "sim_level", self.combo([("strict", "lv_strict"), ("normal", "lv_normal"), ("loose", "lv_loose")]))
        self.c_window = self.field(v, "sim_win", self.combo([(1, "w_1"), (6, "w_6"), (24, "w_24"), (168, "w_168"), (0, "w_0")]))
        self.k_faces = self.T(QCheckBox(), "faces")
        v.addWidget(self.k_faces)
        right.addWidget(f)

        f, v = self.card("c_filters")
        self.k_hidden = self.T(QCheckBox(), "skip_hidden")
        v.addWidget(self.k_hidden)
        self.e_excl = self.field(v, "excl", QLineEdit())
        self.s_min = self.field(v, "minsize", QSpinBox())
        self.s_min.setRange(0, 1_000_000)
        right.addWidget(f)
        right.addStretch(1)

        bottom = QHBoxLayout()
        note = QLabel()
        note.setObjectName("muted")
        self.T(note, "note_safe")
        bottom.addWidget(note, 1)
        go = QPushButton()
        go.setObjectName("primary")
        self.T(go, "btn_analyze")
        go.clicked.connect(self._analyze)
        bottom.addWidget(go)
        outer.addLayout(bottom)
        return page

    def _load_into_ui(self):
        o = self.opts
        self.e_src.setText(o.source)
        self.e_dst.setText(o.dest)
        self.k_photos.setChecked(o.include_photos)
        self.k_videos.setChecked(o.include_videos)
        self.k_verify.setChecked(o.verify_after_copy)
        (self.r_move if o.operation == "move" else self.r_copy).setChecked(True)
        self.e_pdir.setText(o.photos_dir)
        self.e_vdir.setText(o.videos_dir)
        self.pick(self.c_month, o.month_format)
        self.e_unknown.setText(o.unknown_dir)
        self.k_mtime.setChecked(o.date_fallback_mtime)
        self.k_prefix.setChecked(o.date_prefix)
        self.pick(self.c_mode, o.similar_mode)
        self.pick(self.c_level, o.similar_level)
        self.pick(self.c_window, o.similar_window_h)
        self.k_faces.setChecked(o.use_faces)
        self.k_hidden.setChecked(o.skip_hidden)
        self.e_excl.setText(o.exclude_names)
        self.s_min.setValue(o.min_size_kb)

    def _collect(self) -> Options:
        o = Options(
            source=self.e_src.text().strip(), dest=self.e_dst.text().strip(),
            operation="move" if self.r_move.isChecked() else "copy",
            include_photos=self.k_photos.isChecked(), include_videos=self.k_videos.isChecked(),
            photos_dir=self.e_pdir.text().strip() or "Photos", videos_dir=self.e_vdir.text().strip() or "Videos",
            month_format=self.c_month.currentData(), unknown_dir=self.e_unknown.text().strip() or "Unknown date",
            date_fallback_mtime=self.k_mtime.isChecked(), date_prefix=self.k_prefix.isChecked(),
            similar_mode=self.c_mode.currentData(), similar_level=self.c_level.currentData(),
            similar_window_h=self.c_window.currentData(), use_faces=self.k_faces.isChecked(),
            skip_hidden=self.k_hidden.isChecked(), min_size_kb=self.s_min.value(), exclude_names=self.e_excl.text(),
            verify_after_copy=self.k_verify.isChecked())
        self.verify.store(o)
        return o

    def _validate(self, o: Options) -> str:
        src, dst = Path(o.source), Path(o.dest) if o.dest else None
        if not o.source or not src.is_dir():
            return tr("e_src")
        if not dst:
            return tr("e_dst")
        rs, rd = src.resolve(), dst.resolve()
        if rs == rd:
            return tr("e_same")
        if rs.is_relative_to(rd):
            return tr("e_nested")
        if not (o.include_photos or o.include_videos):
            return tr("e_kind")
        return ""

    def _analyze(self):
        o = self._collect()
        err = self._validate(o)
        if err:
            QMessageBox.warning(self, APP_NAME, err)
            return
        self.opts = o
        options.save(o, self.prefs)
        months = month_names()
        self._run("analyze", lambda stop, cb: pipeline.analyze(o, stop, cb, months))

    # ---------- page 2: review ----------
    def _build_review(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        title = QLabel()
        title.setObjectName("h2")
        self.T(title, "r_title")
        v.addWidget(title)
        stats = QHBoxLayout()
        self.stat = {}
        for key in ("s_photos", "s_videos", "s_groups", "s_nodate", "s_size"):
            c = StatCard()
            self.T(c.caption, key)
            stats.addWidget(c)
            self.stat[key] = c
        v.addLayout(stats)
        self.warn = QLabel()
        self.warn.setObjectName("danger")
        self.warn.setWordWrap(True)
        self.warn.hide()
        v.addWidget(self.warn)

        tabs = QTabWidget()
        v.addWidget(tabs, 1)
        plan = QWidget()
        pl = QVBoxLayout(plan)
        pl.setContentsMargins(0, 10, 0, 0)
        top = QHBoxLayout()
        self.c_filter = self.combo([("all", "f_all"), ("photo", "f_photo"), ("video", "f_video"),
                                    ("similar", "f_similar"), ("issues", "f_issues"), ("nodate", "f_nodate")])
        self.c_filter.currentIndexChanged.connect(self._refilter)
        self.e_search = QLineEdit()
        self.e_search.textChanged.connect(self._refilter)
        self._tr.append(lambda: self.e_search.setPlaceholderText(tr("search")))
        top.addWidget(self.c_filter)
        top.addWidget(self.e_search, 1)
        pl.addLayout(top)
        self.model = PlanModel()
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
        for i, w in enumerate((260, 70, 130, 380)):
            self.table.setColumnWidth(i, w)
        pl.addWidget(self.table, 1)
        self.tab_plan_idx = tabs.addTab(plan, "")
        self._tr.append(lambda: tabs.setTabText(0, tr("tab_plan")))

        sim = QWidget()
        sl = QVBoxLayout(sim)
        sl.setContentsMargins(0, 10, 0, 0)
        hint = QLabel()
        hint.setObjectName("muted")
        self.T(hint, "sim_hint")
        sl.addWidget(hint)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIconSize(QSize(72, 72))
        self.tree.setAlternatingRowColors(True)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._tree_menu)
        self.tree.itemExpanded.connect(self._expand_group)
        sl.addWidget(self.tree, 1)
        tabs.addTab(sim, "")
        self._tr.append(lambda: tabs.setTabText(1, tr("tab_similar")))

        bottom = QHBoxLayout()
        back = QPushButton()
        self.T(back, "btn_back")
        back.clicked.connect(lambda: self.stack.setCurrentIndex(0))
        bottom.addWidget(back)
        bottom.addStretch(1)
        self.btn_start = QPushButton()
        self.btn_start.setObjectName("primary")
        self.T(self.btn_start, "btn_start")
        self.btn_start.clicked.connect(self._start)
        bottom.addWidget(self.btn_start)
        v.addLayout(bottom)
        return page

    def _free_space(self) -> int:
        p = Path(self.opts.dest)
        while not p.exists() and p != p.parent:
            p = p.parent
        return shutil.disk_usage(p).free

    def _update_review(self):
        s = self.analysis.stats
        self.stat["s_photos"].value.setText(f"{s['photos']:,}")
        self.stat["s_videos"].value.setText(f"{s['videos']:,}")
        self.stat["s_groups"].value.setText(f"{s['groups']:,}")
        self.stat["s_nodate"].value.setText(f"{s['nodate']:,}")
        self.stat["s_size"].value.setText(fmt_size(s["size"]))
        free = self._free_space()
        short = s["need"] > free
        self.warn.setVisible(short)
        if short:
            self.warn.setText(tr("warn_space", need=fmt_size(s["need"]), free=fmt_size(free)))
        self.btn_start.setEnabled(not short and bool(self.analysis.plan))
        self._refilter()

    def _refilter(self, *_):
        if not self.analysis:
            return
        f, q = self.c_filter.currentData(), self.e_search.text().lower().strip()

        def ok(p):
            return {"all": True, "photo": p.kind == "photo", "video": p.kind == "video",
                    "similar": bool(p.role), "issues": p.renamed or p.action == "skip",
                    "nodate": p.date_source in ("mtime", "none")}[f] and (not q or q in p.src.name.lower())
        self.model.set_rows([p for p in self.analysis.plan if ok(p)], self.opts.dest)

    def _group_text(self, g) -> str:
        d = g.members[0].file.date
        return tr("grp", n=g.id, count=len(g.members), date=d.strftime("%Y-%m-%d") if d else "—")

    def _fill_similar(self):
        self.tree.clear()
        for gi, g in enumerate(self.analysis.groups):
            it = QTreeWidgetItem([self._group_text(g)])
            it.setData(0, UR, ("g", gi))
            it.addChild(QTreeWidgetItem([""]))          # placeholder: thumbnails load on expand
            self.tree.addTopLevelItem(it)

    def _expand_group(self, item: QTreeWidgetItem):
        kind, gi = item.data(0, UR)
        if item.childCount() == 1 and item.child(0).data(0, UR) is None:
            item.takeChild(0)
            self._fill_children(item, gi)

    def _fill_children(self, item: QTreeWidgetItem, gi: int):
        g = self.analysis.groups[gi]
        for mi, m in enumerate(g.members):
            extra = " · " + tr("m_faces", e=f"{m.eyes:g}", f=m.faces) if m.faces else ""
            text = f"{'★ ' if mi == g.best else ''}{m.file.path.name}\n{tr('m_note', s=m.sharp, mp=f'{m.mp:.1f}')}{extra}"
            ch = QTreeWidgetItem([text])
            ch.setIcon(0, thumb_icon(m.file.path))
            ch.setToolTip(0, str(m.file.path))
            ch.setData(0, UR, ("m", gi, mi))
            item.addChild(ch)

    def _tree_menu(self, pos):
        it = self.tree.itemAt(pos)
        data = it.data(0, UR) if it else None
        if not data or data[0] != "m":
            return
        _, gi, mi = data
        g = self.analysis.groups[gi]
        menu = QMenu(self)
        a_best = menu.addAction(tr("mk_best"))
        a_best.setEnabled(mi != g.best)
        a_open = menu.addAction(tr("open_file"))
        chosen = menu.exec(self.tree.viewport().mapToGlobal(pos))
        if chosen is a_best:
            g.best = mi
            pipeline.replan(self.analysis, self.opts, month_names())
            parent = it.parent()
            while parent.childCount():
                parent.takeChild(0)
            self._fill_children(parent, gi)
            self._update_review()
        elif chosen is a_open:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(g.members[mi].file.path)))

    # ---------- page 3: progress / result ----------
    def _build_progress(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.addStretch(1)
        f = QFrame()
        f.setObjectName("card")
        f.setMaximumWidth(720)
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
        self.p_cancel = QPushButton()
        self.T(self.p_cancel, "btn_cancel")
        self.p_cancel.clicked.connect(self._cancel)
        self.p_summary = QLabel()
        self.p_summary.setWordWrap(True)
        self.p_errors = QLabel()
        self.p_errors.setObjectName("danger")
        self.p_errors.setWordWrap(True)
        self.p_btns = QWidget()
        bl = QHBoxLayout(self.p_btns)
        bl.setContentsMargins(0, 0, 0, 0)
        self.b_open = self.T(QPushButton(), "btn_open")
        self.b_report = self.T(QPushButton(), "btn_report")
        self.b_undo = self.T(QPushButton(), "btn_undo")
        self.b_verify = self.T(QPushButton(), "btn_verify")
        self.b_new = self.T(QPushButton(), "btn_new")
        self.b_new.setObjectName("primary")
        for b in (self.b_open, self.b_report, self.b_undo, self.b_verify):
            bl.addWidget(b)
        bl.addStretch(1)
        bl.addWidget(self.b_new)
        self.b_open.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.opts.dest)))
        self.b_report.clicked.connect(self._open_report)
        self.b_undo.clicked.connect(lambda: self._undo_last())
        self.b_new.clicked.connect(self._new)
        self.b_verify.clicked.connect(self._go_verify)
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

    def _progress_view(self, running: bool):
        self.p_bar.setVisible(running)
        self.p_stage.setVisible(running)
        self.p_detail.setVisible(running)
        self.p_cancel.setVisible(running)
        self.p_cancel.setEnabled(True)
        self.p_summary.setVisible(not running)
        self.p_btns.setVisible(not running)
        self.p_errors.setVisible(False)

    def _run(self, mode: str, fn):
        self.mode = mode
        titles = {"analyze": tr("p_analyzing"),
                  "run": tr("p_run_move" if self.opts.operation == "move" else "p_run_copy"), "undo": tr("p_undo")}
        self.p_title.setText(titles[mode])
        self.p_bar.setRange(0, 0)
        self.p_stage.setText("")
        self.p_detail.setText("")
        self._progress_view(True)
        self.stack.setCurrentIndex(2)
        self.worker = Worker(fn)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_ok.connect(self._on_finished)
        self.worker.cancelled.connect(self._on_cancelled)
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
        name = Path(text).name if text else ""
        self.p_detail.setText(f"{counter}   {name}".strip())

    def _cancel(self):
        if self.worker:
            self.worker.stop.set()
            self.p_cancel.setEnabled(False)

    def _on_cancelled(self):
        # analysis stopped -> back to setup; a stopped run still produced a (partial) result, see _on_finished
        self.stack.setCurrentIndex(0 if self.mode != "undo" else (1 if self.analysis else 0))

    def _on_failed(self, msg):
        QMessageBox.critical(self, APP_NAME, tr("e_fail", err=msg))
        self.stack.setCurrentIndex(0 if self.mode == "analyze" else 1 if self.analysis else 0)

    def _on_finished(self, result):
        if self.mode == "analyze":
            self.analysis = result
            if not result.files:
                QMessageBox.information(self, APP_NAME, tr("e_none"))
                self.stack.setCurrentIndex(0)
                return
            self.c_filter.setCurrentIndex(0)
            self.e_search.clear()
            self._update_review()
            self._fill_similar()
            self.stack.setCurrentIndex(1)
        elif self.mode == "run":
            self.last_result = result
            self._progress_view(False)
            self.p_title.setText(tr("d_stopped" if result.cancelled else "d_done"))
            self.p_summary.setText(tr("d_sum", done=f"{result.done:,}", skipped=f"{result.skipped:,}",
                                      errors=len(result.errors), size=fmt_size(result.bytes),
                                      time=fmt_time(result.seconds)))
            if result.errors:
                lines = [f"{Path(s).name}: {m}" for s, m in result.errors[:5]]
                self.p_errors.setText("\n".join(lines))
                self.p_errors.setVisible(True)
            self.b_report.setVisible(True)
            self.b_undo.setVisible(result.done > 0)
            self.b_verify.setVisible(self.opts.operation == "copy" and result.done > 0)
        else:   # undo
            self._progress_view(False)
            self.p_title.setText(tr("d_done"))
            self.p_summary.setText(tr("undone", n=result))
            self.b_report.setVisible(False)
            self.b_undo.setVisible(False)
            self.b_verify.setVisible(False)

    def _start(self):
        plan, o = self.analysis.plan, self.opts
        self._run("run", lambda stop, cb: executor.execute(plan, o, stop, cb))

    def _open_report(self):
        if self.last_result and self.last_result.report:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.last_result.report)))

    def _go_verify(self):
        self.verify.set_paths(self.opts.source, self.opts.dest)
        self.tab_group.button(1).setChecked(True)
        self.pages.setCurrentIndex(1)

    def _new(self):
        self.analysis = None
        self.stack.setCurrentIndex(0)

    def _undo_last(self):
        dest = self.e_dst.text().strip() or self.opts.dest
        journal = executor.find_last_journal(dest) if dest else None
        if not journal:
            QMessageBox.information(self, APP_NAME, tr("undo_none"))
            return
        if QMessageBox.question(self, APP_NAME, tr("undo_ask")) != QMessageBox.StandardButton.Yes:
            return
        self.opts.dest = dest
        self._run("undo", lambda stop, cb: executor.undo(journal, dest, stop, cb))

    def closeEvent(self, e):
        if self.worker and self.worker.isRunning():
            self.worker.stop.set()
            self.worker.wait()
        self.verify.shutdown()
        o = self._collect()
        options.save(o, self.prefs)
        e.accept()
