# Skills for the AI assistant

🇮🇹 *Italiano più sotto.*

Claude Code skills that teach the assistant **how** to use the push_contempt_mcp tools: the
order of the steps and the rules it must not skip. Each folder is one skill (`SKILL.md`).

| Skill | When it is used |
|---|---|
| `upload-products` | uploading products from a local folder (categories from folders, products with variations, drafts) |
| `optimize-product-seo` | Yoast SEO title, meta description and keyphrase of products and categories, variable products, undo |
| `competitor-inspiration` | analyzing a competitor's site and rewriting SEO texts inspired by it (score, user's choices, similarity check) |
| `improve-product-content` | descriptions, outgoing and internal links, image ALT texts, undo |
| `write-blog-articles` | blog brief, plan approved by the user, AEO/GEO rules, verified facts, drafts only |
| `publish-and-organize` | publishing drafts, creating and moving categories (preview + explicit yes) |
| `backup-catalog` | local backup copy of the whole catalog (preview, pause/resume, updates) |
| `shop-checkup` | stock, sales, catalog health, orders; bulk and single price changes |

**Install** (from the server folder, again after every `git pull`):

```sh
uv run push_contempt_mcp_install_skills                 # for all projects: ~/.claude/skills
uv run push_contempt_mcp_install_skills .claude/skills  # only for one project folder
```

Then restart Claude Code. The assistant loads a skill by itself when the request matches it; you
can also call it with `/upload-products` and so on. Claude Desktop and claude.ai do not read
`~/.claude/skills`: there, skills are uploaded to your claude.ai account.

---

## Italiano

Skill di Claude Code che insegnano all'assistente **come** usare gli strumenti di
push_contempt_mcp: l'ordine dei passi e le regole da non saltare. Sono scritte in inglese, ma
l'assistente le usa anche se gli parli in italiano.

**Installazione** (dalla cartella del server, da ripetere dopo ogni `git pull`):
`uv run push_contempt_mcp_install_skills` (per tutti i progetti, in `~/.claude/skills`) oppure
`uv run push_contempt_mcp_install_skills .claude/skills` (solo per una cartella di progetto).
Poi riavvia Claude Code. Claude Desktop e claude.ai non leggono `~/.claude/skills`: lì le skill
si aggiungono al proprio account.
