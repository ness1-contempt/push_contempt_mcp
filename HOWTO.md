# How to install everything, from scratch

🇮🇹 *[Versione italiana](HOWTO.it.md).*

End-to-end guide: WordPress plugin `push_contempt` + MCP server
`push_contempt_mcp` + connecting the AI assistant. For the details of each
piece (available tools, REST endpoints, code structure) see the corresponding
repo's `README.md` — this guide covers only the order of the steps.

## Prerequisites

- WordPress 6.4+ with WooCommerce active (and ideally [Yoast SEO](https://wordpress.org/plugins/wordpress-seo/),
  otherwise the SEO fields stay unused).
- [`uv`](https://docs.astral.sh/uv/) to install and run the MCP server (Python
  3.13+ is managed by `uv` itself, no need to install it separately).
  Installation instructions per system:

  **Windows** (PowerShell):
  ```powershell
  powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
  ```

  **macOS / Linux** (terminal):
  ```sh
  curl -LsSf https://astral.sh/uv/install.sh | sh
  ```

- An AI assistant with MCP support (Claude Code, Claude Desktop, Cursor,
  Windsurf, ...).
- `git`/`node`/`npm` are needed **only** if you install the plugin from source
  (see step 1, option B) — with the ready zip from the Releases page they are
  not needed.

## 1. Install the WordPress plugin

**Option A — from wp-admin, no terminal (recommended):**

From the **Releases** page of the `push_contempt` repo download
`push_contempt-X.Y.Z.zip` (already built). Then wp-admin → Plugins → Add New →
Upload Plugin → choose the zip → Install → Activate.

> It does not work with "Code → Download ZIP" from the repo's main page: that
> downloads only the source code, without the build of the React admin — the
> plugin activates but its page stays empty. You need the zip from the
> Releases page.

**Option B — from source** (for development, the same on Windows/macOS/Linux
once a terminal is open in the `wp-content/plugins` folder):

```sh
cd wp-content/plugins
git clone https://github.com/ness1-contempt/push_contempt.git
cd push_contempt
npm install
npm run build
```

In both cases, activate "Push Contempt" from wp-admin → Plugins. The "Push
Contempt" menu item appears (it requires the `manage_woocommerce` capability).
Its interface follows the WordPress language (English, or Italian on an Italian
site).

## 2. Generate the credentials

In the "Push Contempt" menu → **Settings** tab, press "Generate credentials".
Three values appear (`WP_SITE_URL`, `WP_APP_USER`, `WP_APP_PASSWORD`): keep
them at hand, they are needed in step 3. They are a native WordPress
Application Password and do not expire by themselves.

## 3. Install the MCP server

Same commands on Windows (PowerShell/CMD), macOS and Linux, from a terminal:

```sh
git clone https://github.com/ness1-contempt/push_contempt_mcp.git
cd push_contempt_mcp
uv sync
```

Copy `.env.example` to `.env`:

- Windows (PowerShell): `copy .env.example .env`
- macOS / Linux: `cp .env.example .env`

Open `.env` and paste the three values from step 2 (`WP_SITE_URL`,
`WP_APP_USER`, `WP_APP_PASSWORD`). The other fields (`WP_ADMIN_*`) are needed
only by some specific tools — see the "Configuration" section of this repo's
`README.md`.

If you want the competitor scorecard in the plugin's SEO tab in Italian, also
add `PUSH_CONTEMPT_LANG=it` (it is English by default).

If you will use the tools that go through browser automation (single price
change, category SEO), also install Playwright's browser (same command on all
systems):

```sh
uv run playwright install chromium
```

## 4. Connect the AI assistant

The repo already contains a ready `.mcp.json`: opening the
`push_contempt_mcp` folder with **Claude Code**, the server is detected
automatically — on any operating system.

For **Claude Desktop** or other clients, add the same block to the client's
configuration file. The file path changes per system:

| System | Path (Claude Desktop) |
|---|---|
| Windows | `%APPDATA%\Claude\claude_desktop_config.json` |
| macOS | `~/Library/Application Support/Claude/claude_desktop_config.json` |
| Linux | `~/.config/Claude/claude_desktop_config.json` |

```json
{
  "mcpServers": {
    "push_contempt_mcp": {
      "command": "uv",
      "args": ["run", "--directory", "<absolute-path-to-push_contempt_mcp>", "push_contempt_mcp"]
    }
  }
}
```

The `<absolute-path-to-push_contempt_mcp>` is written in your system's format,
e.g. `C:\Users\name\push_contempt_mcp` on Windows or
`/home/name/push_contempt_mcp` on macOS/Linux.

## 4b. Install the skills (Claude Code)

The skills teach the assistant the workflows and their rules:

```sh
uv run push_contempt_mcp_install_skills
```

Restart Claude Code afterwards (and run it again after every `git pull`).

## 5. Check

Ask the AI assistant to check the products below the stock threshold or the
catalog's SEO status (tools `prodotti_sotto_scorta` /
`lista_stato_seo_prodotti`): if it answers with real data from the site, the
connection works. The tool names are Italian; you can talk to the assistant in
your own language.

## 6. Use the SEO tab with competitors

With everything connected, the plugin's **SEO** tab shows two things fed by
the AI assistant:

- **Competitors and comparison**: ask the assistant to analyze a site
  ("Analyze the site https://… and tell me how its SEO is"; `uv run playwright
  install chromium` is needed only for sites that block simple requests). The
  scores appear in the tab. Have your own site analyzed too, to see it as «Your
  site» and compare it area by area.
- **Versions of the SEO fields**: every time the assistant rewrites a product's
  SEO title, meta description and keyword, the plugin keeps the **base** (the
  starting point), the **previous** and the **current**. From the tab you go
  back to the base or the previous with a click, even on several products.

The complete explanation is in the tab's own collapsible guide and in the
plugin's `README.md` (section «The SEO tab»).
