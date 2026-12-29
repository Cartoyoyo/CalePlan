"""Outils de carte : un clic (PickTool) ou une suite de sommets (LineTool), en coordonnees du projet.
La molette et le bouton du milieu (zoom / deplacement) restent geres par le canevas."""
from qgis.core import QgsGeometry, QgsPointXY
from qgis.gui import QgsMapCanvasItem, QgsMapTool, QgsRubberBand
from qgis.PyQt.QtCore import QPointF, QRectF, Qt, pyqtSignal
from qgis.PyQt.QtGui import QColor, QFont, QPainter


def line_geometry_type():
    """Type « ligne » pour QgsRubberBand : QGIS 3.30+ / 4 (Qgis.GeometryType) ou QGIS 3.28 (QgsWkbTypes)."""
    from qgis.core import Qgis
    gt = getattr(Qgis, "GeometryType", None)
    if gt is not None and hasattr(gt, "Line"):
        return gt.Line
    from qgis.core import QgsWkbTypes
    return QgsWkbTypes.LineGeometry


def set_line_geometry(band, points):
    """Met la polyligne du rubber band a jour d'un coup. addPoint(p, False) puis update() laisse l'emprise
    du dessin perimee : le trait peut alors ne rien montrer ; setToGeometry recalcule tout."""
    if len(points) >= 2:
        band.setToGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(p) for p in points]), None)
    else:
        band.reset(line_geometry_type())


class NumberMarker(QgsMapCanvasItem):
    """Numero d'ordre d'un sommet, ecrit sur la carte a cote du point (liseré blanc : lisible sur tout fond)."""

    def __init__(self, canvas, point, text, color="#e08a00"):
        super().__init__(canvas)
        self._canvas = canvas
        self._pt = QgsPointXY(point)
        self._text = str(text)
        self._color = QColor(color)
        self.setZValue(1000)
        self.updatePosition()

    def set_point(self, point):
        self._pt = QgsPointXY(point)
        self.updatePosition()

    def set_text(self, text):
        self._text = str(text)
        self.update()

    def updatePosition(self):
        self.setPos(self.toCanvasCoordinates(self._pt))

    def boundingRect(self):
        return QRectF(-4, -30, 90, 40)

    def paint(self, painter, option=None, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        base = QPointF(8, -8)
        painter.setPen(QColor("white"))
        for dx, dy in ((-1.5, 0), (1.5, 0), (0, -1.5), (0, 1.5), (-1.5, -1.5), (1.5, 1.5), (-1.5, 1.5), (1.5, -1.5)):
            painter.drawText(QPointF(base.x() + dx, base.y() + dy), self._text)
        painter.setPen(self._color)
        painter.drawText(base, self._text)


class PickTool(QgsMapTool):
    picked = pyqtSignal(object)        # QgsPointXY dans le SCR du canevas
    cancelled = pyqtSignal()

    def __init__(self, canvas):
        super().__init__(canvas)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def canvasReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.picked.emit(self.toMapCoordinates(e.pos()))

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()
            e.accept()


class LineTool(QgsMapTool):
    """Sommets d'une polyligne dans le MEME ordre que sur le plan : chaque clic gauche pose le sommet suivant
    (accroche selon la configuration d'accrochage de QGIS) et le signale ; Retour arriere retire le dernier ;
    Echap annule. Le trait suit la souris (segment du dernier sommet au curseur) et le curseur indique le numero
    du prochain sommet. Les sommets POSES (ronds, numeros, trait) sont dessines par la fenetre, qui les garde
    sur la carte tant qu'elle est ouverte. L'outil ne se termine pas seul : la fenetre sait combien de sommets
    sont attendus."""
    vertexAdded = pyqtSignal(object)   # QgsPointXY dans le SCR du canevas
    vertexRemoved = pyqtSignal()
    cancelled = pyqtSignal()

    def __init__(self, canvas):
        super().__init__(canvas)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self._pts = []
        self._tag = None       # numero du PROCHAIN sommet, accroche au curseur
        self._rb = None
        self._expected = 0

    def set_expected(self, n):
        self._expected = int(n)

    # ------------------------------------------------------------------ cycle
    def activate(self):
        super().activate()
        self._pts, self._tag = [], None
        self._rb = QgsRubberBand(self.canvas(), line_geometry_type())
        self._rb.setColor(QColor("#e08a00"))
        self._rb.setWidth(2)

    def deactivate(self):
        self._drop_items()
        super().deactivate()

    def _drop_items(self):
        scene = self.canvas().scene()
        if self._rb is not None:
            self._rb.reset(line_geometry_type())
            scene.removeItem(self._rb)
            self._rb = None
        if self._tag is not None:
            scene.removeItem(self._tag)
        self._tag = None

    # ----------------------------------------------------------------- dessin
    def _snap(self, pos):
        pt = self.toMapCoordinates(pos)
        try:
            match = self.canvas().snappingUtils().snapToMap(pt)
            if match.isValid():
                return QgsPointXY(match.point())
        except (AttributeError, RuntimeError):      # accrochage indisponible : le clic brut
            pass
        return QgsPointXY(pt)

    def _show(self, cursor=None):
        """Trace elastique : du dernier sommet pose jusqu'au curseur."""
        if self._rb is None:
            return
        if cursor is not None and self._pts:
            set_line_geometry(self._rb, [self._pts[-1], QgsPointXY(cursor)])
        else:
            set_line_geometry(self._rb, [])

    def _full(self):
        return bool(self._expected) and len(self._pts) >= self._expected

    def _move_tag(self, cursor):
        """Numero du prochain sommet, ecrit a cote du curseur."""
        if self._full():
            if self._tag is not None:
                self.canvas().scene().removeItem(self._tag)
                self._tag = None
            return
        text = str(len(self._pts) + 1)
        if self._tag is None:
            self._tag = NumberMarker(self.canvas(), cursor, text, "#1a6b3a")
        else:
            self._tag.set_text(text)
            self._tag.set_point(cursor)

    def canvasMoveEvent(self, e):
        cursor = self.toMapCoordinates(e.pos())
        self._move_tag(cursor)
        if self._pts and not self._full():
            self._show(cursor)

    def canvasReleaseEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or self._full():
            return
        pt = self._snap(e.pos())
        self._pts.append(pt)
        self._show()
        self._move_tag(self.toMapCoordinates(e.pos()))
        self.vertexAdded.emit(pt)

    def keyPressEvent(self, e):
        key = e.key()
        if key == Qt.Key.Key_Escape:
            self.cancelled.emit()
            e.accept()
        elif key == Qt.Key.Key_Backspace:
            if self._pts:
                self._pts.pop()
                self._show()
                self.vertexRemoved.emit()
            e.accept()
