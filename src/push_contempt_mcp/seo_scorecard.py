"""Evaluation of an analyzed site's SEO structure, from 0 to 9, per area.

It serves to decide whether it is worth taking inspiration from a site: a competitor that does
SEO badly is not a good model, but may be a good model on only some
things (Casual Bay has a fixed-field product sheet that works, and meta
descriptions and structured data to avoid). That is why the score is per area
(titles, meta descriptions, headings, structured data, content, technical
aspects) and there is then an overall score as a summary.

Each area is a weighted average of criteria measurable on the sample of pages
analyzed, and each criterion reports its evidence ("titles between 30 and 60 characters:
8 out of 9"): the score can be checked line by line. The judgement is only
a reference for the user, not binding: they decide whether and for which
areas to use the site as inspiration.

Besides the average of the criteria there are the "caps": explicit rules that limit an
area's score when there is a serious defect, whatever the average (images without ALT:
in steps from 15% up, content drops from 8 down to 3; H3 without H2 on more than
half of the pages -> headings at most 6). The report always shows each
cap with its measure, even when it does not trigger, and the effect it had. The thresholds are
constants at the top of the module.

What it does NOT measure: ranking, authority, speed, quality of the texts
(only structure and quantity). Pure functions: no network.
"""

import re
from collections import Counter

from push_contempt_mcp.i18n import tr

# Thresholds and weights: everything one may want to change is here.
TITOLO_MIN, TITOLO_MAX = 30, 60
META_MIN, META_MAX = 110, 160
PAROLE_PROPRIE_PIENE = 150  # product descriptions with at least this many words: full score
MARCHIO_COERENTE_DA = 0.8  # share of titles with the same ending to call them consistent
PESI_AREE = {
    "titoli": 2,
    "meta_description": 2,
    "intestazioni": 1,
    "dati_strutturati": 2,
    "contenuto": 2,
    "tecnico": 0.5,  # HTTPS, canonical, language... come standard on every modern platform
}
RIGHE_SCHEDA_MIN = 3  # "label: value" lines to say the product sheet is organized
PAROLE_PROPRIE_MIN = 60  # alternatively: enough text of its own

SIGNIFICATO = {
    0: "Almost no SEO structure: not a model.",
    1: "Very lacking: little or nothing to learn.",
    2: "Lacking: few elements in order.",
    3: "Weak: quite a few important gaps.",
    4: "Insufficient: half of the things measured do not work.",
    5: "Fair: basics in place, with evident gaps.",
    6: "Good: most things are in order.",
    7: "Very good: few gaps.",
    8: "Excellent: well-kept structure, minor gaps.",
    9: "Outstanding: a model on almost all the points measured.",
}

# Caps: a serious defect limits an area's score, whatever the average of the criteria.
# The report always shows them (rule, measure, whether it triggers and with what effect).
# Images without ALT: several steps, so the score drops in small steps instead of all at once.
# (share beyond which it triggers, maximum score of the area it caps). Some images without ALT
# are normal (decorations, icons): the first threshold is at 15%.
SCAGLIONI_ALT = ((0.15, 8), (0.25, 7), (0.35, 6), (0.50, 5), (0.75, 3))
PAGINE_H3_SENZA_H2_OLTRE = 0.5  # share of pages with H3 but no H2 beyond which it triggers
TETTO_GERARCHIA = 6  # maximum score of the headings area

# Meta description: how much each type is worth (credit from 0 to 1 per page).
CREDITO_META_PROPRIA = 1.0
CREDITO_META_FORMULA = 0.5  # title (or product name) plus a generic phrase identical everywhere
MIN_PAGINE_CONFRONTO = 4  # to judge "identical on many pages" at least this many pages are needed
SOMIGLIANZA_FORMULA = (
    0.7  # Jaccard between the parts added to the title, to say they are the same phrase
)
PAROLE_NUOVE_MINIME = 3  # a meta that adds fewer words to the title is "title only"
PAGINE_FORMULA_STESSO_TIPO = 3  # same generic phrase on many pages of the same type
META_UTILI_PESO_PIENO = 5  # with fewer useful metas, length and uniqueness weigh less
# H1: value of a page according to how many it has.
VALORE_H1_UNO = 1.0
VALORE_H1_UGUALI = 0.6  # several H1s with the same text
VALORE_H1_DIVERSI = 0.3  # several H1s with different texts

PAGINE_MINIME = 5  # below this number of pages the overall score is not meaningful

LIMITI = (
    "Evaluation of the structure only, on a sample of pages: it does not measure "
    "ranking, authority, speed or quality of the texts."
)


def _criterio(nome: str, valore: float, evidenza: str, peso: float = 1.0) -> dict:
    return {
        "criterio": nome,
        "valore": round(max(0.0, min(1.0, valore)), 2),
        "evidenza": evidenza,
        "peso": peso,
    }


def _quota(parte: int, totale: int) -> float:
    return parte / totale if totale else 0.0


def _tetto(regola: str, misura: str, scatta: bool, voto_massimo: int) -> dict:
    return {"regola": regola, "misura": misura, "scatta": scatta, "voto_massimo": voto_massimo}


def _area(criteri: list[dict], tetti: list[dict] | None = None) -> dict:
    """0-9 score of the area: weighted average of the criteria, then limited by the caps that
    trigger (they can never raise it). Without measurable criteria the area has no score."""
    if not criteri:
        return {
            "punteggio": None,
            "criteri": [],
            "nota": tr("Not measurable with the data collected."),
        }
    peso = sum(c["peso"] for c in criteri)
    media = round(9 * sum(c["valore"] * c["peso"] for c in criteri) / peso)
    punteggio = media
    for tetto in tetti or []:
        if tetto["scatta"]:
            punteggio = min(punteggio, tetto["voto_massimo"])
            tetto["effetto"] = (
                tr(
                    "lowers the score from {media} to {massimo}",
                    media=media,
                    massimo=tetto["voto_massimo"],
                )
                if media > tetto["voto_massimo"]
                else tr("no effect: the score was already within the limit")
            )
    area: dict = {"punteggio": punteggio, "criteri": criteri}
    if tetti:
        area["tetti"] = tetti
    if punteggio != media:
        area["punteggio_prima_dei_tetti"] = media
    return area


def _per_tipo(pagine: list[dict], *tipi: str) -> list[dict]:
    return [p for p in pagine if p["tipo"] in tipi]


# --- areas ------------------------------------------------------------------


def _titoli(pagine: list[dict]) -> list[dict]:
    titoli = [p["titolo"] for p in pagine if p["titolo"]]
    if not titoli:
        return [_criterio(tr("titles present"), 0.0, tr("no page has a title"), peso=3)]
    giusti = sum(TITOLO_MIN <= len(t) <= TITOLO_MAX for t in titoli)
    finali: dict[str, int] = {}
    for titolo in titoli:
        for separatore in (" | ", " – ", " — ", " - ", " • "):
            if separatore in titolo:
                finale = titolo.rsplit(separatore, 1)[1].strip().lower()
                finali[finale] = finali.get(finale, 0) + 1
                break
    coerenti = max(finali.values(), default=0)
    quota_marchio = _quota(coerenti, len(titoli))
    return [
        _criterio(
            tr("suitable length"),
            _quota(giusti, len(titoli)),
            tr(
                "titles of {minimo}-{massimo} characters: {x} out of {n}",
                minimo=TITOLO_MIN,
                massimo=TITOLO_MAX,
                x=giusti,
                n=len(titoli),
            ),
            peso=2,
        ),
        _criterio(
            tr("titles different from each other"),
            _quota(len(set(titoli)), len(titoli)),
            tr("distinct titles: {x} out of {n}", x=len(set(titoli)), n=len(titoli)),
            peso=2,
        ),
        _criterio(
            tr("consistent brand in the title"),
            1.0 if quota_marchio >= MARCHIO_COERENTE_DA else quota_marchio,
            tr("{x} titles out of {n} end with the same segment", x=coerenti, n=len(titoli)),
        ),
    ]


def _sembra_scheda_incollata(meta: str) -> bool:
    """Meta description made of product-sheet fields ("CODE: 12SIZE: M...")."""
    campi = [parola for parola in meta.replace(":", ": ").split() if parola.endswith(":")]
    return sum(c[:-1].isupper() and len(c) > 3 for c in campi) >= 2


def _parole(testo: str) -> list[str]:
    return re.findall(r"\w+", testo.lower())


def _jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def _tipo_per_confronto(pagina: dict) -> str:
    """A section's start page is a category for all intents and purposes."""
    return "categoria" if pagina["tipo"] == "sezione" else pagina["tipo"]


def _e_frase_generica(i: int, pagina: dict, con_meta: list, aggiunte: dict) -> bool:
    """The meta adds to the title the same phrase as many other pages: of more than half the
    pages with a meta, or of at least PAGINE_FORMULA_STESSO_TIPO pages of the same type
    (the categories of Euronics and Back Market are few, but all with the same formula)."""
    simili = [
        p
        for j, p in con_meta
        if j != i and _jaccard(aggiunte[i], aggiunte[j]) >= SOMIGLIANZA_FORMULA
    ]
    stesso_tipo = sum(_tipo_per_confronto(p) == _tipo_per_confronto(pagina) for p in simili)
    return len(simili) > (len(con_meta) - 1) / 2 or stesso_tipo >= PAGINE_FORMULA_STESSO_TIPO - 1


def _classifica_meta(pagine: list[dict]) -> dict[int, tuple[str, float]]:
    """For each page with a meta description (key: position in the list) the type and the
    credit. Types, from the worst: pasted product sheet (0), fixed phrase identical on more than
    half the pages (0), title only (0), title plus a generic phrase identical on
    many pages (half credit), own text (full)."""
    con_meta = [(i, p) for i, p in enumerate(pagine) if p["meta_description"]]
    n = len(con_meta)
    uguali = Counter(" ".join(_parole(p["meta_description"])) for _, p in con_meta)
    aggiunte = {}
    for i, p in con_meta:
        gia_dette = set(_parole(p["titolo"])) | {w for h in p["h1"] for w in _parole(h)}
        aggiunte[i] = set(_parole(p["meta_description"])) - gia_dette
    risultato: dict[int, tuple[str, float]] = {}
    for i, p in con_meta:
        testo = " ".join(_parole(p["meta_description"]))
        if _sembra_scheda_incollata(p["meta_description"]):
            risultato[i] = ("pasted product sheet", 0.0)
        elif n >= MIN_PAGINE_CONFRONTO and uguali[testo] > n / 2:
            risultato[i] = ("fixed phrase", 0.0)
        elif len(aggiunte[i]) < PAROLE_NUOVE_MINIME:
            risultato[i] = ("title only", 0.0)
        elif n >= MIN_PAGINE_CONFRONTO and _e_frase_generica(i, p, con_meta, aggiunte):
            risultato[i] = ("title plus generic phrase", CREDITO_META_FORMULA)
        else:
            risultato[i] = ("own text", CREDITO_META_PROPRIA)
    return risultato


def _meta(pagine: list[dict]) -> list[dict]:
    """A meta description is worth what it adds: see _classifica_meta. A pasted
    product sheet, a fixed phrase or the title alone are worth nothing and earn no
    credit for length or uniqueness; title plus generic phrase is worth half."""
    if not pagine:
        return []
    tipi = _classifica_meta(pagine)
    conteggio = Counter(tipo for tipo, _ in tipi.values())
    crediti = sum(credito for _, credito in tipi.values())
    dettagli = [tr("{n} present", n=len(tipi))]
    dettagli += [
        f"{conteggio[t]} {tr(t)}"
        for t in ("title plus generic phrase", "title only", "fixed phrase", "pasted product sheet")
        if conteggio[t]
    ]
    dettaglio = ", ".join(dettagli + _senza_meta_per_tipo(pagine))
    pieno = conteggio["own text"]
    criteri = [
        _criterio(
            tr("useful meta description"),
            crediti / len(pagine),
            tr(
                "meta descriptions with own text: {x} out of {n} ({dettaglio}; "
                "the formula is worth {formula})",
                x=pieno,
                n=len(pagine),
                dettaglio=dettaglio,
                formula=CREDITO_META_FORMULA,
            ),
            peso=3,
        )
    ]
    utili = [pagine[i] for i, (_, credito) in tipi.items() if credito > 0]
    if utili:
        nel_range = sum(META_MIN <= len(p["meta_description"]) <= META_MAX for p in utili)
        distinte = len({p["meta_description"] for p in utili})
        peso = min(1.0, len(utili) / META_UTILI_PESO_PIENO)
        nota = (
            ""
            if peso == 1.0
            else tr(" (weight reduced to {peso}: few metas to measure)", peso=f"{peso:.1f}")
        )
        criteri += [
            _criterio(
                tr("suitable length"),
                _quota(nel_range, len(utili)),
                tr(
                    "metas of {minimo}-{massimo} characters: {x} out of {n}{nota}",
                    minimo=META_MIN,
                    massimo=META_MAX,
                    x=nel_range,
                    n=len(utili),
                    nota=nota,
                ),
                peso=peso,
            ),
            _criterio(
                tr("different from page to page"),
                _quota(distinte, len(utili)),
                tr(
                    "distinct meta descriptions: {x} out of {n}{nota}",
                    x=distinte,
                    n=len(utili),
                    nota=nota,
                ),
                peso=peso,
            ),
        ]
    return criteri


def _senza_meta_per_tipo(pagine: list[dict]) -> list[str]:
    """The page types where the meta description is missing everywhere (e.g. "categoria: none")."""
    senza = []
    for tipo in ("home", "categoria", "prodotto"):
        gruppo = _per_tipo(pagine, tipo)
        if gruppo and not any(p["meta_description"] for p in gruppo):
            senza.append(tr("{tipo}: none", tipo=tipo))
    return senza


def _intestazioni(pagine: list[dict]) -> list[dict]:
    if not pagine:
        return []
    uno = uguali = diversi = nessuno = 0
    valore = 0.0
    for p in pagine:
        h1 = [" ".join(_parole(t)) for t in p["h1"]]
        if len(h1) == 1:
            uno += 1
            valore += VALORE_H1_UNO
        elif len(h1) > 1 and len(set(h1)) == 1:
            uguali += 1
            valore += VALORE_H1_UGUALI
        elif len(h1) > 1:
            diversi += 1
            valore += VALORE_H1_DIVERSI
        else:
            nessuno += 1
    criteri = [
        _criterio(
            tr("a single H1 per page"),
            valore / len(pagine),
            tr(
                "pages with a single H1: {uno} out of {n}; several identical H1s: {uguali}; "
                "several different H1s: {diversi}; no H1: {nessuno}",
                uno=uno,
                n=len(pagine),
                uguali=uguali,
                diversi=diversi,
                nessuno=nessuno,
            ),
            peso=2,
        )
    ]
    contenuto = _per_tipo(pagine, "categoria", "prodotto")
    if contenuto:
        con_h2 = sum(bool(p["h2"]) for p in contenuto)
        criteri.append(
            _criterio(
                tr("content subheadings"),
                _quota(con_h2, len(contenuto)),
                tr(
                    "categories and products with a content H2: {x} out of {n}",
                    x=con_h2,
                    n=len(contenuto),
                ),
                peso=0.5,
            )
        )
    return criteri


def _dati_strutturati(pagine: list[dict]) -> list[dict]:
    criteri = []
    prodotti = _per_tipo(pagine, "prodotto")
    if prodotti:
        con = lambda p, *tipi: any(t in p["dati_strutturati"] for t in tipi)  # noqa: E731
        n = len(prodotti)
        scheda = sum(con(p, "Product", "ProductGroup") for p in prodotti)
        offerta = sum(con(p, "Offer", "AggregateOffer") for p in prodotti)
        valutazioni = sum(bool(p["dati_prodotto"].get("con_valutazioni")) for p in prodotti)
        criteri += [
            _criterio(
                tr("product sheet (Product)"),
                _quota(scheda, n),
                tr("products with Product: {x} out of {n}", x=scheda, n=n),
                2,
            ),
            _criterio(
                tr("price and availability (Offer)"),
                _quota(offerta, n),
                tr("products with Offer: {x} out of {n}", x=offerta, n=n),
            ),
            _criterio(
                tr("customer ratings"),
                _quota(valutazioni, n),
                tr("products with ratings: {x} out of {n}", x=valutazioni, n=n),
            ),
        ]
    interne = [p for p in pagine if p["tipo"] != "home"]
    if interne:
        briciole = sum("BreadcrumbList" in p["dati_strutturati"] for p in interne)
        criteri.append(
            _criterio(
                tr("navigation path (BreadcrumbList)"),
                _quota(briciole, len(interne)),
                tr("inner pages with BreadcrumbList: {x} out of {n}", x=briciole, n=len(interne)),
            )
        )
    categorie = _per_tipo(pagine, "categoria")
    if categorie:
        con_schema = sum(
            any(t in p["dati_strutturati"] for t in ("CollectionPage", "ItemList", "OfferCatalog"))
            for p in categorie
        )
        criteri.append(
            _criterio(
                tr("structured data of the categories"),
                _quota(con_schema, len(categorie)),
                tr(
                    "categories with CollectionPage or ItemList: {x} out of {n}",
                    x=con_schema,
                    n=len(categorie),
                ),
            )
        )
    home = _per_tipo(pagine, "home")
    if home:
        organizzazione = sum(
            any(
                t in p["dati_strutturati"]
                for t in ("Organization", "WebSite", "Store", "LocalBusiness")
            )
            for p in home
        )
        criteri.append(
            _criterio(
                tr("site identity (Organization/WebSite)"),
                _quota(organizzazione, len(home)),
                tr(
                    "home pages with organization data: {x} out of {n}",
                    x=organizzazione,
                    n=len(home),
                ),
                0.5,
            )
        )
    return criteri


def _contenuto(pagine: list[dict]) -> list[dict]:
    criteri = []
    prodotti = _per_tipo(pagine, "prodotto")
    if prodotti:
        n = len(prodotti)
        parole = sum(p["parole_proprie"] for p in prodotti) / n
        organizzati = sum(
            p["righe_scheda"] >= RIGHE_SCHEDA_MIN
            or p["struttura"]["tabelle_o_liste_specifiche"] >= 1
            or p["parole_proprie"] >= PAROLE_PROPRIE_MIN
            for p in prodotti
        )
        con_descrizione = sum(bool(p["dati_prodotto"].get("descrizione")) for p in prodotti)
        criteri += [
            _criterio(
                tr("descriptions with a good amount of text"),
                parole / PAROLE_PROPRIE_PIENE,
                tr(
                    "average own words: {media} (full from {pieno})",
                    media=round(parole),
                    pieno=PAROLE_PROPRIE_PIENE,
                ),
                peso=2,
            ),
            _criterio(
                tr("organized or rich product sheet"),
                _quota(organizzati, n),
                tr(
                    "products with {righe}+ 'label: value' lines, a table or {parole}+ own words: "
                    "{x} out of {n}",
                    righe=RIGHE_SCHEDA_MIN,
                    parole=PAROLE_PROPRIE_MIN,
                    x=organizzati,
                    n=n,
                ),
            ),
            _criterio(
                tr("description in the structured data"),
                _quota(con_descrizione, n),
                tr(
                    "products with a description in Product: {x} out of {n}", x=con_descrizione, n=n
                ),
                0.5,
            ),
        ]
    immagini = sum(p["immagini"] for p in pagine)
    if immagini:
        senza_alt = sum(p["immagini_senza_alt"] for p in pagine)
        criteri.append(
            _criterio(
                tr("images with alternative text"),
                1 - _quota(senza_alt, immagini),
                tr("images without ALT: {x} out of {n}", x=senza_alt, n=immagini),
            )
        )
    return criteri


def _tecnico(pagine: list[dict], sitemap_trovata: bool | None, https: bool | None) -> list[dict]:
    """`sitemap_trovata` and `https` are None when they could not be verified
    (pages saved by the user): in that case the criterion is skipped."""
    if not pagine:
        return []
    n = len(pagine)
    lingua = sum(bool(p["lingua"]) for p in pagine)
    canonical = sum(bool(p["canonical"]) for p in pagine)
    indicizzabili = sum("noindex" not in p["meta_robots"].lower() for p in pagine)
    og = sum(bool(p["open_graph"]) for p in pagine)
    criteri = []
    if https is not None:
        criteri.append(
            _criterio(
                "HTTPS",
                1.0 if https else 0.0,
                tr("the site uses HTTPS") if https else tr("the site does not use HTTPS"),
                2,
            )
        )
    if sitemap_trovata is not None:
        criteri.append(
            _criterio(
                "sitemap",
                1.0 if sitemap_trovata else 0.0,
                tr("sitemap found") if sitemap_trovata else tr("no sitemap found"),
            )
        )
    return criteri + [
        _criterio(
            tr("canonical address"),
            _quota(canonical, n),
            tr("pages with canonical: {x} out of {n}", x=canonical, n=n),
        ),
        _criterio(
            tr("declared language"),
            _quota(lingua, n),
            tr("pages with a declared language: {x} out of {n}", x=lingua, n=n),
        ),
        _criterio(
            tr("indexable pages"),
            _quota(indicizzabili, n),
            tr("pages without noindex: {x} out of {n}", x=indicizzabili, n=n),
        ),
        _criterio(
            tr("social previews (Open Graph)"),
            _quota(og, n),
            tr("pages with Open Graph: {x} out of {n}", x=og, n=n),
            0.5,
        ),
    ]


def _tetti_intestazioni(pagine: list[dict]) -> list[dict]:
    if not pagine:
        return []
    salti = sum(p["n_h3"] > 0 and not p["h2"] for p in pagine)
    return [
        _tetto(
            tr(
                "H3 without H2 on over {quota}% of the pages (skip in the heading hierarchy)",
                quota=round(100 * PAGINE_H3_SENZA_H2_OLTRE),
            ),
            tr("pages with H3 but no H2: {x} out of {n}", x=salti, n=len(pagine)),
            salti > PAGINE_H3_SENZA_H2_OLTRE * len(pagine),
            TETTO_GERARCHIA,
        )
    ]


def _tetti_contenuto(pagine: list[dict]) -> list[dict]:
    immagini = sum(p["immagini"] for p in pagine)
    if not immagini:
        return []
    senza_alt = sum(p["immagini_senza_alt"] for p in pagine)
    quota = senza_alt / immagini
    superati = [voto for soglia, voto in SCAGLIONI_ALT if quota > soglia]
    scaglioni = ", ".join(
        tr("over {quota}%: max {voto}", quota=round(100 * s), voto=v) for s, v in SCAGLIONI_ALT
    )
    return [
        _tetto(
            tr("images without ALT, in steps ({scaglioni})", scaglioni=scaglioni),
            tr(
                "images without ALT: {x} out of {n} ({quota}%)",
                x=senza_alt,
                n=immagini,
                quota=round(100 * quota),
            ),
            bool(superati),
            min(superati) if superati else SCAGLIONI_ALT[0][1],
        )
    ]


# --- overall ----------------------------------------------------------------


def valuta(pagine: list[dict], sitemap_trovata: bool | None, https: bool | None) -> dict:
    """0-9 evaluation per area and overall. `pagine` are the complete records
    of the analyzed pages (after analizza_testi, with `parole_proprie`)."""
    aree = {
        "titoli": _area(_titoli(pagine)),
        "meta_description": _area(_meta(pagine)),
        "intestazioni": _area(_intestazioni(pagine), _tetti_intestazioni(pagine)),
        "dati_strutturati": _area(_dati_strutturati(pagine)),
        "contenuto": _area(_contenuto(pagine), _tetti_contenuto(pagine)),
        "tecnico": _area(_tecnico(pagine, sitemap_trovata, https)),
    }
    misurate = {nome: area for nome, area in aree.items() if area["punteggio"] is not None}
    peso = sum(PESI_AREE[nome] for nome in misurate)
    complessivo = (
        round(sum(PESI_AREE[n] * a["punteggio"] for n, a in misurate.items()) / peso) if peso else 0
    )
    senza_schede = not any(p["tipo"] in ("prodotto", "categoria") for p in pagine)
    if len(pagine) < PAGINE_MINIME or senza_schede:
        # With a single page or just the home page an overall score would be misleading.
        motivo = tr("no product or category page") if senza_schede else tr("at least 5 are needed")
        return {
            "punteggio": None,
            "significato": (
                tr(
                    "Sample too small for an overall score: {n} pages, {motivo}.",
                    n=len(pagine),
                    motivo=motivo,
                )
            ),
            "affidabilita": tr("low"),
            "aree": aree,
            "pagine_valutate": len(pagine),
            "limiti": tr(LIMITI),
        }
    return {
        "punteggio": complessivo,
        "significato": tr(SIGNIFICATO[complessivo]),
        "affidabilita": tr("adequate"),
        "aree": aree,
        "pagine_valutate": len(pagine),
        "limiti": tr(LIMITI),
    }
