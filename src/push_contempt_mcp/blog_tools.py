"""Blog: thin client of the push_contempt plugin's REST API (see
includes/Rest/BlogController.php), same pattern as product_tools.py.

The plugin does not use AI: it offers the shop's brief and context and a place to leave
the articles, which are ALWAYS born as drafts (publishing is left to the user from wp-admin).
The writing is done by the user's assistant; here are the tools to read the material,
upload images and save the article, plus `valida_articolo`, the on-page checks
that do not require AI.
"""

import mimetypes
import re
from pathlib import Path

import requests

from push_contempt_mcp import rest
from push_contempt_mcp.regole_blog import REGOLE_AEO_GEO

# Lengths recommended by Yoast and by search engines (characters).
TITOLO_SEO_MAX = 60
META_MIN = 120
META_MAX = 160
# Below this share of the length asked for in the brief the article is too short.
QUOTA_LUNGHEZZA_MIN = 0.7

_SEGNAPOSTO = re.compile(
    r"lorem ipsum|\[(?:inserire|insert|da completare|to complete|todo|tbd|link|fonte|source"
    r"|prodotto|product)[^\]]*\]|\bTODO\b|\bXXX+\b",
    re.IGNORECASE,
)


def _chiama(metodo: str, percorso: str, **richiesta) -> dict | list:
    """Call the plugin; an HTTP error becomes `{"errore": ...}` with WordPress's real
    message (and `articolo_id` if it is a duplicate), instead of a generic exception."""
    try:
        risposta = rest.chiama(metodo, percorso, timeout=60, **richiesta)
        risposta.raise_for_status()
    except requests.RequestException as errore:
        esito = {"errore": rest.dettaglio(errore)}
        corpo = getattr(getattr(errore, "response", None), "json", None)
        try:
            dati = corpo()["data"] if corpo else {}
        except (ValueError, KeyError, TypeError):
            dati = {}
        if isinstance(dati, dict) and "articolo_id" in dati:
            esito["articolo_id"] = dati["articolo_id"]
        return esito
    return risposta.json()


def _con_regole(brief: dict) -> dict:
    """Add `regole_aeo_geo` to the brief if the `ottimizza_aeo_geo` option is on: the
    rules' text lives in the server, so it does not depend on any user file."""
    if "errore" not in brief and brief.get("ottimizza_aeo_geo"):
        brief["regole_aeo_geo"] = REGOLE_AEO_GEO
    return brief


def leggi_brief_blog() -> dict:
    """The shop's guidelines for the blog (topic, audience, tone, language,
    length, how many articles, product categories, notes, `ottimizza_aeo_geo`) and
    `compilato`. With AEO/GEO optimization on there is also `regole_aeo_geo`."""
    return _con_regole(_chiama("GET", "blog/brief"))


def salva_brief_blog(
    argomento: str | None = None,
    pubblico: str | None = None,
    tono: str | None = None,
    lingua: str | None = None,
    lunghezza_parole: int | None = None,
    n_articoli: int | None = None,
    categorie_prodotti: list[int] | None = None,
    note: str | None = None,
    ottimizza_aeo_geo: bool | None = None,
) -> dict:
    """Update the brief: only the fields passed change, the others stay."""
    campi = {
        "argomento": argomento,
        "pubblico": pubblico,
        "tono": tono,
        "lingua": lingua,
        "lunghezza_parole": lunghezza_parole,
        "n_articoli": n_articoli,
        "categorie_prodotti": categorie_prodotti,
        "note": note,
        "ottimizza_aeo_geo": ottimizza_aeo_geo,
    }
    return _con_regole(
        _chiama("POST", "blog/brief", json={k: v for k, v in campi.items() if v is not None})
    )


def contesto_blog() -> dict:
    """Shop, brief, product and blog categories, best-selling products (with
    address and image) and articles already present."""
    contesto = _chiama("GET", "blog/contesto")
    if isinstance(contesto.get("brief"), dict):
        _con_regole(contesto["brief"])
    return contesto


def lista_articoli(stato: str = "any", ricerca: str = "", limite: int = 50) -> list[dict] | dict:
    """Blog articles (most recent first). `stato`: any, draft or publish."""
    if stato not in ("any", "draft", "publish"):
        return {"errore": 'The status must be one of "any", "draft" and "publish".'}
    return _chiama(
        "GET", "blog/articoli", params={"stato": stato, "ricerca": ricerca, "limite": limite}
    )


def leggi_articolo(articolo_id: int) -> dict:
    """A whole article: text, categories, tags and SEO fields."""
    return _chiama("GET", f"blog/articoli/{articolo_id}")


def carica_immagine_blog(percorso: str, alt: str) -> dict:
    """Upload an image to the WordPress media library (path on the computer
    where the MCP server runs) with its ALT text and return `{ id, url, alt }`:
    `url` is for putting it in the text (<img src=...>), `id` for the featured image."""
    if not alt.strip():
        return {"errore": "The image's ALT text is required."}
    file = Path(percorso)
    if not file.is_file():
        return {
            "errore": f"Image not found: {percorso}. Paths must be given as they are "
            "on the computer where the MCP server runs."
        }
    mime = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
    try:
        risposta = rest.post(
            "media",
            namespace="wp/v2",
            headers={
                "Content-Disposition": f'attachment; filename="{file.name}"',
                "Content-Type": mime,
            },
            data=file.read_bytes(),
            timeout=60,
        )
        risposta.raise_for_status()
        media = risposta.json()
        rest.post(
            f"media/{media['id']}",
            namespace="wp/v2",
            json={"alt_text": alt},
            timeout=30,
        ).raise_for_status()
    except requests.RequestException as errore:
        return {"errore": f"Uploading the image failed: {rest.dettaglio(errore)}"}
    return {"id": media["id"], "url": media.get("source_url"), "alt": alt}


def valida_articolo(
    contenuto: str,
    frase_chiave_focus: str = "",
    titolo_seo: str = "",
    meta_description: str = "",
    lunghezza_attesa: int | None = None,
    n_link_interni: int | None = None,
    n_link_esterni: int | None = None,
    ha_immagine_evidenza: bool = True,
    n_parole: int | None = None,
) -> list[str]:
    """On-page checks that do not need the AI: focus phrase in the text and subheadings,
    structure, SEO title and meta description lengths, internal and external links,
    forgotten placeholders. Returns the warnings to fix (empty if all is well)."""
    avvisi: list[str] = []
    testo = re.sub(r"<[^>]+>", " ", contenuto)
    parole = n_parole if n_parole is not None else len(testo.split())
    frase = frase_chiave_focus.strip().lower()

    if frase:
        presenze = testo.lower().count(frase)
        if presenze < 2:
            avvisi.append(
                f"The focus phrase '{frase_chiave_focus}' appears {presenze} time(s): "
                "use it at least twice, naturally."
            )
        sottotitoli = re.findall(r"<h[23][^>]*>(.*?)</h[23]>", contenuto, re.IGNORECASE | re.DOTALL)
        if not any(frase in s.lower() for s in sottotitoli):
            avvisi.append(f"No H2/H3 contains the focus phrase '{frase_chiave_focus}'.")
    else:
        avvisi.append("The focus phrase is missing: it is needed for the article's SEO.")

    if not re.search(r"<h2\b", contenuto, re.IGNORECASE):
        avvisi.append("No H2 subheading: split the text into sections with clear headings.")
    if re.search(r"<h1\b", contenuto, re.IGNORECASE):
        avvisi.append("There is an H1 in the text: the article title is already the H1, use H2/H3.")

    if lunghezza_attesa and parole < lunghezza_attesa * QUOTA_LUNGHEZZA_MIN:
        avvisi.append(
            f"The text has about {parole} words, the brief asks for about {lunghezza_attesa}."
        )

    if not titolo_seo.strip():
        avvisi.append("The SEO title is missing.")
    elif len(titolo_seo) > TITOLO_SEO_MAX:
        avvisi.append(
            f"The SEO title has {len(titolo_seo)} characters: beyond {TITOLO_SEO_MAX} it gets cut."
        )
    if not meta_description.strip():
        avvisi.append("The meta description is missing.")
    elif not META_MIN <= len(meta_description) <= META_MAX:
        avvisi.append(
            f"The meta description has {len(meta_description)} characters: "
            f"better between {META_MIN} and {META_MAX}."
        )

    if n_link_interni == 0:
        avvisi.append("No internal link: link at least one product or category of the shop.")
    if n_link_esterni == 0:
        avvisi.append("No external link: cite at least one authoritative source (Yoast wants it).")
    if not ha_immagine_evidenza:
        avvisi.append("The featured image is missing.")
    if _SEGNAPOSTO.search(contenuto):
        avvisi.append(
            "There is a placeholder to complete in the text (lorem ipsum, [insert...], TODO)."
        )

    return avvisi


def _con_avvisi(
    risultato: dict,
    contenuto: str,
    frase_chiave_focus: str,
    titolo_seo: str,
    meta_description: str,
    lunghezza_attesa: int | None,
    ha_immagine_evidenza: bool,
) -> dict:
    """Add `avvisi` to a successful plugin response."""
    if "errore" not in risultato:
        risultato["avvisi"] = valida_articolo(
            contenuto,
            frase_chiave_focus,
            titolo_seo,
            meta_description,
            lunghezza_attesa,
            risultato.get("n_link_interni"),
            risultato.get("n_link_esterni"),
            ha_immagine_evidenza,
            risultato.get("n_parole"),
        )
    return risultato


def _corpo(**campi) -> dict:
    """The fields with a value: None ones are not sent (the plugin changes only those present)."""
    return {nome: valore for nome, valore in campi.items() if valore is not None}


def _lunghezza_del_brief() -> int | None:
    brief = leggi_brief_blog()
    valore = brief.get("lunghezza_parole") if isinstance(brief, dict) else None
    return valore if isinstance(valore, int) else None


def crea_articolo_bozza(
    titolo: str,
    contenuto: str,
    frase_chiave_focus: str,
    titolo_seo: str,
    meta_description: str,
    categoria: str | None = None,
    tag: list[str] | None = None,
    estratto: str | None = None,
    immagine_evidenza_id: int | None = None,
    prodotti_ids: list[int] | None = None,
    consenti_duplicato: bool = False,
) -> dict:
    """Create a blog article AS A DRAFT (never published) and return `articolo_id`,
    `url_modifica`, the word and link counts and `avvisi` (on-page checks to fix
    with aggiorna_articolo_bozza before handing over). A title already used by another
    article is rejected (the existing one's `articolo_id` in the error)."""
    risultato = _chiama(
        "POST",
        "blog/articoli",
        json=_corpo(
            titolo=titolo,
            contenuto=contenuto,
            titolo_seo=titolo_seo,
            meta_description=meta_description,
            parola_chiave_focus=frase_chiave_focus,
            categoria=categoria,
            tag=tag,
            estratto=estratto,
            immagine_evidenza_id=immagine_evidenza_id,
            prodotti_ids=prodotti_ids,
            consenti_duplicato=consenti_duplicato or None,
        ),
    )
    return _con_avvisi(
        risultato,
        contenuto,
        frase_chiave_focus,
        titolo_seo,
        meta_description,
        _lunghezza_del_brief(),
        immagine_evidenza_id is not None,
    )


def aggiorna_articolo_bozza(
    articolo_id: int,
    titolo: str | None = None,
    contenuto: str | None = None,
    frase_chiave_focus: str | None = None,
    titolo_seo: str | None = None,
    meta_description: str | None = None,
    categoria: str | None = None,
    tag: list[str] | None = None,
    estratto: str | None = None,
    immagine_evidenza_id: int | None = None,
    prodotti_ids: list[int] | None = None,
) -> dict:
    """Edit a DRAFT (only the fields passed); a published article is rejected.
    It re-reads the article and returns the updated `avvisi` on the complete text."""
    risultato = _chiama(
        "POST",
        f"blog/articoli/{articolo_id}",
        json=_corpo(
            titolo=titolo,
            contenuto=contenuto,
            titolo_seo=titolo_seo,
            meta_description=meta_description,
            parola_chiave_focus=frase_chiave_focus,
            categoria=categoria,
            tag=tag,
            estratto=estratto,
            immagine_evidenza_id=immagine_evidenza_id,
            prodotti_ids=prodotti_ids,
        ),
    )
    if "errore" in risultato:
        return risultato
    completo = leggi_articolo(articolo_id)
    if "errore" in completo:
        return risultato
    return _con_avvisi(
        risultato,
        completo.get("contenuto") or "",
        completo.get("parola_chiave_focus") or "",
        completo.get("titolo_seo") or "",
        completo.get("meta_description") or "",
        _lunghezza_del_brief(),
        completo.get("immagine_evidenza_id") is not None,
    )
