"""Chargement dans le projet du GeoPackage d'un PDF vectoriel cale : UN groupe « <nom> p<page> »,
un sous-groupe par calque du PDF (ou, sans calque, des couches Surfaces et Lignes classees par
couleur), et l'image calee tout en bas.

Les styles lisent les champs ecrits par core/pdfvec : fill / stroke ("r,g,b,a"), width et dash
(unites de carte), draw_order (ordre de dessin), Text / Angle / Height pour les textes. Aucune
expression « overlay_* » (autre couche).
"""
from qgis.core import (Qgis, QgsCategorizedSymbolRenderer, QgsFeatureRequest, QgsFillSymbol, QgsLayerDefinition,
                       QgsLayerTreeGroup,
                       QgsLineSymbol, QgsNullSymbolRenderer, QgsPalLayerSettings, QgsProperty, QgsRasterLayer,
                       QgsRendererCategory, QgsSimpleFillSymbolLayer, QgsSimpleLineSymbolLayer,
                       QgsSingleSymbolRenderer, QgsSymbolLayer, QgsTextFormat, QgsVectorLayer,
                       QgsVectorLayerSimpleLabeling, NULL)
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor, QFont

from .. import i18n

MAX_CLASSES = 30                          # couleurs d'une couche : au-dela, pas de classes
MARK_GPKG = "caleplan/pdfvec"             # groupe : GeoPackage qu'il lit
MARK_SRC = "caleplan/pdfvec_src"          # groupe : PDF et page d'origine (le nom de sortie peut changer)
MARK_TIF = "caleplan/pdfvec_tif"          # groupe : image calee placee en bas
SUFFIX = {"polygons": "(F)", "lines": "(L)", "texts": "(T)"}
FLAT_NAMES = {"polygons": "vec_polygons", "lines": "vec_lines", "texts": "vec_texts"}

# « $id IS NULL » : icone de legende (aucune entite), la couche de symbole pleine est alors dessinee.
ENABLED_FILL = '$id IS NULL OR "fill" IS NOT NULL'
ENABLED_SOLID = '$id IS NULL OR ("stroke" IS NOT NULL AND "dash" IS NULL)'
ENABLED_DASH = '$id IS NOT NULL AND "stroke" IS NOT NULL AND "dash" IS NOT NULL'


def source_key(norm, pdf_path, page):
    return "%s|%d" % (norm(pdf_path), page)


# ------------------------------------------------------------------------------------- styles
def _expr(text):
    return QgsProperty.fromExpression(text)


def _set(layer, prop, expression):
    layer.setDataDefinedProperty(prop, _expr(expression))


def _parse(value):
    """"r,g,b,a" -> QColor."""
    return QColor(*(int(v) for v in value.split(",")))


def _stats(layer, names):
    """Par couleur : les valeurs prises par chaque champ de `names` (None pour un champ vide)."""
    request = QgsFeatureRequest()
    request.setFlags(Qgis.FeatureRequestFlag.NoGeometry)
    request.setSubsetOfAttributes(["color"] + list(names), layer.fields())
    found = {}
    for feature in layer.getFeatures(request):
        color = feature["color"]
        values = found.setdefault("" if color == NULL else str(color), {n: set() for n in names})
        for name in names:
            values[name].add(None if feature[name] == NULL else feature[name])
    return found


def _merge(stats, names):
    return {n: set().union(*(values[n] for values in stats.values())) for n in names}


# Regle commune : une valeur unique pour toutes les entites d'un symbole est un reglage ORDINAIRE, que
# l'utilisateur change dans les proprietes de la couche. Une expression (qui primerait sur son reglage)
# n'est posee que pour une propriete qui varie d'une entite a l'autre.
def _fill_layer(color, fills):
    sl = QgsSimpleFillSymbolLayer()
    sl.setColor(color)
    sl.setStrokeStyle(Qt.PenStyle.NoPen)
    if len(fills) == 1:
        sl.setColor(_parse(next(iter(fills))))
    else:
        _set(sl, QgsSymbolLayer.Property.FillColor, "coalesce(\"fill\", '%s')" % _rgba(color))
        _set(sl, QgsSymbolLayer.Property.LayerEnabled, ENABLED_FILL)
    return sl


def _stroke_layer(color, dashed, style):
    """Trait plein ou pointille : deux couches de symbole distinctes, chacune limitee a ses entites
    (un motif vide ne retombe donc jamais sur le pointille par defaut)."""
    sl = QgsSimpleLineSymbolLayer()
    sl.setColor(color)
    sl.setWidth(0.1)
    sl.setWidthUnit(Qgis.RenderUnit.MapUnits)
    sl.setPenJoinStyle(Qt.PenJoinStyle.RoundJoin)
    sl.setPenCapStyle(Qt.PenCapStyle.FlatCap if dashed else Qt.PenCapStyle.RoundCap)
    strokes, widths, dashes = style["stroke"], style["width"], style["dash"]
    if dashed:
        sl.setUseCustomDashPattern(True)
        sl.setCustomDashPatternUnit(Qgis.RenderUnit.MapUnits)
        sl.setCustomDashVector([1.0, 0.5])
        patterns = dashes - {None}
        if len(patterns) == 1:
            sl.setCustomDashVector([float(v) for v in next(iter(patterns)).split(";")])
        else:
            _set(sl, QgsSymbolLayer.Property.CustomDash, '"dash"')
    inked = strokes - {None}
    if len(inked) == 1:
        sl.setColor(_parse(next(iter(inked))))
    else:
        _set(sl, QgsSymbolLayer.Property.StrokeColor, "coalesce(\"stroke\", '%s')" % _rgba(color))
    if len(widths) == 1 and None not in widths:
        sl.setWidth(float(next(iter(widths))))
    else:
        _set(sl, QgsSymbolLayer.Property.StrokeWidth, 'coalesce("width", 0.1)')
    # certaines entites seulement : sans trait, ou de l'autre sorte (plein / pointille)
    if None in strokes or (None in dashes and dashes - {None}):
        _set(sl, QgsSymbolLayer.Property.LayerEnabled, ENABLED_DASH if dashed else ENABLED_SOLID)
    return sl


def _rgba(color):
    return "%d,%d,%d,%d" % (color.red(), color.green(), color.blue(), color.alpha())


def _symbol(kind, color, style):
    """`color` : couleur de repli ; `style` : valeurs des champs des entites de ce symbole."""
    lines = []
    if style["stroke"] - {None}:
        if None in style["dash"]:
            lines.append(_stroke_layer(color, False, style))
        if style["dash"] - {None}:
            lines.append(_stroke_layer(color, True, style))
    if kind == "polygons":
        fills = [_fill_layer(color, style["fill"])] if style["fill"] - {None} else []
        return QgsFillSymbol(fills + lines)
    return QgsLineSymbol(lines)


def _by_draw_order(renderer):
    renderer.setOrderBy(QgsFeatureRequest.OrderBy([QgsFeatureRequest.OrderByClause('"draw_order"', True)]))
    renderer.setOrderByEnabled(True)


def style_shapes(layer, kind, color, order=(), by_color=False):
    """Une classe (donc une case dans la legende) par couleur quand la couche en a plusieurs, ou
    toujours sans calque (`by_color`) ; au-dela de MAX_CLASSES, un seul symbole lit les champs."""
    names = ("fill", "stroke", "width", "dash")
    stats = _stats(layer, names)
    if not stats:
        return
    values = [c for c in order if c in stats] + sorted(set(stats) - set(order))
    if by_color or 1 < len(values) <= MAX_CLASSES:
        categories = [QgsRendererCategory(v, _symbol(kind, QColor(v), stats[v]), v) for v in values]
        renderer = QgsCategorizedSymbolRenderer("color", categories)
    else:
        renderer = QgsSingleSymbolRenderer(_symbol(kind, QColor(color or values[0]), _merge(stats, names)))
    _by_draw_order(renderer)
    layer.setRenderer(renderer)


def style_texts(layer):
    """Textes : etiquettes seules (aucun symbole), ancrees sur la ligne de base du premier caractere."""
    layer.setRenderer(QgsNullSymbolRenderer())
    settings = QgsPalLayerSettings()
    settings.fieldName = "Text"
    fmt = QgsTextFormat()                       # on garde `fmt` : jamais de chaine .format().background()
    fmt.setFont(QFont("Arial"))
    fmt.setSizeUnit(Qgis.RenderUnit.MapUnits)
    fmt.setSize(1.0)
    fmt.setColor(QColor("#000000"))
    stats = _stats(layer, ("Height",))
    colors, heights = set(stats), _merge(stats, ("Height",))["Height"] if stats else set()
    one_color = len(colors) == 1 and "" not in colors
    one_height = len(heights) == 1 and None not in heights
    if one_color:
        fmt.setColor(QColor(next(iter(colors))))
    if one_height:
        fmt.setSize(float(next(iter(heights))))
    settings.setFormat(fmt)
    dd = settings.dataDefinedProperties()
    prop = QgsPalLayerSettings.Property
    if not one_height:
        dd.setProperty(prop.Size, QgsProperty.fromField("Height"))
    if not one_color:
        dd.setProperty(prop.Color, _expr("coalesce(\"color\", '#000000')"))
    dd.setProperty(prop.PositionX, _expr("x($geometry)"))
    dd.setProperty(prop.PositionY, _expr("y($geometry)"))
    dd.setProperty(prop.Hali, _expr("'Left'"))
    dd.setProperty(prop.Vali, _expr("'Base'"))
    dd.setProperty(prop.LabelRotation, _expr('-coalesce("Angle", 0)'))     # QGIS : sens horaire
    settings.setDataDefinedProperties(dd)
    settings.placement = Qgis.LabelPlacement.OverPoint
    settings.displayAll = True
    layer.setLabeling(QgsVectorLayerSimpleLabeling(settings))
    layer.setLabelsEnabled(True)


# -------------------------------------------------------------------- ancien calage a remplacer
def _file_of(layer, norm):
    src = layer.source().split("|")[0]
    return norm(src) if src else ""


def find_groups(project, gpkg, src_key, norm):
    """Groupes d'un calage precedent : meme GeoPackage, ou meme page du meme PDF."""
    wanted = norm(gpkg)
    return [g for g in project.layerTreeRoot().findGroups(True)
            if g.customProperty(MARK_GPKG) == wanted or (src_key and g.customProperty(MARK_SRC) == src_key)]


def affected(project, groups, anywhere, in_groups, norm):
    """Identifiants des couches du projet qu'un nouveau calage remplacerait."""
    inside = {node.layerId() for g in groups for node in g.findLayers()}
    ids = []
    for lay in project.mapLayers().values():
        if not isinstance(lay, (QgsVectorLayer, QgsRasterLayer)):
            continue
        path = _file_of(lay, norm)
        if path in anywhere or (lay.id() in inside and path in in_groups):
            ids.append(lay.id())
    return ids


def has_unsaved(project, ids):
    """Une couche a remplacer porte des modifications non enregistrees."""
    layers = (project.mapLayer(i) for i in ids)
    return any(isinstance(lay, QgsVectorLayer) and lay.isModified() for lay in layers)


def backup(project, groups, ids, path):
    """Definition des groupes et couches qui vont etre retires (styles compris), pour les remettre si
    le remplacement des fichiers echoue. False : rien a sauvegarder ou ecriture impossible."""
    root = project.layerTreeRoot()
    inside = {node.layerId() for g in groups for node in g.findLayers()}
    nodes = list(groups) + [n for n in (root.findLayer(i) for i in ids if i not in inside) if n is not None]
    if not nodes:
        return False
    ok, _error = QgsLayerDefinition.exportLayerDefinition(path, nodes)
    return ok


def restore(project, path, parent=None):
    """Remet dans le projet ce que backup() a sauvegarde."""
    ok, _error = QgsLayerDefinition.loadLayerDefinition(path, project, parent or project.layerTreeRoot())
    return ok


def take_old(project, groups, anywhere, in_groups, norm):
    """Retire un calage precedent AVANT d'ecraser ses fichiers (verrou Windows).

    anywhere : fichiers dont toutes les couches du projet sont retirees ; in_groups : fichiers dont
    seules les couches rangees dans les anciens groupes sont retirees. Les couches que l'utilisateur a
    glissees dans un de ces groupes sont conservees a cote.
    Retourne (place, image) : (parent, index, visible) ou remettre le groupe, et opacite / visibilite de
    l'ancienne image calee ; None quand il n'y en a pas."""
    root = project.layerTreeRoot()
    ids = affected(project, groups, anywhere, in_groups, norm)

    image, fallback = None, None
    for lid in ids:
        lay = project.mapLayer(lid)
        node = root.findLayer(lid)
        if node is None:
            continue
        parent = node.parent() or root
        if fallback is None:                        # groupe defait par l'utilisateur : place d'une couche
            fallback = (parent, parent.children().index(node), node.isVisible())
        if image is None and isinstance(lay, QgsRasterLayer):
            image = {"opacity": lay.opacity(), "visible": node.itemVisibilityChecked()}

    for g in groups:                                # couches etrangeres : sorties du groupe avant de l'oter
        parent = g.parent() or root
        at = parent.children().index(g) + 1
        for node in g.findLayers():
            if node.layerId() not in ids:
                parent.insertChildNode(at, node.clone())
                at += 1

    if ids:
        project.removeMapLayers(ids)

    place = None
    for g in groups:
        parent = g.parent() or root
        if place is None:
            place = (parent, parent.children().index(g), g.itemVisibilityChecked())
        parent.removeChildNode(g)
    if place is None and fallback is not None:
        parent, index, visible = fallback
        if parent is root or parent.customProperty(MARK_GPKG) is None:
            place = (parent, index, visible)
    return place, image


# ----------------------------------------------------------------------------------- groupe
class Builder:
    """Cree le groupe puis UNE couche par appel de step() : l'appelant rend la main a l'interface
    entre deux (aucun processEvents). `tables` : liste renvoyee par pdfvec.write_gpkg, du haut vers le
    bas de l'arbre ; `raster` : couche de l'image calee, placee tout en bas."""

    def __init__(self, project, gpkg, tables, group_name, crs, norm, src_key="", flat=False, colors=None,
                 raster=None, raster_visible=True, place=None, hide_texts=False):
        self.project, self.gpkg, self.crs = project, gpkg, crs
        self.flat = flat
        self.colors = colors or {}                  # calque -> couleur de la legende ; sans calque : ordre
        self.raster, self.raster_visible = raster, raster_visible
        self.hide_texts = hide_texts
        root = project.layerTreeRoot()
        self.group = QgsLayerTreeGroup(group_name)
        self.group.setCustomProperty(MARK_GPKG, norm(gpkg))
        if src_key:
            self.group.setCustomProperty(MARK_SRC, src_key)
        if raster is not None:
            self.group.setCustomProperty(MARK_TIF, norm(raster.source()))
        if place is not None:
            parent, index, visible = place
            parent.insertChildNode(min(index, len(parent.children())), self.group)
            self.group.setItemVisibilityChecked(visible)
        else:
            root.insertChildNode(0, self.group)
        self._root = root
        self._todo = list(tables)
        self._subs = {}
        self.total = len(self._todo) + (1 if raster is not None else 0)
        self.done = 0
        self.added = []
        self.errors = []

    def step(self):
        """Cree la couche suivante. True quand tout est fini."""
        if self.done < len(self._todo):
            self._add_vector(self._todo[self.done])
            self.done += 1
        elif self.done < self.total:
            self.done += 1
            self.project.addMapLayer(self.raster, False)
            node = self.group.addLayer(self.raster)
            node.setItemVisibilityChecked(self.raster_visible)
            self.added.append(self.raster)
        if self.done < self.total:
            return False
        if not self.added:
            (self.group.parent() or self._root).removeChildNode(self.group)
        return True

    def _parent(self, name):
        if self.flat:
            return self.group
        sub = self._subs.get(name)
        if sub is None:
            sub = self._subs[name] = self.group.addGroup(name or i18n.tr("vec_no_layer"))
            sub.setExpanded(False)
        return sub

    def _add_vector(self, table):
        kind, calque = table["kind"], table.get("group") or ""
        if self.flat:
            name = i18n.tr(FLAT_NAMES[kind])
        else:
            name = "%s %s" % (calque or i18n.tr("vec_no_layer"), SUFFIX[kind])
        layer = QgsVectorLayer("%s|layername=%s" % (self.gpkg, table["table"]), name, "ogr")
        if not layer.isValid():
            self.errors.append(name)
            return
        layer.setCrs(self.crs)
        try:
            if kind == "texts":
                style_texts(layer)
            elif self.flat:
                style_shapes(layer, kind, None, list(self.colors), by_color=True)
            else:
                style_shapes(layer, kind, self.colors.get(calque))
        except (AttributeError, TypeError, ValueError) as exc:      # style rate : la couche reste lisible
            self.errors.append("%s : %s" % (name, exc))
        self.project.addMapLayer(layer, False)
        node = self._parent(calque).addLayer(layer)
        node.setExpanded(self.flat)
        if kind == "texts" and self.hide_texts:      # l'image calee porte deja les textes : pas de doublon
            node.setItemVisibilityChecked(False)
        self.added.append(layer)
