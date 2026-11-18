"""Browser automation for WooCommerce's "sensitive" operations.

Two-phase pattern, designed to have the user review the operation before it
becomes final:
  1. `prepara_*`  fills in the form and STOPS before the submit, returning
     a screenshot to check.
  2. `conferma_modifica_in_corso` / `annulla_modifica_in_corso` carry out (or
     discard) the change remembered from step 1.

RULE: no browser stays open after use. Each tool opens its own browser
with `_browser_loggato()` and always closes it before returning, even if it fails.
Between "prepara" and "conferma" there is therefore no open window: "prepara"
remembers what it wanted to do (and the starting value), "conferma" reopens the
browser, checks again that the value has not changed in the meantime and only
then saves.

It uses Playwright in synchronous mode: this works because the MCP tool is a
synchronous function, run by the SDK in a separate thread.

Interface language: the selectors that depend on visible labels of wp-admin or of
Yoast accept both the Italian and the English label.
"""

import os
import re
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from dotenv import load_dotenv
from playwright.sync_api import BrowserContext, Page, sync_playwright
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from push_contempt_mcp import rest
from push_contempt_mcp.connessione import verifica_tls

load_dotenv()

SCREENSHOT_DIR = Path(__file__).resolve().parent.parent.parent / ".screenshots"
SCREENSHOT_DIR.mkdir(exist_ok=True)

# wp-admin session cookies saved on disk: after the first login (which may
# require a reCAPTCHA to be ticked by hand) later logins are no longer
# needed as long as the cookie is valid ("Remember me" = ~14 days). It contains a
# valid session: it is in .gitignore and is created with 600 permissions.
STATE_FILE = Path(__file__).resolve().parent.parent.parent / ".auth" / "wp_admin_state.json"

# How long to wait for the user to complete the reCAPTCHA in the browser window.
ATTESA_RECAPTCHA_MS = 120_000

# The prepared and not yet confirmed price change (in memory only: no browser left open).
_in_sospeso: dict | None = None

# After this time a prepared and unconfirmed change is no longer valid: the page
# may have changed, "prepara" is done again.
VALIDITA_MODIFICA_SECONDI = 30 * 60

_PATTERN_SFIDA_MATEMATICA = re.compile(r"(\d+)\s*([+\-×x*])\s*(\d+)\s*=")


def _calcola_sfida(testo: str) -> int | None:
    """Read an equation like "7 + 2 =" from the text and calculate its result."""
    corrispondenza = _PATTERN_SFIDA_MATEMATICA.search(testo)
    if not corrispondenza:
        return None
    a, operatore, b = corrispondenza.groups()
    a, b = int(a), int(b)
    return {"+": a + b, "-": a - b}.get(operatore, a * b)


def _risolvi_sfida_antibot(page: Page) -> bool:
    """Altervista sometimes interposes, in place of the login, a challenge like
    "Solve this math problem to prove you are not a
    bot" (shown in Italian on Italian hosting): it is plain text in the page (not
    an image), so it is read and solved without needing a screenshot. After solving
    it the login must be done again from the start (the page itself says so).
    Returns True if the challenge was there and was handled.
    """
    testo = page.inner_text("body")
    if "problema di matematica" not in testo:
        return False

    risultato = _calcola_sfida(testo)
    if risultato is None:
        return False

    page.locator("input[type=text], input[type=number]").first.fill(str(risultato))
    page.get_by_role("button", name=re.compile("Continua")).click()
    page.wait_for_load_state("domcontentloaded")
    return True


def _risolvi_sfida_nel_form(page: Page) -> bool:
    """The login form has a Jetpack Protect challenge of its own ("9 + 1 = [ ]",
    field #jetpack_protect_answer): it is a plain addition, solved here.
    Returns True if the field was there and was filled in.
    """
    if page.locator("#jetpack_protect_answer").count() == 0:
        return False

    risultato = _calcola_sfida(page.inner_text("label[for=jetpack_protect_answer]"))
    if risultato is None:
        return False

    page.fill("#jetpack_protect_answer", str(risultato))
    return True


def _completa_recaptcha(page: Page) -> None:
    """The reCAPTCHA v2 ("I'm not a robot") CANNOT be solved by code, and that is
    the whole point: here we only try clicking the box (sometimes Google
    accepts it by itself) and then wait for the user to complete it in the
    browser window (headed), if needed. The token appears in the textarea
    #g-recaptcha-response when the challenge is passed.
    """
    if page.locator(".g-recaptcha").count() == 0:
        return

    # The .g-recaptcha div is in the HTML right away, but the token textarea is created
    # by Google's script when it has finished rendering the widget.
    page.wait_for_selector("#g-recaptcha-response", state="attached", timeout=15000)

    def _token_presente() -> bool:
        return bool(page.eval_on_selector("#g-recaptcha-response", "el => el.value"))

    if _token_presente():
        return

    try:
        page.frame_locator("iframe[title=reCAPTCHA]").locator("#recaptcha-anchor").click(
            timeout=5000
        )
    except PlaywrightError:
        pass  # never mind: the user takes care of it in the window

    try:
        page.wait_for_function(
            "() => document.querySelector('#g-recaptcha-response')?.value",
            timeout=ATTESA_RECAPTCHA_MS,
        )
    except PlaywrightTimeoutError:
        raise RuntimeError(
            "wp-admin login reCAPTCHA not completed within "
            f"{ATTESA_RECAPTCHA_MS // 1000}s: tick 'I'm not a robot' in the "
            "browser window opened by the MCP server and try again. Once "
            "logged in, the session is saved and it will not need repeating."
        ) from None


def _esegui_login(page: Page, site: str, tentativi_rimasti: int = 2) -> None:
    page.goto(f"{site}/wp-login.php", wait_until="domcontentloaded")
    if _risolvi_sfida_antibot(page):
        page.goto(f"{site}/wp-login.php", wait_until="domcontentloaded")

    page.fill("#user_login", os.environ["WP_ADMIN_USER"])
    page.fill("#user_pass", os.environ["WP_ADMIN_PASSWORD"])
    page.check("#rememberme")  # long-lived cookie: fewer future logins
    _risolvi_sfida_nel_form(page)
    _completa_recaptcha(page)
    page.click("#wp-submit")
    # wp-admin polls continuously (Heartbeat API): "networkidle" never
    # resolves there, so we wait for a concrete element of the destination
    # page (login succeeded, error message, or the anti-bot challenge).
    # No "body" among the alternatives: it already exists on the login page
    # being left, and it would make us read the outcome before the POST finishes.
    esito = (
        page.locator("#wpadminbar")
        .or_(page.locator("#login_error"))
        .or_(page.get_by_text("problema di matematica"))
    )
    esito.first.wait_for(timeout=30000)

    if _risolvi_sfida_antibot(page) and tentativi_rimasti > 0:
        _esegui_login(page, site, tentativi_rimasti - 1)
        return

    if page.locator("#login_error").count():
        raise RuntimeError(f"wp-admin login rejected: {page.inner_text('#login_error').strip()}")


def _sessione_valida(context: BrowserContext, site: str) -> bool:
    """Check with a light HTTP request (same cookies as the browser, without
    navigating) whether the wp-admin session is still alive: when logged in /wp-admin/
    answers 200 with the admin bar, otherwise it redirects to wp-login.php."""
    try:
        risposta = context.request.get(f"{site}/wp-admin/", max_redirects=0, timeout=15000)
    except PlaywrightError:
        return False
    return risposta.status == 200 and 'id="wpadminbar"' in risposta.text()


def _salva_sessione(context: BrowserContext) -> None:
    STATE_FILE.parent.mkdir(mode=0o700, exist_ok=True)
    context.storage_state(path=str(STATE_FILE))
    STATE_FILE.chmod(0o600)


def _assicura_login(page: Page, site: str) -> None:
    """If the current session has expired, log in again and save it to disk."""
    if _sessione_valida(page.context, site):
        return

    _esegui_login(page, site)
    if not _sessione_valida(page.context, site):
        raise RuntimeError("wp-admin login failed: check WP_ADMIN_USER/WP_ADMIN_PASSWORD in .env")
    _salva_sessione(page.context)


@contextmanager
def _browser_loggato() -> Iterator[Page]:
    """Open a browser, restore the saved cookies and log in only if they are not enough;
    returns the page and, on leaving the `with` block, ALWAYS CLOSES the browser
    and stops Playwright, whether the work succeeds or fails. No tool must
    leave a browser open."""
    site = os.environ["WP_SITE_URL"]
    avvio = sync_playwright().start()
    browser = None
    try:
        # headless=False: the "fallback" Chromium build that Playwright downloads on
        # this host (OS not officially supported) miscalculates the position
        # of some wp-admin sidebar elements in headless mode
        # ("outside of viewport" even if visible); in headed mode the
        # rendering is correct and native clicks work without JS tricks.
        # It is also needed for the reCAPTCHA: the user must be able to see and tick it.
        browser = avvio.chromium.launch(headless=False)
        context = browser.new_context(
            ignore_https_errors=not verifica_tls(),
            viewport={"width": 1600, "height": 1200},
            storage_state=str(STATE_FILE) if STATE_FILE.exists() else None,
        )
        page = context.new_page()
        _assicura_login(page, site)
        yield page
    finally:
        _chiudi_browser(browser, avvio)


def _chiudi_browser(browser, avvio) -> None:
    """Close the browser and stop Playwright: each step is protected, so an error
    in the first does not prevent the second."""
    try:
        if browser is not None:
            browser.close()
    except PlaywrightError:
        pass  # already closed or crashed: the important thing is not to leave it open
    finally:
        try:
            avvio.stop()
        except PlaywrightError:
            pass


def _separatore_decimale_woocommerce() -> str:
    """The wp-admin price field applies a mask based on this option:
    a dot sent as the decimal is read as a thousands separator
    (e.g. "9.99" -> "999") if the site uses the comma, as in IT. It must therefore
    be translated before writing into the field.

    Read via REST (see PrezziController::handle_impostazioni), so
    it also works where the DB is not reachable from outside.
    """
    risposta = rest.get("prezzi/impostazioni", timeout=10)
    risposta.raise_for_status()
    return risposta.json()["separatore_decimale"]


def _formatta_prezzo_per_campo(prezzo: str) -> str:
    """Convert a price written with a dot as the decimal (e.g. "9.99")
    to the format the wp-admin price field expects for this site."""
    separatore = _separatore_decimale_woocommerce()
    return prezzo.replace(".", separatore) if separatore != "." else prezzo


def _screenshot(page: Page, etichetta: str) -> str:
    path = SCREENSHOT_DIR / f"{etichetta}-{uuid.uuid4().hex[:8]}.png"
    page.screenshot(path=str(path), full_page=True)
    return str(path)


def _click_js(page: Page, selector: str) -> None:
    """Click an element of wp-admin's product edit page with JavaScript.

    Playwright's actionability checks (including the viewport check)
    are unreliable on that page: they fail intermittently, regardless of
    headless/headed and of the element (sidebar, category checklist, Publish
    button...). The JS click bypasses them and always works here. It is not
    suitable for WordPress's media modal, whose Backbone/jQuery views do not
    react to a synthetic click.
    """
    page.eval_on_selector(selector, "el => el.click()")


def _apri_prodotto(page: Page, prodotto_id: int) -> None:
    site = os.environ["WP_SITE_URL"]
    page.goto(
        f"{site}/wp-admin/post.php?post={prodotto_id}&action=edit", wait_until="domcontentloaded"
    )
    page.wait_for_selector("#_regular_price")


def prepara_modifica_prezzo_prodotto(prodotto_id: int, nuovo_prezzo_regolare: str) -> dict:
    """Open the product in wp-admin and fill in the new regular price, WITHOUT saving,
    then CLOSE the browser.

    `nuovo_prezzo_regolare` must be written with a dot as the decimal separator
    (e.g. "12.50"); it is automatically translated into the site's format.

    Returns a screenshot for the user to check and remembers the
    change. To make the change effective `conferma_modifica_in_corso` must then
    be called: it reopens the browser, checks that the product's price has not
    changed in the meantime and saves.
    """
    global _in_sospeso
    prezzo_campo = _formatta_prezzo_per_campo(nuovo_prezzo_regolare)
    with _browser_loggato() as page:
        _apri_prodotto(page, prodotto_id)
        prezzo_prima = page.input_value("#_regular_price")
        page.fill("#_regular_price", prezzo_campo)
        screenshot = _screenshot(page, f"prezzo-{prodotto_id}-preview")

    _in_sospeso = {
        "prodotto_id": prodotto_id,
        "prezzo_campo": prezzo_campo,
        "prezzo_prima": prezzo_prima,
        "preparata_alle": time.monotonic(),
    }
    return {
        "stato": "in_attesa_di_conferma",
        "prodotto_id": prodotto_id,
        "prezzo_attuale": prezzo_prima,
        "nuovo_prezzo_regolare": nuovo_prezzo_regolare,
        "screenshot": screenshot,
        "nota": "Form filled in but NOT saved, and the browser has been closed. Check the "
        "screenshot, then call conferma_modifica_in_corso to save (it reopens the browser and "
        "checks the price again) or annulla_modifica_in_corso to discard.",
    }


def _modifica_in_sospeso_valida() -> tuple[dict | None, dict | None]:
    """(change, error): the prepared change if there is one and it is still valid,
    otherwise the error to return."""
    global _in_sospeso
    if _in_sospeso is None:
        return None, {"stato": "errore", "nota": "No change pending."}
    if time.monotonic() - _in_sospeso["preparata_alle"] > VALIDITA_MODIFICA_SECONDI:
        _in_sospeso = None
        return None, {
            "stato": "errore",
            "nota": "The prepared change has expired (more than 30 minutes): redo "
            "prepara_modifica_prezzo_prodotto.",
        }
    return _in_sospeso, None


def conferma_modifica_in_corso() -> dict:
    """Save the price change prepared by `prepara_modifica_prezzo_prodotto`:
    reopens the browser, checks again that the product's price is still the starting
    one (otherwise it saves nothing), clicks 'Update' and CLOSES the browser."""
    global _in_sospeso
    modifica, errore = _modifica_in_sospeso_valida()
    if errore:
        return errore

    with _browser_loggato() as page:
        _apri_prodotto(page, modifica["prodotto_id"])
        prezzo_ora = page.input_value("#_regular_price")
        if prezzo_ora != modifica["prezzo_prima"]:
            _in_sospeso = None
            return {
                "stato": "annullato",
                "prodotto_id": modifica["prodotto_id"],
                "nota": f"The product's price changed after the preparation (it was "
                f"«{modifica['prezzo_prima']}», now «{prezzo_ora}»): I saved nothing. "
                "Redo prepara_modifica_prezzo_prodotto.",
            }
        page.fill("#_regular_price", modifica["prezzo_campo"])
        _click_js(page, "#publish")
        page.wait_for_selector("#message")
        screenshot = _screenshot(page, "dopo-salvataggio")

    _in_sospeso = None
    return {"stato": "salvato", "prodotto_id": modifica["prodotto_id"], "screenshot": screenshot}


def annulla_modifica_in_corso() -> dict:
    """Discard the prepared price change, without saving. There is no
    browser to close: after `prepara_*` it is already closed."""
    global _in_sospeso
    if _in_sospeso is None:
        return {"stato": "errore", "nota": "No pending change to cancel."}
    _in_sospeso = None
    return {"stato": "annullato"}


def _scrivi_campo_draftjs(page: Page, selettore: str, testo: str) -> None:
    """Yoast's title/meta description fields (also on taxonomy terms) are
    React/Draft.js editors, not <input>: .fill() does not update them. We click,
    select all and retype.
    """
    campo = page.locator(selettore)
    campo.click()
    page.keyboard.press("Control+A")
    page.keyboard.press("Backspace")
    page.keyboard.type(testo)


def aggiorna_seo_categoria(term_id: int, titolo_seo: str, meta_description: str) -> dict:
    """Write the SEO title and meta description of a product category (taxonomy
    product_cat) going through the wp-admin UI.

    Unlike products, for taxonomy terms Yoast does not re-read its own
    fields if written via the DB directly (even after a reindex): the real
    save of the category edit page must be used, which correctly updates
    Yoast's internal indexable.
    """
    site = os.environ["WP_SITE_URL"]
    url = f"{site}/wp-admin/term.php?taxonomy=product_cat&tag_ID={term_id}&post_type=product"
    with _browser_loggato() as page:
        page.goto(url, wait_until="domcontentloaded")
        page.wait_for_selector("#name")
        page.wait_for_timeout(1500)  # the Yoast metabox (React) mounts after the DOM ready

        _scrivi_campo_draftjs(page, "#yoast-google-preview-title-metabox", titolo_seo)
        _scrivi_campo_draftjs(page, "#yoast-google-preview-description-metabox", meta_description)

        page.wait_for_timeout(500)
        page.click("input[type=submit][value='Aggiorna'], input[type=submit][value='Update']")
        page.wait_for_selector("#name")

    return {
        "stato": "aggiornato",
        "term_id": term_id,
        "titolo_seo": titolo_seo,
        "meta_description": meta_description,
    }


_INTESTAZIONE_CATEGORIA = re.compile(
    r"^(Problemi|Miglioramenti|Risultati buoni|Problems|Improvements|Good results) \(\d+\)$"
)
_NOME_CHIAVE_CATEGORIA = {
    "Problemi": "problemi",
    "Problems": "problemi",
    "Miglioramenti": "miglioramenti",
    "Improvements": "miglioramenti",
    "Risultati buoni": "risultati_buoni",
    "Good results": "risultati_buoni",
}
# Yoast's analysis panel, in the two interface languages the server knows (it, en).
_RE_RISULTATI_ANALISI = re.compile(r"Risultati dell'analisi|Analysis results", re.IGNORECASE)
_RE_SCHEDA_ANALISI_SEO = re.compile(r"Analisi SEO|SEO analysis", re.IGNORECASE)
_RE_FRASE_CORRELATA = re.compile(r"Aggiungi una frase chiave correlata|Add related keyphrase")


def _analisi_seo_da_testo(blocco: str) -> dict:
    """Split the raw text of Yoast's "Analysis results" panel ("Risultati
    dell'analisi" in Italian) into its three categories. The block is a sequence of
    paragraphs separated by an empty line: a heading ("Problems (1)" / "Problemi (1)")
    followed by the paragraphs of that category, up to the next heading. The last
    line of each paragraph is the one checked, so the very first heading (which in
    the text is preceded by "Analysis results\\n" on the same paragraph line)
    is recognized anyway.
    """
    sezioni: dict = {"problemi": [], "miglioramenti": [], "risultati_buoni": []}
    categoria_corrente = None

    for paragrafo in blocco.split("\n\n"):
        paragrafo = paragrafo.strip()
        if not paragrafo:
            continue
        corrispondenza = _INTESTAZIONE_CATEGORIA.match(paragrafo.splitlines()[-1])
        if corrispondenza:
            categoria_corrente = _NOME_CHIAVE_CATEGORIA[corrispondenza.group(1)]
            continue
        if categoria_corrente:
            sezioni[categoria_corrente].append(paragrafo)

    return sezioni


def leggi_analisi_seo_yoast(prodotto_id: int) -> dict:
    """Open the product in wp-admin and read Yoast's REAL verdict
    (problems/improvements/good results), not our approximation
    in seo_tools.valida_contenuto_seo: Yoast calculates its analysis in client-side
    JS in the editor, there is no REST API that gives the same
    detail, so it must be read from there.
    """
    site = os.environ["WP_SITE_URL"]
    url = f"{site}/wp-admin/post.php?post={prodotto_id}&action=edit"
    with _browser_loggato() as page:
        page.goto(url, wait_until="domcontentloaded")
        page.wait_for_selector("#wpseo-metabox-root")

        risultati = page.get_by_text(_RE_RISULTATI_ANALISI).first
        page.wait_for_timeout(1500)  # Yoast calculates the analysis asynchronously after the mount
        if not risultati.is_visible():
            page.get_by_text(_RE_SCHEDA_ANALISI_SEO).first.click()
        risultati.wait_for(timeout=15000)

        testo = page.inner_text("#wpseo-metabox-root")
    trovato = _RE_RISULTATI_ANALISI.search(testo)
    inizio = trovato.start() if trovato else -1
    correlata = _RE_FRASE_CORRELATA.search(testo)
    blocco = testo[inizio : correlata.start() if correlata else None]

    return {"prodotto_id": prodotto_id, **_analisi_seo_da_testo(blocco)}
