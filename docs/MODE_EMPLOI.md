# CalePlan — Mode d'emploi

CalePlan pose un **PDF**, une **image** (JPEG, PNG, TIFF, BMP, GIF) ou un **DXF** au bon endroit sur la carte QGIS.

Le principe : vous montrez un endroit sur le plan, puis **le même endroit** sur la carte. Deux fois suffisent.

> Ce mode d'emploi décrit CalePlan **2.0.0**.
> Sur les captures, le **cadre orange** montre où regarder. Le projet présenté est fictif.

## Sommaire

1. [Installer et ouvrir CalePlan](#installer)
2. [Caler votre premier plan](#premier)
3. [La fenêtre en un coup d'œil](#fenetre)
4. [Ouvrir un PDF](#pdf)
5. [Caler une image JPEG, un scan](#jpeg)
6. [Poser de bons repères](#reperes)
7. [La polyligne de calage](#polyligne)
8. [Vérifier le calage](#verifier)
9. [La couleur transparente](#transparence)
10. [Enregistrer et recaler](#enregistrer)
11. [Caler un DXF](#dxf)
12. [Reprendre les vecteurs d'un PDF](#vecteurs)
13. [Travailler dans un autre système de coordonnées](#scr)
14. [Tous les boutons et raccourcis](#boutons)
15. [Un problème ?](#probleme)
16. [Limites](#limites)

---

<a name="installer"></a>
## 1. Installer et ouvrir CalePlan

1. Dans QGIS : **Extensions → Installer/Gérer les extensions**.
2. Cherchez **CalePlan**, puis cliquez **Installer**.
3. Une icône apparaît dans la barre des extensions. Elle existe aussi dans le menu **Extensions → CalePlan**.

![Icône CalePlan dans la barre des extensions de QGIS](mode_emploi/00_icone.webp)

Si le dépôt QGIS propose encore une version plus ancienne que la 1.2.0, téléchargez le ZIP de la [version 2.0.0](https://github.com/Cartoyoyo/CalePlan/releases/tag/v2.0.0), puis utilisez **Installer depuis un ZIP**. Le DXF et la polyligne n'existent pas avant la 1.2.0.

Il faut QGIS **3.44 ou plus récent**.

---

<a name="premier"></a>
## 2. Caler votre premier plan

### Avant de commencer

- Chargez un fond dans QGIS : cadastre, photo aérienne ou plan existant.
- Zoomez sur le secteur du plan.
- Travaillez dans un système de coordonnées **en mètres**, par exemple Lambert-93 (EPSG:2154).

### Étape 1 — Ouvrir le plan

Cliquez l'icône CalePlan, puis **Ouvrir…**. Vous pouvez aussi glisser le fichier dans la fenêtre.

![Fenêtre CalePlan vide, bouton Ouvrir](mode_emploi/01_fenetre_vide.webp)

Pour un PDF de plusieurs pages, cliquez la **vignette** de la page à caler.

![PDF ouvert, page 2 choisie](mode_emploi/03_page_choisie.webp)

### Étape 2 — Montrer un repère, deux fois

Cliquez un détail net du plan : angle de parcelle, coin de bâtiment, croix de coordonnées. La fenêtre disparaît et un message s'affiche en haut de la carte.

Sur la carte, zoomez avec la molette (déplacement : bouton du milieu), puis cliquez **le même détail**. La fenêtre revient. La touche **Échap** annule.

![QGIS attend le clic sur la carte](mode_emploi/04_clic_carte.webp)

Recommencez avec un deuxième détail, **le plus loin possible** du premier.

![Deux repères posés, le bouton Caler est actif](mode_emploi/05_deux_points.webp)

### Étape 3 — Choisir de garder le fichier

Cochez **Enregistrer le GeoTIFF** et choisissez le dossier.

> ⚠️ Case décochée, le plan calé va dans un dossier temporaire de Windows. Il peut disparaître. C'est le réglage à la première utilisation ; CalePlan retient ensuite votre choix.

![Case Enregistrer le GeoTIFF cochée](mode_emploi/07_enregistrer.webp)

### Étape 4 — Caler

Cliquez le bouton vert **Caler**. Un message confirme la réussite en bas de la fenêtre.

![Message de réussite](mode_emploi/08_cale_message.webp)

Le plan est sur la carte, en haut du panneau des couches.

![Plan calé sur le cadastre](mode_emploi/09_cale_qgis.webp)

---

<a name="fenetre"></a>
## 3. La fenêtre en un coup d'œil

![Les six zones de la fenêtre](mode_emploi/02_pdf_ouvert.webp)

| Zone | Rôle |
|---|---|
| **① Source** | Ouvrir un fichier, choisir la page et la résolution. |
| **② Repères sur l'image** | Zoomer, poser les repères, tracer une polyligne, rendre une couleur transparente. |
| **③ Points de contrôle** | Liste des repères, écarts, choix de la transformation. |
| **④ Résultat** | Nom, dossier, système de coordonnées, opacité. |
| **⑤ Ajouter au projet** | Activé : le plan calé s'ouvre dans QGIS. |
| **⑥ Masquer au clic** | Activé : la fenêtre disparaît le temps du clic sur la carte. |

En bas : un résumé, un message d'état, la barre de progression et les boutons **Journal**, **Caler** et **Fermer**.

---

<a name="pdf"></a>
## 4. Ouvrir un PDF

- Toutes les pages apparaissent en vignettes. Posez la souris sur une vignette : son format s'affiche (A0 à A5, ou dimensions en mm).
- **Résolution du rendu** : 100, 150, 200 ou 300 dpi. **150 dpi** convient à la plupart des plans. Montez à 200 ou 300 si les petits textes sont flous. Vos repères restent en place.
- Au-delà de 12 000 pixels de côté, CalePlan réduit la résolution et l'indique.
- Chaque page garde ses propres repères. **Ouvrir un autre fichier efface tous les repères.**
- Un PDF protégé par mot de passe n'est pas lu.
- Un PDF vectoriel peut aussi donner des [couches vecteur](#vecteurs).
- **PyMuPDF** est recommandé pour lire les PDF (`pip install pymupdf` dans le Python de QGIS). Sans lui, CalePlan utilise le lecteur fourni avec QGIS. Les images n'ont besoin de rien.

![Les vignettes des quatre pages](mode_emploi/02_pdf_ouvert.webp)

---

<a name="jpeg"></a>
## 5. Caler une image JPEG, un scan

Une image se cale comme un PDF : mêmes repères, même bouton **Caler**. Il n'y a qu'une « page », et la liste de résolution n'a pas d'effet.

![Image JPEG ouverte avec deux repères](mode_emploi/20_jpeg_reperes.webp)

![Image JPEG calée : le blanc du papier cache le fond](mode_emploi/21_jpeg_sans_transparence.webp)

Le blanc du papier cache la carte. La [couleur transparente](#transparence) règle ce point.

**À savoir pour les scans et les photos**

- Un scan un peu déformé : posez **4 repères ou plus**. La transformation devient « affine » et corrige la déformation.
- Une photo prise de biais : la perspective **n'est pas** corrigée. Photographiez le plan bien à plat, de face.
- Une image de plus de 12 000 pixels de côté est réduite.
- CalePlan écrit un nouveau GeoTIFF. Votre fichier d'origine n'est pas modifié.

---

<a name="reperes"></a>
## 6. Poser de bons repères

- Choisissez des détails **nets** et **sûrs**, qui existent sur le plan et sur la carte.
- **Éloignez-les** : les quatre coins du plan valent mieux que quatre détails voisins.
- Zoomez sur le plan avec la molette avant de cliquer. Glissez la souris pour vous déplacer. **Ajuster** montre le plan entier.
- Sur la carte, un point simple se pose **exactement où vous cliquez** : il ne s'accroche pas aux sommets. Zoomez avant de cliquer. (La [polyligne](#polyligne), elle, s'accroche.)

### Saisir des coordonnées au clavier

Votre plan porte des croix avec leurs coordonnées ? Désactivez **⑥ Masquer au clic**, cliquez la croix sur le plan, puis double-cliquez les cases **X carte** et **Y carte** du tableau et tapez les valeurs.

### Corriger

- **↶ Annuler** retire le dernier point ou la dernière polyligne.
- Sélectionnez une ligne du tableau, puis **Supprimer**.
- **Tout effacer** retire tous les repères de la page.

---

<a name="polyligne"></a>
## 7. La polyligne de calage

La polyligne sert à suivre un contour : limite de parcelle, façade, bord de route. Chaque sommet devient un repère.

**1.** Cliquez **〰 Polyligne**. Cliquez les sommets sur le plan, dans l'ordre.

![Polyligne en cours de tracé sur le plan](mode_emploi/14_polyligne_plan.webp)

**2.** Terminez par un **clic droit** ou la touche **Entrée**.

**3.** Sur la carte, cliquez **les mêmes sommets, dans le même ordre**. Le numéro du prochain sommet suit la souris.

![Sommets cliqués sur la carte](mode_emploi/15_polyligne_carte.webp)

Le sommet attendu est entouré sur le plan. **Retour arrière** retire le dernier sommet, **Échap** annule la polyligne.

![La fenêtre attend les sommets suivants](mode_emploi/16_polyligne_attente.webp)

**4.** La saisie se termine seule au dernier sommet. Le tableau affiche une ligne **L1** avec son écart moyen.

![Polyligne complète dans le tableau](mode_emploi/17_polyligne_faite.webp)

- Deux sommets suffisent.
- Pour un clic précis, activez l'**accrochage de QGIS** : les sommets s'accrochent alors aux objets de la carte.
- Relâchez le bouton **Polyligne** pour revenir aux points simples. Vous pouvez mélanger points et polylignes.

---

<a name="verifier"></a>
## 8. Vérifier le calage

La colonne **Écart** donne, pour chaque repère, la distance en mètres entre sa place calculée et votre clic sur la carte.

| Nombre de repères | Transformation automatique | Contrôle |
|:---:|---|---|
| 2 | Similitude : déplacement, rotation, échelle | Aucun. L'écart vaut toujours **0.00** : il ne prouve rien. |
| 3 | Similitude | Écart par point. |
| 4 et plus | Affine : corrige aussi la déformation | Écart par point et écart moyen. |

Les sommets d'une polyligne comptent comme des repères.

![Trois points : les écarts apparaissent](mode_emploi/10_trois_points.webp)

![Quatre points : la transformation devient affine](mode_emploi/11_quatre_points.webp)

### Reconnaître un clic faux

Ci-dessous, le cinquième point a été cliqué 7 m à côté. L'**écart quadratique moyen** passe de quelques centimètres à plus d'un mètre.

![Un point faux fait monter les écarts](mode_emploi/12_point_faux.webp)

> Le plus grand écart n'est **pas toujours** le point faux : l'erreur se répartit sur les autres. Supprimez le point douteux et regardez si l'écart moyen retombe.

### Choisir la transformation

La liste **Transformation** propose :

- **Automatique** : le bon choix dans la plupart des cas.
- **Similitude (sans déformation)** : pour un plan propre (PDF d'origine), même avec beaucoup de points.
- **Affine (corrige la déformation)** : pour un scan étiré. Avec 3 points, elle est exacte, donc sans contrôle. Si les points sont alignés, CalePlan revient à la similitude.

La ligne sous le calage donne la **taille d'un pixel** au sol et la **rotation** du plan.

---

<a name="transparence"></a>
## 9. La couleur transparente

Elle rend une couleur invisible, le plus souvent le blanc du papier. La carte apparaît alors sous le plan.

**1.** Cliquez la pipette **💧**, puis la couleur à effacer sur le plan. La touche **Échap** annule.

![Pipette active](mode_emploi/22_pipette.webp)

**2.** La transparence s'active seule. Le damier montre les zones transparentes.

**3.** Réglez la tolérance **±** (de 0 à 80, 12 au départ).

Tolérance trop faible : des grains gris restent. C'est fréquent avec un JPEG, dont le blanc n'est pas uniforme.

![Tolérance 0 : le blanc reste granuleux](mode_emploi/23_tolerance_faible.webp)

Bonne tolérance : le fond est net.

![Tolérance 14 : le fond est propre](mode_emploi/24_tolerance_bonne.webp)

**4.** Cliquez **Caler** (de nouveau, si le plan était déjà calé).

![Plan calé avec le fond transparent](mode_emploi/25_jpeg_transparent_qgis.webp)

**À savoir**

- La couleur disparaît **partout**, pas seulement dans le fond. Vérifiez les zones claires du dessin.
- Trop de tolérance efface aussi les teintes pâles.
- Une seule couleur à la fois.
- Le carré de couleur à côté de l'interrupteur permet de choisir la couleur sans pipette.
- Après un changement de couleur ou de tolérance, cliquez **Caler** pour l'appliquer.

---

<a name="enregistrer"></a>
## 10. Enregistrer et recaler

![Réglages du résultat](mode_emploi/06_resultat_reglages.webp)

| Réglage | Effet |
|---|---|
| **Enregistrer le GeoTIFF** | Coché : fichier gardé dans le dossier choisi. Décoché : fichier temporaire. |
| **Nom du GeoTIFF** | Proposé d'après le fichier ouvert, avec le numéro de page. |
| **Dossier** | Le dernier utilisé ; sinon celui du projet ; sinon *Documents\CalePlan*. |
| **SCR** | Système de coordonnées du fichier. Voir [section 12](#scr). |
| **Opacité** | Appliquée au premier calage. |
| **⑤ Ajouter au projet** | Ajoute la couche et zoome dessus. Avec un fichier temporaire, la couche est toujours ajoutée. |

CalePlan demande confirmation avant de remplacer un fichier qu'il n'a pas écrit.

> ⚠️ **Donnez un nom différent à chaque plan.** `Plan.pdf` et `Plan.jpg` proposent le même nom, `Plan.tif`. Le second remplace alors le premier **sans question**, et sa couche disparaît du projet.

### Recaler

Ajoutez, supprimez ou corrigez un repère, puis cliquez de nouveau **Caler**. La couche est **remplacée** : même place, même nom, même opacité. Pas de doublon.

![Le message indique le remplacement](mode_emploi/13_recalage.webp)

Enfin, **enregistrez votre projet QGIS**.

---

<a name="dxf"></a>
## 11. Caler un DXF

Un DXF dessiné dans un repère local se cale aussi avec des repères. Le résultat reste du **vectoriel**.

### La première fois

CalePlan propose d'installer la bibliothèque **ezdxf** (environ 12 Mo, connexion internet). Répondez **Oui**. Après une mise à jour de l'extension, la question peut revenir.

### Ouvrir et pointer

Ouvrez le DXF comme un autre plan. Seul l'**espace objet** (le modèle) est lu. Un gros dessin prend plusieurs dizaines de secondes.

![DXF ouvert](mode_emploi/28_dxf_ouvert.webp)

- Le clic **s'accroche au sommet** le plus proche : bout de ligne, sommet de polyligne, centre de cercle, point d'insertion.
- Un simple croisement de deux traits n'est pas un sommet. Gardez **Maj** enfoncée pour cliquer sans accrochage.
- **Définition de l'aperçu** : augmentez-la si les traits sont peu lisibles.

![Trois repères sur le DXF](mode_emploi/29_dxf_reperes.webp)

Un DXF n'est **jamais déformé** : la transformation est toujours une similitude. L'**échelle** affichée tient compte de l'unité du dessin.

### Choisir ce qui est produit

![Sorties DXF et GeoPackage](mode_emploi/30_dxf_sorties.webp)

| Case | Résultat |
|---|---|
| **DXF** | Un nouveau DXF calé (`…_cale.dxf`), avec ses calques, ses blocs et ses textes. |
| **GeoPackage** | Un fichier pour QGIS, **ajouté au projet**. |

> ⚠️ Si seule la case **DXF** est cochée, **rien n'est ajouté au projet**, même avec ⑤ activé.

Votre DXF d'origine n'est jamais écrasé. La transparence et l'opacité n'existent pas pour un DXF.

Un objet que CalePlan ne sait pas transformer est **retiré** du DXF calé. Un objet non reconnu manque dans l'aperçu. Lisez le message de fin et le **Journal** : ils les comptent.

![Message de fin](mode_emploi/31_dxf_message.webp)

### Dans QGIS

Un **groupe** porte le nom du DXF, avec un sous-groupe par calque. Les couches sont notées **(P)** points et textes, **(L)** lignes, **(F)** surfaces. Un nouveau calage remplace le groupe.

![Groupe du DXF dans le panneau des couches](mode_emploi/32_dxf_qgis.webp)

---

<a name="vecteurs"></a>
## 12. Reprendre les vecteurs d'un PDF

Un PDF **vectoriel** (imprimé depuis un logiciel de dessin ou de SIG) contient de vrais traits. CalePlan peut les reprendre en **couches vecteur** calées. Un scan n'en contient pas.

### La première fois

La lecture des vecteurs demande **PyMuPDF** (licence AGPL, environ 20 Mo). S'il manque, le bouton **Installer PyMuPDF (AGPL)…** l'installe dans votre profil QGIS. Il faut une connexion internet.

![Bandeau et bouton d'installation de PyMuPDF](mode_emploi/34_vec_installer.webp)

### Ouvrir et pointer

1. Ouvrez le PDF et cliquez la page. Un bandeau indique ce qu'il contient : **avec calques**, **sans calque** (classement par couleur), ou **rien à extraire**.
2. La lecture dure de quelques secondes à une vingtaine sur un grand plan. Vous pouvez poser vos repères pendant ce temps.
3. Posez vos repères comme pour une image. Le clic s'accroche au sommet le plus proche (**Maj** : sans accrochage).

![Bandeau « PDF vectoriel avec calques »](mode_emploi/35_vec_ouvert.webp)

### Choisir ce qui est produit

- **Vecteurs** : les couches, écrites dans un GeoPackage, toujours dans le dossier choisi.
- **Image calée** : le GeoTIFF habituel, placé sous les vecteurs.
- **Choisir…** (ligne *Contenu*) : cochez les calques, ou les couleurs, à reprendre. Les textes et les **motifs de texture** (herbe, hachures répétées) ont leur propre case ; les motifs sont écartés par défaut.

![Lignes Produire et Contenu](mode_emploi/36_vec_sorties.webp)

![Choix des calques à reprendre](mode_emploi/37_vec_contenu.webp)

### Dans QGIS

Un **groupe** « nom du PDF p1 » s'ouvre en haut du panneau Couches.

- PDF **avec calques** : un sous-groupe par calque, couches **(F)** surfaces, **(L)** lignes, **(T)** textes.
- PDF **sans calque** : couches **Surfaces** et **Lignes**, avec une case par couleur, et **Textes**.
- Si l'image calée est produite, les textes sont chargés **décochés** (l'image les montre déjà).

![Groupe du PDF dans le panneau des couches](mode_emploi/38_vec_qgis.webp)

Ces couches sont des couches ordinaires : changez leur style, déplacez un sommet, ajoutez ou supprimez un objet. Un calque de plusieurs couleurs a une classe par couleur : double-cliquez une classe pour la changer. Une valeur qui varie d'un objet à l'autre (l'épaisseur des traits, par exemple) est lue dans les champs : modifiez alors le champ, ou retirez l'expression dans le style. Un nouveau calage **remplace** le groupe : CalePlan le demande d'abord, car vos modifications seraient perdues. Renommer le groupe ne suffit pas : pour les garder, exportez d'abord ces couches dans un autre fichier.

![Places, noues et allées recolorées dans QGIS](mode_emploi/39_vec_style.webp)

### Ce qui diffère du PDF

- La police, le gras et le halo des textes ne sont pas reproduits.
- Sans calque, toutes les lignes passent au-dessus de toutes les surfaces.
- La reprise a été essayée sur des PDF produits par QGIS. Elle n'a **pas encore été essayée** sur des PDF AutoCAD ou Covadis : contrôlez le résultat.

---

<a name="scr"></a>
## 13. Travailler dans un autre système de coordonnées

Par défaut, CalePlan utilise le système du projet. Si votre plan est coté dans un autre système (par exemple CC46), choisissez-le dans la liste **SCR**.

![SCR CC46 choisi](mode_emploi/18_scr_3946.webp)

Vos clics sur la carte sont convertis. Les points déjà posés gardent leur position réelle. Les coordonnées tapées au clavier sont lues dans ce système : choisissez-le **avant** de les saisir.

Un système **en degrés** (WGS 84) est refusé : choisissez un système en mètres.

![Message pour un système en degrés](mode_emploi/19_scr_degres.webp)

---

<a name="boutons"></a>
## 14. Tous les boutons et raccourcis

### Boutons

| Bouton | Action |
|---|---|
| **Ouvrir…** | Choisir un PDF, une image ou un DXF. |
| **−**, **+**, **Ajuster** | Zoomer, revoir le plan entier. |
| **〰 Polyligne** | Tracer une polyligne de calage. |
| **↶ Annuler** | Retirer le dernier repère posé. |
| **Rendre transparent**, carré de couleur, **💧**, **±** | Couleur transparente. |
| **Supprimer**, **Tout effacer** | Retirer des repères. |
| **📁** | Choisir le dossier de sortie. |
| **Journal** | Voir le détail : points, écarts, fichiers écrits. |
| **Caler** | Écrire le résultat. |
| **Fermer** | Fermer la fenêtre. Les repères restent jusqu'à la fermeture de QGIS. |
| **Liste des langues** | Français, English, Español, Português, Deutsch. |
| **Mode d'emploi** | Ouvrir cette page. |
| **À propos** | Version, liens, documentation. |

![Le journal ouvert](mode_emploi/27_journal.webp)

![La fenêtre À propos](mode_emploi/33_a_propos.webp)

### Souris et clavier

| Sur le plan | Effet |
|---|---|
| Clic gauche | Poser un repère ou un sommet. |
| Molette | Zoomer sous la souris. |
| Glisser | Se déplacer. |
| Clic droit ou **Entrée** | Terminer la polyligne. |
| **Échap** | Quitter la pipette, abandonner la polyligne en cours. Sinon, ferme la fenêtre. |
| **Maj** (DXF, PDF vectoriel) | Cliquer sans accrochage. |

| Sur la carte | Effet |
|---|---|
| Clic gauche | Poser le repère attendu. |
| Molette, bouton du milieu | Zoomer, se déplacer. |
| **Retour arrière** | Retirer le dernier sommet de la polyligne. |
| **Échap** | Annuler le repère ou la polyligne. |

Les repères restent dessinés sur la carte tant que la fenêtre est ouverte.

---

<a name="probleme"></a>
## 15. Un problème ?

| Vous voyez | Que faire |
|---|---|
| Le bouton **Caler** est grisé | Posez 2 repères complets. Terminez le point en attente. Pour un DXF, cochez une sortie. |
| « En attente du clic sur la carte QGIS… » | Cliquez la carte, ou **Échap**. |
| « Points alignés » | Ajoutez un point en dehors de la ligne. |
| « Deux points sont identiques » | Supprimez le doublon. |
| « Points très rapprochés » | Éloignez les repères. |
| « Le calage retournerait l'image (effet miroir) » | Vérifiez l'ordre des points : un repère est mal associé. |
| « Le SCR du calage est géographique (degrés) » | Choisissez un SCR en mètres, par exemple EPSG:2154. |
| « Aucun moteur de lecture PDF n'est disponible » | Installez PyMuPDF (`pip install pymupdf`) dans le Python de QGIS, ou utilisez une image. |
| « Ce PDF est protégé par un mot de passe » | Enregistrez une copie sans protection, ou une image de la page. |
| « L'installation d'ezdxf a échoué » | Lancez la commande affichée dans l'**OSGeo4W Shell**. |
| « Ce DXF ne contient aucun objet dessinable » | Le dessin est en présentation : placez-le dans l'espace objet. |
| « Indiquez un nom de fichier de sortie » | Remplissez la case du nom, zone ④. |
| « Cochez au moins une sortie » | DXF : cochez **DXF**, **GeoPackage**, ou les deux. PDF vectoriel : **Vecteurs**, **Image calée**, ou les deux. |
| « Une couche à remplacer a des modifications non enregistrées » | Enregistrez ou annulez vos modifications, puis **Caler** de nouveau. |
| « PDF image : rien à extraire » | La page est un scan : seule l'image peut être calée. |
| « Points alignés : calage en similitude » | Simple avertissement. Ajoutez un point hors de la ligne pour corriger la déformation. |
| « Lecture impossible » ou « Page introuvable » | Le fichier est abîmé ou a changé. Ouvrez-le ailleurs, puis réenregistrez-le. |
| « Lecture du DXF impossible » | Réenregistrez le dessin en DXF depuis votre logiciel de dessin. |
| « Conversion impossible vers ce SCR » | Le SCR choisi ne couvre pas la zone. Choisissez-en un autre. |
| « couche TEMPORAIRE » | Cochez **Enregistrer le GeoTIFF**, puis **Caler** de nouveau. |
| « Écriture impossible » | Le fichier est ouvert ailleurs, ou le dossier est protégé. Changez de nom ou de dossier. |
| La couche a disparu à la réouverture du projet | Elle était temporaire. Recalez avec **Enregistrer le GeoTIFF** coché. |
| Le plan n'est pas visible | Clic droit sur la couche → **Zoomer sur la couche**. Vérifiez l'ordre et la visibilité. |

---

<a name="limites"></a>
## 16. Limites

- Transformations disponibles : similitude et affine. Pas de correction de perspective ni de déformation locale.
- Vecteurs d'un PDF : voir les [différences](#vecteurs). Un scan reste une image.
- Un DXF est calé par similitude seulement.
- Une seule couleur transparente.
- QGIS 4 : le code est prévu pour, mais **pas encore testé**.

---

[Retour au sommaire](#sommaire) · [README](../README.md) · Auteur : [Yoan Laloux](https://www.linkedin.com/in/ylaloux/)
