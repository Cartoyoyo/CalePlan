"""Choix du contenu a reprendre d'un PDF vectoriel : une case par calque (ou par couleur), les
textes, et les motifs de texture ecartes par defaut."""
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from qgis.PyQt.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QHBoxLayout, QHeaderView, QLabel,
                                 QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from .. import i18n
from .widgets import GO_CSS


def _swatch(color):
    pm = QPixmap(14, 14)
    pm.fill(QColor(color) if color else QColor(0, 0, 0, 0))
    p = QPainter(pm)
    p.setPen(QPen(QColor("#7f8c8d"), 1))
    p.drawRect(0, 0, 13, 13)
    p.end()
    return QIcon(pm)


class ContentDialog(QDialog):
    """`data` : VecData ; `keys` : ensemble des cles gardees (None = toutes)."""

    def __init__(self, data, keys=None, textures=False, texts=True, parent=None):
        super().__init__(parent)
        t = i18n.tr
        flat = data.kind == "flat"
        self.setWindowTitle(t("vec_dlg_title"))
        self.resize(520, 500)
        self.setMaximumHeight(600)
        box = QVBoxLayout(self)
        box.setContentsMargins(8, 8, 8, 8)
        box.setSpacing(6)

        note = QLabel(t("vec_dlg_flat" if flat else "vec_dlg_layers", n=len(data.groups)))
        note.setWordWrap(True)
        box.addWidget(note)

        self.tree = QTreeWidget()
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.tree.setHeaderLabels([t("vec_col_color" if flat else "vec_col_layer"), t("vec_col_shapes"),
                                   t("vec_col_texts"), t("vec_col_textures")])
        head = self.tree.header()
        head.setStretchLastSection(False)
        head.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in (1, 2, 3):
            head.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        for group in data.groups:
            name = group.key or t("vec_no_layer")
            it = QTreeWidgetItem([name, str(group.n_shapes), str(group.n_texts), str(group.n_textures)])
            it.setData(0, Qt.ItemDataRole.UserRole, group.key)
            it.setToolTip(0, name)
            it.setIcon(0, _swatch(group.color or (group.key if flat else None)))
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            checked = keys is None or group.key in keys
            it.setCheckState(0, Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
            for col in (1, 2, 3):
                it.setTextAlignment(col, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tree.addTopLevelItem(it)
        self.tree.itemChanged.connect(lambda _it, _c: self._update_ok())
        box.addWidget(self.tree, 1)

        row = QHBoxLayout()
        for key, state in (("vec_all", Qt.CheckState.Checked), ("vec_none", Qt.CheckState.Unchecked)):
            btn = QPushButton(t(key))
            btn.setAutoDefault(False)
            btn.clicked.connect(lambda _c=False, s=state: self._set_all(s))
            row.addWidget(btn)
        row.addStretch(1)
        box.addLayout(row)

        n_texts = sum(g.n_texts for g in data.groups)
        self.chk_texts = QCheckBox(t("vec_texts_cb", n=n_texts))
        self.chk_texts.setChecked(bool(texts))
        self.chk_texts.setEnabled(n_texts > 0)
        self.chk_texts.toggled.connect(lambda _v: self._update_ok())
        box.addWidget(self.chk_texts)
        self.chk_textures = QCheckBox(t("vec_textures_cb", n=data.n_textures))
        self.chk_textures.setChecked(bool(textures))
        self.chk_textures.setEnabled(data.n_textures > 0)
        self.chk_textures.toggled.connect(lambda _v: self._update_ok())
        box.addWidget(self.chk_textures)

        foot = QHBoxLayout()
        foot.addStretch(1)
        self.btn_ok = QPushButton(t("vec_ok"))
        self.btn_ok.setStyleSheet(GO_CSS)
        self.btn_ok.setDefault(True)
        self.btn_ok.clicked.connect(self.accept)
        cancel = QPushButton(t("vec_cancel"))
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        foot.addWidget(self.btn_ok)
        foot.addWidget(cancel)
        box.addLayout(foot)
        self._update_ok()

    def _items(self):
        return [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())]

    def _set_all(self, state):
        for it in self._items():
            it.setCheckState(0, state)

    def _update_ok(self):
        self.btn_ok.setEnabled(any(it.checkState(0) == Qt.CheckState.Checked for it in self._items()))

    def choice(self):
        """(cles gardees ou None pour toutes, reprendre les motifs, reprendre les textes)."""
        items = self._items()
        keys = {it.data(0, Qt.ItemDataRole.UserRole) for it in items if it.checkState(0) == Qt.CheckState.Checked}
        return (None if len(keys) == len(items) else keys), self.chk_textures.isChecked(), self.chk_texts.isChecked()
