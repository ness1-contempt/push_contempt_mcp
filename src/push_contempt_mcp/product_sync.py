"""Scan of the local products folder and comparison with the WooCommerce catalog.

Read-only: it creates or changes nothing. Expected structure
`<folder>/<Category>/<Product>/` with the photos and a free-text .txt file
(description/price). Only the deterministic part is here (filesystem scan,
comparison of names with the DB): extracting the price from the text and writing
the laid-out description are a job for the AI that calls this tool and then
`crea_prodotto`, not for this module.
"""

import re
import unicodedata
from pathlib import Path

from push_contempt_mcp import product_tools
from push_contempt_mcp.varianti import varianti_dal_testo

ESTENSIONI_IMMAGINE = {".jpg", ".jpeg", ".png", ".webp"}
FILE_IGNORATI = {"media_ids.json"}


def _normalizza_nome(nome: str) -> str:
    """Comparable name: lowercase, without accents, letters/digits only.

    It prevents a product already uploaded with a slightly different spelling
    (case, accents, punctuation) from showing up as "new" just for that.
    """
    nome = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", nome.lower())


def _nomi_prodotti_esistenti() -> set[str]:
    prodotti = product_tools.elenco_prodotti(limite=-1)
    return {_normalizza_nome(p["titolo"]) for p in prodotti if p["stato"] != "trash"}


def _file_prodotto(cartella: Path) -> tuple[list[str], str | None]:
    """Photos and text inside a product's folder, ignoring service files
    (hidden, .py scripts, media_ids.json, __pycache__...)."""
    immagini: list[str] = []
    testo: str | None = None
    for voce in sorted(cartella.iterdir()):
        if voce.name.startswith(".") or voce.name in FILE_IGNORATI:
            continue
        if voce.is_dir():
            continue
        suffisso = voce.suffix.lower()
        if suffisso in ESTENSIONI_IMMAGINE:
            immagini.append(str(voce))
        elif suffisso == ".txt":
            testo = voce.read_text(encoding="utf-8")
    return immagini, testo


def _sottocartelle(cartella: Path) -> list[Path]:
    """Subfolders to walk. Hidden ones (".") and service ones ("_", like the
    "_rimossi dal sito" folder of a catalog export) are not categories or products."""
    return sorted(v for v in cartella.iterdir() if v.is_dir() and not v.name.startswith((".", "_")))


def _ha_file_prodotto(cartella: Path) -> bool:
    """The folder has photos or a .txt file (a product's files)."""
    immagini, testo = _file_prodotto(cartella)
    return bool(immagini) or testo is not None


def _contiene_prodotti(cartella: Path) -> bool:
    """The folder, or a folder below it, is a product."""
    return _ha_file_prodotto(cartella) or any(
        _contiene_prodotti(f) for f in _sottocartelle(cartella)
    )


def _cerca_prodotti(cartella: Path, percorso: list[str], trovati: list, da_controllare: list):
    """Walk the tree: a folder with photos or .txt is a product and the path of the
    folders above it is its category path; a folder with only subfolders is a
    category. Doubtful cases go in `da_controllare`."""
    for sub in _sottocartelle(cartella):
        nuovo = [*percorso, sub.name]
        figli = _sottocartelle(sub)
        ha_file = _ha_file_prodotto(sub)
        figli_con_prodotti = any(_contiene_prodotti(f) for f in figli)

        if ha_file and figli_con_prodotti:
            da_controllare.append(
                {
                    "cartella": str(sub),
                    "motivo": "It has photos or text and also subfolders with other products: "
                    "I cannot tell whether it is a product or a category. Separate the two.",
                }
            )
        elif ha_file or (not figli and percorso):
            # A product (even an empty folder, which we report further down).
            if not percorso:
                da_controllare.append(
                    {
                        "cartella": str(sub),
                        "motivo": "It is a product outside a category folder: put it "
                        "inside its category's folder.",
                    }
                )
            else:
                trovati.append((sub, percorso))
        elif figli:
            _cerca_prodotti(sub, nuovo, trovati, da_controllare)


def _nome_in_conflitto(percorso: list[str], conflitti: list[dict]) -> list[str]:
    """The category names in conflict among folders that touch this path."""

    def chiave(testo: str) -> str:
        return " ".join(testo.lower().split())

    suoi = {chiave(" > ".join(percorso[: i + 1])) for i in range(len(percorso))}
    return [
        conflitto["nome"]
        for conflitto in conflitti
        if any(chiave(posto) in suoi for posto in conflitto["posti"])
    ]


def scansiona_cartella_prodotti(percorso_cartella: str) -> dict:
    """Compare the products folder with the WooCommerce catalog and split the
    products found into new and already present.

    The folder structure mirrors the WooCommerce category tree, at any depth:
    `<folder>/Indumenti/Magliette/Maglietta rossa/` (with photos and a .txt) is the
    product "Maglietta rossa" in the category Magliette, inside Indumenti. A folder
    with photos or a .txt is a product; the folders above it, up to the root, are its
    `percorso_categoria`. The comparison with existing products is by normalized name
    (lowercase, without accents/punctuation) and ignores the trash.

    It creates or changes nothing. For each new product it returns the raw materials
    (category, category path, image paths, uninterpreted text): it is up to whoever
    calls this tool to read the text, work out price and description, and then call
    `crea_prodotto` (passing `percorso_categoria`) - it is not a deterministic
    extraction, so this tool does not try.

    The only exception: the line `varianti: Colore: Nero, Bianco | Memoria: 256 GB, 512 GB`
    (if it is in the text) is read here deterministically and returned in `varianti`
    (`riga`, `attributi`, `errori`); without the `varianti` line it is None and any
    variations are to be worked out from the text. For a product with variations
    `crea_prodotto_variabile` is used.

    CATEGORIES: a category name must exist ONCE in the whole tree. The tool compares
    the paths with the site's categories (`piano_categorie`: for each level
    esiste / da_creare / conflitto) and reports in `problemi_categorie` and in `avviso`
    the cases where the same name appears in two places (among the folders or between
    folders and the site): for those products create nothing and report the problem to
    the user. Doubtful folders (files and subfolders together, a product without a
    category) are in `da_controllare` and must not be uploaded.
    """
    radice = Path(percorso_cartella)
    if not radice.is_dir():
        return {"errore": f"Folder not found: {percorso_cartella}"}

    esistenti = _nomi_prodotti_esistenti()
    trovati: list[tuple[Path, list[str]]] = []
    da_controllare: list[dict] = []
    _cerca_prodotti(radice, [], trovati, da_controllare)

    nuovi = []
    gia_presenti = []
    for cartella_prodotto, percorso in trovati:
        nome_prodotto = cartella_prodotto.name
        if _normalizza_nome(nome_prodotto) in esistenti:
            gia_presenti.append(nome_prodotto)
            continue

        immagini, testo = _file_prodotto(cartella_prodotto)
        nuovi.append(
            {
                "nome": nome_prodotto,
                "categoria": percorso[-1],
                "percorso_categoria": percorso,
                "percorsi_immagini": immagini,
                "testo_grezzo": testo,
                "varianti": varianti_dal_testo(testo),
                "avviso": None
                if (immagini and testo)
                else "Photos or the .txt file are missing: check before uploading.",
            }
        )

    risultato = {
        "cartella": str(radice),
        "nuovi": nuovi,
        "gia_presenti": gia_presenti,
        "da_controllare": da_controllare,
    }
    risultato.update(_confronta_categorie(nuovi))
    return risultato


def _confronta_categorie(nuovi: list[dict]) -> dict:
    """Compare the category paths of the new products with the site's tree (a
    single call to the plugin, read-only) and flag the products with a problem."""
    if not nuovi:
        return {"categorie_da_creare": [], "conflitti_categorie": []}
    percorsi = []
    for prodotto in nuovi:
        if prodotto["percorso_categoria"] not in percorsi:
            percorsi.append(prodotto["percorso_categoria"])
    try:
        verifica = product_tools.verifica_categorie(percorsi)
    except Exception as errore:  # noqa: BLE001 - the scan stays useful even without the comparison
        for prodotto in nuovi:
            prodotto["piano_categorie"] = None
            prodotto["problemi_categorie"] = []
        return {
            "categorie_da_creare": [],
            "conflitti_categorie": [],
            "avviso_categorie": f"Comparison with the site's categories failed: {errore}",
        }

    piani = {tuple(voce["percorso"]): voce for voce in verifica["percorsi"]}
    conflitti = verifica.get("conflitti", [])
    da_creare: list[str] = []
    for prodotto in nuovi:
        voce = piani.get(tuple(prodotto["percorso_categoria"]), {"livelli": [], "errori": []})
        problemi = list(voce["errori"])
        for nome in _nome_in_conflitto(prodotto["percorso_categoria"], conflitti):
            problemi.append(f"The name «{nome}» appears in several places in the folders.")
        prodotto["piano_categorie"] = voce["livelli"]
        prodotto["problemi_categorie"] = problemi
        if problemi:
            prodotto["avviso"] = "CATEGORY PROBLEM, do not upload: " + " ".join(problemi)
        for livello in voce["livelli"]:
            if livello["stato"] == "da_creare" and livello["percorso"] not in da_creare:
                da_creare.append(livello["percorso"])
    return {"categorie_da_creare": da_creare, "conflitti_categorie": conflitti}
