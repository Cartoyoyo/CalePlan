"""Installation a la demande d'ezdxf (lecture / ecriture des DXF) et de PyMuPDF (vecteurs des PDF).

Deux groupes separes. DXF : seul le calage d'un DXF en a besoin ; PDF et images fonctionnent sans. La bibliotheque n'est
donc pas embarquee dans le paquet publie : a la premiere ouverture d'un DXF, l'extension
propose de l'installer dans `<plugin>/libs` (pip, sans dependances : numpy vient de QGIS).
ezdxf, fontTools et pyparsing sont sous licence MIT. `libs/` est efface par QGIS a chaque
mise a jour de l'extension : l'installation est alors a refaire.

PDF : PyMuPDF (licence AGPL, non embarque) sert a extraire les vecteurs ; sans lui le calage de
l'image d'un PDF continue par GDAL. Il contient des DLL, verrouillees par Windows une fois
chargees : il va HORS du dossier de l'extension (sinon la mise a jour echoue), dans
`<profil>/python/caleplan_libs/pyXY`.
"""
import os
import sys

REQUIRED = (
    ("ezdxf", "ezdxf==1.4.4"),
    ("fontTools", "fontTools==4.63.0"),
    ("pyparsing", "pyparsing==3.3.2"),
    ("typing_extensions", "typing_extensions"),
)
PDF_REQUIRED = (("pymupdf", "pymupdf==1.28.2"),)


def libs_dir():
    """`<plugin>/libs`, cree au besoin et place en tete du sys.path."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    libs = os.path.join(root, "libs")
    os.makedirs(libs, exist_ok=True)
    if libs not in sys.path:
        sys.path.insert(0, libs)
    return libs


def pdf_libs_dir():
    """`<profil>/python/caleplan_libs/pyXY` : l'extension est dans `<profil>/python/plugins/<nom>`.
    N'est pas cree ici."""
    plugin = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    python = os.path.dirname(os.path.dirname(plugin))
    return os.path.join(python, "caleplan_libs", "py%d%d" % sys.version_info[:2])


def add_pdf_path():
    """Met le dossier de PyMuPDF en tete du sys.path, s'il existe."""
    libs = pdf_libs_dir()
    if libs not in sys.path and os.path.isdir(libs):
        sys.path.insert(0, libs)


def missing():
    """Specifications pip des bibliotheques absentes (ou dont l'import echoue)."""
    libs_dir()
    absent = []
    for module, spec in REQUIRED:
        try:
            __import__(module)
        except Exception:        # absente ou installation tronquee : seule la reinstallation y remedie
            absent.append(spec)
    return absent


def python_exe():
    """python.exe de l'installation (sys.executable est qgis-bin.exe sous Windows), ou None."""
    candidates = []
    exe = sys.executable or ""
    if os.path.basename(exe).lower().startswith("python"):
        candidates.append(exe)
    if os.name == "nt":
        candidates += [os.path.join(sys.prefix, "python.exe"), os.path.join(sys.prefix, "python3.exe"),
                       os.path.join(sys.prefix, "Scripts", "python.exe")]
    else:
        candidates += [os.path.join(sys.prefix, "bin", "python3"), os.path.join(sys.prefix, "bin", "python")]
    import shutil
    for name in ("python3", "python"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return None


def missing_pdf():
    """Specifications pip des bibliotheques PDF absentes."""
    add_pdf_path()
    absent = []
    for module, spec in PDF_REQUIRED:
        try:
            __import__(module)
        except Exception:        # absente, ou installation tronquee
            absent.append(spec)
    return absent


def pip_command(specs, target=None):
    python = python_exe()
    if not python:
        return None
    return [python, "-m", "pip", "install", "--target", target or libs_dir(), "--upgrade", "--no-deps",
            "--no-warn-script-location"] + list(specs)


def manual_command(specs):
    """La meme commande en texte, a coller dans l'OSGeo4W Shell si l'installation automatique echoue."""
    return '"%s" -m pip install --target "%s" --upgrade --no-deps %s' % (
        python_exe() or "python", libs_dir(), " ".join(specs))


def manual_command_pdf():
    """La commande d'installation de PyMuPDF, a coller dans l'OSGeo4W Shell."""
    return '"%s" -m pip install --target "%s" --upgrade --no-deps --only-binary=:all: %s' % (
        python_exe() or "python", pdf_libs_dir(), " ".join(spec for _m, spec in PDF_REQUIRED))


def install_pdf(timeout=600):
    """Installe PyMuPDF. Retourne (succes, sortie) ; l'import est verifie dans ce processus."""
    target = pdf_libs_dir()
    try:
        os.makedirs(target, exist_ok=True)
    except OSError as exc:
        return False, "%s: %s" % (type(exc).__name__, exc)
    ok, out = _run(pip_command([spec for _m, spec in PDF_REQUIRED], target), timeout,
                   ["--only-binary=:all:"])
    if not ok:
        return False, out
    for name in [m for m in sys.modules if m.split(".")[0] in ("pymupdf", "fitz")]:
        del sys.modules[name]           # restes d'un import rate
    sys.path_importer_cache.pop(target, None)
    add_pdf_path()
    try:
        __import__("pymupdf")
    except Exception as exc:            # DLL manquante, antivirus... : montre a l'utilisateur
        return False, "%s\n\n%s: %s" % (out, type(exc).__name__, exc)
    return True, out


def install(specs, timeout=600):
    """Lance pip. Retourne (succes, sortie). Ne leve pas : l'appelant affiche la sortie."""
    return _run(pip_command(specs), timeout)


def _run(cmd, timeout, extra=()):
    import subprocess  # nosec B404
    if cmd is None:
        return False, "Python introuvable (sys.prefix = %s)." % sys.prefix
    try:
        # Liste d'arguments sans shell : argv[0] est un python.exe localise sur le disque, le reste
        # est constitue de litteraux et des noms de paquets figes dans REQUIRED / PDF_REQUIRED.
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)         # pas de console qui clignote
        res = subprocess.run(cmd + list(extra), capture_output=True, text=True,  # nosec B603
                             timeout=timeout, creationflags=flags)
    except Exception as exc:        # reseau, droits, delai : le detail est montre a l'utilisateur
        return False, "%s: %s" % (type(exc).__name__, exc)
    out = ((res.stdout or "") + (res.stderr or "")).strip()
    if res.returncode != 0:
        return False, out or "pip : code %s" % res.returncode
    import importlib
    importlib.invalidate_caches()
    return True, out
