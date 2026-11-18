---
name: improve-product-content
description: Improve WooCommerce product descriptions, image ALT texts and links in descriptions with the push_contempt_mcp tools (analizza_link_prodotti, leggi_descrizione_prodotto, aggiorna_descrizione_prodotto, leggi_alt_immagini_prodotto, aggiorna_alt_immagini_prodotto, ripristina_descrizione_prodotti). Use when the user asks to rewrite or expand descriptions, add missing outgoing or internal links, fix missing or weak image ALT texts, or restore an older description. Also for "riscrivi la descrizione", "aggiungi un link in uscita", "sistema gli ALT delle immagini".
---

# Improve product content: descriptions, links, image ALT

Three related jobs on the product page's text. The plugin keeps every description's **base**
and **previous** version, so a rewrite can always be undone.

Tool names, parameters and result keys are Italian on purpose; talk to the user in their language.

## 1. Find what needs work

- **Links**: `analizza_link_prodotti(stato="publish", solo_senza_link_in_uscita=True)` lists the
  products without an outgoing link (the Yoast check that fails most often), with counts at the
  top. `analizza_link_prodotto(prodotto_id)` shows one product's internal, external and other
  links.
- **ALT**: `leggi_alt_immagini_prodotto(prodotto_id)` gives each image (featured, gallery and,
  for variable products, the variations' images with `ruolo` "variante") with its `problema`:
  `mancante` (empty), `senza_parola_chiave` (no focus keyphrase) or null.
- **Descriptions**: `leggi_descrizione_prodotto(prodotto_id)` returns the current long and short
  description (HTML) and the saved versions.

Propose a short plan (which products, which job) and get the user's ok.

## 2. Rewrite a description

Read the current one first. Write HTML (the post filter keeps normal tags, removes scripts):
- H2/H3 subheadings (no H1), the focus keyphrase used naturally at least twice and in one
  subheading;
- at least one **internal link** (another product or the category, real addresses only) and one
  **outgoing link** to an authoritative source (manufacturer, official data sheet);
- only facts you know: never invent technical data, materials or claims; if information is
  missing, keep the text shorter rather than filling it;
- no prices in the text;
- for a variable product, talk about the product with its real variation values.

Show before/after, then `aggiorna_descrizione_prodotto(prodotto_id, descrizione_html,
descrizione_breve)` (omit `descrizione_breve` to keep the current short one). It empties the
site cache.

To **add just a link**, rewrite the description changing nothing else: insert the link where it
reads naturally.

## 3. Fix image ALT texts

For each image write a short ALT that describes **what is really visible** and contains the
focus keyphrase, without repeating the identical text on every image. A variation's image
describes that variation (e.g. "Black cotton hoodie"). Then
`aggiorna_alt_immagini_prodotto(prodotto_id, immagini=[{"allegato_id": 62, "alt": "..."}])` with
only the images to change (an empty ALT removes it). If an `allegato_id` does not belong to the
product nothing is written: always take the ids from `leggi_alt_immagini_prodotto`.

## Undo

Only at the user's request: `ripristina_descrizione_prodotti(prodotto_ids, versione="base")` or
`"precedente"`; the version being left becomes the "previous". There is no tool to redefine the
base: the user does it from the plugin's Content tab.

## Report

Per product: what changed (description, links added, ALTs), before/after where useful, and what
is left (e.g. products without enough information to write more).
