---
name: upload-products
description: Upload new products to a WooCommerce shop from a local folder with the push_contempt_mcp tools (scansiona_cartella_prodotti, crea_prodotto, crea_prodotto_variabile). Use when the user asks to upload, import or create products from a folder of photos and text files, including products with variations (colors, sizes, memory) and folders organized as a category tree. Also for "carica i prodotti", "carica la cartella prodotti", "crea i prodotti da questa cartella".
---

# Upload products from a folder

The user keeps one folder per product (photos + a `.txt` file) inside folders that mirror the
WooCommerce category tree. You read the folder, write the texts, and create **drafts**. The
user publishes them later (see the `publish-and-organize` skill): never publish here.

Tool names, parameters and result keys are Italian on purpose; use them exactly as written and
talk to the user in their language.

## Workflow

1. **Get the path.** Ask for the full path of the products folder if the user did not give it
   (it is a path on the computer where the MCP server runs, not on the site).
2. **Scan** with `scansiona_cartella_prodotti(percorso_cartella)`. It is read-only. Look at:
   - `nuovi`: the products to create, each with `percorso_categoria`, `percorsi_immagini`,
     `testo_grezzo` and `varianti` (the parsed `varianti:` line, or null);
   - `gia_presenti`: already in the catalog, skip them;
   - `da_controllare`, `conflitti_categorie`, each product's `problemi_categorie` / `avviso`.
3. **Stop on category problems.** A category name must exist **only once** in the whole tree.
   If the scan reports `problemi_categorie`, `conflitti_categorie` or folders in
   `da_controllare`, do **not** create those products: report the problem to the user exactly as
   it is (where the category is, where the folder wants it) and let them fix folders or
   categories. Never work around it, e.g. by creating the category somewhere else. The other
   products can go ahead.
4. **Tell the user the plan** in one short list: how many new products, which are variable,
   which categories will be created (`categorie_da_creare`), what is skipped and why.
5. **Write the texts** for each product from its `testo_grezzo` and photos: title,
   HTML description (H2/H3 subheadings, the focus keyphrase used naturally at least twice and in
   one subheading, at least one internal link), focus keyphrase, SEO title (up to ~60
   characters), meta description (~120-160 characters), one descriptive ALT per image (same order
   as `percorsi_immagini`), price with a dot as decimal separator. Use **only facts that are in
   the text or visible in the photos**: never invent specifications, materials, awards or
   variation values. If the price is missing or ambiguous, ask.
6. **Create.**
   - Simple product: `crea_prodotto(...)` passing `percorso_categoria` from the scan.
   - Product with variations: see below.
   Both create a **draft**, set SEO and image ALT, and create missing categories one inside the
   other. After each creation read `avvisi_seo` and fix what it reports (rewrite the description
   and call the tool again only if the user agrees, or note it for the SEO pass).
7. **Report**: created products (title, category path, variations), skipped ones with the
   reason, open warnings. Remind the user that they are drafts to review before publishing.

## Products with variations

Use `crea_prodotto_variabile`. All variations get the **same price** and **no stock
management**; per-variation prices, stock and photos are changed later in wp-admin. Limits: at
most 4 attributes and 50 variations.

There are two ways to give the attributes, exactly one per call:

- **Precise (`riga_varianti`)**: if the scan returned `varianti` (the text file had a line
  starting with `varianti:`), pass `varianti["riga"]` as it is, e.g.
  `Colore: Nero, Bianco | Memoria: 256 GB, 512 GB`. If `varianti["errori"]` is not empty, do not
  guess: show the errors and ask the user to fix the line. The keyword `varianti:` is Italian on
  purpose; `variants:` and `variations:` are accepted as aliases.
- **Automatic (`attributi`)**: if there is no such line, work the attributes out of the free text,
  e.g. `{"Color": ["Black", "White"], "Memory": ["256 GB"]}`. This is where mistakes happen, so:
  use only values **literally written** in the text, no "typical" values for the model, no
  descriptive sentences mistaken for variations; if the text is ambiguous, ask.

**Always preview first**: call with `anteprima=True` (the default). It writes nothing and returns
the variations that would be created and whether the category is new.
- With `riga_varianti`, if the preview matches the line you may create right away.
- With `attributi`, **show the preview to the user and wait for their ok**. If they change a
  variation, preview again.

Then call again with `anteprima=False`. Check `avvisi_seo`: the SEO title and focus keyphrase
must not name a single variation (e.g. "Black hoodie" when there are other colors), the
description should mention the real variation values, and no prices in the texts.

## Errors you may see

- `409` "The category «X» already exists as «A > X», but the folder wants it in «B > X»":
  same rule as step 3, report it, create nothing.
- "Image not found": image paths are paths on the MCP server's computer; ask for the right one.
- "There are N combinations: at most 50 variations": reduce values or split the product.
- "The single price of the variations must be a number greater than zero": write it like
  `702.50`, no currency symbol.
- A plugin error about an unknown type or route: the plugin on the site is older than the server;
  the user must install the plugin zip with the same version number.
