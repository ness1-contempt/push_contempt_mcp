---
name: shop-checkup
description: Give a WooCommerce shop owner an overview of the shop and act on prices with the push_contempt_mcp tools (prodotti_sotto_scorta, report_vendite_prodotti, controllo_salute_catalogo, lista_ordini, dettaglio_ordine, calcola_aggiornamento_prezzi, applica_aggiornamento_prezzi, prepara_modifica_prezzo_prodotto). Use when the user asks how the shop is doing, for a report, low stock, best or never sold products, incomplete products, recent or pending orders, or to change prices (single product or a whole category). Also for "come va il negozio", "cosa manca in magazzino", "aumenta i prezzi del 10%".
---

# Shop checkup and prices

A read-only overview of the shop, with priorities, plus the two ways of changing prices.

Tool names, parameters and result keys are Italian on purpose; talk to the user in their language.

## Overview (read-only)

Run what the request needs; for "how is the shop doing" run the first three:

- **Stock**: `prodotti_sotto_scorta(soglia=5)` — out of stock first, then by increasing stock.
  Variations of variable products appear on their own rows (`variante`, e.g. "Size: L").
- **Sales**: `report_vendite_prodotti(periodo="1_mese")` (`1_mese`, `3_mesi`, `6_mesi`, `1_anno`) —
  best sellers with quantity and net revenue, plus published products never sold.
- **Catalog health**: `controllo_salute_catalogo()` — published products without featured image,
  without category, with missing/invalid price (simple products) or a too short description.
- **Orders**: `lista_ordini(stato="processing", ultime_ore=48)` and similar. Statuses are
  WooCommerce slugs: `pending`, `processing`, `on-hold`, `completed`, `cancelled`, `refunded`,
  `failed` (there is no "shipped/fulfilled" status). Time filters: `ultime_ore`,
  `piu_vecchi_di_ore`, `da`/`a` (YYYY-MM-DD). The list has no personal data beyond the city;
  `dettaglio_ordine(ordine_id)` includes the customer's personal data: use it only when really
  needed and do not repeat personal data beyond what the user asked.

Report in a short summary: what needs attention now (out of stock best sellers, orders waiting
too long, broken products), what can wait, and suggested next steps. A variable product has no
single price: read `prezzo_min` / `prezzo_max`.

## Changing prices of a category

1. `calcola_aggiornamento_prezzi(categoria, percentuale=10)` or `delta=-5` (exactly one of the
   two; `categoria` is the slug). Read-only: it lists simple products with current and new price;
   variable products are listed apart and excluded.
2. Show the list and **wait for the user's approval**; remove the products they exclude.
3. `applica_aggiornamento_prezzi(aggiornamenti)` with the approved items (each needs `id` and
   `prezzo_regolare_nuovo`). It empties the site cache. Report what changed.

## Changing the price of a single product

Two steps through wp-admin, with a screenshot to check:
1. `prepara_modifica_prezzo_prodotto(prodotto_id, "12.50")` (dot as decimal) fills in the price
   without saving and returns a screenshot and the current price. Show them to the user.
2. After their ok, `conferma_modifica_in_corso()` saves (it refuses if the price changed in the
   meantime: then prepare again); otherwise `annulla_modifica_in_corso()`. The prepared change
   expires after 30 minutes.

Prices of single variations are changed in wp-admin.
