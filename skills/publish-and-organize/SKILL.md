---
name: publish-and-organize
description: Publish WooCommerce product drafts and create or move product categories with the push_contempt_mcp tools (prodotti_in_bozza, pubblica_prodotti, lista_categorie_prodotti, crea_categoria_prodotti, sposta_categoria_prodotti), always with a preview and the user's explicit yes. Use when the user asks to publish drafts, put products online, create a category, move or reorganize categories. Also for "pubblica le bozze", "metti online i prodotti", "sposta la categoria", "crea la categoria".
---

# Publish drafts and organize categories

These actions **change the public site**: publishing makes products visible to everyone, moving
a category changes its address. They are always done in **two steps**, and the second step only
after a **clear yes from the user to that exact list**.

Tool names, parameters and result keys are Italian on purpose; talk to the user in their language.

## The two-step rule

1. Call the tool with `anteprima=True` (the default). Nothing changes; you get what would happen
   and a `codice_conferma`.
2. Show the user the **whole** preview (lists, warnings, reasons, addresses) and **ask
   explicitly** whether to proceed.
3. Only after their yes, call again with `anteprima=False` and that `codice_conferma`.

- A generic request ("publish everything", "put the drafts online") is **not** a yes: still
  preview and ask.
- If the list changes, the user adds something, or the plugin answers that the confirmation code
  is no longer valid (something changed after the preview), **preview again** and ask again.
- Never repeat the action on items already done. Never invent a confirmation code.

## Publishing drafts

1. `prodotti_in_bozza()` lists the drafts, most recent first. Agree with the user which ones
   (ids).
2. `pubblica_prodotti(prodotto_ids)` — at most 50 per call. The preview splits them into:
   - `da_pubblicare`, each with categories, price and `avvisi` (no featured image, missing SEO
     title / meta description / keyphrase, only in the default category). Warnings do not block:
     tell the user and let them decide;
   - `non_pubblicabili` with `motivi` (not a draft, no title, no price, broken variations): these
     are fixed in wp-admin, not here;
   - `non_trovati`.
3. After the yes: `pubblica_prodotti(prodotto_ids, anteprima=False, codice_conferma=...)`. Report
   `pubblicati` (with their addresses) and `falliti`.

There is no tool to put a product back to draft: it is done from wp-admin.

## Categories

`lista_categorie_prodotti()` gives every category with `id`, `percorso` ("Clothing > T-shirts"),
level, number of products and address. Use it to find ids; never guess them.

**A category name exists only once in the whole tree.** Both tools below refuse a name that is
already used anywhere (with any capitalization) and say where it is. Maximum depth: 5 levels.

### Create an empty category: `crea_categoria_prodotti(nome, madre_id)`

Needed only when the category must exist **before** it has products (e.g. create "Clothing" to
move "T-shirts" under it). New products already create their categories from the folder path.
The preview shows `percorso_dopo`; an empty category is visible to no one, so there is no
confirmation code: the user's ok to the path is enough, then call with `anteprima=False`.

### Move a category: `sposta_categoria_prodotti(categoria_id, nuova_madre_id)`

Moves the category **with all its subcategories** under another one (`nuova_madre_id`), or to
the root with 0. Products stay in their categories. The preview shows path and address before
and after, the subcategories, the products in the branch and the warnings. Always tell the user:

- the category's **address changes** (e.g. `/product-category/t-shirts/` becomes
  `/product-category/clothing/t-shirts/`); WordPress does **not** create a 301 redirect: the old
  address keeps answering with the new one as canonical; a permanent redirect must be set up
  separately if they want one;
- if the shop's product permalinks include the category, the **product addresses change too**
  (the preview says how many).

Refused: moving the default category, moving a category into itself or one of its
subcategories, exceeding 5 levels, "moving" where it already is.

## After the action

The tools empty the site cache by themselves. If the site still looks old, `purga_cache_sito()`;
with a page-cache plugin other than LiteSpeed Cache the user may need to empty it from its own
settings.
