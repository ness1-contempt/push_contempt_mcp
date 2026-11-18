"""Language of the texts the server writes for people to read outside the chat.

Most of what the server returns is read by the AI assistant, which answers the user in
their own language, so it is in English. Some texts, though, end up shown as they are in
the plugin's wp-admin pages (the competitor scorecard: criteria, evidence, caps): those
follow `PUSH_CONTEMPT_LANG` ("en", the default, or "it").

`tr("template with {name}", name=...)` returns the template in the chosen language,
filled in. A template missing from the catalogue stays in English.
"""

import os

from dotenv import load_dotenv

load_dotenv()

LINGUE = ("en", "it")


def lingua() -> str:
    """The configured language: "it" or "en" (default; anything unknown is "en")."""
    valore = os.environ.get("PUSH_CONTEMPT_LANG", "en").strip().lower()[:2]
    return valore if valore in LINGUE else "en"


def tr(modello: str, **valori) -> str:
    """`modello` (English) in the configured language, with `valori` filled in."""
    if lingua() == "it":
        modello = CATALOGO_IT.get(modello, modello)
    return modello.format(**valori) if valori else modello


# English template -> Italian template. The Italian texts are the ones the server
# produced before the English translation, so Italian users see exactly what they saw.
CATALOGO_IT = {
    # competitor_seo
    "page {percorso}": "pagina {percorso}",
    # seo_scorecard: overall meaning
    "Almost no SEO structure: not a model.": "Struttura SEO quasi assente: non e' un modello.",
    "Very lacking: little or nothing to learn.": "Molto carente: poco o nulla da imparare.",
    "Lacking: few elements in order.": "Carente: pochi elementi in regola.",
    "Weak: quite a few important gaps.": "Debole: parecchie lacune importanti.",
    "Insufficient: half of the things measured do not work.": (
        "Insufficiente: meta' delle cose misurate non funziona."
    ),
    "Fair: basics in place, with evident gaps.": "Discreta: base presente, con lacune evidenti.",
    "Good: most things are in order.": "Buona: la maggior parte delle cose e' in regola.",
    "Very good: few gaps.": "Molto buona: poche lacune.",
    "Excellent: well-kept structure, minor gaps.": "Ottima: struttura curata, lacune minori.",
    "Outstanding: a model on almost all the points measured.": (
        "Eccellente: modello su quasi tutti i punti misurati."
    ),
    "Evaluation of the structure only, on a sample of pages: it does not measure "
    "ranking, authority, speed or quality of the texts.": (
        "Valutazione della sola struttura, su un campione di pagine: non misura "
        "posizionamento, autorevolezza, velocita' ne' qualita' dei testi."
    ),
    "Sample too small for an overall score: {n} pages, {motivo}.": (
        "Campione troppo piccolo per un punteggio complessivo: {n} pagine, {motivo}."
    ),
    "no product or category page": "nessuna scheda prodotto o categoria",
    "at least 5 are needed": "ne servono almeno 5",
    "low": "bassa",
    "adequate": "adeguata",
    # seo_scorecard: areas and caps
    "Not measurable with the data collected.": "Non misurabile con i dati raccolti.",
    "lowers the score from {media} to {massimo}": "abbassa il voto da {media} a {massimo}",
    "no effect: the score was already within the limit": (
        "nessun effetto: il voto era gia' dentro il limite"
    ),
    # titles
    "titles present": "titoli presenti",
    "no page has a title": "nessuna pagina ha un titolo",
    "suitable length": "lunghezza adatta",
    "titles of {minimo}-{massimo} characters: {x} out of {n}": (
        "titoli fra {minimo} e {massimo} caratteri: {x} su {n}"
    ),
    "titles different from each other": "titoli diversi fra loro",
    "distinct titles: {x} out of {n}": "titoli distinti: {x} su {n}",
    "consistent brand in the title": "marchio coerente nel titolo",
    "{x} titles out of {n} end with the same segment": (
        "{x} titoli su {n} finiscono con lo stesso segmento"
    ),
    # meta descriptions
    "pasted product sheet": "scheda incollata",
    "fixed phrase": "frase fissa",
    "title only": "solo il titolo",
    "title plus generic phrase": "titolo piu' frase generica",
    "{n} present": "{n} presenti",
    "useful meta description": "meta description utile",
    "meta descriptions with own text: {x} out of {n} ({dettaglio}; "
    "the formula is worth {formula})": (
        "meta description con testo proprio: {x} su {n} ({dettaglio}; la formula vale {formula})"
    ),
    " (weight reduced to {peso}: few metas to measure)": (
        " (peso ridotto a {peso}: poche meta da misurare)"
    ),
    "metas of {minimo}-{massimo} characters: {x} out of {n}{nota}": (
        "meta fra {minimo} e {massimo} caratteri: {x} su {n}{nota}"
    ),
    "different from page to page": "diversa da pagina a pagina",
    "distinct meta descriptions: {x} out of {n}{nota}": (
        "meta description distinte: {x} su {n}{nota}"
    ),
    "{tipo}: none": "{tipo}: nessuna",
    # headings
    "a single H1 per page": "un solo H1 per pagina",
    "pages with a single H1: {uno} out of {n}; several identical H1s: {uguali}; "
    "several different H1s: {diversi}; no H1: {nessuno}": (
        "pagine con un solo H1: {uno} su {n}; piu' H1 uguali: {uguali}; "
        "piu' H1 diversi: {diversi}; nessun H1: {nessuno}"
    ),
    "content subheadings": "sottotitoli di contenuto",
    "categories and products with a content H2: {x} out of {n}": (
        "categorie e prodotti con almeno un H2 di contenuto: {x} su {n}"
    ),
    "H3 without H2 on over {quota}% of the pages (skip in the heading hierarchy)": (
        "H3 senza H2 su oltre il {quota}% delle pagine (salto nella gerarchia delle intestazioni)"
    ),
    "pages with H3 but no H2: {x} out of {n}": "pagine con H3 ma senza H2: {x} su {n}",
    # structured data
    "product sheet (Product)": "scheda prodotto (Product)",
    "products with Product: {x} out of {n}": "prodotti con Product: {x} su {n}",
    "price and availability (Offer)": "prezzo e disponibilita' (Offer)",
    "products with Offer: {x} out of {n}": "prodotti con Offer: {x} su {n}",
    "customer ratings": "valutazioni dei clienti",
    "products with ratings: {x} out of {n}": "prodotti con valutazioni: {x} su {n}",
    "navigation path (BreadcrumbList)": "percorso di navigazione (BreadcrumbList)",
    "inner pages with BreadcrumbList: {x} out of {n}": (
        "pagine interne con BreadcrumbList: {x} su {n}"
    ),
    "structured data of the categories": "dati strutturati delle categorie",
    "categories with CollectionPage or ItemList: {x} out of {n}": (
        "categorie con CollectionPage o ItemList: {x} su {n}"
    ),
    "site identity (Organization/WebSite)": "identita' del sito (Organization/WebSite)",
    "home pages with organization data: {x} out of {n}": (
        "home con dati dell'organizzazione: {x} su {n}"
    ),
    # content
    "descriptions with a good amount of text": "descrizioni con una buona quantita' di testo",
    "average own words: {media} (full from {pieno})": (
        "parole proprie medie: {media} (pieno da {pieno})"
    ),
    "organized or rich product sheet": "scheda organizzata o ricca",
    "products with {righe}+ 'label: value' lines, a table or {parole}+ own words: {x} out of {n}": (
        "prodotti con {righe}+ righe 'etichetta: valore', una tabella o {parole}+ parole "
        "proprie: {x} su {n}"
    ),
    "description in the structured data": "descrizione nei dati strutturati",
    "products with a description in Product: {x} out of {n}": (
        "prodotti con descrizione in Product: {x} su {n}"
    ),
    "images with alternative text": "immagini con testo alternativo",
    "images without ALT: {x} out of {n}": "immagini senza ALT: {x} su {n}",
    "over {quota}%: max {voto}": "oltre il {quota}%: max {voto}",
    "images without ALT, in steps ({scaglioni})": "immagini senza ALT, per scaglioni ({scaglioni})",
    "images without ALT: {x} out of {n} ({quota}%)": "immagini senza ALT: {x} su {n} ({quota}%)",
    # technical
    "the site uses HTTPS": "il sito usa HTTPS",
    "the site does not use HTTPS": "il sito non usa HTTPS",
    "sitemap found": "sitemap trovata",
    "no sitemap found": "nessuna sitemap trovata",
    "canonical address": "indirizzo canonico",
    "pages with canonical: {x} out of {n}": "pagine con canonical: {x} su {n}",
    "declared language": "lingua dichiarata",
    "pages with a declared language: {x} out of {n}": "pagine con lingua dichiarata: {x} su {n}",
    "indexable pages": "pagine indicizzabili",
    "pages without noindex: {x} out of {n}": "pagine senza noindex: {x} su {n}",
    "social previews (Open Graph)": "anteprime social (Open Graph)",
    "pages with Open Graph: {x} out of {n}": "pagine con Open Graph: {x} su {n}",
}
