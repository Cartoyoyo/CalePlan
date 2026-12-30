"""Vecteurs d'un PDF -> GeoPackage. Ni qgis ni Qt : pymupdf, osgeo.ogr / osr, bibliotheque standard.

Toutes les coordonnees sont en points de la page AFFICHEE (page.rect : rotation, CropBox et UserUnit
appliques), y vers le bas : c'est le repere de page.get_pixmap(), donc celui de l'image calee.

PyMuPDF (AGPL) n'est pas sur entre fils : il n'est appele que sous render.MUPDF_LOCK, pour la seule
lecture du fichier. Une exception levee DANS le rappel de get_cdrawings plante le processus (violation
d'acces) : le rappel ne leve jamais, il note l'erreur, relevee apres l'appel.
"""
import bisect
import collections
import functools
import math
import os
import re
import struct
import unicodedata

from osgeo import gdal, ogr, osr

from . import render
from .render import MUPDF_LOCK

FLATNESS = 0.1            # ecart maximal d'une courbe aplatie, en points
WHITE = 250               # composante minimale d'un « blanc »
BACKGROUND_PART = 0.2     # part de la page a partir de laquelle un rectangle blanc est un fond
TEXTURE_SIZE = 8.0        # un motif de texture est fait de formes plus petites que cela (points)
TEXTURE_RUN = 100         # ... dessinees a la suite, au moins autant
TEXTURE_SHAPES = 4        # ... dont les formes les plus frequentes (3 au plus sur un vrai semis) ...
TEXTURE_COVER = 0.8       # ... couvrent au moins cette part (chiffres ou lettres en contours : non)
SNAP_CELL = 6.0


class PdfVecError(Exception):
    """`code` : "no_pymupdf", "open_failed", "cancelled" ou "write_failed"."""

    def __init__(self, code, detail=""):
        super().__init__(code if not detail else "%s : %s" % (code, detail))
        self.code = code
        self.detail = detail


class Group:
    """Un calque du PDF (kind "layers") ou une couleur (kind "flat")."""

    def __init__(self, key, color=None):
        self.key = key
        self.color = color
        self.n_shapes = 0
        self.n_texts = 0
        self.n_textures = 0


class _Obj:
    __slots__ = ("layer", "fill", "stroke", "width", "dash", "order", "eo", "subs", "anchors",
                 "bbox", "clip", "texture", "polys", "lines", "main", "stroke_order")

    def __init__(self):
        self.layer = ""
        self.fill = self.stroke = self.dash = self.clip = None
        self.width = 0.0
        self.order = 0
        self.eo = False
        self.subs = self.anchors = self.bbox = None
        self.texture = False
        self.polys = self.lines = None
        self.main = None              # couleur de la forme d'origine, pour un contour separe du fond
        self.stroke_order = None      # contour dessine APRES un motif pose sur le fond

    def color(self):
        if self.main:
            return self.main
        c = self.fill or self.stroke
        return "#%02x%02x%02x" % c[:3]


class VecData:
    def __init__(self):
        self.kind = "flat"
        self.width_pt = 0.0
        self.height_pt = 0.0
        self.groups = []
        self.n_textures = 0
        self._objs = []
        self._texts = []          # (layer, texte, x, y, dx, dy, taille, couleur, ordre)
        self._clips = None
        self._grid = {}

    def snap(self, x, y, radius):
        """Sommet le plus proche de (x, y) a moins de `radius` points, ou None."""
        if radius <= 0 or not self._grid:
            return None
        radius = min(radius, 200.0)
        best, best_d = None, radius * radius
        for i in range(int((x - radius) // SNAP_CELL), int((x + radius) // SNAP_CELL) + 1):
            for j in range(int((y - radius) // SNAP_CELL), int((y + radius) // SNAP_CELL) + 1):
                for px, py in self._grid.get((i, j), ()):
                    d = (px - x) * (px - x) + (py - y) * (py - y)
                    if d <= best_d:
                        best, best_d = (px, py), d
        return best


# --------------------------------------------------------------------------- outils
def _mupdf():
    with MUPDF_LOCK:
        mu = render._import_pymupdf()
    if mu is None:
        raise PdfVecError("no_pymupdf")
    return mu


def _open(mu, path, page):
    """Document ouvert ; a appeler et fermer sous MUPDF_LOCK."""
    try:
        doc = mu.open(path)
    except Exception as exc:
        raise PdfVecError("open_failed", str(exc)) from exc
    if doc.needs_pass or not 0 <= page < doc.page_count:
        why = "password" if doc.needs_pass else "page %d" % (page + 1)
        doc.close()
        raise PdfVecError("open_failed", why)
    return doc


def _check(cancelled):
    if cancelled is not None and cancelled():
        raise PdfVecError("cancelled")


def _tick(progress, fraction):
    if progress is not None:
        progress(min(1.0, max(0.0, fraction)))


# --------------------------------------------------------------------------- detection
def _heavy_layers(doc, pg):
    """Voie rapide d'un gros PDF a calques : des blocs « /OC » et des formes volumineuses."""
    if not re.search(rb"/OC\s*/\S+\s+BDC", pg.read_contents()):
        return False
    total = 0
    for item in pg.get_xobjects():
        kind, value = doc.xref_get_key(item[0], "Length")
        if kind == "xref":
            value = doc.xref_object(int(value.split()[0])).strip()
        total += int(value) if value.isdigit() else 0
    return total > 300000


def detect(path, page):
    """'layers', 'flat', 'image' ou 'none'."""
    mu = _mupdf()
    log = drawings = None
    try:
        with MUPDF_LOCK:
            doc = _open(mu, path, page)
            try:
                pg = doc[page]
                # voie rapide : aucun calque possible, pas de grande image, contenu enorme = des traces
                small_images = sum(i[2] * i[3] for i in pg.get_images(full=True)) < 200000
                if not doc.get_ocgs() and small_images:
                    content = pg.read_contents()
                    if len(content) > 1000000 and (b"BI" not in content or not re.search(rb"\sBI\s", content)):
                        return "flat"
                elif small_images and _heavy_layers(doc, pg):
                    return "layers"
                log = pg.get_bboxlog(layers=True)
                width, height = pg.rect.width, pg.rect.height
                if pg.rotation in (90, 270):      # le bboxlog est dans le repere non tourne
                    width, height = height, width
            finally:
                pg = None
                doc.close()
        paths = [(r, lay) for t, r, lay in log if t in ("fill-path", "stroke-path")]
        images = [r for t, r, _lay in log if t in ("fill-image", "fill-imgmask")]
        if not paths:                             # le texte (meme OCR invisible) ne compte pas
            return "image" if images else "none"
        vector = "layers" if any(lay for _r, lay in paths) else "flat"
        covered = set()                           # part de la page sous les images (grille 20 x 20)
        for x0, y0, x1, y1 in images:
            for i in range(20):
                if x0 <= (i + .5) * width / 20 <= x1:
                    covered.update((i, j) for j in range(20) if y0 <= (j + .5) * height / 20 <= y1)
        part = len(covered) / 400.0
        if part < .2:                             # logo, vignette : pas un fond image
            return vector
        cells = set()                             # grille 10 x 10 touchee par la geometrie

        def mark(x, y):
            if 0 <= x <= width and 0 <= y <= height:
                cells.add((min(9, int(10 * x / width)), min(9, int(10 * y / height))))

        def enough():
            if part < .5:                         # image minoritaire : un seul vrai trace suffit
                return bool(cells)
            mid = [(i, j) for i, j in cells if 2 <= i <= 7 and 2 <= j <= 7]
            return len(mid) >= 8 and len({i for i, _j in mid}) >= 3 and len({j for _i, j in mid}) >= 3

        for (x0, y0, x1, y1), _lay in paths:      # petits traces : la boite suffit
            if x1 - x0 < width / 10 and y1 - y0 < height / 10:
                mark((x0 + x1) / 2, (y0 + y1) / 2)
        if enough():
            return vector
        with MUPDF_LOCK:
            doc = _open(mu, path, page)
            try:
                drawings = doc[page].get_cdrawings()
            finally:
                doc.close()
        for d in drawings:                        # grands traces : segment par segment
            for it in d["items"]:
                if it[0] == "l":
                    a, b = it[1], it[2]
                elif it[0] == "c":
                    a, b = it[1], it[4]
                else:                             # grand rectangle = habillage
                    r = it[1]
                    if it[0] == "qu":
                        xs, ys = [p[0] for p in r], [p[1] for p in r]
                        r = (min(xs), min(ys), max(xs), max(ys))
                    if r[2] - r[0] < .3 * width and r[3] - r[1] < .3 * height:
                        mark((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)
                    continue
                dx, dy = abs(b[0] - a[0]), abs(b[1] - a[1])
                if (dy < 1 and dx > .3 * width) or (dx < 1 and dy > .3 * height):
                    continue                      # cadre, filet de cartouche
                n = 1 + int(20 * max(dx / width, dy / height))
                for k in range(n + 1):
                    mark(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n)
        return vector if enough() else "image"
    except PdfVecError:
        raise
    except Exception as exc:
        raise PdfVecError("open_failed", "%s: %s" % (type(exc).__name__, exc)) from exc


# --------------------------------------------------------------------------- lecture
def _read(mu, path, page, progress, cancelled):
    """Seule partie sous verrou. Retourne (entrees, textes bruts, largeur, hauteur, rotation).
    MuPDF n'emet pas le contenu des calques eteints : rien a filtrer."""
    entries = []
    state = {"n": 0, "stop": False, "error": None}

    def collect(entry):
        # ne doit JAMAIS lever (violation d'acces dans MuPDF) ; s'arrete de ranger si annule
        try:
            if state["stop"]:
                return
            entries.append(entry)
            state["n"] += 1
            if state["n"] % 500 == 0:
                if cancelled is not None and cancelled():
                    state["stop"] = True
                    return
                _tick(progress, 0.45 * state["n"] / (state["n"] + 30000.0))
        except BaseException as exc:      # releve apres l'appel
            state["error"] = exc
            state["stop"] = True

    try:
        with MUPDF_LOCK:
            doc = _open(mu, path, page)
            try:
                pg = doc[page]
                width, height, rotation = pg.rect.width, pg.rect.height, pg.rotation % 360
                pg.get_cdrawings(extended=True, callback=collect)
            finally:
                pg = None
                doc.close()
        if state["error"] is not None:
            raise state["error"]
        _check(cancelled)
        _tick(progress, 0.48)
        with MUPDF_LOCK:
            doc = _open(mu, path, page)
            try:
                spans = doc[page].get_texttrace()
            finally:
                doc.close()
    except PdfVecError:
        raise
    except Exception as exc:
        raise PdfVecError("open_failed", "%s: %s" % (type(exc).__name__, exc)) from exc
    _check(cancelled)
    return entries, spans, width, height, rotation


def _transform(rotation, width, height):
    """(point, direction) du repere non tourne de PyMuPDF vers la page affichee. Fait ici :
    page.rotation_matrix est fausse quand UserUnit != 1."""
    if rotation == 90:
        return (lambda p: (width - p[1], p[0])), (lambda d: (-d[1], d[0]))
    if rotation == 180:
        return (lambda p: (width - p[0], height - p[1])), (lambda d: (-d[0], -d[1]))
    if rotation == 270:
        return (lambda p: (p[1], height - p[0])), (lambda d: (d[1], -d[0]))
    return (lambda p: (p[0], p[1])), (lambda d: (d[0], d[1]))


@functools.lru_cache(maxsize=None)
def _weights(n):
    res = []
    for i in range(1, n):
        t = i / n
        u = 1 - t
        res.append((u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t))
    return tuple(res)


def _bezier(out, p0, p1, p2, p3):
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = p0, p1, p2, p3
    dev = max(math.hypot(x0 - 2 * x1 + x2, y0 - 2 * y1 + y2), math.hypot(x1 - 2 * x2 + x3, y1 - 2 * y2 + y3))
    n = math.ceil(math.sqrt(0.75 * dev / FLATNESS))
    if n > 1:
        out.extend([(a * x0 + b * x1 + c * x2 + d * x3, a * y0 + b * y1 + c * y2 + d * y3)
                    for a, b, c, d in _weights(min(64, n))])
    out.append(p3)


def _subpaths(items, tr):
    """(sous-chemins aplatis, sommets vrais) dans la page affichee."""
    subs, anchors, cur = [], [], []
    for it in items:
        k = it[0]
        if k == "l" or k == "c":
            a = tr(it[1])
            if not cur or abs(cur[-1][0] - a[0]) + abs(cur[-1][1] - a[1]) > 1e-3:
                if len(cur) > 1:
                    subs.append(cur)
                cur = [a]
                anchors.append(a)
            if k == "l":
                b = tr(it[2])
                cur.append(b)
            else:
                b = tr(it[4])
                _bezier(cur, a, tr(it[2]), tr(it[3]), b)
            anchors.append(b)
            continue
        if len(cur) > 1:
            subs.append(cur)
        cur = []
        if k == "re":
            x0, y0, x1, y1 = it[1]
            ring = [tr((x0, y0)), tr((x1, y0)), tr((x1, y1)), tr((x0, y1))]
            if len(it) > 2 and it[2] > 0:          # sens reel du trace : compte pour « non nul »
                ring.reverse()
        else:                                      # "qu" : ul, ur, ll, lr
            ul, ur, ll, lr = it[1]
            ring = [tr(ul), tr(ur), tr(lr), tr(ll)]
        anchors.extend(ring)
        ring.append(ring[0])
        subs.append(ring)
    if len(cur) > 1:
        subs.append(cur)
    return subs, anchors


def _bbox(subs):
    xs, ys = zip(*(subs[0] if len(subs) == 1 else [p for s in subs for p in s]))
    return min(xs), min(ys), max(xs), max(ys)


@functools.lru_cache(maxsize=4096)
def _rgba(color, alpha):
    if color is None:
        return None
    a = int(round(max(0.0, min(1.0, 1.0 if alpha is None else alpha)) * 255))
    if a == 0:
        return None
    if len(color) == 1:
        color = (color[0],) * 3
    elif len(color) == 4:
        c, m, y, k = color
        color = ((1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k))
    return tuple(int(round(max(0.0, min(1.0, v)) * 255)) for v in color[:3]) + (a,)


def _dashes(text, cap=None, width=0.0):
    """'[ 9 6 ] 3' -> (9.0, 6.0) ; None pour un trait plein. Des bouts ronds ou carres (`cap`, tel que
    lineCap : debut, tiret, fin) allongent chaque tiret d'une largeur de trait et raccourcissent d'autant
    l'espace ; QGIS dessine les pointilles a bouts plats, les longueurs rendues sont donc celles vues."""
    if not text or "[" not in text:
        return None
    values = [float(v) for v in text[text.index("[") + 1:text.index("]")].split()]
    if not values or sum(values) <= 0:
        return None
    values = values * 2 if len(values) % 2 else values
    if cap and cap[1] and width > 0:
        values = [max(v - width, 0.05 * width) if i % 2 else v + width for i, v in enumerate(values)]
    return tuple(values)


def _is_white(rgba):
    return rgba is not None and min(rgba[:3]) >= WHITE


def _area(ring):
    s = 0.0
    px, py = ring[-1]
    for x, y in ring:
        s += px * y - x * py
        px, py = x, y
    return s / 2.0


# --------------------------------------------------------------------------- surfaces (trous)
def _inside(x, y, ring):
    res = False
    px, py = ring[-1]
    for qx, qy in ring:
        if (qy > y) != (py > y) and x < (px - qx) * (y - qy) / (py - qy) + qx:
            res = not res
        px, py = qx, qy
    return res


def _ring_within(a, b):
    """L'anneau `a` est-il dans `b` ? Vote sur trois milieux d'aretes (les anneaux peuvent se toucher)."""
    n = len(a)
    votes = 0
    for k in (0, n // 3, 2 * n // 3):
        p, q = a[k], a[(k + 1) % n]
        votes += _inside((p[0] + q[0]) / 2, (p[1] + q[1]) / 2, b[1])
    return votes >= 2


def _surface(subs, even_odd):
    """Regle de remplissage du PDF -> [[exterieur, trou, ...], ...] (anneaux non refermes)."""
    rings = []
    for s in subs:
        ring = s[:-1] if len(s) > 1 and abs(s[0][0] - s[-1][0]) + abs(s[0][1] - s[-1][1]) < 1e-3 else s
        if len(ring) < 3:
            continue
        a = _area(ring)
        if abs(a) > 1e-4:
            rings.append((abs(a), 1 if a > 0 else -1, ring))
    if not rings:
        return []
    if len(rings) == 1:
        return [[rings[0][2]]]
    rings.sort(key=lambda r: -r[0])
    seen, polys = [], []          # seen : (boite, anneau, somme des sens, profondeur, rempli, polygone)
    for _a, sign, ring in rings:
        box = _bbox([ring])
        me = (box, ring)
        parent = None
        for other in reversed(seen):          # le plus petit contenant d'abord
            b = other[0]
            if box[0] >= b[0] - 1e-3 and box[1] >= b[1] - 1e-3 and box[2] <= b[2] + 1e-3 \
                    and box[3] <= b[3] + 1e-3 and _ring_within(ring, other):
                parent = other
                break
        winding = sign + (parent[2] if parent else 0)
        depth = 1 + (parent[3] if parent else 0)
        filled = depth % 2 == 1 if even_odd else winding != 0
        outer_filled = parent[4] if parent else False
        poly = parent[5] if parent else None
        if filled and not outer_filled:
            poly = [ring]
            polys.append(poly)
        elif outer_filled and not filled and poly is not None:
            poly.append(ring)
        seen.append(me + (winding, depth, filled, poly))
    return polys


# --------------------------------------------------------------------------- OGR
def _wkb_line(points, close=False):
    n = len(points) + (1 if close else 0)
    flat = [v for p in points for v in p]
    if close:
        flat += [points[0][0], points[0][1]]
    return n, struct.pack("<%dd" % len(flat), *flat)


def _wkb_polygons(polys):
    out = [struct.pack("<BII", 1, 6, len(polys))]
    for poly in polys:
        out.append(struct.pack("<BII", 1, 3, len(poly)))
        for ring in poly:
            n, data = _wkb_line(ring, close=True)
            out.append(struct.pack("<I", n))
            out.append(data)
    return b"".join(out)


def _wkb_lines(lines):
    out = [struct.pack("<BII", 1, 5, len(lines))]
    for line in lines:
        n, data = _wkb_line(line)
        out.append(struct.pack("<BII", 1, 2, n))
        out.append(data)
    return b"".join(out)


def _ogr(wkb):
    return ogr.CreateGeometryFromWkb(wkb)


def _valid(geom):
    gdal.PushErrorHandler("CPLQuietErrorHandler")          # « Self-intersection » : attendu, repare
    try:
        return geom if geom.IsValid() else geom.MakeValid()
    finally:
        gdal.PopErrorHandler()


def _parts(geom, dim):
    """Geometries simples de dimension `dim` contenues dans `geom`."""
    if geom is None or geom.IsEmpty():
        return
    if ogr.GT_Flatten(geom.GetGeometryType()) in (ogr.wkbPolygon, ogr.wkbLineString):
        if geom.GetDimension() == dim:
            yield geom
        return
    for i in range(geom.GetGeometryCount()):
        yield from _parts(geom.GetGeometryRef(i), dim)


def _points(ring):
    return [(ring.GetX(i), ring.GetY(i)) for i in range(ring.GetPointCount())]


def _polys_of(geom):
    res = []
    for part in _parts(geom, 2):
        if part.GetArea() > 1e-3:
            res.append([_points(part.GetGeometryRef(i))[:-1] for i in range(part.GetGeometryCount())])
    return res


def _lines_of(geom):
    return [_points(part) for part in _parts(geom, 1) if part.Length() > 1e-3]


class _Clips:
    """Decoupes du PDF ; l'intersection d'une pile est calculee une fois."""

    def __init__(self, width, height):
        self.page = (0.0, 0.0, width, height)
        self.paths = []           # (sous-chemins, pair-impair, boite)
        self._one = {}
        self._stack = {}

    def add(self, subs, even_odd):
        self.paths.append((subs, even_odd, _bbox(subs)))
        return len(self.paths) - 1

    def _rect_geom(self, box):
        x0, y0, x1, y1 = box
        return _ogr(_wkb_polygons([[[(x0, y0), (x1, y0), (x1, y1), (x0, y1)]]]))

    def _single(self, i):
        if i not in self._one:
            subs, even_odd, box = self.paths[i]
            polys = _surface(subs, even_odd)
            rect = len(polys) == 1 and len(polys[0]) == 1 and \
                abs(abs(_area(polys[0][0])) - (box[2] - box[0]) * (box[3] - box[1])) < 0.5
            geom = None if rect or not polys else _valid(_ogr(_wkb_polygons(polys)))
            self._one[i] = (box if polys else (0.0, 0.0, 0.0, 0.0), geom)
        return self._one[i]

    def get(self, stack):
        """(boite, geometrie ou None si la decoupe est un rectangle), la page comprise."""
        if stack not in self._stack:
            box, geom = self.page, None
            for i in stack:
                b, g = self._single(i)
                box = (max(box[0], b[0]), max(box[1], b[1]), min(box[2], b[2]), min(box[3], b[3]))
                if g is not None:
                    geom = g if geom is None else geom.Intersection(g)
            if box[2] <= box[0] or box[3] <= box[1]:
                box, geom = (0.0, 0.0, 0.0, 0.0), None
            elif geom is not None:
                geom = geom.Intersection(self._rect_geom(box))
            self._stack[stack] = (box, geom)
        return self._stack[stack]

    def effective(self, o):
        """Decoupe qui agit reellement sur `o` : deux decoupes sans effet (ou le meme rectangle) se valent."""
        box, geom = self.get(o.clip or ())
        if geom is not None:
            return o.clip
        x0, y0, x1, y1 = o.bbox
        if x0 >= box[0] - 0.01 and y0 >= box[1] - 0.01 and x1 <= box[2] + 0.01 and y1 <= box[3] + 0.01:
            return None
        return box

    def apply(self, o):
        """Decoupe `o` ; retourne la liste des objets visibles (vide, un, ou surface + ligne)."""
        box, geom = self.get(o.clip or ())
        x0, y0, x1, y1 = o.bbox
        if x1 < box[0] or x0 > box[2] or y1 < box[1] or y0 > box[3] or box[2] <= box[0]:
            return []
        inside = x0 >= box[0] - 0.01 and y0 >= box[1] - 0.01 and x1 <= box[2] + 0.01 and y1 <= box[3] + 0.01
        if inside and geom is None:
            return [o]
        clip = geom if geom is not None else self._rect_geom(box)
        if inside:
            shape = _ogr(_wkb_polygons(o.polys)) if o.polys else _ogr(_wkb_lines(o.lines))
            if clip.Contains(shape):
                return [o]
        res = []
        if o.polys:
            polys = _polys_of(_valid(_ogr(_wkb_polygons(o.polys))).Intersection(clip))
            if o.stroke is None:
                o.polys = polys
                return [o] if polys else []
            # fond + contour : le contour est decoupe a part, sinon le bord de la decoupe serait trace
            line = _outline(o, o.polys)
            line.lines = _lines_of(_ogr(_wkb_lines(line.lines)).Intersection(clip))
            o.polys, o.stroke, o.stroke_order = polys, None, None
            if polys:
                res.append(o)
            if line.lines:
                res.append(line)
            return res
        o.lines = _lines_of(_ogr(_wkb_lines(o.lines)).Intersection(clip))
        return [o] if o.lines else []


# --------------------------------------------------------------------------- extraction
def _objects(entries, tr, clips, progress, cancelled):
    """Entrees de get_cdrawings -> objets bruts (un par trace), decoupes et opacites de groupe suivies.
    Retourne aussi la liste (ordre, decoupes) de tous les traces, pour decouper les textes."""
    objs, order_clips = [], []
    stack = []                     # (niveau, decoupe ou None, opacite)
    clip_key, alpha = (), 1.0
    total = max(1, len(entries))
    for n, e in enumerate(entries):
        if n % 1000 == 0:
            _check(cancelled)
            _tick(progress, 0.5 + 0.25 * n / total)
        level = e.get("level", 0)
        popped = False
        while stack and stack[-1][0] >= level:
            stack.pop()
            popped = True
        if popped:
            clip_key = tuple(s[1] for s in stack if s[1] is not None)
            alpha = 1.0
            for s in stack:
                alpha *= s[2]
        kind = e["type"]
        if kind == "clip":
            subs, _anchors = _subpaths(e.get("items", []), tr)
            if subs:
                i = clips.add(subs, bool(e.get("even_odd")))
                stack.append((level, i, 1.0))
                clip_key += (i,)
            continue
        if kind == "group":
            op = e.get("opacity")
            op = 1.0 if op is None else op
            stack.append((level, None, op))
            alpha *= op
            continue
        order_clips.append((int(e.get("seqno", n)), clip_key))
        layer = e.get("layer") or ""
        o = _Obj()
        if "f" in kind:
            fo = e.get("fill_opacity")
            o.fill = _rgba(e.get("fill"), (1.0 if fo is None else fo) * alpha)
        if "s" in kind:
            so = e.get("stroke_opacity")
            o.stroke = _rgba(e.get("color"), (1.0 if so is None else so) * alpha)
            o.width = e.get("width") or 0.0
            o.dash = _dashes(e.get("dashes"), e.get("lineCap"), o.width)
        if o.fill is None and o.stroke is None:
            continue
        o.subs, o.anchors = _subpaths(e["items"], tr)
        if not o.subs:
            continue
        if o.stroke is not None and e.get("closePath"):
            last = o.subs[-1]
            if last[0] != last[-1]:
                last.append(last[0])
        o.layer, o.eo, o.clip = layer, bool(e.get("even_odd")), clip_key
        o.order = int(e.get("seqno", n))
        o.bbox = _bbox(o.subs)
        objs.append(o)
    order_clips.sort(key=lambda t: t[0])
    return objs, order_clips


def _text_clip(order, order_clips, orders):
    """Decoupes qui enferment a coup sur le texte de rang `order` : celles actives a la fois pour le
    trace d'avant et le trace d'apres (une decoupe PDF ne se rouvre pas)."""
    i = bisect.bisect_left(orders, order)
    if i == 0 or i >= len(orders):
        return ()
    common = []
    for a, b in zip(order_clips[i - 1][1], order_clips[i][1]):
        if a != b:
            break
        common.append(a)
    return tuple(common)


def _texts(spans, tr, tr_dir, clips, order_clips):
    """(textes retenus, boites des textes dans la page affichee)."""
    texts, boxes = [], []
    orders = [t[0] for t in order_clips]
    for s in spans:
        layer = s.get("layer") or ""
        if s.get("type") == 3 or s.get("opacity", 1) == 0:
            continue                      # texte invisible (OCR)
        chars = s["chars"]
        word = "".join(chr(c[0]) for c in chars if 31 < c[0] < 0x110000 and not 0xD800 <= c[0] < 0xE000)
        word = word.replace("\ufffd", "").strip()
        if not word:
            continue
        x, y = tr(chars[0][2])
        d = s["dir"]
        if len(chars) > 1:
            a, b = chars[0][2], chars[-1][2]
            length = math.hypot(b[0] - a[0], b[1] - a[1])
            # la corde n'est retenue que si elle confirme la direction (texte vertical, chiffres empiles...)
            if length > 1e-3 and ((b[0] - a[0]) * d[0] + (b[1] - a[1]) * d[1]) / length > 0.99:
                d = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
        dx, dy = tr_dir(d)
        bx = s["bbox"]
        p, q = tr((bx[0], bx[1])), tr((bx[2], bx[3]))
        box = (min(p[0], q[0]), min(p[1], q[1]), max(p[0], q[0]), max(p[1], q[1]))
        area = clips.get(_text_clip(int(s.get("seqno", 0)), order_clips, orders))[0]      # page comprise
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        if not (area[0] <= cx <= area[2] and area[1] <= cy <= area[3]):
            continue                      # hors de la page ou du cadre qui decoupe : invisible
        color = _rgba(s.get("color") or (0.0, 0.0, 0.0), 1.0)
        boxes.append((box, s["size"]))
        texts.append((layer, word, x, y, dx, dy, s["size"], "#%02x%02x%02x" % color[:3],
                      int(s.get("seqno", 0))))
    return texts, boxes


def _drop_background(objs, width, height):
    """Fond blanc de page ou de cadre : il masquerait l'image posee dessous."""
    res = []
    for o in objs:
        if _is_white(o.fill) and o.fill[3] >= 230:
            x0, y0, x1, y1 = o.bbox
            x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, width), min(y1, height)
            box = max(0.0, x1 - x0) * max(0.0, y1 - y0)
            if box >= BACKGROUND_PART * width * height:
                largest = max(o.subs, key=lambda s: abs(_area(s)))
                full = (o.bbox[2] - o.bbox[0]) * (o.bbox[3] - o.bbox[1])
                if abs(_area(largest)) >= 0.98 * full:
                    if o.stroke is None:
                        continue
                    o.fill = None
        res.append(o)
    return res


def _drop_halos(objs, boxes):
    """Detourage blanc des etiquettes : contour blanc dans l'emprise d'un texte."""
    grid = collections.defaultdict(list)
    for box, size in boxes:
        m = max(3.0, 0.6 * size)
        b = (box[0] - m, box[1] - m, box[2] + m, box[3] + m)
        for i in range(int(b[0] // 50), int(b[2] // 50) + 1):
            for j in range(int(b[1] // 50), int(b[3] // 50) + 1):
                grid[(i, j)].append(b)
    res = []
    for o in objs:
        if o.fill is None and _is_white(o.stroke) and o.width >= 0.5 and sum(len(s) for s in o.subs) >= 8:
            x0, y0, x1, y1 = o.bbox
            if any(x0 >= b[0] and y0 >= b[1] and x1 <= b[2] and y1 <= b[3]
                   for b in grid.get((int(x0 // 50), int(y0 // 50)), ())):
                continue
        res.append(o)
    return res


def _shape_key(o):
    """Signature d'une forme, insensible a sa position et a sa rotation."""
    length = 0.0
    for s in o.subs:
        for (ax, ay), (bx, by) in zip(s, s[1:]):
            length += math.hypot(bx - ax, by - ay)
    return sum(len(s) for s in o.subs), round(length * 2)


def _segment(o):
    """Un simple segment : tiret, ou trait de lettre. Jamais un motif a lui seul."""
    return o.fill is None and len(o.subs) == 1 and len(o.subs[0]) == 2


def _repeated(shapes):
    """Les formes d'un motif (les memes quelques-unes, redessinees), ou [] s'il n'y en a pas."""
    keys = [_shape_key(o) for o in shapes]
    top = collections.Counter(keys).most_common(TEXTURE_SHAPES)
    if sum(n for _k, n in top) < TEXTURE_COVER * len(shapes):
        return []
    often = {k for k, n in top if n >= 0.05 * len(shapes)}      # pas les quelques formes d'a cote
    return [o for o, k in zip(shapes, keys) if k in often]


def _flag_run(run):
    """`run` : petites formes dessinees a la suite. Les segments ne comptent pas ; ils ne suivent un
    semis que s'ils touchent une de ses formes (brin d'une touffe d'herbe)."""
    shapes = [o for o in run if not _segment(o)]
    if len(shapes) < TEXTURE_RUN:
        return
    repeated = _repeated(shapes)
    if not repeated:
        return
    for o in repeated:
        o.texture = True
    for sequence in (run, run[::-1]):
        previous = None
        for o in sequence:
            if not _segment(o):
                previous = o
            elif previous is not None and previous.texture and o.bbox[0] <= previous.bbox[2] + 1 \
                    and o.bbox[2] >= previous.bbox[0] - 1 and o.bbox[1] <= previous.bbox[3] + 1 \
                    and o.bbox[3] >= previous.bbox[1] - 1:
                o.texture = True


def _flag_textures(objs, clips, width, height, cancelled):
    """Marque les motifs de texture (herbe, gravillons, hachures) sans les retirer."""
    # 1. longue suite de petites formes repetees, du meme calque (semis de symboles)
    run, layer = [], None
    for o in objs:
        x0, y0, x1, y1 = o.bbox
        small = x1 - x0 < TEXTURE_SIZE and y1 - y0 < TEXTURE_SIZE
        if not small or o.layer != layer:
            _flag_run(run)
            run, layer = [], o.layer
        if small:
            run.append(o)
    _flag_run(run)
    _check(cancelled)
    # 2. motif sous une decoupe locale (remplissage d'un polygone)
    groups = collections.defaultdict(list)
    local_of = {}
    limit = 0.25 * width * height
    for o in objs:
        if o.clip not in local_of:
            local_of[o.clip] = None
            for i in reversed(o.clip):
                b = clips.paths[i][2]
                if (b[2] - b[0]) * (b[3] - b[1]) < limit:
                    local_of[o.clip] = i
                    break
        i = local_of[o.clip]
        if i is not None:
            groups[(i, o.layer, o.fill, o.stroke)].append(o)
    for key, group in groups.items():
        if len(group) < 4:
            continue
        cx0, cy0, cx1, cy1 = clips.paths[key[0]][2]
        diag = math.hypot(cx1 - cx0, cy1 - cy0)
        shapes = [o for o in group if not _segment(o)]
        if len(shapes) >= 20 and len(shapes) >= 0.5 * len(group):
            small = sum(math.hypot(o.bbox[2] - o.bbox[0], o.bbox[3] - o.bbox[1]) < 0.2 * diag for o in shapes)
            repeated = _repeated(shapes) if small >= 0.9 * len(shapes) else []
            if repeated:
                for o in repeated:
                    o.texture = True
                continue
        angles = []                                 # hachures : segments paralleles qui debordent
        for o in group:
            if o.fill is None and len(o.subs) == 1 and len(o.subs[0]) == 2:
                (ax, ay), (bx, by) = o.subs[0]
                angles.append(round(math.degrees(math.atan2(by - ay, bx - ax))) % 180)
        if len(angles) < 0.9 * len(group):
            continue
        if sum(n for _a, n in collections.Counter(angles).most_common(2)) < 0.9 * len(angles):
            continue
        out = sum(not (o.bbox[0] > cx0 + 0.5 and o.bbox[1] > cy0 + 0.5
                       and o.bbox[2] < cx1 - 0.5 and o.bbox[3] < cy1 - 0.5) for o in group)
        if out >= 0.5 * len(group):
            for o in group:
                o.texture = True


def _perimeter(subs):
    total = 0.0
    for s in subs:
        px, py = s[-1]
        for x, y in s:
            total += math.hypot(x - px, y - py)
            px, py = x, y
    return total


def _closed(subs):
    return all(len(s) > 2 and abs(s[0][0] - s[-1][0]) + abs(s[0][1] - s[-1][1]) < 0.2 for s in subs)


def _vertices(o):
    return frozenset((round(x * 5), round(y * 5)) for s in o.subs for x, y in s)


def _near(a, others):
    return all(any((x + i, y + j) in others for i in (-1, 0, 1) for j in (-1, 0, 1)) for x, y in a)


def _same_shape(a, vertices, b):
    """Meme geometrie ? Le fond et le contour d'un PDF different parfois de quelques milliemes."""
    pa = _perimeter(a.subs)
    if abs(pa - _perimeter(b.subs)) > 0.01 * pa:
        return False
    other = _vertices(b)
    if vertices == other:
        return True
    only_a, only_b = vertices - other, other - vertices
    return len(only_a) + len(only_b) <= 4 + 0.2 * len(vertices) and _near(only_a, other) and _near(only_b, vertices)


def _merge(objs, clips):
    """Fond et contour de meme geometrie -> un seul objet (le contour n'est pas perdu) ; contour blanc
    dessine SOUS son propre fond (detourage de lettres) et contours repetes retires."""
    buckets = collections.defaultdict(list)
    for o in objs:
        buckets[(o.layer, clips.effective(o), o.texture, tuple(round(v * 2) for v in o.bbox))].append(o)
    drop = set()
    for bucket in buckets.values():
        if len(bucket) < 2:
            continue
        fills, strokes = [], []               # (objet, sommets) encore libres
        for o in bucket:
            if (o.fill is None) == (o.stroke is None):
                continue
            vertices = _vertices(o)
            if o.fill is not None:
                for k, (prev, _v) in enumerate(strokes):
                    if _same_shape(o, vertices, prev):
                        del strokes[k]
                        drop.add(id(prev))
                        if not _is_white(prev.stroke):
                            o.stroke, o.width, o.dash = prev.stroke, prev.width, prev.dash
                        break
                fills.append((o, vertices))
                continue
            closed = _closed(o.subs)
            host = next((f for f, _v in fills if _same_shape(o, vertices, f)), None) if closed else None
            if host is not None and host.stroke is None:
                host.stroke, host.width, host.dash = o.stroke, o.width, o.dash
                host.stroke_order = o.order
                drop.add(id(o))
            elif host is not None and host.stroke == o.stroke and host.dash == o.dash:
                host.width = max(host.width, o.width)
                host.stroke_order = o.order
                drop.add(id(o))
            elif host is None and (closed or _is_white(o.stroke)):
                strokes.append((o, vertices))
    res = [o for o in objs if id(o) not in drop]
    _keep_outline_order(res)
    return res


def _keep_outline_order(objs):
    """Ne garde `stroke_order` que si un motif du calque est dessine entre le fond et son contour :
    a l'ecriture avec les motifs, le contour est alors separe pour rester au-dessus d'eux."""
    textures = collections.defaultdict(list)
    for o in objs:
        if o.texture:
            textures[o.layer].append(o.order)
    for orders in textures.values():
        orders.sort()
    for o in objs:
        if o.stroke_order is not None:
            orders = textures.get(o.layer, ())
            i = bisect.bisect_right(orders, o.order)
            if i >= len(orders) or orders[i] > o.stroke_order:
                o.stroke_order = None


def _outline(o, polys):
    """Contour de `polys` en ligne, avec le trait de `o`."""
    line = _Obj()
    line.layer, line.stroke, line.width, line.dash = o.layer, o.stroke, o.width, o.dash
    line.texture, line.bbox, line.main = o.texture, o.bbox, o.color()
    line.order = o.order if o.stroke_order is None else o.stroke_order
    line.lines = [ring + [ring[0]] for poly in polys for ring in poly]
    return line


def _geometry(o):
    """Surfaces a trous ou lignes, depuis les sous-chemins ; False si rien de visible."""
    if o.fill is not None:
        o.polys = _surface(o.subs, o.eo)
        if o.polys:
            return True
        o.fill = None                                  # surface nulle : il reste le contour
        if o.stroke is None:
            return False
    o.lines = [s for s in o.subs if any(abs(x - s[0][0]) + abs(y - s[0][1]) > 1e-3 for x, y in s)]
    return bool(o.lines)


def _cross(a, b):
    """Point de croisement de deux segments qui se coupent vers leur milieu, ou None."""
    (ax, ay), (bx, by) = a
    (cx, cy), (dx, dy) = b
    rx, ry, sx, sy = bx - ax, by - ay, dx - cx, dy - cy
    den = rx * sy - ry * sx
    if abs(den) < 0.3 * math.hypot(rx, ry) * math.hypot(sx, sy) or den == 0:
        return None
    t = ((cx - ax) * sy - (cy - ay) * sx) / den
    u = ((cx - ax) * ry - (cy - ay) * rx) / den
    if 0.2 <= t <= 0.8 and 0.2 <= u <= 0.8:
        return ax + rx * t, ay + ry * t
    return None


def _snap_grid(objs, clips, cancelled):
    grid = collections.defaultdict(set)

    def add(x, y, box):
        if box[0] - 0.01 <= x <= box[2] + 0.01 and box[1] - 0.01 <= y <= box[3] + 0.01:
            grid[(int(x // SNAP_CELL), int(y // SNAP_CELL))].add((x, y))

    previous = None
    for n, (o, subs, anchors, clip) in enumerate(objs):
        if n % 2000 == 0:
            _check(cancelled)
        box = clips.get(clip)[0]
        for x, y in anchors:
            add(x, y, box)
        # croix : son centre n'est pas un sommet
        segments = [s for s in subs if len(s) == 2] if len(subs) <= 2 else []
        if len(segments) == 2:
            p = _cross(segments[0], segments[1])
            if p:
                add(p[0], p[1], box)
        elif len(subs) == 1 and len(segments) == 1:
            if previous is not None and previous[1] == o.stroke:
                p = _cross(previous[0], segments[0])
                if p:
                    add(p[0], p[1], box)
            previous = (segments[0], o.stroke)
            continue
        previous = None
    return {k: tuple(v) for k, v in grid.items()}


def _groups(kind, objs, texts):
    """Groupes dans l'ordre d'affichage."""
    groups, colors = {}, collections.defaultdict(collections.Counter)
    # ordres de dessin : des formes, a defaut des motifs, a defaut des textes (ecrits a la fin du PDF)
    shapes, textures, words = (collections.defaultdict(list) for _i in range(3))

    def group(key):
        if key not in groups:
            groups[key] = Group(key, key if kind == "flat" else None)
        return groups[key]

    for o in objs:
        key = o.layer if kind == "layers" else o.color()
        g = group(key)
        if o.texture:
            g.n_textures += 1
            textures[key].append(o.order)
        else:
            g.n_shapes += 1
            colors[key][o.color()] += 1
            shapes[key].append(o.order)
    for t in texts:
        key = t[0] if kind == "layers" else t[7]
        group(key).n_texts += 1
        colors[key][t[7]] += 1
        words[key].append(t[8])
    for o in objs:                                    # calques faits seulement de motifs
        key = o.layer if kind == "layers" else o.color()
        if o.texture and not colors[key]:
            colors[key][o.color()] += 1
    for key, g in groups.items():
        g.color = colors[key].most_common(1)[0][0] if colors[key] else g.color
    if kind == "flat":
        return sorted(groups.values(), key=lambda g: (-(g.n_shapes + g.n_texts), -g.n_textures, g.key))

    def height(g):
        # un calque dessine plus tard passe au-dessus (ordre median de ses formes)
        o = sorted(shapes[g.key] or textures[g.key] or words[g.key])
        return o[len(o) // 2] if o else 0

    return sorted(groups.values(), key=lambda g: (-height(g), g.key))


def extract(path, page, progress=None, cancelled=None):
    """Lit les vecteurs de la page `page` (0 = premiere) ; retourne un VecData."""
    try:
        return _extract(path, page, progress, cancelled)
    except PdfVecError:
        raise
    except Exception as exc:
        raise PdfVecError("open_failed", "%s: %s" % (type(exc).__name__, exc)) from exc


def _extract(path, page, progress, cancelled):
    mu = _mupdf()
    _check(cancelled)
    _tick(progress, 0.0)
    entries, spans, width, height, rotation = _read(mu, path, page, progress, cancelled)
    tr, tr_dir = _transform(rotation, width, height)
    clips = _Clips(width, height)
    raw, order_clips = _objects(entries, tr, clips, progress, cancelled)
    del entries
    texts, boxes = _texts(spans, tr, tr_dir, clips, order_clips)
    del spans
    kind = "layers" if any(o.layer for o in raw) else "flat"
    raw = _drop_background(raw, width, height)
    raw = _drop_halos(raw, boxes)
    _check(cancelled)
    _tick(progress, 0.77)
    _flag_textures(raw, clips, width, height, cancelled)
    _tick(progress, 0.8)
    raw = _merge(raw, clips)
    _check(cancelled)

    data = VecData()
    data.kind, data.width_pt, data.height_pt = kind, width, height
    data._clips = clips
    snappable = []
    total = max(1, len(raw))
    for n, o in enumerate(raw):
        if n % 1000 == 0:
            _check(cancelled)
            _tick(progress, 0.82 + 0.15 * n / total)
        subs, anchors, clip = o.subs, o.anchors, o.clip
        ok = _geometry(o)
        o.subs = o.anchors = None
        if not ok:
            continue
        if o.texture:
            # motifs : decoupes a l'ecriture seulement s'ils sont demandes (des dizaines de milliers)
            box = clips.get(clip)[0]
            if not (o.bbox[2] < box[0] or o.bbox[0] > box[2] or o.bbox[3] < box[1] or o.bbox[1] > box[3]):
                data._objs.append(o)
            continue
        kept = clips.apply(o)
        if kept:
            data._objs.extend(kept)
            snappable.append((kept[0], subs, anchors, clip))
    data._texts = texts
    data._grid = _snap_grid(snappable, clips, cancelled)
    data.n_textures = sum(o.texture for o in data._objs)
    data.groups = _groups(kind, data._objs, texts)
    _tick(progress, 1.0)
    return data


# --------------------------------------------------------------------------- ecriture
def _table_name(key, used):
    """Nom de table sur, unique sans tenir compte de la casse."""
    base = unicodedata.normalize("NFKD", key).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9]+", "_", base).strip("_")[:48] or ("calque" if key else "sans_calque")
    if base.startswith(("gpkg", "rtree", "sqlite")) or base[0].isdigit():
        base = "c_" + base
    name, n = base, 1
    while name in used:
        n += 1
        name = "%s_%d" % (base, n)
    used.add(name)
    return name


def _g6(v):
    """6 chiffres significatifs (un arrondi en decimales annulerait les largeurs d'un SCR en degres)."""
    return float("%.6g" % v)


_SHAPE_FIELDS = (("layer", ogr.OFTString), ("color", ogr.OFTString), ("fill", ogr.OFTString),
                 ("stroke", ogr.OFTString), ("width", ogr.OFTReal), ("dash", ogr.OFTString),
                 ("draw_order", ogr.OFTInteger))
_TEXT_FIELDS = (("layer", ogr.OFTString), ("Text", ogr.OFTString), ("Angle", ogr.OFTReal),
                ("Height", ogr.OFTReal), ("color", ogr.OFTString), ("draw_order", ogr.OFTInteger))
_GEOM = {"polygons": ogr.wkbMultiPolygon, "lines": ogr.wkbMultiLineString, "texts": ogr.wkbPoint}


def write_gpkg(data, gpkg_path, crs_wkt, matrix, keys=None, textures=False, texts=True,
               progress=None, cancelled=None):
    """Ecrit `gpkg_path` (ecrase). `matrix` = (a, b, c, d, e, f) : X = a*x + b*y + c ;
    Y = d*x + e*y + f, (x, y) en points de la page affichee. Retourne, du haut vers le bas de l'arbre
    des couches, la liste des {"table", "group", "kind": "polygons"|"lines"|"texts", "count"}."""
    _check(cancelled)
    _tick(progress, 0.0)
    keys = None if keys is None else set(keys)
    layered = data.kind == "layers"

    # repartition : (groupe, nature) -> objets
    buckets = collections.defaultdict(list)
    n_objs = max(1, len(data._objs))
    for n, o in enumerate(data._objs):
        if n % 2000 == 0:
            _check(cancelled)
            _tick(progress, 0.15 * n / n_objs)
        if o.texture and not textures:
            continue
        key = o.layer if layered else o.color()
        if keys is not None and key not in keys:
            continue
        parts = [o] if not o.texture else data._clips.apply(_copy(o))
        if textures and o.stroke_order is not None and o.polys and o.stroke:
            fill = _copy(o)
            fill.stroke = None
            parts = [fill, _outline(o, o.polys)]
        if o.texture and not layered:       # deux couches seulement : « Lignes » est au-dessus de tout
            parts = [_thicken(part) for part in parts]
        for part in parts:
            kind = "polygons" if part.polys else "lines"
            buckets[(key if layered else "", kind)].append(part)
    if texts:
        for t in data._texts:
            key = t[0] if layered else t[7]
            if keys is None or key in keys:
                buckets[(key if layered else "", "texts")].append(t)

    order = [g.key for g in data.groups] if layered else [""]
    plan = [(g, kind) for g in order for kind in ("texts", "lines", "polygons") if buckets.get((g, kind))]
    total = max(1, sum(len(buckets[k]) for k in plan))
    result, used, names = [], set(), {}
    try:
        _write(data, gpkg_path, crs_wkt, matrix, buckets, plan, total, result, used, names, layered,
               progress, cancelled)
    except PdfVecError:
        _remove(gpkg_path)
        raise
    except Exception as exc:
        _remove(gpkg_path)
        raise PdfVecError("write_failed", "%s: %s" % (type(exc).__name__, exc)) from exc
    _tick(progress, 1.0)
    return result


def _thicken(o):
    """Trait de motif -> surface de meme largeur, pour qu'il reste a son rang de dessin."""
    if not (o.lines and o.stroke and o.width > 0):
        return o
    polys = _polys_of(_ogr(_wkb_lines(o.lines)).Buffer(o.width / 2.0, 2))
    if not polys:
        return o
    c = _copy(o)
    c.fill, c.stroke, c.polys, c.lines = o.stroke, None, polys, None
    return c


def _copy(o):
    c = _Obj()
    for name in _Obj.__slots__:
        setattr(c, name, getattr(o, name))
    return c


def _remove(path):
    if os.path.exists(path):
        try:
            os.remove(path)
        except OSError as exc:
            raise PdfVecError("write_failed", str(exc)) from exc


def _write(data, gpkg_path, crs_wkt, matrix, buckets, plan, total, result, used, names, layered,
           progress, cancelled):
    a, b, c, d, e, f = matrix
    scale = math.sqrt(abs(a * e - b * d))

    def tr(points):
        return [(a * x + b * y + c, d * x + e * y + f) for x, y in points]

    with render._gdal_exceptions():
        srs = osr.SpatialReference()
        srs.ImportFromWkt(crs_wkt)
        if hasattr(osr, "OAMS_TRADITIONAL_GIS_ORDER"):
            srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        _remove(gpkg_path)
        ds = layer = feature = None
        try:
            ds = ogr.GetDriverByName("GPKG").CreateDataSource(gpkg_path)
            ds.StartTransaction()
            done = 0
            for group, kind in plan:
                if group not in names:
                    names[group] = _table_name(group, used) if layered else ""
                table = "%s_%s" % (names[group], kind) if layered else kind
                layer = ds.CreateLayer(table, srs, _GEOM[kind])
                for name, ftype in (_TEXT_FIELDS if kind == "texts" else _SHAPE_FIELDS):
                    layer.CreateField(ogr.FieldDefn(name, ftype))
                defn = layer.GetLayerDefn()
                items = buckets[(group, kind)]
                items.sort(key=(lambda t: t[8]) if kind == "texts" else (lambda o: o.order))
                for item in items:
                    if done % 500 == 0:
                        _check(cancelled)
                        _tick(progress, 0.15 + 0.82 * done / total)
                    done += 1
                    feature = ogr.Feature(defn)
                    if kind == "texts":
                        name, word, x, y, dx, dy, size, color, seq = item
                        px, py = tr([(x, y)])[0]
                        angle = math.degrees(math.atan2(d * dx + e * dy, a * dx + b * dy))
                        values = (name, word, round(angle, 3), _g6(size * scale), color, seq)
                        geom = ogr.Geometry(ogr.wkbPoint)
                        geom.AddPoint_2D(px, py)
                    else:
                        fill = "%d,%d,%d,%d" % item.fill if item.fill else None
                        stroke = "%d,%d,%d,%d" % item.stroke if item.stroke else None
                        dash = None
                        if stroke and item.dash:
                            # un tiret nul (pointille rond) garde la largeur du trait, sinon il disparait
                            dash = ";".join("%.6g" % (scale * (v if v > 0 or i % 2 else max(item.width, 0.1)))
                                            for i, v in enumerate(item.dash))
                        values = (item.layer, item.color(), fill, stroke,
                                  _g6(item.width * scale) if stroke else 0.0, dash, item.order)
                        if kind == "polygons":
                            geom = _ogr(_wkb_polygons([[tr(r) for r in p] for p in item.polys]))
                        else:
                            geom = _ogr(_wkb_lines([tr(line) for line in item.lines]))
                    for i, v in enumerate(values):
                        if v is not None:
                            feature.SetField(i, v)
                    feature.SetGeometryDirectly(geom)
                    layer.CreateFeature(feature)
                    feature = None
                result.append({"table": table, "group": group, "kind": kind, "count": len(items)})
            ds.CommitTransaction()
        finally:
            # liberer les references OGR avant tout renommage ou effacement (verrou de fichier Windows)
            feature = layer = defn = None
            ds = None
