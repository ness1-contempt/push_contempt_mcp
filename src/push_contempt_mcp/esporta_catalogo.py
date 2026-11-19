"""Export of the WooCommerce catalog to a local folder (a backup copy, read-only on the site).

The folder mirrors the category tree, like the folders used to upload products: one
folder per product inside its main category, with `descrizione.txt` (plain text, the only
.txt), `prodotto.json` (everything else) and the photos next to them. A product in more
categories has a `<name>.collegamento.json` file in each extra category pointing to the
real folder. Products that leave the site are moved to `_rimossi dal sito/<date>/`, never
deleted. Format: ~/Progetti/reports/Export catalogo - specifica formato.md.

The state lives in `<folder>/.catalogo.json`. A run is a pass over all the products, page by
page (`dopo_id` cursor of the plugin); it stops when the time budget ends and the next call
continues from the saved cursor (that is the pause/resume), skipping what is already
exported and unchanged (same fingerprint, files present).
"""

import hashlib
import json
import os
import re
import time
from datetime import date, datetime
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

import requests

from push_contempt_mcp import rest
from push_contempt_mcp.connessione import verifica_tls

VERSIONE_FORMATO = 1
FILE_STATO = ".catalogo.json"
CARTELLA_RIMOSSI = "_rimossi dal sito"
SENZA_CATEGORIA = "Senza categoria"
SUFFISSO_COLLEGAMENTO = ".collegamento.json"
PRODOTTI_PER_PAGINA = 20
BUDGET_SECONDI = 240
SALVA_OGNI = 5
TENTATIVI_DOWNLOAD = 3
MAX_LUNGHEZZA_NOME = 100
_VIETATI = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_RISERVATI = {
    "con",
    "prn",
    "aux",
    "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}


# --- Pure formatting -------------------------------------------------------------------


def nome_sicuro(nome: str, vuoto: str = "senza nome") -> str:
    """A name usable as folder or file name on any system (Windows too)."""
    nome = _VIETATI.sub(" ", unescape(nome or ""))
    nome = " ".join(nome.split())[:MAX_LUNGHEZZA_NOME].rstrip(" .")
    if not nome:
        return vuoto
    if nome.split(".")[0].lower() in _RISERVATI:
        nome = f"_{nome}"
    return nome


class _TestoSemplice(HTMLParser):
    _A_CAPO = {
        "p",
        "div",
        "br",
        "li",
        "ul",
        "ol",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "tr",
        "table",
    }

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.pezzi: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "li":
            self.pezzi.append("\n- ")
        elif tag in self._A_CAPO:
            self.pezzi.append("\n")

    def handle_endtag(self, tag):
        if tag in self._A_CAPO and tag not in {"br", "li"}:
            self.pezzi.append("\n")

    def handle_data(self, dati):
        self.pezzi.append(dati)


def testo_semplice(html: str | None) -> str:
    """HTML to plain text: paragraphs become blank-line separated, lists become "- "."""
    if not html:
        return ""
    analizzatore = _TestoSemplice()
    analizzatore.feed(html)
    testo = "".join(analizzatore.pezzi).replace("\xa0", " ")
    righe = [
        " ".join(riga.split()) if not riga.startswith("- ") else riga.rstrip()
        for riga in testo.split("\n")
    ]
    testo = "\n".join(righe)
    return re.sub(r"\n{3,}", "\n\n", testo).strip()


def riga_varianti(prodotto: dict) -> str | None:
    """The `varianti:` line (same syntax the upload reads) from the variation attributes, or
    None if there are none or a value contains a "," or "|" that the line cannot hold."""
    parti = []
    for attributo in prodotto.get("attributi", []):
        if not attributo.get("per_varianti"):
            continue
        valori = [str(v) for v in attributo.get("valori", [])]
        if not valori or any("," in v or "|" in v for v in valori) or ":" in attributo["nome"]:
            return None
        parti.append(f"{attributo['nome']}: {', '.join(valori)}")
    return "varianti: " + " | ".join(parti) if parti else None


def descrizione_txt(prodotto: dict) -> str:
    """Content of descrizione.txt: long description, short description, varianti line."""
    blocchi = [testo_semplice(prodotto.get("descrizione_html"))]
    breve = testo_semplice(prodotto.get("descrizione_breve_html"))
    if breve:
        blocchi.append(f"Descrizione breve:\n{breve}")
    if prodotto.get("tipo") == "variable" and (riga := riga_varianti(prodotto)):
        blocchi.append(riga)
    return "\n\n".join(b for b in blocchi if b).strip() + "\n"


def percorso_principale(prodotto: dict) -> list[str]:
    """Category folders of the product: its main category (the plugin sends it first)."""
    categorie = prodotto.get("categorie") or []
    percorso = categorie[0]["percorso"] if categorie else []
    return [nome_sicuro(n) for n in percorso] or [SENZA_CATEGORIA]


def nome_file_immagine(immagine: dict) -> str:
    """`NN-role.ext`: order and role in the name, the original file name in the JSON."""
    estensione = Path(immagine.get("nome_file") or immagine.get("url", "")).suffix.lower()
    estensione = estensione if re.fullmatch(r"\.[a-z0-9]{1,5}", estensione) else ".jpg"
    return f"{int(immagine['ordine']):02d}-{immagine['ruolo']}{estensione}"


def dati_json(prodotto: dict) -> dict:
    """The prodotto.json content: the product as the plugin sent it, with the local file
    name of every image and the categories as "A/B" paths (the first is the main one)."""
    dati = json.loads(json.dumps(prodotto))
    dati["categorie"] = [
        {"id": c["id"], "percorso": "/".join(c["percorso"])} for c in prodotto.get("categorie", [])
    ]
    for immagine in dati.get("immagini", []):
        immagine["file"] = nome_file_immagine(immagine)
    return {"versione_formato": VERSIONE_FORMATO, **dati}


def impronta(prodotto: dict, dimensione_immagini: str) -> str:
    base = json.dumps([prodotto, dimensione_immagini, VERSIONE_FORMATO], sort_keys=True)
    return hashlib.sha256(base.encode()).hexdigest()


def max_px_da(dimensione_immagini: str) -> int | None:
    """0 for "originale", the pixels for "max_1600", None if the value is not valid."""
    if dimensione_immagini == "originale":
        return 0
    trovata = re.fullmatch(r"max_(\d{2,5})", dimensione_immagini)
    return int(trovata.group(1)) if trovata else None


# --- Files -------------------------------------------------------------------------------


def _scrivi_atomico(percorso: Path, contenuto: str) -> None:
    percorso.parent.mkdir(parents=True, exist_ok=True)
    temporaneo = percorso.with_name(percorso.name + ".part")
    temporaneo.write_text(contenuto, encoding="utf-8")
    os.replace(temporaneo, percorso)


def _leggi_stato(cartella: Path) -> dict:
    try:
        stato = json.loads((cartella / FILE_STATO).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        stato = {}
    stato.setdefault("versione_formato", VERSIONE_FORMATO)
    stato.setdefault("prodotti", {})
    stato.setdefault("corsa", None)
    return stato


def _salva_stato(cartella: Path, stato: dict) -> None:
    _scrivi_atomico(cartella / FILE_STATO, json.dumps(stato, ensure_ascii=False, indent=1))


def _scarica(url: str, destinazione: Path) -> None:
    """Download one file (public URL of the media library) to `destinazione`, atomically."""
    destinazione.parent.mkdir(parents=True, exist_ok=True)
    temporaneo = destinazione.with_name(destinazione.name + ".part")
    ultimo: Exception | None = None
    for tentativo in range(TENTATIVI_DOWNLOAD):
        try:
            with requests.get(url, stream=True, timeout=60, verify=verifica_tls()) as risposta:
                risposta.raise_for_status()
                with open(temporaneo, "wb") as uscita:
                    for blocco in risposta.iter_content(65536):
                        uscita.write(blocco)
            os.replace(temporaneo, destinazione)
            return
        except (requests.RequestException, OSError) as errore:
            ultimo = errore
            time.sleep(min(2**tentativo, 5))
    temporaneo.unlink(missing_ok=True)
    raise OSError(f"{url}: {ultimo}")


def _pagina(dopo_id: int, max_px: int) -> dict:
    risposta = rest.get(
        "catalogo/esporta",
        params={"dopo_id": dopo_id, "quanti": PRODOTTI_PER_PAGINA, "max_px": max_px},
        timeout=120,
    )
    risposta.raise_for_status()
    return risposta.json()


def _riepilogo() -> dict:
    risposta = rest.get("catalogo/riepilogo", timeout=120)
    risposta.raise_for_status()
    return risposta.json()


# --- Run ---------------------------------------------------------------------------------


class _Corsa:
    """One pass over the catalog: counters and the (optional) writing of the files."""

    def __init__(self, cartella: Path, stato: dict, dimensione: str, max_px: int, scrivi: bool):
        self.cartella, self.stato, self.dimensione = cartella, stato, dimensione
        self.max_px, self.scrivi = max_px, scrivi
        self.conta = {"nuovi": 0, "modificati": 0, "spostati": 0, "invariati": 0, "rimossi": 0}
        self.immagini_da_scaricare = 0
        self.byte_da_scaricare = 0
        self.immagini_scaricate = 0
        self.errori: list[str] = []
        self.rimossi: list[str] = []
        self.occupati = {voce["cartella"]: pid for pid, voce in stato["prodotti"].items()}

    def _cartella_prodotto(self, prodotto: dict, precedente: dict | None) -> str:
        pid = str(prodotto["id"])
        nome = nome_sicuro(prodotto["nome"], vuoto=f"prodotto-{pid}")
        base = "/".join([*percorso_principale(prodotto), nome])
        con_id = f"{base} (id {pid})"
        if precedente and precedente["cartella"] in (base, con_id):
            return precedente["cartella"]
        return con_id if self.occupati.get(base, pid) != pid else base

    def _immagini_mancanti(self, prodotto: dict, cartella_rel: str) -> list[dict]:
        mancanti = []
        for immagine in prodotto.get("immagini", []):
            file = self.cartella / cartella_rel / nome_file_immagine(immagine)
            atteso = immagine.get("dimensione_byte") if self.max_px == 0 else None
            if not file.is_file() or (atteso is not None and file.stat().st_size != atteso):
                mancanti.append(immagine)
        return mancanti

    def prodotto(self, prodotto: dict) -> None:
        pid = str(prodotto["id"])
        precedente = self.stato["prodotti"].get(pid)
        cartella_rel = self._cartella_prodotto(prodotto, precedente)
        nuova_impronta = impronta(prodotto, self.dimensione)
        cartella = self.cartella / cartella_rel
        spostato = bool(precedente) and precedente["cartella"] != cartella_rel

        completo = (
            precedente is not None
            and precedente["impronta"] == nuova_impronta
            and not spostato
            and (cartella / "prodotto.json").is_file()
            and (cartella / "descrizione.txt").is_file()
            and not self._immagini_mancanti(prodotto, cartella_rel)
        )
        if completo:
            self.conta["invariati"] += 1
            return

        mancanti = (
            self._immagini_mancanti(prodotto, cartella_rel)
            if not spostato
            else list(prodotto.get("immagini", []))
        )
        self.immagini_da_scaricare += len(mancanti)
        self.byte_da_scaricare += sum(i.get("dimensione_byte") or 0 for i in mancanti)
        chiave = "spostati" if spostato else ("modificati" if precedente else "nuovi")
        self.conta[chiave] += 1
        if not self.scrivi:
            return

        if spostato:
            self._sposta(precedente, cartella_rel)
        self._scrivi_prodotto(prodotto, cartella_rel, precedente, nuova_impronta)

    def _sposta(self, precedente: dict, nuova_rel: str) -> None:
        vecchia = self.cartella / precedente["cartella"]
        nuova = self.cartella / nuova_rel
        if vecchia.is_dir() and not nuova.exists():
            nuova.parent.mkdir(parents=True, exist_ok=True)
            os.rename(vecchia, nuova)
            self._pulisci_vuote(vecchia.parent)

    def _pulisci_vuote(self, cartella: Path) -> None:
        while cartella != self.cartella and cartella.is_dir() and not any(cartella.iterdir()):
            cartella.rmdir()
            cartella = cartella.parent

    def _scrivi_prodotto(
        self, prodotto: dict, cartella_rel: str, precedente: dict | None, nuova_impronta: str
    ) -> None:
        pid = str(prodotto["id"])
        cartella = self.cartella / cartella_rel
        scaricate_ok = True
        nomi = []
        for immagine in prodotto.get("immagini", []):
            nome = nome_file_immagine(immagine)
            nomi.append(nome)
        for immagine in self._immagini_mancanti(prodotto, cartella_rel):
            try:
                _scarica(immagine["url"], cartella / nome_file_immagine(immagine))
                self.immagini_scaricate += 1
            except OSError as errore:
                scaricate_ok = False
                self.errori.append(f"Product {pid}: image not downloaded ({errore})")
        for vecchio in (precedente or {}).get("immagini", []):
            if vecchio not in nomi:
                (cartella / vecchio).unlink(missing_ok=True)

        _scrivi_atomico(cartella / "descrizione.txt", descrizione_txt(prodotto))
        _scrivi_atomico(
            cartella / "prodotto.json",
            json.dumps(dati_json(prodotto), ensure_ascii=False, indent=1),
        )

        collegamenti = self._scrivi_collegamenti(prodotto, cartella_rel, precedente)
        self.occupati[cartella_rel] = pid
        voce = {
            "impronta": nuova_impronta if scaricate_ok else "",
            "cartella": cartella_rel,
            "collegamenti": collegamenti,
            "immagini": nomi,
            "data_modifica": prodotto.get("data_modifica"),
        }
        self.stato["prodotti"][pid] = voce

    def _scrivi_collegamenti(
        self, prodotto: dict, cartella_rel: str, precedente: dict | None
    ) -> list[str]:
        nome = cartella_rel.rsplit("/", 1)[-1]
        nuovi = []
        for categoria in (prodotto.get("categorie") or [])[1:]:
            percorso = [nome_sicuro(n) for n in categoria["percorso"]]
            rel = "/".join([*percorso, nome + SUFFISSO_COLLEGAMENTO])
            _scrivi_atomico(
                self.cartella / rel,
                json.dumps(
                    {
                        "versione_formato": VERSIONE_FORMATO,
                        "id": prodotto["id"],
                        "percorso": cartella_rel,
                    },
                    ensure_ascii=False,
                    indent=1,
                ),
            )
            nuovi.append(rel)
        for vecchio in (precedente or {}).get("collegamenti", []):
            if vecchio not in nuovi:
                (self.cartella / vecchio).unlink(missing_ok=True)
                self._pulisci_vuote((self.cartella / vecchio).parent)
        return nuovi

    def rimozioni(self, visti: set[str]) -> None:
        """Products no longer on the site: their folder goes to `_rimossi dal sito/<date>/`."""
        oggi = date.today().isoformat()
        for pid in [p for p in self.stato["prodotti"] if p not in visti]:
            voce = self.stato["prodotti"][pid]
            self.conta["rimossi"] += 1
            self.rimossi.append(voce["cartella"])
            if not self.scrivi:
                continue
            origine = self.cartella / voce["cartella"]
            if origine.is_dir():
                destinazione = self.cartella / CARTELLA_RIMOSSI / oggi / voce["cartella"]
                if destinazione.exists():
                    destinazione = destinazione.with_name(f"{destinazione.name} (id {pid})")
                destinazione.parent.mkdir(parents=True, exist_ok=True)
                os.rename(origine, destinazione)
                self._pulisci_vuote(origine.parent)
            for collegamento in voce.get("collegamenti", []):
                (self.cartella / collegamento).unlink(missing_ok=True)
                self._pulisci_vuote((self.cartella / collegamento).parent)
            del self.stato["prodotti"][pid]


def esporta_catalogo(
    percorso_cartella: str,
    anteprima: bool = True,
    dimensione_immagini: str = "originale",
    budget_secondi: int = BUDGET_SECONDI,
) -> dict:
    """Export (or update) the whole catalog into a local folder. See the module docstring.

    Preview (default): writes nothing; counts what is new, changed, moved, removed and how
    many images and bytes would be downloaded. Real run: stops after `budget_secondi` and
    reports `completato: False`; calling it again continues where it stopped."""
    max_px = max_px_da(dimensione_immagini)
    if max_px is None:
        return {
            "errore": 'dimensione_immagini must be "originale" or "max_<pixels>", e.g. max_1600.'
        }
    cartella = Path(percorso_cartella).expanduser()
    if not anteprima:
        cartella.mkdir(parents=True, exist_ok=True)
    elif not cartella.parent.exists() and not cartella.exists():
        return {"errore": f"Folder not found: {percorso_cartella}"}

    stato = _leggi_stato(cartella) if cartella.exists() else _leggi_stato(Path("/nonexistent"))
    corsa_salvata = stato.get("corsa")
    if corsa_salvata and corsa_salvata.get("dimensione") != dimensione_immagini:
        corsa_salvata = None
    corsa = _Corsa(cartella, stato, dimensione_immagini, max_px, scrivi=not anteprima)

    ultimo_id = corsa_salvata["ultimo_id"] if (corsa_salvata and not anteprima) else 0
    visti = set(corsa_salvata["visti"]) if (corsa_salvata and not anteprima) else set()
    ripresa = ultimo_id > 0
    scadenza = time.monotonic() + budget_secondi
    elaborati = 0
    finito = False
    try:
        while True:
            pagina = _pagina(ultimo_id, max_px)
            for prodotto in pagina["prodotti"]:
                corsa.prodotto(prodotto)
                visti.add(str(prodotto["id"]))
                ultimo_id = prodotto["id"]
                elaborati += 1
                if corsa.scrivi:
                    stato["corsa"] = {
                        "ultimo_id": ultimo_id,
                        "visti": sorted(visti),
                        "dimensione": dimensione_immagini,
                    }
                    if elaborati % SALVA_OGNI == 0:
                        _salva_stato(cartella, stato)
                if corsa.scrivi and time.monotonic() > scadenza:
                    break
            else:
                ultimo_id = max(ultimo_id, pagina.get("ultimo_id", 0))
                if pagina["finito"]:
                    finito = True
                    break
                continue
            break
    except requests.RequestException as errore:
        corsa.errori.append(f"Connection to the site failed: {rest.dettaglio(errore)}")
    finally:
        if corsa.scrivi and stato.get("corsa") is not None:
            _salva_stato(cartella, stato)

    if finito:
        corsa.rimozioni(visti)
        if corsa.scrivi:
            stato["corsa"] = None
            stato["sito"] = os.environ.get("WP_SITE_URL", "")
            stato["dimensione_immagini"] = dimensione_immagini
            stato["ultima_esportazione"] = datetime.now().isoformat(timespec="seconds")
            _salva_stato(cartella, stato)

    risultato = {
        "cartella": str(cartella),
        "anteprima": anteprima,
        "completato": finito and not corsa.errori,
        "ripresa": ripresa and not anteprima,
        "prodotti_esaminati": elaborati,
        **corsa.conta,
        "immagini_da_scaricare" if anteprima else "immagini_scaricate": (
            corsa.immagini_da_scaricare if anteprima else corsa.immagini_scaricate
        ),
        "dimensione_da_scaricare_mb": round(corsa.byte_da_scaricare / 1_048_576, 1),
        "rimossi_dal_sito": corsa.rimossi,
        "errori": corsa.errori,
    }
    if anteprima:
        risultato["prossimo_passo"] = (
            "Nothing has been written. Show the user the numbers and the download size, "
            "and ask before calling again with anteprima=False."
        )
    elif not finito and not corsa.errori:
        risultato["prossimo_passo"] = (
            "Time budget reached: the export is paused, not lost. Tell the user how far it "
            "got and call esporta_catalogo again with the same arguments to continue."
        )
    elif corsa.errori:
        risultato["prossimo_passo"] = (
            "Some things failed (see `errori`). Report them and call again with the same "
            "arguments: only the missing parts are retried."
        )
    return risultato
