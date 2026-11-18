---
name: write-blog-articles
description: Write articles for a WooCommerce shop's blog and save them as drafts with the push_contempt_mcp tools (leggi_brief_blog, salva_brief_blog, contesto_blog, crea_articolo_bozza, aggiorna_articolo_bozza, carica_immagine_blog), following the shop's brief and the AEO/GEO rules, with verified facts only. Use when the user asks to write blog posts or articles, plan blog content or set up the blog brief. Also for "scrivi articoli per il blog", "prepara il piano del blog".
---

# Write blog articles (always drafts)

Articles are **always saved as drafts**: there is no tool to publish them and you must never
try. A person rereads and publishes them from wp-admin.

Tool names, parameters and result keys are Italian on purpose; talk to the user in their language.

## 1. Brief

`leggi_brief_blog()` returns topic, audience, tone, language (`lingua`), length
(`lunghezza_parole`), articles per session (`n_articoli`), product categories, notes and
`ottimizza_aeo_geo`. If `compilato` is false (no topic), ask the user for topic, audience and tone
(or take them from their request) and save **only what they said or confirmed** with
`salva_brief_blog(...)`; only the fields passed change.

## 2. Context

`contesto_blog()` returns the shop, the brief, product and blog categories, the best-selling
products (with `url`, `immagine_id`, `immagine_url`) and `articoli_esistenti`.

## 3. Plan, then wait

Propose the plan: for each article a title, a key phrase and the products to link. Do not repeat
topics of `articoli_esistenti`; at most `n_articoli` articles. **Wait for the user's ok** before
writing.

## 4. Write

- HTML with H2/H3 (no H1: the title already is one), in the brief's `lingua`, with its tone and
  notes, about `lunghezza_parole` long.
- **Only verifiable information**: look for sources on the web if you have a search tool and link
  at least one authoritative source. Never invent data, statistics, quotes, awards or product
  features; if you do not know something, do not write it. No prices (they change).
- Internal links only to the real addresses from `contesto_blog`.
- If `ottimizza_aeo_geo` is on, the brief includes `regole_aeo_geo`: apply them (questions as
  subheadings with a 40-60 word answer, real lists and tables, a closing FAQ, original content).
  If a rule would push you to write something unverified, the rule of not inventing wins.
- If you take inspiration from a competitor, check the text with `controlla_somiglianza` and let
  the user choose the accepted level before saving (see `competitor-inspiration`).

## 5. Images

Do not generate images. Reuse `immagine_id` / `immagine_url` of the products from
`contesto_blog`, or upload the user's files with `carica_immagine_blog(percorso, alt)` (a
descriptive ALT is mandatory; the path is on the MCP server's computer). Set a featured image.

## 6. Save and fix

`crea_articolo_bozza(titolo, contenuto, frase_chiave_focus, titolo_seo, meta_description,
categoria, tag, estratto, immagine_evidenza_id, prodotti_ids)`: SEO title up to 60 characters,
meta description 120-160. It returns `articolo_id`, `url_modifica` and `avvisi` (keyphrase use,
H2, lengths, links, featured image, leftover placeholders): fix them with
`aggiorna_articolo_bozza(articolo_id, ...)` (only the fields passed change).

An already used title is refused: tell the user, do not force it with `consenti_duplicato`
unless they want it. A published article cannot be edited from here.

## 7. Report

For each article: title, words, links, `url_modifica` and the warnings left. Remind the user that
drafts must be reviewed by a person (facts, sources, links) before going out.
