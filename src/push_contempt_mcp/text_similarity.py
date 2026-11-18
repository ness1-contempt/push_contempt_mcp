"""Similarity check between our text and the texts of a site analyzed with
analizza_seo_sito: it makes the rule "take inspiration, do not copy" verifiable.

The score goes from 0 (no similarity) to 9 (copy) and is calculated with fixed
rules, so that it can be explained and repeated:
- sequences of at least 5 consecutive words are compared (case and
  punctuation ignored);
- "coverage" = share of our text's words that are part of a sequence also
  present in the reference texts;
- "longest sequence" = the longest run of identical words;
- the score is the higher of the coverage level and the longest-sequence level
  (see _livello_copertura and _livello_sequenza).

Known limit: identical technical specifications and product names ("6.7 inch
AMOLED display") raise the score a little even in an original text. For this
reason the result lists the matching passages: the final judgement belongs to
the user, who chooses how far along the scale they accept (`soglia`).

The reference texts are those of the analyzed pages, saved locally
(the user's cache folder, never on the WordPress site) by
analizza_seo_sito; texts can be added by hand.
"""

import json
import os
import re
from datetime import date
from pathlib import Path

PAROLE_MINIME_SEQUENZA = 5
MAX_PASSAGGI = 5
MAX_FONTI = 3
MAX_CARATTERI_PASSAGGIO = 300
MAX_CARATTERI_PAGINA_SALVATA = 30_000

SIGNIFICATO = {
    0: "No sequence of 5 or more words in common with the reference texts.",
    1: "Occasional coincidences (common phrases, technical specifications).",
    2: "A few short coincidences.",
    3: "A few phrases in common.",
    4: "Several phrases in common.",
    5: "Substantial parts very similar.",
    6: "Substantial parts traced.",
    7: "A good part of the text traced, with some changes.",
    8: "A barely touched-up rewrite.",
    9: "Copy.",
}


def _parole(testo: str) -> list[str]:
    return re.findall(r"\w+", testo.lower())


def _livello_copertura(copertura: float) -> int:
    if copertura <= 0:
        return 0
    for livello, limite in enumerate((0.02, 0.05, 0.10, 0.20, 0.35, 0.50, 0.70, 0.90), start=1):
        if copertura <= limite:
            return livello
    return 9


def _livello_sequenza(parole: int) -> int:
    for livello, minimo in (
        (6, 40),
        (5, 25),
        (4, 18),
        (3, 12),
        (2, 8),
        (1, PAROLE_MINIME_SEQUENZA),
    ):
        if parole >= minimo:
            return livello
    return 0


def _sequenze_comuni(nostre: list[str], loro: list[str], k: int) -> list[tuple[int, int]]:
    """Intervals [start, end) of our words that are part of a sequence of at
    least k words also present in `loro`, merged when they overlap or touch."""
    if len(nostre) < k or len(loro) < k:
        return []
    presenti = {tuple(loro[i : i + k]) for i in range(len(loro) - k + 1)}
    intervalli: list[tuple[int, int]] = []
    for i in range(len(nostre) - k + 1):
        if tuple(nostre[i : i + k]) in presenti:
            if intervalli and i <= intervalli[-1][1]:
                intervalli[-1] = (intervalli[-1][0], i + k)
            else:
                intervalli.append((i, i + k))
    return intervalli


def controlla(
    testo: str, riferimenti: list[dict], soglia: int | None = None, k: int = PAROLE_MINIME_SEQUENZA
) -> dict:
    """Similarity of `testo` with the `riferimenti` ({"fonte": ..., "testo": ...}),
    from 0 to 9. If `soglia` (0-9) is given, it also says whether the text meets it."""
    nostre = _parole(testo)
    if len(nostre) < k:
        return {
            "punteggio": 0,
            "significato": SIGNIFICATO[0],
            "avviso": f"Text too short for the comparison (fewer than {k} words).",
            **_esito(0, soglia),
        }

    coperte = [False] * len(nostre)
    per_fonte: list[tuple[str, int]] = []
    sequenze: list[tuple[int, int, str]] = []
    for riferimento in riferimenti:
        intervalli = _sequenze_comuni(nostre, _parole(riferimento["testo"]), k)
        parole_fonte = 0
        for inizio, fine in intervalli:
            parole_fonte += fine - inizio
            sequenze.append((inizio, fine, riferimento["fonte"]))
            for i in range(inizio, fine):
                coperte[i] = True
        if parole_fonte:
            per_fonte.append((riferimento["fonte"], parole_fonte))

    copertura = sum(coperte) / len(nostre)
    sequenze.sort(key=lambda s: s[0] - s[1])  # the longest first
    piu_lunga = sequenze[0][1] - sequenze[0][0] if sequenze else 0
    punteggio = max(_livello_copertura(copertura), _livello_sequenza(piu_lunga))

    passaggi: list[dict] = []
    usate: set[int] = set()
    for inizio, fine, fonte in sequenze:
        if len(passaggi) == MAX_PASSAGGI:
            break
        if any(i in usate for i in range(inizio, fine)):
            continue  # already shown (same area of the text, another source)
        usate.update(range(inizio, fine))
        passaggi.append(
            {
                "testo": " ".join(nostre[inizio:fine])[:MAX_CARATTERI_PASSAGGIO],
                "parole": fine - inizio,
                "fonte": fonte,
            }
        )
    per_fonte.sort(key=lambda f: -f[1])
    return {
        "punteggio": punteggio,
        "significato": SIGNIFICATO[punteggio],
        "copertura_percentuale": round(100 * copertura),
        "sequenza_piu_lunga_in_parole": piu_lunga,
        "passaggi_simili": passaggi,
        "fonti_piu_simili": [
            {"fonte": fonte, "parole_in_comune": n} for fonte, n in per_fonte[:MAX_FONTI]
        ],
        "confrontato_con": len(riferimenti),
        **_esito(punteggio, soglia),
    }


NOTA = (
    "The score is only a reference for the user, it is not binding: the "
    "responsibility for the published texts remains theirs."
)


def _esito(punteggio: int, soglia: int | None) -> dict:
    esito = {"nota": NOTA}
    if soglia is not None:
        esito.update({"soglia": soglia, "accettabile": punteggio <= soglia})
    return esito


# --- reference texts saved locally ------------------------------------------


def cartella_cache() -> Path:
    percorso = os.environ.get("SEO_ANALISI_CACHE_DIR")
    return (
        Path(percorso) if percorso else Path.home() / ".cache" / "push_contempt_mcp" / "seo_analisi"
    )


def _nome_file(sito: str) -> str:
    host = re.sub(r"^https?://", "", sito.strip().lower()).split("/")[0].removeprefix("www.")
    return re.sub(r"[^a-z0-9.-]", "_", host) + ".json"


def elimina_corpus(sito: str) -> bool:
    """Remove a site's locally saved texts. True if there were any."""
    file = cartella_cache() / _nome_file(sito)
    if not file.is_file():
        return False
    file.unlink()
    return True


def salva_corpus(sito: str, pagine: list[dict]) -> Path:
    """Save the texts of the analyzed pages (url, title, meta description,
    text) for later comparisons. Raises OSError if it cannot write."""
    cartella = cartella_cache()
    cartella.mkdir(parents=True, exist_ok=True)
    percorso = cartella / _nome_file(sito)
    contenuto = {
        "sito": sito,
        "data": date.today().isoformat(),
        "pagine": [
            {
                "url": p["url"],
                "titolo": p["titolo"],
                "meta_description": p["meta_description"],
                "testo": p["testo"][:MAX_CARATTERI_PAGINA_SALVATA],
            }
            for p in pagine
        ],
    }
    percorso.write_text(json.dumps(contenuto, ensure_ascii=False), encoding="utf-8")
    return percorso


def carica_riferimenti(sito: str | None = None) -> list[dict]:
    """Saved texts: those of `sito`, or of all analyzed sites if None.
    Each page's title and meta description are separate references, so the SEO
    written by us is also checked."""
    cartella = cartella_cache()
    if sito:
        file = cartella / _nome_file(sito)
        files = [file] if file.exists() else []
    else:
        files = sorted(cartella.glob("*.json")) if cartella.exists() else []
    riferimenti: list[dict] = []
    for file in files:
        try:
            dati = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for pagina in dati.get("pagine", []):
            for campo, nome in (
                ("testo", ""),
                ("titolo", " (title)"),
                ("meta_description", " (meta description)"),
            ):
                if pagina.get(campo):
                    riferimenti.append({"fonte": pagina["url"] + nome, "testo": pagina[campo]})
    return riferimenti
