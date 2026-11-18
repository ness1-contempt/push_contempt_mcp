"""Read/write Yoast's SEO fields on WooCommerce products: thin client of the
push_contempt plugin's REST API (see
includes/Rest/SeoStatoController.php and SeoProdottoController.php) - same
principle as inventory_tools.py and pricing_tools.py.

I/O only here: there is no "what to write" logic (ideal length,
keyword density, etc.) - that is done by the AI that calls these tools,
reasoning on the product's data.
"""

import os
import re
from urllib.parse import urlsplit

import requests
from dotenv import load_dotenv

from push_contempt_mcp import rest

load_dotenv()


def lista_stato_seo_prodotti() -> list[dict]:
    """Overview: for each published or draft product, SEO title/meta
    description set or missing, their lengths, status and creation date
    (useful to understand where to intervene, and to tell just-added
    products apart from those of the established catalog).
    """
    risposta = rest.get(
        "seo/stato",
        timeout=10,
    )
    risposta.raise_for_status()
    return risposta.json()


def leggi_seo_prodotto(prodotto_id: int) -> dict:
    """Detailed SEO status of a product, plus title/description/price as
    context for whoever has to write the new texts."""
    risposta = rest.get(
        "seo/prodotto",
        params={"id": prodotto_id},
        timeout=10,
    )
    if risposta.status_code == 404:
        return {"errore": f"No product with id {prodotto_id}"}
    risposta.raise_for_status()
    return risposta.json()


def leggi_seo_prodotti_selezionati(prodotto_ids: list[int]) -> list[dict]:
    """SEO status of a selection of products in a single call (same
    content as leggi_seo_prodotto, for each id).

    Designed for the plugin's "optimize SEO" button: the user selects the
    products to work on (even uploaded before the plugin, there is no
    link with the creation), and one call per product is avoided.
    """
    return [leggi_seo_prodotto(pid) for pid in prodotto_ids]


def aggiorna_seo_prodotto(
    prodotto_id: int,
    titolo_seo: str,
    meta_description: str,
    parola_chiave_focus: str,
    origine: str = "",
) -> dict:
    """Write a product's SEO title, meta description and focus keyword.

    Overwrites the existing values. Returns before/after so that it can be
    checked: the effect is public (what Google shows in the SERP).
    The plugin keeps the base (the state before the first intervention) and the
    previous one (the version just replaced): they are put back with
    ripristina_seo_prodotti. `origine` says who wrote it and appears in the SEO
    tab next to the version.
    """
    prima = leggi_seo_prodotto(prodotto_id)
    if "errore" in prima:
        return prima

    corpo = {
        "id": prodotto_id,
        "titolo_seo": titolo_seo,
        "meta_description": meta_description,
        "parola_chiave_focus": parola_chiave_focus,
    }
    if origine:
        corpo["origine"] = origine
    risposta = rest.post(
        "seo/prodotto",
        json=corpo,
        timeout=10,
    )
    risposta.raise_for_status()
    dopo = risposta.json()

    return {
        "stato": "aggiornato",
        "prodotto_id": prodotto_id,
        "prima": {
            "titolo_seo": prima["titolo_seo"],
            "meta_description": prima["meta_description"],
            "parola_chiave_focus": prima["parola_chiave_focus"],
        },
        "dopo": dopo,
    }


def ripristina_seo_prodotti(prodotto_ids: list[int], versione: str = "base") -> dict:
    """Put back the SEO title, meta description and focus keyword as in the
    version chosen among those kept by the plugin: "base" (the starting
    point, normally Yoast's original state) or "precedente" (the version we come
    from). The version being left becomes the "precedente", so it is always
    possible to go back. Returns the outcome for each id:
    "ripristinato", "gia_in_uso", "nessuno_snapshot" (never modified, not
    touched) or "non_trovato"."""
    if versione not in ("base", "precedente"):
        return {"errore": 'The version must be one of "base" and "precedente".'}
    risposta = rest.post(
        "seo/ripristina",
        json={"ids": prodotto_ids, "versione": versione},
        timeout=30,
    )
    risposta.raise_for_status()
    return risposta.json()


def _host(indirizzo: str) -> str:
    """The site without scheme, leading "www." and path (a stable key to compare them)."""
    host = urlsplit(indirizzo if "//" in indirizzo else f"//{indirizzo}").netloc.lower()
    return host.removeprefix("www.")


def riepilogo_analisi_per_plugin(report: dict, url: str = "") -> dict | None:
    """From the report of analizza_seo_sito / analizza_pagine_salvate, only what
    the plugin keeps: scores per area with the evidence for each criterion. None of
    the pages' texts is sent. `url` is the address the user gave to analyze
    (the plugin needs it to offer it again to the assistant). None if the
    report has no evaluation (error, or no measurable area)."""
    valutazione = report.get("valutazione")
    if not valutazione or not valutazione.get("aree") or not report.get("sito"):
        return None
    host = _host(report["sito"])
    return {
        "sito": host,
        "url": url,
        "proprio": host == _host(os.environ.get("WP_SITE_URL", "")),
        "perimetro": report.get("perimetro") or "",
        "data": report.get("data", ""),
        "metodo": report.get("metodo", ""),
        "pagine": valutazione.get("pagine_valutate", 0),
        "punteggio": valutazione.get("punteggio"),
        "aree": valutazione["aree"],
    }


def salva_analisi_nel_plugin(report: dict, url: str = "") -> dict:
    """Send the plugin the summary of an analysis, so it appears in the SEO tab of
    wp-admin. Never blocking: if the site configuration is missing, if the user
    turned it off (SEO_ANALISI_SALVA_NEL_PLUGIN=0) or if the plugin does not
    answer, the analysis stays valid and here we only say why it was not saved."""
    if os.environ.get("SEO_ANALISI_SALVA_NEL_PLUGIN", "1") == "0":
        return {"salvata": False, "motivo": "turned off (SEO_ANALISI_SALVA_NEL_PLUGIN=0)"}
    if not all(os.environ.get(v) for v in ("WP_SITE_URL", "WP_APP_USER", "WP_APP_PASSWORD")):
        return {"salvata": False, "motivo": "WordPress site not configured"}
    riepilogo = riepilogo_analisi_per_plugin(report, url)
    if riepilogo is None:
        return {"salvata": False, "motivo": "the report has no evaluation to save"}
    try:
        risposta = rest.post(
            "concorrenti",
            json=riepilogo,
            timeout=15,
        )
        risposta.raise_for_status()
    except requests.RequestException as errore:
        return {"salvata": False, "motivo": f"the plugin did not accept the analysis: {errore}"}
    return {"salvata": True, "sito": riepilogo["sito"], "proprio": riepilogo["proprio"]}


def rimuovi_analisi_dal_plugin(sito: str) -> dict:
    """Remove a site's analysis (with its history) from the plugin's SEO tab.
    It never blocks: if the plugin does not answer it says so in the outcome."""
    if not all(os.environ.get(v) for v in ("WP_SITE_URL", "WP_APP_USER", "WP_APP_PASSWORD")):
        return {"rimossa": False, "motivo": "WordPress site not configured"}
    host = _host(sito)
    try:
        risposta = rest.delete(
            "concorrenti",
            params={"sito": host},
            timeout=15,
        )
        risposta.raise_for_status()
    except requests.RequestException as errore:
        return {"rimossa": False, "motivo": f"the plugin did not answer: {errore}"}
    if not risposta.json().get("eliminata"):
        return {"rimossa": False, "motivo": f"{host} was not in the plugin's list"}
    return {"rimossa": True, "sito": host}


def valida_contenuto_seo(descrizione: str, parola_chiave_focus: str) -> list[str]:
    """On-page checks on the same criteria used by Yoast: focus phrase
    density, presence in the H2/H3 subheadings, presence of at least one internal
    link. Read-only: it changes nothing, it returns the warnings to
    fix (empty list if all is fine).
    """
    avvisi = []
    testo = descrizione.lower()
    frase = parola_chiave_focus.lower().strip()

    occorrenze = testo.count(frase) if frase else 0
    if occorrenze < 2:
        avvisi.append(
            f"Focus phrase '{parola_chiave_focus}' appears only {occorrenze} time(s) in the "
            "text: add at least one more natural mention (minimum 2 for Yoast)."
        )

    sottotitoli = re.findall(r"<h[23][^>]*>(.*?)</h[23]>", descrizione, re.IGNORECASE | re.DOTALL)
    if frase and not any(frase in s.lower() for s in sottotitoli):
        avvisi.append(
            f"No H2/H3 subheading contains the focus phrase '{parola_chiave_focus}': "
            "add it to at least one H2/H3 (e.g. '<Focus Phrase>: complete product details')."
        )

    if "<a href=" not in testo:
        avvisi.append(
            "No internal link in the description: add at least one link to a related "
            "product or to the category page (e.g. /prodotto/<slug>/ or "
            "/categoria-prodotto/<slug>/)."
        )

    return avvisi
