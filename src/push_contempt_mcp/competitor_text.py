"""Analysis of the text of a site's pages: phrases repeated across the whole site,
vocabulary, style and intent signals. Pure functions only (no network), used by
competitor_seo.py.

The code extracts what can be measured (recurring words and word pairs, how often
calls to buy or reassurances appear, how technical the descriptions are, tone,
sentence length). The judgement on intent and on the way products are described is
given by the AI assistant reading the short excerpts: there is no AI here.

Phrases that repeat identically on half of the pages are the site's template
(menu, notices, shipping, "add to cart"): they are removed from excerpts and
vocabulary, which thus describe the real content of the products, and reported
separately as "repeated messages".
"""

import math
import re
from collections import Counter

MAX_MESSAGGI_RIPETUTI = 8
MAX_CARATTERI_MESSAGGIO = 140

PAROLE_VUOTE = frozenset(
    """
    della delle degli dello dell alla alle agli allo dalla dalle dagli dallo nella nelle negli
    nello sulla sulle sugli sullo come anche con per tra fra che non una uno gli del dei nel
    nei sul sui questo questa questi queste quello quella quelli tutti tutte tutto ogni
    dal dai piu piu' più pure poi gia già sono sia siamo hai ha ho hanno sei essere stato
    suo sua suoi sue loro cui dove quando mentre perche perché cosi così molto molti molte
    solo anche ancora oltre senza sotto sopra dopo prima fino verso circa invece dello
    the and for with from your you our this that are not all new can will has have more
    one its their been was were but also any only each than then them they into out over
    shop store online home sito pagina
    """.split()
)

_UNITA = r"gb|tb|mb|mp|mah|hz|ghz|mhz|mm|cm|kg|pollici|inch|fps|nm|wh|w|v"
_RE_MISURA = re.compile(rf"\b\d[\d.,]*\s?({_UNITA})\b")
_RE_TOKEN = re.compile(r"[a-zàèéìòù0-9][a-zàèéìòù0-9+\-]+")
_RE_SEGMENTO = re.compile(r"[.!?;:\n|•·()\[\]]+")
_RE_FRASE = re.compile(r"[.!?]+(?:\s|$)")

# Phrase lists, in Italian and English: deliberately short and in common use.
# They count how often they appear, they do not decide the intent on their own.
_SEGNALI = {
    "inviti_all_azione": (
        r"\b(?:acquista\w*|compra\w*|ordina\w*|aggiungi al carrello|scopri\w*|prenota\w*"
        r"|richiedi\w*|contattaci|approfitta\w*|non perdere|buy now|add to cart|shop now"
        r"|order now)\b"
    ),
    "fiducia_e_servizio": (
        r"\b(?:spedizione (?:gratuita|gratis|rapida|veloce|express)"
        r"|spedizion\w*|consegn\w*|ritiro|pagament\w*|resi?|rimbors\w*|garanzia"
        r"|ufficial\w*|original\w*|assistenza|chat|recension\w*"
        r"|free shipping|shipping|delivery|payment|warranty|returns?|support)\b"
    ),
    "offerta_e_urgenza": (
        r"(?:\b(?:offert\w*|sconto|sconti|risparmi\w*|promo\w*|solo oggi|ultimi pezzi"
        r"|ultimi disponibili|limitat\w*|disponibil\w*|in stock|discount|limited)\b"
        r"|-\s?\d+\s?%)"
    ),
    "confronto_e_guida": (
        r"\b(?:confront\w*|differenz\w*|come scegliere|guida|quale|migliore|migliori"
        r"|alternativ\w*|perch[eé]|vs|versus|domande frequenti|faq)\b"
    ),
    "rivolto_al_cliente": r"\b(?:tu|ti|tuo|tua|tuoi|tue|you|your)\b",
    "parla_di_se": r"\b(?:noi|nostro|nostra|nostri|nostre|we|our)\b",
}
_RE_SEGNALI = {nome: re.compile(modello) for nome, modello in _SEGNALI.items()}


_RE_IMPORTO = re.compile(r"(?:[€$£]\s?\d[\d.,]*|\d[\d.,]*\s?(?:€|(?:eur|euro)\b))", re.IGNORECASE)


def _norm(testo: str) -> str:
    """Text in lowercase, with whitespace collapsed and currency amounts replaced by
    "€#": so "List price €16.50" and "List price €19.90" come out as
    the same block (a site label) and not two different contents."""
    return " ".join(_RE_IMPORTO.sub("€#", testo.lower()).split())


def _termine_valido(token: str) -> bool:
    if token in PAROLE_VUOTE or token.isdigit():
        return False
    return len(token) >= 3 or (any(c.isdigit() for c in token) and any(c.isalpha() for c in token))


# --- site template -----------------------------------------------------------


# "LABEL: value" (e.g. "CONDITION: 9/10"): a product-sheet field, even if the
# value repeats on many products. It is not template.
_RE_ETICHETTA_VALORE = re.compile(r"^[^:]{2,40}:\s*\S.{0,40}$")


def _e_campo_della_scheda(blocco: str) -> bool:
    return len(blocco.split()) <= 8 and bool(_RE_ETICHETTA_VALORE.match(blocco))


def blocchi_ripetuti(blocchi_per_pagina: list[list[str]]) -> dict[str, int]:
    """Identical text blocks present in at least half of the pages (and in no
    fewer than 3): the site's template. With fewer than 4 pages nothing is decided:
    no block is considered repeated. Returns normalized block ->
    number of pages."""
    if len(blocchi_per_pagina) < 4:
        return {}
    conteggio: Counter = Counter()
    for blocchi in blocchi_per_pagina:
        conteggio.update({_norm(b) for b in blocchi if not _e_campo_della_scheda(b)})
    soglia = max(3, math.ceil(len(blocchi_per_pagina) / 2))
    return {blocco: n for blocco, n in conteggio.items() if n >= soglia}


# Interface and accessibility phrases (not commercial messages) that themes
# repeat everywhere.
_RE_RUMORE_INTERFACCIA = re.compile(
    r"si apre in una nuova finestra|opens in a new window|aggiornamento completo della pagina"
    r"|full page refresh|vai direttamente ai contenuti|skip to content|consenso ai cookie"
    r"|cookie consent",
    re.IGNORECASE,
)


def blocchi_ripetuti_nel_gruppo(
    blocchi_per_pagina: list[list[str]], minimo_pagine: int = 3, quota: float = 0.8
) -> set[str]:
    """Blocks present in almost all the pages of the same type (at least `quota`, and in
    no fewer than `minimo_pagine`). It is for listing pages: filters and sorting are
    interface text even when the categories are fewer than half of all the
    pages and the global comparison does not see them. It is not used for products, where
    the repeated labels of the specifications ("Battery", "Display") are content."""
    if len(blocchi_per_pagina) < minimo_pagine:
        return set()
    conteggio: Counter = Counter()
    for blocchi in blocchi_per_pagina:
        conteggio.update({_norm(b) for b in blocchi if not _e_campo_della_scheda(b)})
    soglia = max(minimo_pagine, math.ceil(quota * len(blocchi_per_pagina)))
    return {blocco for blocco, n in conteggio.items() if n >= soglia}


def messaggi_ripetuti(ripetuti: dict[str, int]) -> list[dict]:
    """The repeated blocks that look like messages (3 to 25 words), the most
    widespread first: calls to buy, shipping, returns, warranties. Interface
    phrases (accessibility, cookies) are excluded."""
    messaggi = [
        (b, n)
        for b, n in ripetuti.items()
        if 3 <= len(b.split()) <= 25 and not _RE_RUMORE_INTERFACCIA.search(b)
    ]
    messaggi.sort(key=lambda coppia: -coppia[1])
    return [
        {"testo": blocco[:MAX_CARATTERI_MESSAGGIO], "pagine": n}
        for blocco, n in messaggi[:MAX_MESSAGGI_RIPETUTI]
    ]


def senza_ripetuti(blocchi: list[str], ripetuti: dict[str, int]) -> list[str]:
    return [b for b in blocchi if _norm(b) not in ripetuti]


def intestazioni_ripetute(liste: list[list[str]]) -> set[str]:
    """Headings (H2) present in at least half of the pages (and in no fewer than
    3), like "Cookie consent" or "Language": they belong to the template, not to
    the content. Here too at least 4 pages are needed."""
    if len(liste) < 4:
        return set()
    conteggio: Counter = Counter()
    for intestazioni in liste:
        conteggio.update({_norm(h) for h in intestazioni})
    soglia = max(3, math.ceil(len(liste) / 2))
    return {h for h, n in conteggio.items() if n >= soglia}


# --- excerpt and signals of a page -------------------------------------------


def estratto(blocchi_propri: list[str], max_caratteri: int, escludi: set[str] = frozenset()) -> str:
    """First blocks of "real" text, cut at a word boundary: enough to
    understand tone and intent, not to copy a description. Short lines are also kept
    ("SIZE: M"), which on many product pages are the content; prices, repetitions
    within the page and the texts in `escludi` (titles) are skipped."""
    if max_caratteri <= 0:
        return ""
    scelti: list[str] = []
    visti: set[str] = set(escludi)
    lunghezza = 0
    for blocco in blocchi_propri:
        chiave = _norm(blocco)
        if chiave in visti or len(chiave) < 3 or _e_prezzo(chiave):
            continue
        visti.add(chiave)
        scelti.append(blocco)
        lunghezza += len(blocco) + 1
        if lunghezza >= max_caratteri:
            break
    testo = " ".join(scelti)
    if len(testo) <= max_caratteri:
        return testo
    return testo[:max_caratteri].rsplit(" ", 1)[0] + "…"


def _e_prezzo(chiave: str) -> bool:
    """Short block that contains an amount (already normalized to "€#")."""
    return "€#" in chiave and len(chiave.split()) <= 8


def segnali_pagina(blocchi: list[str], blocchi_propri: list[str]) -> dict:
    """Raw counts for a page. Phrases are counted over all the text
    (also the template: free shipping in the footer is part of how the
    site sells); sentences over the page's own text only."""
    testo = "\n".join(blocchi).lower()
    proprio = "\n".join(blocchi_propri)
    frasi = [f for f in _RE_FRASE.split(proprio) if f.split()]
    conteggi = {nome: len(r.findall(testo)) for nome, r in _RE_SEGNALI.items()}
    conteggi["misure_tecniche"] = len(_RE_MISURA.findall(testo))
    conteggi["esclamazioni"] = testo.count("!")
    conteggi["domande"] = testo.count("?")
    return {
        "parole": len(testo.split()),
        "frasi": len(frasi),
        "parole_nelle_frasi": sum(len(f.split()) for f in frasi),
        **conteggi,
    }


def riepilogo_stile(segnali: list[dict]) -> dict:
    """Signals of several pages summed and reported per 1000 words."""
    parole = sum(s["parole"] for s in segnali)
    frasi = sum(s["frasi"] for s in segnali)

    def ogni_mille(chiave: str) -> float:
        return round(1000 * sum(s[chiave] for s in segnali) / parole, 1) if parole else 0.0

    chiavi = [*_SEGNALI, "misure_tecniche", "esclamazioni", "domande"]
    return {
        "ogni_1000_parole": {chiave: ogni_mille(chiave) for chiave in chiavi},
        "lunghezza_media_frase_in_parole": (
            round(sum(s["parole_nelle_frasi"] for s in segnali) / frasi, 1) if frasi else 0.0
        ),
    }


# --- vocabulary --------------------------------------------------------------


def vocabolario(testi: list[str]) -> dict:
    """Terms, pairs of adjacent words and units of measure present in at least
    20% of the pages (and in no fewer than 2), sorted by spread. The texts
    are the pages' own (without template), with blocks separated by
    newlines; pairs do not cross punctuation."""
    minimo = max(2, math.ceil(0.2 * len(testi)))
    pagine_termine: Counter = Counter()
    occorrenze: Counter = Counter()
    pagine_coppia: Counter = Counter()
    pagine_misura: Counter = Counter()
    for testo in testi:
        minuscolo = testo.lower()
        termini: set[str] = set()
        coppie: set[str] = set()
        for segmento in _RE_SEGMENTO.split(minuscolo):
            token = _RE_TOKEN.findall(segmento)
            validi = [_termine_valido(t) for t in token]
            for i, termine in enumerate(token):
                if not validi[i]:
                    continue
                termini.add(termine)
                occorrenze[termine] += 1
                if i + 1 < len(token) and validi[i + 1]:
                    coppie.add(f"{termine} {token[i + 1]}")
        pagine_termine.update(termini)
        pagine_coppia.update(coppie)
        pagine_misura.update(set(_RE_MISURA.findall(minuscolo)))

    def migliori(conteggio: Counter, quanti: int, chiave: str, secondario=None) -> list[dict]:
        ordinati = sorted(
            (voce for voce in conteggio.items() if voce[1] >= minimo),
            key=lambda voce: (-voce[1], -(secondario[voce[0]] if secondario else 0), voce[0]),
        )
        return [{chiave: voce, "pagine": n} for voce, n in ordinati[:quanti]]

    return {
        "termini": migliori(pagine_termine, 25, "termine", occorrenze),
        "coppie_di_parole": migliori(pagine_coppia, 15, "coppia"),
        "unita_di_misura": migliori(pagine_misura, 8, "unita"),
    }


# --- overall -----------------------------------------------------------------


def analizza_testi(pagine: list[dict], max_caratteri: int) -> dict:
    """Enrich the pages (in place) with `estratto`, `_segnali` and
    `_testo_proprio` (internal fields, used for the summaries), remove the template's
    H2 headings and consume `_blocchi` (content after the
    H1) and `_blocchi_tutti` (all the text, used to recognize the template,
    because notices and banners come before the H1). Returns the site's repeated
    messages and, for each page type other than home,
    style/intent and vocabulary."""
    ripetuti = blocchi_ripetuti([p["_blocchi_tutti"] for p in pagine])
    intestazioni = intestazioni_ripetute([p["h2"] for p in pagine])
    categorie = [p for p in pagine if p["tipo"] == "categoria"]
    ripetuti_categorie = blocchi_ripetuti_nel_gruppo([p["_blocchi_tutti"] for p in categorie])
    intestazioni_categorie = {
        _norm(h) for h in blocchi_ripetuti_nel_gruppo([p["h2"] for p in categorie])
    }
    for pagina in pagine:
        blocchi = pagina.pop("_blocchi")
        pagina.pop("_blocchi_tutti")
        propri = senza_ripetuti(blocchi, ripetuti)
        if pagina["tipo"] == "categoria":
            propri = [b for b in propri if _norm(b) not in ripetuti_categorie]
            intestazioni_da_togliere = intestazioni | intestazioni_categorie
        else:
            intestazioni_da_togliere = intestazioni
        pagina["h2"] = [h for h in pagina["h2"] if _norm(h) not in intestazioni_da_togliere]
        titoli = {_norm(t) for t in [pagina["titolo"], *pagina["h1"]] if t}
        pagina["estratto"] = estratto(propri, max_caratteri, titoli)
        pagina["_segnali"] = segnali_pagina(blocchi, propri)
        pagina["_testo_proprio"] = "\n".join(propri)
        pagina["parole_proprie"] = len(pagina["_testo_proprio"].split())
        pagina["righe_scheda"] = sum(_e_campo_della_scheda(b) for b in propri)

    per_tipo = {}
    for tipo in ("categoria", "prodotto"):
        gruppo = [p for p in pagine if p["tipo"] == tipo]
        if gruppo:
            per_tipo[tipo] = {
                "stile_e_intenzione": riepilogo_stile([p["_segnali"] for p in gruppo]),
                "vocabolario": vocabolario([p["_testo_proprio"] for p in gruppo]),
            }
    return {"messaggi_ripetuti_sul_sito": messaggi_ripetuti(ripetuti), "per_tipo": per_tipo}
