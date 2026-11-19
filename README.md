# push_contempt_mcp

🇮🇹 *[Versione italiana](README.it.md).*

Python MCP server (SDK `mcp` 2.x, `MCPServer` class) to manage a WooCommerce
catalog from an AI assistant (Claude Code and other MCP clients), together
with the WordPress plugin `push_contempt` (separate repo). Most tools are thin
clients of that plugin's REST API (no direct DB access, so it also works on
hosting that blocks external MySQL connections); a small number of operations
go through browser automation (Playwright) on wp-admin instead, when a change
must be reviewable before it takes effect.

For the complete installation (plugin + server + connecting the AI assistant,
in order) see [`HOWTO.md`](HOWTO.md).

## Configuration

Copy `.env.example` to `.env` and fill in:

- `WP_SITE_URL` — URL of the WordPress site.
- `WP_APP_USER` / `WP_APP_PASSWORD` — WordPress Application Password
  (wp-admin → Users → Profile → Application Passwords), used by most tools to
  call the REST API of the `push_contempt` plugin. The plugin generates it
  automatically from its "Settings" tab (one click, no WP-CLI needed). Native
  WordPress Application Passwords do not expire by themselves.
- `WP_ADMIN_USER` / `WP_ADMIN_PASSWORD` — wp-admin login credentials, used only
  by the tools that go through browser automation (single price change with
  preview, category SEO). The Playwright browser runs in **headed** mode (not
  headless): on some hosts the "fallback" Chromium build (OS not officially
  supported) has rendering problems in headless mode, see the comments in
  `browser_tools.py`. A display (`DISPLAY`) must therefore be available.

  **Session and captcha:** the login goes through a session saved in
  `.auth/wp_admin_state.json` (permissions 600, in `.gitignore`): as long as the
  cookie is valid there is no new login, not even after a server restart. If a
  new login is needed, the Jetpack Protect sum is solved by itself, while the
  "I'm not a robot" reCAPTCHA must be ticked by hand in the browser window (it
  waits up to 2 minutes).
- `WP_VERIFY_TLS` — optional, development only: `0` turns off the verification of the
  site's TLS certificate, for a local site with a self-signed certificate (e.g.
  `https://localhost`). Never on a real site: certificates are verified by default.
- `PUSH_CONTEMPT_CACHE_DOCKER` — optional, `ols-docker-env` development environment only: `1`
  also flushes Redis and OpenLiteSpeed's on-disk cache with `docker` after every write
  (container names in `LITESPEED_CONTAINER` / `REDIS_CONTAINER`). On a real site the cache is
  emptied by the plugin (`POST /cache/svuota`: object cache, then LiteSpeed Cache if present).
- `PUSH_CONTEMPT_LANG` — optional: language of the texts the plugin shows exactly
  as the server sends them (criteria and evidence of the competitor scorecard in
  the SEO tab): `en` (default) or `it`.

## Language

Tool names, parameters and the keys of the results are in Italian: they are the
stable interface and do not change. Descriptions and messages are in English; the
assistant talks to the user in the user's language. The plugin's interface follows
the WordPress language.

## Skills

The [`skills/`](skills/) folder contains Claude Code skills that teach the assistant the
workflows (products, SEO, competitors, content, blog, publishing and categories, local catalog backup, shop overview and prices) with their
rules. Install them with `uv run push_contempt_mcp_install_skills` (see
[`skills/README.md`](skills/README.md)).

## Versions

The server and the [push_contempt plugin](https://github.com/ness1-contempt/push_contempt) have **the same version
number** and change it together at every release (same tag, for example `v0.1.14` on both). To work well, use the
two parts with the same number: if a tool answers that a route does not exist, the plugin on the site is older than
the server. The server is updated with `git pull`, the plugin by reinstalling the zip from the Releases page.

## Available tools

**Catalog**
- `lista_prodotti` — text search in the catalog: title, sku, stock, type
  (simple, variable, grouped, external) and price. A variable or grouped product
  has no single price: `prezzo` is null and `prezzo_min` and `prezzo_max` are read
  (the variations on sale), plus `numero_varianti`. The same fields are in
  `leggi_seo_prodotto`.
- `controllo_salute_catalogo` — published but incomplete products (no featured
  image, no category, invalid price, description too short).
- `prodotti_sotto_scorta` — products out of stock or below a stock threshold. For a
  variable product the single variations out of stock or below the threshold also
  appear (`variante`, `variante_id`); those that inherit stock from the parent are not
  repeated.
- `report_vendite_prodotti` — best sellers and never sold in a period.

**Orders** (read-only, they require a plugin version that includes `/ordini`)
- `lista_ordini` — orders filterable by WooCommerce status (`pending`,
  `processing`, `on-hold`, `completed`, `cancelled`, `refunded`, `failed`; there is
  no "fulfilled" status) and by time window (`ultime_ore`, `piu_vecchi_di_ore`,
  `da`/`a`). The list contains no personal data other than the shipping city.
- `dettaglio_ordine` — a single order with lines, amounts, dates and customer
  data (name, email, phone, addresses).

**Product creation**
- `scansiona_cartella_prodotti` — compares a local folder with the catalog and separates
  the new products from those already present. The folders are the **mirror of the
  WooCommerce category tree**, at any depth (up to 5 levels): a folder with photos or a
  `.txt` is a product, the folders above it are its `percorso_categoria`
  (`Clothing/T-shirts/Red T-shirt/` = product «Red T-shirt» in the T-shirts category, inside
  Clothing). It compares the paths with the site's categories (read-only) and returns for
  each product `piano_categorie` (for each level: esiste / da_creare / conflitto), plus
  `categorie_da_creare`, `conflitti_categorie` and `da_controllare` (doubtful folders).
- `crea_prodotto` — creates a WooCommerce product **as a draft** (title, description,
  price, category or `percorso_categoria`, images: the first becomes the featured one,
  the others go in the gallery), with SEO and image ALT already set in the same call. It
  is never published automatically: it stays to be reviewed and published from wp-admin
  (or with `pubblica_prodotti`, on request and with the user's confirmation). The
  response includes `avvisi_seo` (key phrase density, H2/H3 subheadings, internal links)
  to check before considering the product ready.
- `crea_prodotto_variabile` — like `crea_prodotto` but for a product **with variations**
  (colors, memory, sizes): one variation for each combination of the attributes, all at the
  same price and without stock, always as a draft. It starts from the **preview**
  (`anteprima=True`, default): it writes nothing, not even images or category, and shows the
  variations that would be created. Only with `anteprima=False` does it really create. Two
  ways to give the attributes, see below.
- `prodotti_in_bozza` — list of the products created and not yet published.
- **Blog** (articles written by the assistant, always as drafts): `leggi_brief_blog` and `salva_brief_blog`
  (topic, audience, tone, language, length, product categories, notes and `ottimizza_aeo_geo`: when on, the
  brief includes `regole_aeo_geo`, the AEO/GEO rules contained in the server), `contesto_blog` (shop,
  products with address and image, existing articles), `lista_articoli_blog`, `leggi_articolo_blog`,
  `carica_immagine_blog` (user's image with ALT), `crea_articolo_bozza` and `aggiorna_articolo_bozza`.
  The last two return `avvisi` on the on-page checks (key phrase, H2, SEO title and meta description,
  internal and external links, length compared with the brief, placeholders). An already used title is
  refused and a published article is not edited from here. The server instructs the assistant to use only
  verifiable information and never to publish.
- `pubblica_prodotti` — publishes drafts (at most 50 at a time). **Action visible to everyone, always in two
  steps:** the preview (default) publishes nothing, lists what would be published with the warnings (no
  image, empty SEO...) and what would not with the reasons (no price, wrong variations), and returns a
  `codice_conferma`; the real publication requires it and the plugin refuses it if even a single product
  changed after the preview.
- `lista_categorie_prodotti` — the category tree with id, path, level, products and address.
- `crea_categoria_prodotti` — creates a category on its own (without products), at the root or under
  another one: needed when the category must exist beforehand (for example «Clothing» before moving
  «T-shirts» under it). Preview by default. A name exists only once in the tree (if it is already there,
  even in another branch, it refuses and says where), at most 5 levels. An empty category is visible to
  no one, so no confirmation code is needed.
- `sposta_categoria_prodotti` — moves a category (with its subcategories) under another one or to the
  root. Same rule: preview with path and address before/after, products involved and warnings
  (WordPress does not create the 301 redirect: the old address stays reachable with the canonical on
  the new one), then the real action only with the `codice_conferma`.
- `esporta_catalogo` — makes (or updates) a **local backup copy of the whole catalog** in a folder on the
  computer: one folder per product inside its main category (the same structure `scansiona_cartella_prodotti`
  reads), with `descrizione.txt`, `prodotto.json` (SKU, prices, stock, Yoast SEO, ALT, variations, categories,
  status) and the photos; a product in several categories has a `<name>.collegamento.json` file in the others.
  Read-only on the site. Preview by default (counts and download size); the real run works for
  `budget_secondi` and can be **paused and resumed** by calling it again; images `originale` or
  `max_<pixels>`; products that left the site go to `_rimossi dal sito/<date>/`, never deleted.

**Categories: the folder tree**
- With `percorso_categoria` (e.g. `["Clothing", "T-shirts"]`) the missing categories are created
  **one inside the other**, existing ones are reused (the comparison ignores case and spaces) and
  the product goes **only in the lowest category**: the ones above show it anyway. Without
  `percorso_categoria` the usual single `categoria` applies.
- **A category name exists only once in the whole tree.** If the site already has a category
  with that name somewhere else (the folder wants `Clothing > T-shirts`, the site has
  `Apparel > T-shirts`), or there is more than one, or the same name appears in two branches of
  the folders, **nothing is created** (neither product nor categories): the plugin answers with a
  409 error that says where the category is and where the folder would want it, and the scan
  already reports it in `problemi_categorie`. It must be fixed by hand (moving the folder or the
  category), not worked around.
- Doubtful folders, not uploaded and reported in `da_controllare`: a folder with photos or text
  **and** subfolders with other products, and a product outside a category folder.

**Variable products: the two ways**
- **Precise** (`riga_varianti`): in the product's text file a single line starting with
  `varianti:` (the keyword is Italian, like the tool names; `variants:` and `variations:` work too), with the attributes separated by
  `|` and the values by commas: `varianti: Color: Black, White | Memory: 256 GB, 512 GB`
  (4 variations). The server reads it without interpreting it (`scansiona_cartella_prodotti`
  returns it already parsed in `varianti`); if it is badly written it gives a clear error.
  Names and values cannot contain `|` or commas.
- **Automatic** (`attributi`): if the line is not there, the assistant works out the attributes
  from the free text. It is convenient but **it can be wrong**: misread a value, invent one, take
  a descriptive sentence for a variation. That is why the assistant must use only values really
  written, ask if the text is ambiguous and **show you the preview, waiting for your ok** before
  creating. Always check it.
- Common rules, checked by the plugin before writing: at most 4 attributes and 50 variations,
  no duplicate or empty values, numeric price greater than zero with a dot as the decimal
  separator. If something fails halfway, the plugin removes what it had already created.
- Different prices or stock per variation and photos per variation are not handled: they are
  changed later from wp-admin.

**Prices**
- `calcola_aggiornamento_prezzi` / `applica_aggiornamento_prezzi` — bulk price update by
  category (percentage or fixed delta), with a preview to have approved before writing.
- `prepara_modifica_prezzo_prodotto` / `conferma_modifica_in_corso` /
  `annulla_modifica_in_corso` — price change of a single product in two phases via browser
  (fills in and shows a screenshot to check, then saves or discards).

**SEO**
- `lista_stato_seo_prodotti` — overview: SEO title and meta description set or missing on the
  whole catalog.
- `leggi_seo_prodotto` / `leggi_seo_prodotti_selezionati` / `aggiorna_seo_prodotto` —
  reading/writing the Yoast fields (SEO title, meta description, focus keyword) of one or more
  products. I/O only: the optimization of the texts is done by whoever calls the tools. The
  plugin keeps base and previous of each product (`origine` says who wrote).
- `ripristina_seo_prodotti` — puts the Yoast fields of one or more products back as in the
  **base** (starting point, normally Yoast's original state) or the **previous** (the version
  replaced by the last write); the version left becomes the previous, so you can go back.
  Products never modified are not touched. Redefining the base is not a tool: only the user
  does it, from the SEO tab.
- `leggi_descrizione_prodotto` / `aggiorna_descrizione_prodotto` — long and short description
  of a product (HTML filtered as in a WordPress post). Returns before/after; the plugin keeps
  base and previous as for SEO.
- `ripristina_descrizione_prodotti` — puts the description and short description back as in
  the **base** or the **previous**; the version left becomes the previous. Products never
  modified with these tools are not touched.
- `leggi_alt_immagini_prodotto` / `aggiorna_alt_immagini_prodotto` — ALT text of the featured
  image and of the gallery, with the Yoast focus keyword at hand. In writing you give the
  `allegato_id` to change; attachments that do not belong to the product are refused.
- `leggi_seo_varianti` / `aggiorna_seo_varianti` — SEO of **variable** products: attributes,
  variations (price, SKU, image, description) and the problems found, most serious first; in
  writing, description and/or SKU of the variations (refuses variations not belonging to the
  product and SKUs already in use, with `solo_anteprima` it does not save). Variation images are
  handled with the ALT tools (role `variante`). The rules for the assistant and the
  `ProductGroup` structured data the plugin generates are in the wiki, page «SEO of variable
  products».
- `analizza_link_prodotto` — the links in a product's description, split into internal,
  external and other (anchors, mailto, tel), with `ha_link_in_uscita`: the check Yoast most
  often reports as missing. Read-only.
- `analizza_link_prodotti` — the same check on all products in one call: for each one the totals
  of internal and external links, plus the overall counts (how many without outgoing links, how
  many without internal links); with `solo_senza_link_in_uscita` the list contains only those
  missing one. For a product's addresses use `analizza_link_prodotto`.
- `aggiorna_seo_categoria` — the same for product categories (`product_cat` taxonomy), via
  browser: for taxonomy terms Yoast does not re-read fields written via REST/direct DB (see
  Notes).
- `analizza_seo_sito` — sample analysis of another shop's site to understand how its SEO is
  built and how it describes its products (home, sitemap, a few categories, about ten
  products). Besides the SEO fields (titles, meta descriptions, H1/H2, structured data) it
  analyzes the text: vocabulary (recurring words and word pairs, units of measure), style and
  intent signals per 1000 words (calls to buy, trust and service, offers, comparison and
  guidance, "you"/"we" tone, technicality, sentence length), structure of the descriptions and
  a short excerpt per page (`caratteri_per_pagina`, 600 by default: it is what weighs on
  tokens), so the assistant judges intent and tone. Phrases repeated all over the site
  (shipping, returns, "add to cart") are kept apart from the content. It runs on your PC, not
  on the WordPress site; it respects `robots.txt` and pauses between requests. If the address
  points to a section (e.g. `https://site.com/phones/`) the analysis stays inside that section
  (`perimetro`); if it points to a category page (`.../smartphone-1001.html`) the sample comes
  from that page's links, without the sitemap. Methods, from the lightest: HTTP; if the home
  page answers 403/429 or is built with JavaScript and the browser is on
  (`SEO_ANALISI_USA_BROWSER=1` or `usa_browser`), after waiting for the `Retry-After` it
  switches to a real local Chromium; if that is not enough, `analizza_pagine_salvate`. With
  `browser_visibile` (or `SEO_ANALISI_BROWSER_VISIBILE=1`) the browser opens with its window
  visible: some sites refuse the windowless one. It is one more attempt after a refusal, to use
  with the user's consent. The report says the `metodo` used. With `usa_curl` (the user's
  explicit choice) it makes the requests with the `curl` program, always with our declared
  User-Agent; if the site still answers 429 it stops, it does not work around blocks. It
  refuses private networks; to try it on a local site `SEO_ANALISI_CONSENTI_RETE_PRIVATA=1`.
  Vocabulary and excerpts are for analysis: our texts must be written in our own words.
- `analizza_pagine_salvate` — the same analysis on `.html` pages saved by the user from their
  own browser (files or folders), with no network request at all: for sites that block
  automatic tools or are built with JavaScript.
- `controlla_somiglianza` — measures how much our text resembles the texts of a site analyzed
  with `analizza_seo_sito` (saved locally after each analysis) or texts given by hand, on a
  scale from 0 (no similarity) to 9 (copy). It is based on sequences of at least 5 consecutive
  words in common and returns score, meaning, matching passages and most similar sources. The
  `soglia` (0-9) is the maximum the user accepts: with it the result also says whether the text
  is acceptable. Identical technical specifications raise the score a little even in original
  texts, which is why the passages are listed and the final judgement stays with the user. The
  score is only a reference, not binding: it must be shown to the user and the accepted level
  chosen by them before applying any change to products.
- `rimuovi_analisi_sito` — removes a site from the «Competitors and comparison» table of the SEO
  tab (with its history) and, normally, also deletes its locally saved texts; used only at the
  user's request, for example when a report is useless. Afterwards, `controlla_somiglianza` no
  longer compares against that site until it is analyzed again. The user can also remove the
  row by hand from the tab («Remove from the list»), which however keeps the local texts.
- The summary of each evaluation (scores per area with the evidence for the criteria, never the
  page texts) is sent to the plugin (`POST /concorrenti`) and appears in the "Competitors and
  comparison" section of the SEO tab; if the address is `WP_SITE_URL`'s it is marked as "Your
  site" and the others show the difference. It never blocks the analysis (the report has a
  `plugin` field); `SEO_ANALISI_SALVA_NEL_PLUGIN=0` turns it off. Its texts are in English, or
  in Italian with `PUSH_CONTEMPT_LANG=it`.
- The `valutazione` that `analizza_seo_sito` and `analizza_pagine_salvate` add to the report
  (module `seo_scorecard.py`) gives the analyzed site's SEO structure a score from 0 to 9 per
  area (titles, meta descriptions, headings, structured data, content, technical aspects) and an
  overall one, with the evidence for each criterion. It says whether the site is a good model
  to take inspiration from: it is only a reference, and a poor site can be good in one area.
  The thresholds (title and meta lengths, minimum words) are constants at the top of the
  module. Some serious defects put a **cap** on the area's score (missing ALT in steps: over 15%
  of images content at most 8, over 25% 7, over 35% 6, over 50% 5, over 75% 3; H3 without H2 on
  more than half the pages: headings at most 6); the report shows each cap with its measure and
  its effect. Rules decided with the user: a meta description is worth what it adds to the title
  (own text 1; title plus a generic phrase identical on more than half the pages, or on at least
  3 pages of the same type, 0.5; title only, fixed phrase identical on more than half the pages
  or pasted product sheet 0; with fewer than 5 useful metas, length and uniqueness weigh
  proportionally); H1s count in levels (a single one 1; several identical H1s 0.6; several
  different H1s 0.3; none 0). Before proposing texts, the user must be shown score and areas,
  and they decide whether and for which areas to use the site as inspiration.

**Maintenance**
- `purga_cache_sito` — manually invalidates the site cache (the other write tools already
  call it automatically where needed).

## Commands

| What | Command |
|---|---|
| Install/update the dependencies | `uv sync` |
| Start the server (stdio) | `uv run push_contempt_mcp` |
| Tests | `uv run pytest` |
| Lint / format | `uv run ruff check --fix . && uv run ruff format .` |
| Try it with MCP Inspector (web UI) | `npx -y @modelcontextprotocol/inspector uv run push_contempt_mcp` |
| Add a dependency | `uv add <package>` |

## Structure

- `src/push_contempt_mcp/server.py` — registration of the MCP tools
- `src/push_contempt_mcp/rest.py` — client of the WordPress REST API shared by all the tools (address, Application Password, TLS, error messages)
- `src/push_contempt_mcp/connessione.py` — TLS verification setting (`WP_VERIFY_TLS`)
- `src/push_contempt_mcp/product_tools.py` — product creation: REST client + image upload to `/wp/v2/media`
- `src/push_contempt_mcp/pricing_tools.py` — bulk price update: REST client
- `src/push_contempt_mcp/inventory_tools.py` — stock: REST client
- `src/push_contempt_mcp/order_tools.py` — orders: REST client
- `src/push_contempt_mcp/sales_tools.py` — sales report: REST client
- `src/push_contempt_mcp/catalog_health.py` — catalog health: REST client
- `src/push_contempt_mcp/seo_tools.py` — reading/writing Yoast SEO fields: REST client
- `src/push_contempt_mcp/competitor_seo.py` — download and sampling of a competitor site's pages, SEO fields (standard library + `requests` only)
- `src/push_contempt_mcp/seo_scorecard.py` — 0-9 evaluation per area of an analyzed site's SEO structure
- `src/push_contempt_mcp/text_similarity.py` — 0-9 similarity check between our text and the analyzed ones (local cache of the competitors' texts)
- `src/push_contempt_mcp/competitor_text.py` — analysis of those pages' text: template, vocabulary, style and intent signals
- `src/push_contempt_mcp/product_sync.py` — scan of the local products folder (name comparison with the catalog via REST)
- `src/push_contempt_mcp/browser_tools.py` — Playwright automation for the operations that are still manual (single price with preview, category SEO)
- `src/push_contempt_mcp/cache_tools.py` — site cache invalidation after a write (through the plugin; docker in the development environment)
- `src/push_contempt_mcp/i18n.py` — language of the texts shown by the plugin (`PUSH_CONTEMPT_LANG`) and Italian catalogue
- `src/push_contempt_mcp/__init__.py` — `main()`, entry point
- `tests/` — in-process tests with `mcp.Client(mcp)` for the server, unit tests with mocked `requests` for the REST clients
- `.mcp.json` — registers the server in Claude Code when you open this folder

## Notes

- With the stdio transport **do not use `print()`**: stdout is reserved for the protocol. Use `logging`.
- SDK 2.x: `FastMCP` was renamed `MCPServer` (`from mcp.server.mcpserver import MCPServer`).
  Many online examples are still for v1.
- For Claude Desktop add the same block as `.mcp.json` to `~/.config/Claude/claude_desktop_config.json`.
- For **taxonomy terms** (product categories) `wp yoast index --reindex` is not enough: the
  term's Yoast indexable stays empty even afterwards, regardless of reindex/cache flush/`wp term
  update`. The only reliable way found is to really save from the category edit UI (hence
  `aggiorna_seo_categoria`, via browser) — the title/meta description fields there are Draft.js
  editors, not `<input>`, they must be filled by clicking + selecting all + retyping, not with
  `.fill()`.
