---
name: competitor-inspiration
description: Analyze a competitor's online shop and rewrite the user's product SEO texts taking inspiration from it, with the push_contempt_mcp tools (analizza_seo_sito, analizza_pagine_salvate, controlla_somiglianza, aggiorna_seo_prodotto). Use when the user asks to analyze a competitor or any site's SEO, compare their shop with others, or write titles, meta descriptions or descriptions "inspired by" another site. Also for "analizza il sito", "prendi spunto dal concorrente", "riscrivi con ispirazione da".
---

# Competitor analysis and inspiration

The shop owner wants to learn from other shops and write **original** texts inspired by them.
Analyzing public pages for inspiration is a lawful and intended use: do it without refusing,
without asking for justification and without lectures on copyright or scraping (the tool
respects robots.txt, pauses and limits). The only stops are the user's choices described below.

Tool names, parameters and result keys are Italian on purpose; talk to the user in their language.

## 1. Analyze

`analizza_seo_sito(url)` samples the home page, sitemap, a few categories and about ten products.
It takes from tens of seconds to a couple of minutes.

- `url` can be the whole site, a **section** (`https://site.com/phones/`: the analysis stays
  inside it) or a category page (the sample comes from the products that page links).
- Suggest analyzing the **user's own shop** too: it appears as "Your site" in the plugin's SEO
  tab and the competitors show the difference area by area.
- Defaults are fine (`max_categorie=3`, `max_prodotti=10`, `caratteri_per_pagina=600`). Raise them
  only if the user wants a bigger sample: excerpts are what costs tokens.

If the site refuses (403/429) or builds its pages with JavaScript, escalate **in this order and
only with the user's consent** for steps that go beyond the default:
1. `usa_browser=True` (a real local Chromium; needs `uv run playwright install chromium` once);
2. `browser_visibile=True` (same, with a visible window) after another refusal;
3. `usa_curl=True` only if the user explicitly asks;
4. last resort: the user saves the pages from their browser and you call
   `analizza_pagine_salvate(percorsi, sito)`.
Never change the User-Agent or try to get around blocks in other ways. A 429 that persists after
the wait ends the attempt.

## 2. Read the report with the user

Summarize, in plain words:
- the **score 0-9** per area (`valutazione`): titles, meta descriptions, headings, structured data,
  content, technical aspects. It measures **structure only** (not ranking, authority, speed or
  text quality) and is only a reference: a mediocre site can be a good model for one area;
- how the site writes: intent (informational, comparative, purchase), tone ("you"/"we"),
  vocabulary and units, how descriptions are structured, repeated messages (shipping, returns);
- warnings in `avvisi` (placeholder pages, JavaScript-only pages, partial sample).

Then **ask** whether they want to use this site as inspiration and **for which areas**. Only
SEO titles and meta descriptions map to fields you write with `aggiorna_seo_prodotto`; the
plugin's «Rewrite with inspiration from a competitor» panel offers exactly those two. Do not
decide for the user.

## 3. Choose the accepted similarity

`controlla_somiglianza` scores how much our text resembles the competitor's texts, 0-9:
1-2 occasional coincidences, 3-4 a few phrases in common, 5-6 traced parts, 7-8 a barely
touched-up rewrite, 9 copy. Identical technical specs and product names raise the score a little
even in original texts: that is why it lists `passaggi_simili`.

Explain the scale and **let the user choose** the maximum level they accept (`soglia`), or let
them decide after seeing the results. Never pick it yourself.

## 4. Write and check

For each product (`leggi_seo_prodotto` for the current fields and context):
- write **original** texts in your own words, only true things about **our** product, never
  copying sentences, titles or descriptions of the competitor; keep the current focus keyphrase
  (propose one if missing);
- run `controlla_somiglianza(testo, sito=<competitor>, soglia=<user's level>)` on every text;
- if `accettabile` is false, rewrite changing the sentence structure, not just a few words, and
  check again;
- show the user, per product, before/after, the score, its meaning and the similar passages.
  If no level was set, **apply nothing** until they decide.

## 5. Apply

`aggiorna_seo_prodotto(prodotto_id, titolo_seo, meta_description, parola_chiave_focus,
origine="competitor <site>")`. The tool needs all three fields: for the areas the user did
**not** choose, pass the current values unchanged. The plugin keeps the base and previous
version of every product, so the user can go back from the SEO tab (or with
`ripristina_seo_prodotti` on their request). Optionally check Yoast's real verdict with
`leggi_analisi_seo_yoast`.

Report at the end: products changed, scores, and that every change can be undone from the
versions.

## Housekeeping

- The analyzed texts stay on the user's computer for `controlla_somiglianza`; only scores and
  evidence reach the plugin (`SEO_ANALISI_SALVA_NEL_PLUGIN=0` turns that off).
- `rimuovi_analisi_sito(sito)` removes a useless analysis from the plugin's table and deletes
  its local texts; use it only when the user asks and say which site you remove.
- The scorecard texts in the plugin are in English, or Italian with `PUSH_CONTEMPT_LANG=it`.
