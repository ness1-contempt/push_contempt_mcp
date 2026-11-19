---
name: backup-catalog
description: Make or update a local backup copy of a WooCommerce shop's whole catalog (products, descriptions, prices, stock, Yoast SEO, ALT texts, variations, categories, photos) in a folder on the computer, with the push_contempt_mcp tool esporta_catalogo. Use when the user asks to back up, export, save a copy of, download or archive the catalog or the products, or to update a copy made earlier. Also for "fai un backup del catalogo", "scarica tutti i prodotti sul computer", "esporta il negozio", "aggiorna la copia dei prodotti".
---

# Back up the catalog to the computer

One tool, `esporta_catalogo`, makes (or updates) a copy of the whole catalog in a folder. It only
**reads** the site: nothing on the shop changes. The copy can be big (photos), so it is always
**preview first**, and it can be **paused and resumed**.

Tool names, parameters and result keys are Italian on purpose; talk to the user in their language.

## Steps

1. **Ask where.** The folder on the computer where this server runs (a new or empty one the first
   time; the same one every time to update the copy). Do not pick a folder inside the shop's
   products-to-upload folder.
2. **Image size.** Default `dimensione_immagini="originale"` (the file as uploaded: a true
   backup, heavier). Offer `"max_1600"` (no wider than 1600 px, lighter) only if the user cares
   about space; say that it is then not an exact copy of the originals.
3. **Preview**: `esporta_catalogo(percorso_cartella, dimensione_immagini=...)` (`anteprima=True`
   is the default and writes nothing). Show the user: products to write (`nuovi`, `modificati`,
   `spostati`), `invariati`, `rimossi` (gone from the site, listed in `rimossi_dal_sito`),
   `immagini_da_scaricare` and `dimensione_da_scaricare_mb`. **Ask before going on.**
4. **Run** after their yes: the same call with `anteprima=False`. It works for up to
   `budget_secondi` (240 by default) and then answers `completato: False`: it is a pause, not a
   failure. Tell the user how far it got (`prodotti_esaminati`) and call it again, **with the
   same arguments**, until `completato: True`. Already exported and unchanged products are
   skipped, so repeating is cheap. The user can stop at any time and continue another day.
5. **Report**: what was written, what failed (`errori`: usually a photo that did not download;
   calling again retries only that), and where the copy is.

## What the folder looks like

- Folders = the category tree, like the folders used to upload products. A product is a folder
  named after it, inside its **main** category, with `descrizione.txt` (plain text; the short
  description and, for variable products, the `varianti:` line), `prodotto.json` (SKU, prices,
  stock, Yoast SEO, ALT texts, variations, all categories, status, dates) and the photos
  (`01-principale.jpg`, `02-galleria.jpg`...).
- A product in several categories lives in one folder; in the others there is a
  `<name>.collegamento.json` file pointing to it.
- Products without a category are in `Senza categoria`. Drafts, private and pending products
  are included (the status is in the JSON); the trash is not.
- `.catalogo.json` is the copy's memory (what was exported, how far a paused run got). Do not
  edit or delete it: without it the next run rewrites everything.
- Products that **left the site** are never deleted from the copy: they are moved to
  `_rimossi dal sito/<date>/`. Tell the user when there are some, because it may also mean a
  product was deleted by mistake on the site.

## Updating the copy

Run the same steps on the same folder. Only products that changed, were moved to another
category, or have missing files are rewritten. Changing `dimensione_immagini` makes it rewrite
the photos.

## Rules

- This is a one-way copy **from the site to the computer**. There is no restore from the copy to
  the site; the folder has the same structure that `scansiona_cartella_prodotti` reads, so
  products can be re-uploaded with the `upload-products` skill if ever needed (descriptions and
  photos; other fields are in the JSON for reference).
- Never delete or move files in the copy by hand while a run is paused.
- Do not invent numbers: report exactly what the tool returned.
