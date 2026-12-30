# Changelog

## [2.0.0] - 2026-12-30

### Added
- **PDF vectoriel** : les traits, les surfaces et les textes d'un PDF sont repris en couches vecteur calées (GeoPackage), en plus ou à la place de l'image.
  Avec calques : un sous-groupe par calque. Sans calque : couches Surfaces et Lignes classées par couleur. Choix des calques ou des couleurs à reprendre,
  motifs de texture écartés par défaut, accrochage aux sommets pendant le calage. PyMuPDF (AGPL) est installé à la demande.
- Vector PDF: lines, polygons and texts become georeferenced vector layers (GeoPackage), sorted by PDF layer or by colour, ready to restyle and edit.
- Essayé sur des PDF produits par QGIS uniquement ; pas encore sur des PDF AutoCAD ou Covadis.

### Changed
- CalePlan demande désormais **QGIS 3.44 ou plus récent** (3.28 auparavant).
- QGIS 3.44 or later is now required (previously 3.28).

## [1.2.1] - 2026-12-29

### Added
- Mode d'emploi illustré (`docs/MODE_EMPLOI.md`), bouton **Mode d'emploi** dans la fenêtre et boutons Mode d'emploi / README dans « À propos ».
- Illustrated user guide (French) and a button to open it.

## [1.2.0] - 2026-12-29

### Added
- Calage d'un **DXF** : similitude, accrochage aux sommets du dessin (Maj pour s'en passer), sortie en DXF calé et / ou GeoPackage,
  groupe de couches au nom du DXF avec un sous-groupe par calque. La bibliothèque ezdxf (MIT) est installée à la demande.
- **Polylignes de calage** : les sommets se cliquent sur le plan, puis dans le même ordre sur la carte ; chaque paire devient un point de calage.
- Repères et polylignes numérotés, visibles sur la carte tant que la fenêtre est ouverte.
- Georeferencing of a DXF and calibration polylines (vertices matched one by one, in the same order).

### Changed
- Puce « Enregistrer le GeoTIFF », **décochée par défaut** : le GeoTIFF est alors écrit dans le dossier temporaire ; la cocher pour le garder.

## [1.0.1] - 2026-11-17

### Changed
- Publication automatique par tag : workflow GitHub (ZIP, Bandit, detect-secrets, envoi sur plugins.qgis.org, release GitHub) et dossier `tools/`.
- README : logo en tete, a la meme taille que CanaPlan.
- No change in the plugin's behaviour.

## [1.0.0] - 2026-11-17

### Added
- First release.
- Opens a PDF (page picker with thumbnails) or an image (JPG, PNG, TIFF, BMP, GIF).
- Click a landmark on the plan, then the same landmark on the QGIS map; coordinates can also be typed in the table.
- Similarity from 2 points, least-squares similarity with an error check from 3 points, affine from 4 points
  (or forced from the transformation list).
- GeoTIFF written in the project CRS (DEFLATE, overviews, transparent corners when the plan is rotated) and added to the project.
- Interface in 5 languages (FR, EN, ES, PT, DE); QGIS 3.28 to 4 (Qt 5 and Qt 6, QGIS 4 not tested yet).
- Transparent colour (eyedropper, tolerance, checkerboard preview, alpha band in the GeoTIFF).
- Re-georeferencing replaces the layer already in the project (same position, name, opacity).
- Toolbar button and Extensions menu entry; metadata and About page in the same style as my other plugins.
