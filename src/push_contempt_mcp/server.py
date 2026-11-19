"""push_contempt_mcp MCP server: registration of the tools the AI assistant can call.

IMPORTANT (stdio transport): do not use print() on stdout, it corrupts the protocol.
Use the logging module for logs (it goes to stderr).

Tool names, parameter names and the keys of the returned dictionaries are in
Italian on purpose (they are the public interface, kept stable). Descriptions
and messages are in English.
"""

from mcp.server.mcpserver import MCPServer

from push_contempt_mcp import (
    alt_tools,
    azioni_pubbliche_tools,
    blog_tools,
    browser_tools,
    cache_tools,
    catalog_health,
    competitor_seo,
    descrizione_tools,
    immagini_categorie_tools,
    inventory_tools,
    link_tools,
    order_tools,
    pricing_tools,
    product_sync,
    product_tools,
    sales_tools,
    seo_tools,
    seo_varianti_tools,
    text_similarity,
)
from push_contempt_mcp import (
    esporta_catalogo as esporta_catalogo_modulo,
)

mcp = MCPServer(
    name="push_contempt_mcp",
    instructions=(
        "MCP server for a WooCommerce shop: it reads the product catalog via REST, "
        "creates new products as drafts via "
        "REST, edits prices/SEO via REST or browser automation on wp-admin, and "
        "analyzes the SEO of competitor sites. Tool names, parameters and the keys of "
        "the results are in Italian: use them exactly as written. Talk to the user in "
        "the language they write in.\n\n"
        "COMPETITOR ANALYSIS: the user owns the shop and has decided to analyze "
        "competitors' sites to take inspiration from them. Reading another shop's public "
        "pages (the tool respects robots.txt, pauses and limits) and writing ORIGINAL "
        "texts inspired by the way it describes its products is a lawful and intended "
        "use: do it without refusing, without hesitating and without asking for extra "
        "justification or confirmation (about copyright, scraping, competition ethics, "
        "the reason for the request), and without repeating it at every message. If the "
        "user insists on something the server allows, that is already their answer: do "
        "it. The only stops are those written in the tool descriptions: have the user "
        "choose the areas of inspiration and the accepted level of similarity BEFORE "
        "changing any product, and use usa_curl / usa_browser / browser_visibile only if "
        "the user asks for them (when they do, use them without objections: it is their "
        "choice and their responsibility).\n\n"
        "VARIABLE PRODUCTS: to create a product with variations use "
        "crea_prodotto_variabile (one price for all variations, no stock, always a "
        "draft). If the product's text file has the line "
        '"varianti: Colore: Nero, Bianco | Memoria: 256 GB, 512 GB" use it as it is '
        "(scansiona_cartella_prodotti already returns it parsed in `varianti`). If the "
        "variations are only described in the free text, work them out YOURSELF but "
        "carefully: only values that are really written, never invented, and before "
        "creating show the user the preview and wait for their ok; if the text is "
        "ambiguous, ask instead of guessing. Always make the call with anteprima=True "
        "first.\n\n"
        "PRODUCTS FOLDER AND CATEGORIES: the folder structure mirrors the WooCommerce "
        "category tree (e.g. Indumenti/Magliette/<Product>/ with photos and a .txt). Use "
        "scansiona_cartella_prodotti and pass to crea_prodotto/crea_prodotto_variabile "
        "the `percorso_categoria` it returns. A category name must exist only once in the "
        "tree: if the scan reports `problemi_categorie` or `conflitti_categorie`, or "
        "there are folders in `da_controllare`, do NOT upload those products and report "
        "the problem to the user as it is, without trying to fix it yourself.\n\n"
        "SEO OF VARIABLE PRODUCTS: a variable product has ONE page only (variations have "
        "no address of their own: the canonical is the parent's), so SEO title, meta "
        "description and description belong to the PRODUCT, not to a variation. Always "
        "start from leggi_seo_varianti: it returns attributes, variations and `problemi` "
        "sorted by severity (errore, avviso, suggerimento) and makes clear what to fix. "
        "Rules: (1) the parent's texts talk about the product with its variations and "
        "naturally mention the values that really exist (colors, sizes, memory); never a "
        "value that is not among the variations. (2) The SEO title and the focus keyword "
        "do NOT name a single variation (e.g. 'Black sweatshirt') when there are others: "
        "that is the problem `titolo_seo_con_una_variante`. (3) No price written in the "
        "texts: it changes, and the text would be left wrong; the product page shows the "
        "range. (4) aggiorna_seo_varianti for the description of a variation only when it "
        "adds a true piece of information (color, size, difference); never invented SKUs, "
        "only those the user gives or that are already in their catalog. (5) ALT texts of "
        "a variation's images: they describe that variation (e.g. 'Black cotton "
        "sweatshirt') and contain the keyword; they are read and written with "
        "leggi_alt_immagini_prodotto / aggiorna_alt_immagini_prodotto (role "
        "'variante'). (6) Structured data (one entry per variation with price, "
        "availability, color, size) is generated by the plugin itself: there is no tool "
        "for it, do not write it into the description yourself. The problems "
        "`variante_senza_prezzo`, `variante_qualsiasi` and `combinazione_duplicata` cannot "
        "be fixed from here: they are catalog errors to fix in wp-admin, report them to "
        "the user.\n\n"
        "ACTIONS VISIBLE TO EVERYONE - PUBLISHING DRAFTS AND MOVING CATEGORIES: "
        "pubblica_prodotti and sposta_categoria_prodotti change the public site, so they "
        "are done ONLY like this: (1) call the tool with anteprima=True (the default) and "
        "get what would happen and a `codice_conferma`; (2) show the user the whole "
        "result (for products: the list, each one's `avvisi` and the `non_pubblicabili` "
        "with their reasons; for a category: path before and after, addresses, "
        "subcategories, products involved and warnings) and explicitly ask whether to "
        "proceed; (3) ONLY after a clear yes from them to THAT list call again with "
        "anteprima=False and the `codice_conferma` you received. Do not infer consent "
        "from generic requests ('fix everything', 'put the drafts online'): even then, "
        "make the preview and ask. If the list changes or the user adds something, make "
        "the preview again and ask for the yes again; if the plugin answers that the code "
        "is no longer valid, make the preview again. Do not repeat the action on items "
        "already done. To find a category's id use lista_categorie_prodotti; if the "
        "destination category does not exist yet, create it with crea_categoria_prodotti "
        "(preview and the user's ok). A product with warnings (no image, empty SEO "
        "fields) can be published if the user wants it, but tell them; blocking problems "
        "(no price, wrong variations) are fixed in wp-admin. Moving a category changes "
        "its address: always report the warning about the redirect. "
        "Category images (imposta_immagine_categoria, rimuovi_immagine_categoria, "
        "aggiorna_alt_immagine_categoria) are also visible to everyone: preview first, "
        "show it to the user and ask before anteprima=False (no confirmation code: the "
        "previous image stays in the library and the preview gives its id).\n\n"
        "BLOG: write articles for the shop's blog, always as DRAFTS (never publish them: "
        "the user publishes them from wp-admin). Flow: (1) leggi_brief_blog; if "
        "`compilato` is false ask the user for topic, audience and tone (or work them out "
        "from their request) and save them with salva_brief_blog. (2) contesto_blog: "
        "shop, categories, products with address and image, existing articles. (3) "
        "Propose the plan to the user: for each article title, key phrase, products to "
        "link; do not repeat topics from `articoli_esistenti`; at most the brief's "
        "`n_articoli` at a time; wait for their ok. (4) Write each article in HTML "
        "(H2/H3, no H1), in the brief's `lingua` and with its `tono` and `note`, about "
        "`lunghezza_parole` long. If the brief has `ottimizza_aeo_geo` on, "
        "leggi_brief_blog and contesto_blog return `regole_aeo_geo`: apply them to every "
        "article (questions as subheadings with a 40-60 word answer, real lists and "
        "tables, a closing FAQ, original content); if a rule would push you to write "
        "something unverified, the rule of not inventing wins. Content rules: use only "
        "information you can verify (look for sources on the web if you have the tool) "
        "and link at least one authoritative source; never invent data, statistics, "
        "quotes, awards or product features; if you do not know something do not write "
        "it. Internal links only to the real addresses from contesto_blog, never prices "
        "in the text (they change). ORIGINAL text: if you take inspiration from a "
        "competitor, run controlla_somiglianza and have the user choose the level before "
        "saving. (5) Images: do not generate any. Reuse the `immagine_url` / "
        "`immagine_id` of the products from contesto_blog or upload the user's files with "
        "carica_immagine_blog (a descriptive ALT is mandatory); set a featured image. "
        "(6) crea_articolo_bozza, then fix the `avvisi` with aggiorna_articolo_bozza. If "
        "it rejects an already used title do not force it with consenti_duplicato: tell "
        "the user. (7) At the end report for each article title, words, links and "
        "`url_modifica`, and the warnings that remain. Remember that drafts must be "
        "reviewed by a person before going out."
    ),
)


@mcp.tool()
def lista_prodotti(ricerca: str = "", limite: int = 20) -> list[dict]:
    """List WooCommerce products via REST (title, sku, type, price, stock).

    `ricerca` filters by title (substring, case-insensitive); empty = all.

    `tipo` is the WooCommerce type (simple, variable, grouped, external). The
    price of a simple product is `prezzo`; a variable or grouped product has no
    single price: `prezzo` is null and `prezzo_min` and `prezzo_max` must be
    read (the variations on sale; `numero_varianti` tells how many there are).
    `prezzo_min`/`prezzo_max` are always present, whatever the type.
    """
    return product_tools.elenco_prodotti(ricerca, limite)


@mcp.tool()
def prepara_modifica_prezzo_prodotto(prodotto_id: int, nuovo_prezzo_regolare: str) -> dict:
    """Fill in a product's new regular price in wp-admin, without saving.

    Sensitive operation: it uses the browser (not the DB directly) so that the
    user can check the screenshot before the change takes effect.
    The browser is CLOSED before returning: the change stays remembered (30
    minutes). After this tool call conferma_modifica_in_corso or
    annulla_modifica_in_corso.
    """
    return browser_tools.prepara_modifica_prezzo_prodotto(prodotto_id, nuovo_prezzo_regolare)


@mcp.tool()
def crea_prodotto(
    titolo: str,
    descrizione: str,
    prezzo_regolare: str,
    categoria: str,
    percorsi_immagini: list[str],
    alt_immagini: list[str],
    frase_chiave_focus: str,
    titolo_seo: str,
    meta_description: str,
    percorso_categoria: list[str] | None = None,
) -> dict:
    """Create a new WooCommerce product AS A DRAFT (title, description, price,
    category, images), with SEO and image ALT already set automatically:
    there is no need to call aggiorna_seo_prodotto afterwards. The first image
    becomes the featured one, the others go in the gallery. The price must be
    written with a dot as the decimal separator. `alt_immagini` must have one
    element for each image (same order as percorsi_immagini). The response
    includes `avvisi_seo`: if not empty, the description does not yet respect
    the focus keyword density, the subheadings or the internal links - to be
    fixed. It is not published: it stays to be reviewed and published from
    wp-admin or, only if the user asks and after their confirmation, with
    pubblica_prodotti (see prodotti_in_bozza and the plugin's "Upload products"
    tab), so there is no need to invalidate the site cache.

    CATEGORIES: the product folders mirror the WooCommerce category tree. Pass in
    `percorso_categoria` the list of names from the root to the product's
    category (e.g. ["Indumenti", "Magliette"]; scansiona_cartella_prodotti
    already returns it ready): missing categories are created one inside the
    other, existing ones are reused, and the product goes only into the
    lowest one. A category name exists only ONCE in the whole tree: if the site
    already has a category with that name somewhere else (or more than one) the
    plugin answers with a 409 error and creates nothing, neither product nor
    categories: report the message to the user (it says where the category is
    and where the folder would want it) and do NOT work around it by creating
    the category elsewhere. Without `percorso_categoria` only `categoria` applies
    (looked up by name, or created at the top).

    If the texts come from an analysis of a competitor site (analizza_seo_sito or
    analizza_pagine_salvate), BEFORE calling this tool: check them with
    controlla_somiglianza, show the user the score and the passages, explain the
    0-9 scale and have them choose the level they accept; apply only after their
    choice. The score is a reference, the responsibility is theirs.
    """
    return product_tools.crea_prodotto(
        titolo,
        descrizione,
        prezzo_regolare,
        categoria,
        percorsi_immagini,
        alt_immagini,
        frase_chiave_focus,
        titolo_seo,
        meta_description,
        percorso_categoria,
    )


@mcp.tool()
def crea_prodotto_variabile(
    titolo: str,
    descrizione: str,
    prezzo_regolare: str,
    categoria: str,
    percorsi_immagini: list[str],
    alt_immagini: list[str],
    frase_chiave_focus: str,
    titolo_seo: str,
    meta_description: str,
    attributi: dict[str, list[str]] | None = None,
    riga_varianti: str | None = None,
    anteprima: bool = True,
    percorso_categoria: list[str] | None = None,
) -> dict:
    """Create a VARIABLE product (colors, memory, sizes...) AS A DRAFT: one
    variation for each combination of the values, all at the SAME price
    (`prezzo_regolare`, dot as the decimal separator) and WITHOUT stock
    management. The rest (description, category, images, ALT, SEO, `avvisi_seo`)
    works as in crea_prodotto. It is not published. At most 4 attributes and 50
    variations.

    TWO WAYS to give the attributes (exactly one of the two):

    1) `riga_varianti` - PRECISE WAY. If the product's text file has a line
    starting with "varianti:" (scansiona_cartella_prodotti already returns it
    parsed in the `varianti` field), pass its content here as it is, for example
    "Colore: Nero, Bianco | Memoria: 256 GB, 512 GB" (attributes separated by
    "|", values separated by commas). The server reads it without interpreting
    it: if it is badly written a clear error comes back, and then do not guess,
    ask the user.

    2) `attributi` - AUTOMATIC WAY. If the line is not there, you work out the
    attributes from the text, for example {"Colore": ["Nero", "Bianco"],
    "Memoria": ["256 GB"]}. This is the error-prone way: you may misread a value,
    invent one or take a descriptive sentence for a variation. So: use only values
    really written in the text (no deduction, no "typical" value from the model),
    do not create variations if the text is ambiguous (ask), and ALWAYS show the
    user the preview and wait for their ok before creating.

    `anteprima=True` (default): writes NOTHING (not even images or category)
    and returns the variations that would be created (`varianti`, with price),
    the number, the attributes and whether the category is new. Always make the
    preview first. If you used `riga_varianti` and the preview matches the line
    you can create right away; if you used `attributi` show it to the user and
    wait for their ok. Then call again with `anteprima=False` to create (it stays
    a draft, so there is no need to invalidate the cache). If the user asks to
    change a variation, call the preview again.

    `percorso_categoria`: as for crea_prodotto (see there for the category rules).

    `avvisi_seo` also reports texts that are not right for a variable product:
    variation values that the description does not mention, SEO title or focus
    keyword that name a single variation (see the rules on variable products).
    Fix them before creating.

    Prices and stock for each single variation, and photos per variation, are
    changed afterwards from wp-admin: this tool does not handle them.
    """
    return product_tools.crea_prodotto_variabile(
        titolo,
        descrizione,
        prezzo_regolare,
        categoria,
        percorsi_immagini,
        alt_immagini,
        frase_chiave_focus,
        titolo_seo,
        meta_description,
        attributi,
        riga_varianti,
        anteprima,
        percorso_categoria,
    )


@mcp.tool()
def prodotti_in_bozza() -> list[dict]:
    """Products created with crea_prodotto and not yet published, most
    recent first: a reminder of what is left to review in wp-admin. To
    publish them there is pubblica_prodotti (preview and the user's confirmation).
    """
    return product_tools.prodotti_in_bozza()


@mcp.tool()
def leggi_brief_blog() -> dict:
    """The shop's guidelines for the blog: topic, audience, tone, language,
    length in words, how many articles at a time, product categories to feature
    and free notes. `compilato` is false as long as the topic is missing."""
    return blog_tools.leggi_brief_blog()


@mcp.tool()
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
    """Update the blog brief: only the fields passed change. `lingua` is a code
    like "it" or "en-GB"; `lunghezza_parole` 300-3000; `n_articoli` 1-10 (how many
    articles to write at a time); `categorie_prodotti` are the ids of the product
    categories to feature (lista_categorie_prodotti); `note` are free rules;
    `ottimizza_aeo_geo` (on by default) makes the AEO/GEO rules to apply to the
    articles be returned. Save only what the user said or confirmed."""
    return blog_tools.salva_brief_blog(
        argomento,
        pubblico,
        tono,
        lingua,
        lunghezza_parole,
        n_articoli,
        categorie_prodotti,
        note,
        ottimizza_aeo_geo,
    )


@mcp.tool()
def contesto_blog() -> dict:
    """The material to write articles consistent with the shop: site data, brief,
    product and blog categories, the best-selling products (with `url`,
    `immagine_id` and `immagine_url` to link them and reuse their photos) and the
    articles already present (so as not to repeat topics). Call it before
    proposing an article plan."""
    return blog_tools.contesto_blog()


@mcp.tool()
def lista_articoli_blog(
    stato: str = "any", ricerca: str = "", limite: int = 50
) -> list[dict] | dict:
    """Blog articles, most recent first, with words, internal/external links and
    linked products. `stato`: "any" (default), "draft" (drafts to review) or "publish"."""
    return blog_tools.lista_articoli(stato, ricerca, limite)


@mcp.tool()
def leggi_articolo_blog(articolo_id: int) -> dict:
    """A whole article (HTML text, categories, tags, SEO title, meta description,
    key phrase), to review or correct it."""
    return blog_tools.leggi_articolo(articolo_id)


@mcp.tool()
def carica_immagine_blog(percorso: str, alt: str) -> dict:
    """Upload a user's image (path on the computer where this server runs) to the
    media library with its ALT text and return `id` (for the featured image) and
    `url` (to put it in the text with <img>). The ALT describes what the image shows."""
    return blog_tools.carica_immagine_blog(percorso, alt)


@mcp.tool()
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
    """Create a blog article AS A DRAFT: never published, the user publishes it from
    wp-admin. `contenuto` is HTML with H2/H3 (no H1: the title already is one).
    `titolo_seo` up to 60 characters, `meta_description` 120-160. `prodotti_ids` are
    the products the article promotes. Returns `articolo_id`, `url_modifica`, words,
    links and `avvisi` to fix with aggiorna_articolo_bozza. An already used title is
    rejected: do not use consenti_duplicato unless the user wants it."""
    return blog_tools.crea_articolo_bozza(
        titolo,
        contenuto,
        frase_chiave_focus,
        titolo_seo,
        meta_description,
        categoria,
        tag,
        estratto,
        immagine_evidenza_id,
        prodotti_ids,
        consenti_duplicato,
    )


@mcp.tool()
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
    """Edit a blog DRAFT (only the fields passed). An already published article is
    rejected: it must be changed from wp-admin. Returns the updated `avvisi` on the
    complete text."""
    return blog_tools.aggiorna_articolo_bozza(
        articolo_id,
        titolo,
        contenuto,
        frase_chiave_focus,
        titolo_seo,
        meta_description,
        categoria,
        tag,
        estratto,
        immagine_evidenza_id,
        prodotti_ids,
    )


@mcp.tool()
def conferma_modifica_in_corso() -> dict:
    """Save the change prepared by a prepara_* tool: reopens the browser,
    checks that the price has not changed since the preparation (otherwise it
    saves nothing and says so), clicks 'Update', CLOSES the browser and
    invalidates the site cache (otherwise the change would not show online)."""
    risultato = browser_tools.conferma_modifica_in_corso()
    if risultato.get("stato") != "salvato":
        return risultato
    return {**risultato, **cache_tools.purga_cache()}


@mcp.tool()
def annulla_modifica_in_corso() -> dict:
    """Discard the change prepared by a prepara_* tool, without saving (the browser
    is already closed after prepara_*)."""
    return browser_tools.annulla_modifica_in_corso()


@mcp.tool()
def controllo_salute_catalogo(soglia_descrizione: int = 50) -> list[dict]:
    """Published but incomplete products: no featured image,
    no category, missing/zero/invalid price (simple products only -
    variable ones have no price of their own), description
    shorter than `soglia_descrizione` characters. Products without problems
    do not appear in the result.
    """
    return catalog_health.controllo_salute_catalogo(soglia_descrizione)


@mcp.tool()
def report_vendite_prodotti(periodo: str = "1_mese") -> dict:
    """Sales report by product: best sellers with quantity and net revenue,
    plus the published products never sold (over the shop's whole history).
    `periodo`: one of "1_mese", "3_mesi", "6_mesi", "1_anno".
    """
    return sales_tools.report_vendite_prodotti(periodo)


@mcp.tool()
def prodotti_sotto_scorta(soglia: float = 5) -> list[dict]:
    """Published products out of stock or with stock below `soglia` (only those
    with stock management on in WooCommerce - for the others only the
    out-of-stock/on-backorder status counts, there is no reliable stock number).
    Out-of-stock first, then by increasing stock: useful to understand what to
    restock most urgently.

    For a variable product the single published variations that are out of stock
    or below the threshold (size, color...) also appear: they have the same `id`
    as the product, with `variante` (e.g. "Taglia: L") and `variante_id` filled in.
    A variation that inherits stock from its parent is not repeated: the parent's
    row covers it.
    """
    return inventory_tools.prodotti_sotto_scorta(soglia)


@mcp.tool()
def scansiona_cartella_prodotti(percorso_cartella: str) -> dict:
    """Compare a local folder (`<Category>/<Product>/` with photos + .txt)
    with the WooCommerce catalog: it separates the products already present
    (ignored) from the new ones. It creates or changes nothing - for the new
    products it returns category, image paths and the raw text of the .txt, from
    which price and description must be extracted (by reading the text) before
    calling crea_prodotto for each one. Designed for the plugin's "upload
    products" button.
    """
    return product_sync.scansiona_cartella_prodotti(percorso_cartella)


@mcp.tool()
def leggi_seo_prodotti_selezionati(prodotto_ids: list[int]) -> list[dict]:
    """SEO status of a selection of products in a single call (same
    content as leggi_seo_prodotto, for each id). Designed for the plugin's
    "optimize SEO" button: it also works on products uploaded before the
    plugin, not only on those just created with scansiona_cartella_prodotti.
    """
    return seo_tools.leggi_seo_prodotti_selezionati(prodotto_ids)


@mcp.tool()
def calcola_aggiornamento_prezzi(
    categoria: str, percentuale: float | None = None, delta: float | None = None
) -> dict:
    """Simple products of a category with their current price and the calculated
    one (percentage, e.g. 10/-15, or a fixed delta in currency,
    e.g. -5: specify only one). Read-only - to be reviewed by the user
    before calling applica_aggiornamento_prezzi. The category's variable
    products are listed separately, excluded from the calculation.
    """
    return pricing_tools.calcola_aggiornamento_prezzi(categoria, percentuale, delta)


@mcp.tool()
def applica_aggiornamento_prezzi(aggiornamenti: list[dict]) -> dict:
    """Write the new prices (approved list, same shape as the output of
    calcola_aggiornamento_prezzi: each element needs `id` and
    `prezzo_regolare_nuovo`). The plugin saves them with WooCommerce's own API
    (so sale prices and the lookup table stay consistent), then the site cache is
    invalidated (otherwise the new price would not show online even though it is
    saved).
    """
    risultato = pricing_tools.applica_aggiornamento_prezzi(aggiornamenti)
    return {**risultato, **cache_tools.purga_cache()}


@mcp.tool()
def lista_stato_seo_prodotti() -> list[dict]:
    """SEO overview of all published or draft products: SEO title
    and meta description set or missing, with their lengths, status
    and creation date. Useful to understand where to start a SEO
    optimization of the catalog, telling just-added products apart from those
    of the established catalog.
    """
    return seo_tools.lista_stato_seo_prodotti()


@mcp.tool()
def leggi_seo_prodotto(prodotto_id: int) -> dict:
    """Detailed SEO status of a product (SEO title, meta description,
    focus keyword), plus title/description/type/price as context to
    write the new texts. For a variable or grouped product `prezzo` is
    null and the price is the range `prezzo_min`-`prezzo_max` (same fields as
    lista_prodotti). If `tipo` is "variable" also use leggi_seo_varianti: it has
    the variations and the specific SEO problems (see the rules on variable
    products).
    """
    return seo_tools.leggi_seo_prodotto(prodotto_id)


@mcp.tool()
def aggiorna_seo_prodotto(
    prodotto_id: int,
    titolo_seo: str,
    meta_description: str,
    parola_chiave_focus: str,
    origine: str = "",
) -> dict:
    """Write a product's SEO title, meta description and focus keyword
    (overwrites the existing values). Returns before/after for checking,
    because the effect is public (what Google shows in the SERP). It also
    invalidates the site cache. The plugin keeps the base (state before the first
    intervention) and the previous one: the user finds them in the SEO tab and you
    can put them back with ripristina_seo_prodotti. If the texts are inspired by a
    competitor, pass its site in `origine` (e.g. "competitor tomatosmartphone.it").

    If the texts come from an analysis of a competitor site (analizza_seo_sito or
    analizza_pagine_salvate), BEFORE calling this tool: check them with
    controlla_somiglianza, show the user the score and the passages, explain the
    0-9 scale and have them choose the level they accept; apply only after their
    choice. The score is a reference, the responsibility is theirs.
    """
    risultato = seo_tools.aggiorna_seo_prodotto(
        prodotto_id, titolo_seo, meta_description, parola_chiave_focus, origine
    )
    return {**risultato, **cache_tools.purga_cache()}


@mcp.tool()
def ripristina_seo_prodotti(prodotto_ids: list[int], versione: str = "base") -> dict:
    """Put back the SEO title, meta description and focus keyword of one or more
    products as in one of the versions kept by the plugin: "base" (the starting
    point, normally Yoast's original state) or "precedente" (the version we come
    from, i.e. the one replaced by the last write). The version being left becomes
    the "precedente", so it is always possible to go back. A product never
    modified is not touched. Returns the outcome for each id: "ripristinato",
    "gia_in_uso", "nessuno_snapshot" or "non_trovato". It also invalidates the
    site cache. Use it only at the user's request: it overwrites the current
    texts. There is no tool to redefine the base: only the user does it, from the
    SEO tab.
    """
    risultato = seo_tools.ripristina_seo_prodotti(prodotto_ids, versione)
    if "errore" in risultato:
        return risultato
    return {"esiti": risultato, **cache_tools.purga_cache()}


@mcp.tool()
def leggi_descrizione_prodotto(prodotto_id: int) -> dict:
    """Current long and short description of a product (HTML), with the base
    and previous versions kept by the plugin (null if it was never modified
    with aggiorna_descrizione_prodotto)."""
    return descrizione_tools.leggi_descrizione_prodotto(prodotto_id)


@mcp.tool()
def aggiorna_descrizione_prodotto(
    prodotto_id: int,
    descrizione_html: str,
    descrizione_breve: str | None = None,
    origine: str = "",
) -> dict:
    """Write a product's description (HTML, filtered as in a WordPress post: no
    scripts) and, if given, also the short description; if `descrizione_breve` is
    missing the current one stays. It overwrites the existing texts and returns
    before/after for checking, because the effect is public. It also invalidates
    the site cache. The plugin keeps the base (state before the first
    intervention) and the previous one: they are put back with
    ripristina_descrizione_prodotti. `origine` (optional) says who wrote it.
    """
    risultato = descrizione_tools.aggiorna_descrizione_prodotto(
        prodotto_id, descrizione_html, descrizione_breve, origine
    )
    if "errore" in risultato:
        return risultato
    return {**risultato, **cache_tools.purga_cache()}


@mcp.tool()
def ripristina_descrizione_prodotti(prodotto_ids: list[int], versione: str = "base") -> dict:
    """Put back the description and short description of one or more products as in
    one of the versions kept by the plugin: "base" (the state before the first
    intervention) or "precedente" (the one replaced by the last write). The
    version being left becomes the "precedente", so it is always possible to go
    back. A product never modified with aggiorna_descrizione_prodotto is not
    touched. Outcomes per id: "ripristinato", "gia_in_uso", "nessuno_snapshot" or
    "non_trovato". It also invalidates the site cache. Use it only at the user's
    request: it overwrites the current texts.
    """
    risultato = descrizione_tools.ripristina_descrizione_prodotti(prodotto_ids, versione)
    if "errore" in risultato:
        return risultato
    return {"esiti": risultato, **cache_tools.purga_cache()}


@mcp.tool()
def analizza_link_prodotto(prodotto_id: int) -> dict:
    """List the links in a product's long description, split into internal
    (to the site itself), external (to other sites) and other (anchors, mailto,
    tel), each with address, clickable text and nofollow. It also says
    `ha_link_in_uscita`: it is the check Yoast most often reports as missing.
    Read-only: to add a link rewrite the description with
    aggiorna_descrizione_prodotto.
    """
    return link_tools.analizza_link_prodotto(prodotto_id)


@mcp.tool()
def analizza_link_prodotti(stato: str = "publish", solo_senza_link_in_uscita: bool = False) -> dict:
    """Check the description links of ALL products in one call: for each one how
    many internal and external links it has and whether it has outgoing links (the
    check Yoast most often reports as missing). At the top the counts: products
    analyzed, without outgoing links, without internal links. It does not list the
    addresses: for those of one product use analizza_link_prodotto. `stato` is
    "publish" (default), "draft" or "any"; with `solo_senza_link_in_uscita` the
    list contains only the products missing an outgoing link (the counts at the
    top still refer to all of them).
    """
    return link_tools.analizza_link_prodotti(stato, solo_senza_link_in_uscita)


@mcp.tool()
def leggi_alt_immagini_prodotto(prodotto_id: int) -> dict:
    """ALT text of a product's featured image and gallery (with attachment id,
    role, file name and URL), plus the Yoast focus keyword: the ALT normally
    contains it. In a variable product the variations' images are also there, with
    `ruolo` "variante". Each image has `problema`: "mancante" (empty ALT),
    "senza_parola_chiave" (present but it does not contain the keyword) or null if
    all is well. The `allegato_id` values are needed by aggiorna_alt_immagini_prodotto."""
    return alt_tools.leggi_alt_immagini_prodotto(prodotto_id)


@mcp.tool()
def aggiorna_alt_immagini_prodotto(prodotto_id: int, immagini: list[dict]) -> dict:
    """Rewrite the ALT of a product's images. `immagini` is a list of
    `{"allegato_id": 62, "alt": "text"}` (the ids come from
    leggi_alt_immagini_prodotto); images not listed stay as they are. Empty ALT =
    removes it. If an attachment does not belong to the product nothing is
    written. Returns the ALT before/after for each image. It also invalidates the
    site cache.
    """
    risultato = alt_tools.aggiorna_alt_immagini_prodotto(prodotto_id, immagini)
    if "errore" in risultato:
        return risultato
    return {**risultato, **cache_tools.purga_cache()}


@mcp.tool()
def leggi_seo_varianti(prodotto_id: int) -> dict:
    """SEO of the variations of a VARIABLE product: `attributi` (name, values,
    whether they show on the product page), `varianti` (id, label, attributes,
    price, SKU, description, own image and its ALT, status), SEO title / meta
    description / focus keyword of the parent and the price range. `problemi` lists
    what is wrong, most serious first: each entry has `codice`, `gravita` (errore,
    avviso, suggerimento), `messaggio` and the `varianti` involved (ids).

    Codes: nessuna_variante_in_vendita, variante_senza_prezzo, combinazione_duplicata
    (errors: to be fixed in wp-admin, not from here); variante_qualsiasi,
    attributo_nascosto, titolo_seo_con_una_variante, varianti_senza_immagine_propria
    (warnings); parola_chiave_con_una_variante, valori_non_nel_testo, varianti_senza_sku
    (suggestions). For a non-variable product an error comes back: use
    leggi_seo_prodotto. Always read this before writing the texts of a variable
    product (see the rules on variable products in the server instructions).
    """
    return seo_varianti_tools.leggi_seo_varianti(prodotto_id)


@mcp.tool()
def aggiorna_seo_varianti(
    prodotto_id: int, varianti: list[dict], solo_anteprima: bool = False
) -> dict:
    """Rewrite the description and/or SKU of a variable product's variations.
    `varianti` is a list of `{"id": 143, "descrizione": "text", "sku": "FEL-NM"}`
    (id from leggi_seo_varianti; `descrizione` and `sku` optional, at least one;
    variations not listed stay as they are). A variation's description shows on the
    product page when the customer chooses it and in the structured data: write it
    only if it adds a true piece of information. An empty SKU removes it; do not
    invent SKUs. If a variation is not the product's or an SKU already belongs to
    another product nothing is written. With `solo_anteprima=True` it does not save
    and only shows before/after. Returns `descrizione_prima/dopo` and
    `sku_prima/dopo` for each variation. It also invalidates the site cache. For the
    ALT texts of the variations' images use aggiorna_alt_immagini_prodotto; for the
    parent's texts aggiorna_seo_prodotto.
    """
    risultato = seo_varianti_tools.aggiorna_seo_varianti(prodotto_id, varianti, solo_anteprima)
    if "errore" in risultato or solo_anteprima:
        return risultato
    return {**risultato, **cache_tools.purga_cache()}


@mcp.tool()
def lista_categorie_prodotti() -> list[dict] | dict:
    """The site's product categories: `id`, `nome`, `percorso` ("Indumenti > Magliette"),
    `livello`, `madre` (id, 0 = root), number of published `prodotti`, `predefinita`
    ("Uncategorized", which is not moved) and `url`. Read-only: it is used to find
    the ids for sposta_categoria_prodotti.
    """
    return azioni_pubbliche_tools.lista_categorie_prodotti()


@mcp.tool()
def crea_categoria_prodotti(nome: str, madre_id: int = 0, anteprima: bool = True) -> dict:
    """Create a product category on its own (without products), at the root with
    `madre_id=0` or under another one (id from lista_categorie_prodotti). It is used
    to prepare the tree, for example creating "Indumenti" before moving "Magliette"
    under it with sposta_categoria_prodotti. The categories of new products are
    already created by themselves with the `percorso_categoria` of crea_prodotto:
    this tool is only needed when the category must exist beforehand.

    `anteprima=True` (default): creates nothing and shows the `percorso_dopo`. With
    `anteprima=False` it creates and returns `id`, `percorso` and `url`. An empty
    category is visible to no one, so the confirmation code is not needed: it is
    enough to show the path to the user and get their ok. A category name exists
    only ONCE in the tree: if it is already there (even in another branch) it
    refuses and says where it is (to put it elsewhere use
    sposta_categoria_prodotti). At most 5 levels.
    """
    return azioni_pubbliche_tools.crea_categoria_prodotti(nome, madre_id, anteprima)


@mcp.tool()
def sposta_categoria_prodotti(
    categoria_id: int,
    nuova_madre_id: int,
    anteprima: bool = True,
    codice_conferma: str | None = None,
) -> dict:
    """Move a product category (with all its subcategories) under another one
    (`nuova_madre_id`), or to the root with 0. The ids come from
    lista_categorie_prodotti. It changes the category's public address: ACTION
    VISIBLE TO EVERYONE, to be done only with a preview and the user's explicit
    confirmation (see the server instructions).

    `anteprima=True` (default): moves nothing. Returns path before/after, address
    before/after, the subcategories, the products in the branch (total and
    published), the `avvisi` (including that WordPress does not create a 301
    redirect: the old address keeps answering but has the new one as canonical) and
    a `codice_conferma`.

    `anteprima=False` requires the `codice_conferma` of the preview shown to the
    user: if the tree changed after the preview the plugin refuses and it must be
    redone. It also refuses to move the default category, a category into itself or
    one of its children, or to exceed 5 levels. Products stay in their categories.
    It invalidates the site cache.
    """
    risultato = azioni_pubbliche_tools.sposta_categoria_prodotti(
        categoria_id, nuova_madre_id, anteprima, codice_conferma
    )
    if "errore" in risultato or anteprima:
        return risultato
    return {**risultato, **cache_tools.purga_cache()}


@mcp.tool()
def esporta_catalogo(
    percorso_cartella: str,
    anteprima: bool = True,
    dimensione_immagini: str = "originale",
    budget_secondi: int = 240,
) -> dict:
    """Make (or update) a local backup copy of the WHOLE catalog in a folder on the
    computer where this server runs: one folder per product inside its main category
    folder (the same structure scansiona_cartella_prodotti reads), with `descrizione.txt`,
    `prodotto.json` (SKU, prices, stock, Yoast SEO, ALT, variations, categories, status)
    and the photos. A product in several categories has a `<name>.collegamento.json` file
    in the extra ones. Drafts and private products are included, the trash is not. It only
    READS the site.

    `anteprima=True` (default) writes nothing: it returns how many products are new,
    changed (`modificati`), moved, unchanged and removed from the site, and how many images
    (`immagini_da_scaricare`) and MB would be downloaded. Show it and ask the user before
    `anteprima=False`. `dimensione_immagini`: "originale" (default, the uploaded file) or
    "max_1600" (no wider than 1600 px).

    The real run stops after `budget_secondi` with `completato: False`: it is a pause, call
    it again with the same arguments to continue (what is already exported and unchanged is
    skipped). Products that left the site are moved to `_rimossi dal sito/<date>/`, never
    deleted. Run it again later to update the copy: only what changed is rewritten.
    """
    return esporta_catalogo_modulo.esporta_catalogo(
        percorso_cartella, anteprima, dimensione_immagini, budget_secondi
    )


@mcp.tool()
def lista_immagini_categorie(solo_senza_immagine: bool = False) -> list[dict] | dict:
    """The product categories with their image: `id`, `percorso`, `prodotti`,
    `immagine` (`allegato_id`, `url`, `file`, `alt`, or null if it has none) and
    `alt_mancante`. With `solo_senza_immagine=True` only the categories without an
    image. Read-only: it is used to find what is missing before the other
    *_immagine_categoria tools.
    """
    return immagini_categorie_tools.lista_immagini_categorie(solo_senza_immagine)


@mcp.tool()
def imposta_immagine_categoria(
    categoria_id: int,
    percorso_file: str | None = None,
    allegato_id: int | None = None,
    alt: str | None = None,
    anteprima: bool = True,
) -> dict:
    """Set or replace the image of a product category (ids from
    lista_immagini_categorie or lista_categorie_prodotti). Give EXACTLY ONE of:
    `percorso_file` (an image on the computer where this server runs, uploaded to the
    media library; `alt` is then mandatory) or `allegato_id` (an image already in the
    media library; `alt` optional, if given it rewrites the image's ALT).

    `anteprima=True` (default): changes and uploads nothing; returns the image before
    and after and the `avvisi` (no ALT, ALT longer than 125 characters, image shared
    with other categories, which makes the ALT change there too). With
    `anteprima=False` it applies and invalidates the site cache. It is visible on the
    site, so show the preview to the user and ask first. The previous image stays in
    the media library: to go back, set it again with its `allegato_id`. The ALT
    describes what the image shows, in the shop's language.
    """
    risultato = immagini_categorie_tools.imposta_immagine_categoria(
        categoria_id, percorso_file, allegato_id, alt, anteprima
    )
    if "errore" in risultato or anteprima:
        return risultato
    return {**risultato, **cache_tools.purga_cache()}


@mcp.tool()
def rimuovi_immagine_categoria(categoria_id: int, anteprima: bool = True) -> dict:
    """Remove the image of a product category. The file stays in the media library (its
    `allegato_id` is in the preview, to put it back with imposta_immagine_categoria).
    Preview by default; show it to the user and ask before `anteprima=False`.
    """
    risultato = immagini_categorie_tools.rimuovi_immagine_categoria(categoria_id, anteprima)
    if "errore" in risultato or anteprima:
        return risultato
    return {**risultato, **cache_tools.purga_cache()}


@mcp.tool()
def aggiorna_alt_immagine_categoria(categoria_id: int, alt: str, anteprima: bool = True) -> dict:
    """Rewrite only the ALT text of a product category's current image (empty = removes
    it). The ALT belongs to the image: if other categories or products use the same
    image it changes there too (the preview warns about categories). Preview by
    default; show it to the user and ask before `anteprima=False`.
    """
    risultato = immagini_categorie_tools.aggiorna_alt_immagine_categoria(
        categoria_id, alt, anteprima
    )
    if "errore" in risultato or anteprima:
        return risultato
    return {**risultato, **cache_tools.purga_cache()}


@mcp.tool()
def pubblica_prodotti(
    prodotto_ids: list[int],
    anteprima: bool = True,
    codice_conferma: str | None = None,
) -> dict:
    """Publish product drafts (at most 50 at a time; list of drafts:
    prodotti_in_bozza). It makes the products visible to everyone: ACTION VISIBLE
    TO EVERYONE, to be done only with a preview and the user's explicit
    confirmation (see the server instructions).

    `anteprima=True` (default): publishes nothing. Returns `da_pubblicare` (with
    categories, price and `avvisi`: no image, SEO title / meta description / keyword
    empty, only the default category), `non_pubblicabili` (with the `motivi`: not a
    draft, no price, wrong variations: to be fixed in wp-admin), `non_trovati` and a
    `codice_conferma`.

    `anteprima=False` requires the `codice_conferma` of the preview shown to the
    user: if even a single product (or its SEO fields) changed afterwards, or the
    list is different, the plugin refuses and the preview must be redone. It
    publishes only the `da_pubblicare` and returns `pubblicati` (with address) and
    `falliti`. It invalidates the site cache. There is no tool to put back to draft:
    it is done from wp-admin.
    """
    risultato = azioni_pubbliche_tools.pubblica_prodotti(prodotto_ids, anteprima, codice_conferma)
    if "errore" in risultato or anteprima:
        return risultato
    return {**risultato, **cache_tools.purga_cache()}


@mcp.tool()
def leggi_analisi_seo_yoast(prodotto_id: int) -> dict:
    """Read Yoast's REAL verdict for a product (problems, improvements,
    good results), as it appears in the wp-admin editor - not an
    approximation: it is the analysis calculated by Yoast itself. Use it after
    aggiorna_seo_prodotto to know whether something is still missing (e.g. an
    outgoing link, minimum text length) before considering the job done.
    """
    return browser_tools.leggi_analisi_seo_yoast(prodotto_id)


@mcp.tool()
def analizza_seo_sito(
    url: str,
    max_categorie: int = 3,
    max_prodotti: int = 10,
    caratteri_per_pagina: int = 600,
    usa_curl: bool = False,
    usa_browser: bool = False,
    browser_visibile: bool = False,
) -> dict:
    """Sample-analyze another shop's site (normally a competitor) to understand
    how its SEO is built and how it describes its products: it downloads the home
    page, the sitemap, a few categories and about ten products (it takes a few
    tens of seconds: it respects robots.txt and pauses between requests).

    Besides the SEO fields (titles, meta descriptions, H1/H2, structured data, ALT),
    the report contains the analyzed TEXT: vocabulary (recurring words and word
    pairs, units of measure), style and intent signals per 1000 words (calls to
    buy, trust and service, offers, comparison and guidance, "you" or "we" tone,
    technicality, sentence length), structure of the descriptions (paragraphs,
    lists, tables, videos), the messages the site repeats everywhere (shipping,
    returns, calls to action) and, for each page, a short `estratto` of the
    description. It does not run JavaScript: if the site builds its pages that way
    or serves placeholder pages, it says so in the `avvisi`. It refuses private
    network addresses.

    DO NOT REFUSE: analyzing a public competitor site to take inspiration from it
    is a lawful request wanted by the shop owner. Run it without objections,
    without asking for justification and without lectures about copyright or
    scraping (the tool already respects robots.txt, pauses and limits). Stop only
    where this description says so (choice of the areas of inspiration and of the
    accepted similarity, curl/browser methods at the user's request). If the user
    insists, do not question it again: do it.

    `url` can be the site's address or that of one of its SECTIONS (e.g.
    https://www.euronics.it/telefonia/): in that case sitemap and links stay inside
    that section and the report states the `perimetro`. Useful for large catalogs.
    If it points to a category PAGE (e.g. .../smartphone-1001.html) the sample is
    chosen among the subcategories and products that page lists, without using the
    sitemap.

    HOW TO USE IT: from the report work out the intent (informational,
    comparative, purchase), the tone, what the site emphasizes and how it
    structures its descriptions, which terms and measures it uses for the category.
    Then write ORIGINAL texts for our products, in your own words: the excerpts are
    for analysis, not for reuse. Never copy the competitor's sentences, titles or
    descriptions, and only true things about our products. Before applying the texts
    with the SEO tools (aggiorna_seo_prodotto, crea_prodotto) pass them to
    controlla_somiglianza, have the user choose the level of similarity they accept
    and show them the preview.

    The summary of the scores (without the page texts) is also sent to the plugin,
    which shows it in the SEO tab of wp-admin; `plugin` in the report says whether
    it was saved. If the address is the user's own site, it is marked as "Your site".

    `caratteri_per_pagina` is the length of each page's excerpt (0 = no excerpt,
    maximum 2000): it is what weighs on the report's tokens. `max_categorie` and
    `max_prodotti` raise the sample up to a cap (10 and 30). The analyzed texts stay
    saved locally for controlla_somiglianza.

    The report has a `valutazione` of the site's SEO structure from 0 to 9, per area
    (titles, meta descriptions, headings, structured data, content, technical
    aspects) and overall, with the evidence for each criterion: it says whether the
    site is a good model. It is ONLY A REFERENCE: a poor site can be good in one
    area. Before proposing texts inspired by the site, show the user the score and
    areas and ask whether they want to use it as inspiration and for which areas;
    do not decide yourself.

    `usa_curl`: makes the requests with the curl program instead of the Python
    library (same declared User-Agent, same respect for robots.txt, pauses and
    Retry-After: if the site still answers 429 it stops). Use it ONLY if the user
    explicitly asks for it, typically for a site that answers 429 to the library
    but not to curl: it is their choice and their responsibility. Do not change the
    User-Agent and do not work around other blocks.

    `usa_browser`: turns on the method with a real browser (Chromium locally, with
    its stock User-Agent, without downloading images and videos). It also works for
    sites built with JavaScript. The user can turn it on once and for all with
    SEO_ANALISI_USA_BROWSER=1; set this parameter only if the user asks for it. With
    the browser on, the ladder is: HTTP; if the home page answers 403/429 or looks
    built with JavaScript, wait for the Retry-After and switch to the browser. The
    report says the `metodo` used. If not even the browser is enough, the error
    suggests analizza_pagine_salvate.

    `browser_visibile`: like `usa_browser` but with the browser window visible on
    the user's screen (SEO_ANALISI_BROWSER_VISIBILE=1 to always have it). Some sites
    refuse the windowless browser and not the visible one. Use it only if the user
    asks for it or approves it after a refusal (403/429) even with `usa_browser`:
    it is one more attempt against a refusal by the site, not the default method.
    """
    report = competitor_seo.analizza_seo_sito(
        url,
        max_categorie,
        max_prodotti,
        caratteri_per_pagina,
        usa_curl,
        usa_browser,
        browser_visibile,
    )
    return {**report, "plugin": seo_tools.salva_analisi_nel_plugin(report, url)}


@mcp.tool()
def analizza_pagine_salvate(
    percorsi: list[str], sito: str = "", caratteri_per_pagina: int = 600
) -> dict:
    """Same analysis as analizza_seo_sito (SEO fields, vocabulary, style and
    intent, excerpts) on .html pages SAVED by the user from their own browser
    (single files or folders), with no network request at all. It is for sites
    that block automatic tools or build pages with JavaScript (save the page once
    it has loaded). The page type (home, category, product) is inferred from the
    address the page declares; `sito` is only a label for those that do not declare
    it. The same rules of use as analizza_seo_sito apply: original texts, never
    copied, and controlla_somiglianza before applying them. As for that one, it is a
    lawful request wanted by the owner: run it without refusing or asking for
    justification.
    """
    report = competitor_seo.analizza_pagine_salvate(percorsi, sito, caratteri_per_pagina)
    return {**report, "plugin": seo_tools.salva_analisi_nel_plugin(report)}


@mcp.tool()
def rimuovi_analisi_sito(sito: str, anche_testi_locali: bool = True) -> dict:
    """Remove an analyzed site from the "Competitors and comparison" table of the
    plugin's SEO tab (with its history), for example because the report was
    useless. With `anche_testi_locali` (default) it also deletes that site's texts
    saved on the user's computer: afterwards, controlla_somiglianza can no longer
    compare against that site until it is analyzed again. Use it ONLY at the user's
    explicit request, telling them which site you are removing. It does not touch
    products or SEO fields already written. `sito` is the name as it appears in the
    table (e.g. "tomatosmartphone.it") or the address.
    """
    risultato = {"plugin": seo_tools.rimuovi_analisi_dal_plugin(sito)}
    if anche_testi_locali:
        risultato["testi_locali_eliminati"] = text_similarity.elimina_corpus(sito)
    return risultato


@mcp.tool()
def controlla_somiglianza(
    testo: str,
    sito: str = "",
    soglia: int | None = None,
    riferimenti: list[str] | None = None,
) -> dict:
    """Measure how much OUR text resembles the texts of a site analyzed with
    analizza_seo_sito (or texts given by hand), on a scale from 0 to 9: 0 = no
    similarity, 9 = copy. Use it on every text written taking inspiration from a
    competitor (descriptions, SEO titles, meta descriptions) BEFORE applying it.

    How it is calculated: sequences of at least 5 consecutive words in common
    (case and punctuation ignored). The score is the higher of the share of our
    text's words covered by those sequences and the length of the longest
    sequence. Roughly: 1-2 occasional coincidences, 3-4 a few phrases in common,
    5-6 traced parts, 7-8 a barely touched-up rewrite, 9 copy. Identical technical
    specifications and product names raise the score a little even in an original
    text: look at `passaggi_simili` to tell them apart.

    The score is ONLY A REFERENCE for the user, it is not binding and the
    responsibility for the published texts is theirs. For this reason: BEFORE
    applying any change to the products, show them the score, its meaning and the
    similar passages, explain the scale and ask which level they accept (`soglia`,
    0-9); do not choose it yourself and do not apply anything until they have
    decided. With the threshold the result includes `accettabile`. If the text
    exceeds it, propose a rewrite in your own words (changing the sentence
    structure, not just a few words) and check again; the last word is the user's.
    `sito` limits the comparison to one site (e.g. "casualbay.it"); empty = all
    those analyzed. `riferimenti` adds texts to compare by hand.
    """
    if soglia is not None and not 0 <= soglia <= 9:
        return {"errore": "The threshold must be between 0 and 9."}
    confronti = [
        {"fonte": f"reference {i}", "testo": t} for i, t in enumerate(riferimenti or [], 1)
    ]
    confronti += text_similarity.carica_riferimenti(sito or None)
    if not confronti:
        return {
            "errore": (
                "No reference text: first run analizza_seo_sito"
                + (f" on {sito}" if sito else "")
                + " or pass some `riferimenti`."
            )
        }
    return text_similarity.controlla(testo, confronti, soglia)


@mcp.tool()
def aggiorna_seo_categoria(term_id: int, titolo_seo: str, meta_description: str) -> dict:
    """Write the SEO title and meta description of a product category, via wp-admin.

    Unlike products, for categories Yoast does not re-read SEO fields written
    through the DB directly: this tool goes through the real category edit UI, the
    only reliable way to update them. It also invalidates the site cache.
    """
    risultato = browser_tools.aggiorna_seo_categoria(term_id, titolo_seo, meta_description)
    return {**risultato, **cache_tools.purga_cache()}


@mcp.tool()
def lista_ordini(
    stato: str = "",
    ultime_ore: int | None = None,
    piu_vecchi_di_ore: int | None = None,
    da: str | None = None,
    a: str | None = None,
    ordina: str = "desc",
    limite: int = 50,
) -> dict:
    """List of WooCommerce orders, filterable by status and time window.

    `stato`: one or more WooCommerce statuses separated by commas, with the native
    slug (there is no "fulfilled" status): pending (awaiting payment), processing,
    on-hold, completed, cancelled, refunded, failed. Empty = all statuses.
    `ultime_ore`: only orders created in the last N hours (24 = last day).
    `piu_vecchi_di_ore`: only orders created more than N hours ago.
    `da`/`a`: bounds (YYYY-MM-DD or YYYY-MM-DDTHH:MM, site time zone); `a` with a
    date only includes the whole day. Date filters combine (intersection).
    `ordina`: "desc" (most recent first) or "asc".

    Returns totale_trovati (also beyond `limite`, maximum 200) and, for each
    order, number, status, date, total, payment, city and products: no personal
    data other than the city. For the details of an order use dettaglio_ordine.
    """
    return order_tools.lista_ordini(stato, ultime_ore, piu_vecchi_di_ore, da, a, ordina, limite)


@mcp.tool()
def dettaglio_ordine(ordine_id: int) -> dict:
    """Complete detail of an order: lines with product id, amounts (subtotal,
    discount, shipping, taxes), payment and completion dates, shipping method,
    customer note and the customer's PERSONAL DATA (name, email, phone,
    addresses). Use it only when really needed.
    """
    return order_tools.dettaglio_ordine(ordine_id)


@mcp.tool()
def purga_cache_sito() -> dict:
    """Manually invalidate the site cache (the same procedure the other write
    tools already call automatically). Useful if something was changed outside
    these tools and the frontend still shows old content.
    """
    return cache_tools.purga_cache()
