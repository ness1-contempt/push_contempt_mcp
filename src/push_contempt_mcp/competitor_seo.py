"""Sample-based SEO analysis of another shop's site, to take inspiration from how
it is built: structure of the titles, words used, way of describing the
products, intent, structured data.

It runs on the user's machine, not on the WordPress site (hosting often
blocks outgoing requests, see Altervista), and without AI: it downloads a few
pages, extracts the SEO fields and the text with ordinary code and returns a
compact report. Whoever calls it (the AI assistant) reads only the summary, so
the token cost does not depend on how many pages are downloaded but on how
much sample text is asked for (`caratteri_per_pagina`).

Design choices:
- Fixed and small sample (home, sitemap, a few categories, about ten
  products); the limits are parameters, with a maximum cap.
- It respects robots.txt (including Crawl-delay), introduces itself with a
  recognizable User-Agent, pauses between one request and the next and does not
  leave the given domain.
- Text counts: besides the SEO fields the report has vocabulary (recurring words and
  word pairs), style and intent signals and a short excerpt of each page's
  description, so that the assistant judges tone and way of describing the
  products (see competitor_text.py). Phrases that repeat on half of the
  pages (the site's template) are separated from the content. The excerpts are for
  analysis, not for reuse: our own texts must be written in our own words.
- It refuses private network addresses (localhost, 192.168.x.x, ...) so as not to
  use the tool against internal resources; to try it on a local site
  set SEO_ANALISI_CONSENTI_RETE_PRIVATA=1.
"""

import html
import ipaddress
import json
import os
import re
import socket
import subprocess
import time
from collections import Counter
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import requests

from push_contempt_mcp import competitor_text, seo_scorecard, text_similarity
from push_contempt_mcp.i18n import tr

USER_AGENT_TOKEN = "push_contempt_mcp-seo"
USER_AGENT = f"{USER_AGENT_TOKEN}/0.1 (+https://github.com/ness1-contempt/push_contempt_mcp)"

PAUSA_SECONDI = 1.0
PAUSA_MASSIMA_SECONDI = 10.0
TIMEOUT_SECONDI = 10
MAX_BYTE = 1_500_000
# Sitemaps are much larger than pages (the protocol allows 50 MB per file):
# with the pages' cap only the beginning would be read, and the sample would be
# skewed towards the first groups of the list.
MAX_BYTE_SITEMAP = 50_000_000
MAX_REDIRECT = 3
MAX_SITEMAP_FIGLIE = 2
RETRY_AFTER_MASSIMO_SECONDI = 120

MAX_CATEGORIE_DEFAULT = 3
MAX_PRODOTTI_DEFAULT = 10
TETTO_CATEGORIE = 10
TETTO_PRODOTTI = 30
CARATTERI_DEFAULT = 600
TETTO_CARATTERI = 2000

_SEPARATORI_TITOLO = (" | ", " - ", " – ", " — ", " • ", " · ")
_FRAGMENT_CATEGORIA = (
    "/product-category/",
    "/categoria-prodotto/",
    "/categoria/",
    "/category/",
    "/l/",  # list pages (e.g. /it-it/l/smartphone/...)
)
_FRAGMENT_COLLEZIONE = ("/collections/", "/collection/")
_FRAGMENT_PRODOTTO = ("/product/", "/products/", "/prodotto/", "/prodotti/", "/p/")


class ErroreAnalisi(Exception):
    """Expected error (network, robots.txt, invalid URL): it ends up in the report."""


class SitoBloccato(ErroreAnalisi):
    """The home page answers 403/429: the site does not accept this kind of request.
    Whoever calls can retry with another method (browser)."""

    def __init__(self, messaggio: str, retry_after: float | None = None):
        super().__init__(messaggio)
        self.retry_after = retry_after


class _Risposta:
    def __init__(self, status: int, url: str, testo: str, retry_after: float | None = None):
        self.status = status
        self.url = url
        self.testo = testo
        self.retry_after = retry_after  # secondi, dall'intestazione Retry-After


# --- rete -------------------------------------------------------------------


def _host_base(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower()
    return host.removeprefix("www.")


def _normalizza_url(url: str) -> str:
    url = url.strip()
    if not url:
        raise ErroreAnalisi("Empty URL")
    if "://" not in url:
        url = f"https://{url}"
    parti = urlsplit(url)
    if parti.scheme not in ("http", "https") or not parti.hostname:
        raise ErroreAnalisi(f"Invalid URL: {url} (http:// or https:// is required)")
    return url if parti.path else urlunsplit(parti._replace(path="/"))


def _risolvi(host: str) -> list[str]:
    try:
        return sorted({info[4][0] for info in socket.getaddrinfo(host, None)})
    except socket.gaierror as errore:
        raise ErroreAnalisi(f"Domain not reachable: {host} ({errore})") from errore


def _controlla_destinazione(url: str) -> None:
    if os.environ.get("SEO_ANALISI_CONSENTI_RETE_PRIVATA") == "1":
        return
    host = urlsplit(url).hostname or ""
    for indirizzo in _risolvi(host):
        if not ipaddress.ip_address(indirizzo.split("%")[0]).is_global:
            raise ErroreAnalisi(
                f"{host} points to a private or local network ({indirizzo}): "
                "for safety the analysis is only for public sites."
            )


def _limite_byte(url: str) -> int:
    """Cap on the response size: higher for sitemaps and robots.txt."""
    percorso = urlsplit(url).path.lower()
    return MAX_BYTE_SITEMAP if "sitemap" in percorso or percorso.endswith(".xml") else MAX_BYTE


def _decodifica(dati: bytes, codifica: str | None) -> str:
    try:
        return dati.decode(codifica or "utf-8", errors="replace")
    except LookupError:
        return dati.decode("utf-8", errors="replace")


_ACCEPT = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.5"


def _richiesta_requests(url: str) -> tuple[int, dict[str, str], bytes, str | None]:
    """A GET without following redirects: (status, lowercase headers,
    body up to MAX_BYTE, declared encoding)."""
    try:
        risposta = requests.get(
            url,
            headers={"User-Agent": USER_AGENT, "Accept": _ACCEPT},
            timeout=TIMEOUT_SECONDI,
            allow_redirects=False,
            stream=True,
        )
    except requests.RequestException as errore:
        raise ErroreAnalisi(f"{url}: {errore.__class__.__name__}") from errore
    try:
        limite = _limite_byte(url)
        pezzi: list[bytes] = []
        letti = 0
        for blocco in risposta.iter_content(262144):
            pezzi.append(blocco)
            letti += len(blocco)
            if letti > limite:
                break
        intestazioni = {k.lower(): v for k, v in risposta.headers.items()}
        return risposta.status_code, intestazioni, b"".join(pezzi)[:limite], risposta.encoding
    finally:
        risposta.close()


def _separa_risposta_curl(grezzo: bytes) -> tuple[int, dict[str, str], bytes, str | None]:
    """Interpret the output of `curl -i`: status line, headers, body."""
    testa, _, corpo = grezzo.partition(b"\r\n\r\n")
    while testa.startswith(b"HTTP/") and b" 100 " in testa.split(b"\r\n", 1)[0]:
        testa, _, corpo = corpo.partition(b"\r\n\r\n")  # risposta provvisoria
    righe = testa.decode("latin-1").split("\r\n")
    stato = re.match(r"HTTP/\S+\s+(\d{3})", righe[0])
    if not stato:
        raise ErroreAnalisi("curl response not recognized")
    intestazioni = {}
    for riga in righe[1:]:
        nome, due_punti, valore = riga.partition(":")
        if due_punti:
            intestazioni[nome.strip().lower()] = valore.strip()
    codifica = re.search(r"charset=([\w-]+)", intestazioni.get("content-type", ""), re.I)
    return (
        int(stato.group(1)),
        intestazioni,
        corpo,
        codifica.group(1) if codifica else None,
    )


def _richiesta_curl(url: str) -> tuple[int, dict[str, str], bytes, str | None]:
    """Like _richiesta_requests, but with the `curl` program (same declared
    User-Agent). No shell: the arguments are a list."""
    comando = [
        "curl",
        "-sS",
        "-i",
        "--proto",
        "=http,https",
        "--max-time",
        str(TIMEOUT_SECONDI),
        "-A",
        USER_AGENT,
        "-H",
        f"Accept: {_ACCEPT}",
        url,
    ]
    try:
        with subprocess.Popen(comando, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as processo:
            grezzo = processo.stdout.read(_limite_byte(url) + 65536)
            processo.kill()  # if the body is larger than the cap, the rest is not needed
            processo.wait()
            errore = processo.stderr.read().decode("utf-8", errors="replace").strip()
            if not grezzo:
                raise ErroreAnalisi(f"{url}: curl with no response ({errore or 'no error'})")
    except FileNotFoundError as eccezione:
        raise ErroreAnalisi("curl is not installed on this machine") from eccezione
    return _separa_risposta_curl(grezzo)


def _scarica(url: str, host_base: str, richiesta) -> _Risposta:
    """GET with redirects handled by hand (staying on the same domain),
    destination check and size cap, with the transport
    `richiesta` (requests or curl). No pause and no check of
    robots.txt: _Scaricatore takes care of that."""
    for _ in range(MAX_REDIRECT + 1):
        _controlla_destinazione(url)
        status, intestazioni, dati, codifica = richiesta(url)
        destinazione = intestazioni.get("location")
        if status in (301, 302, 303, 307, 308) and destinazione:
            url = urljoin(url, destinazione)
            if _host_base(url) != host_base:
                raise ErroreAnalisi(f"Redirect to another domain: {url}")
            continue
        tipo = intestazioni.get("content-type", "").lower()
        if status == 200 and not any(t in tipo for t in ("text/", "xml", "json")):
            raise ErroreAnalisi(f"{url}: non-text content ({tipo or 'unknown'})")
        attesa = intestazioni.get("retry-after", "").strip()
        return _Risposta(
            status, url, _decodifica(dati, codifica), float(attesa) if attesa.isdigit() else None
        )
    raise ErroreAnalisi(f"Troppi redirect: {url}")


def _scarica_grezzo(url: str, host_base: str) -> _Risposta:
    return _scarica(url, host_base, _richiesta_requests)


def _scarica_grezzo_curl(url: str, host_base: str) -> _Risposta:
    return _scarica(url, host_base, _richiesta_curl)


def _avvia_playwright(visibile: bool = False):
    """Start a Chromium (windowless, or with the window visible if `visibile`),
    with its stock User-Agent, which does not download images, videos and fonts (they weigh
    on the site and are not needed for the analysis). Returns (function that closes
    everything, page)."""
    from playwright.sync_api import sync_playwright

    avvio = sync_playwright().start()
    browser = None

    def chiudi():
        # Each step protected: an error in the first must not leave the second open.
        try:
            if browser is not None:
                browser.close()
        finally:
            avvio.stop()

    try:
        browser = avvio.chromium.launch(headless=not visibile)
        pagina = browser.new_page()
        pagina.route(
            "**/*",
            lambda route: (
                route.abort()
                if route.request.resource_type in ("image", "media", "font")
                else route.continue_()
            ),
        )
    except BaseException:
        chiudi()  # if the start fails halfway neither the browser nor the driver is left
        raise

    return chiudi, pagina


class _Browser:
    """Transport with a real browser: it loads the page (JavaScript included) and
    returns the already built HTML. It starts at the first request."""

    def __init__(self, visibile: bool = False):
        self.visibile = visibile
        self._chiudi = None
        self._pagina = None

    def scarica(self, url: str, host_base: str) -> _Risposta:
        _controlla_destinazione(url)
        if self._pagina is None:
            try:
                self._chiudi, self._pagina = (
                    _avvia_playwright(visibile=True) if self.visibile else _avvia_playwright()
                )
            except Exception as errore:  # noqa: BLE001 - Playwright missing or no Chromium
                raise ErroreAnalisi(
                    f"Browser not available: {errore.__class__.__name__}"
                ) from errore
        try:
            risposta = self._pagina.goto(url, wait_until="domcontentloaded", timeout=30000)
            try:
                self._pagina.wait_for_load_state("load", timeout=10000)
            except Exception:  # noqa: BLE001 - if "load" is not reached, use what is there
                pass
            self._pagina.wait_for_timeout(500)  # a moment for the page's JavaScript
            if risposta is None:
                raise ErroreAnalisi(f"{url}: no response")
            if _host_base(self._pagina.url) != host_base:
                raise ErroreAnalisi(f"Redirect to another domain: {self._pagina.url}")
            tipo = risposta.headers.get("content-type", "").lower()
            testo = self._pagina.content() if "html" in tipo else risposta.text()
            attesa = (risposta.headers.get("retry-after") or "").strip()
            return _Risposta(
                risposta.status,
                self._pagina.url,
                testo[: _limite_byte(url)],
                float(attesa) if attesa.isdigit() else None,
            )
        except ErroreAnalisi:
            raise
        except Exception as errore:  # noqa: BLE001 - timeout, network, page closed
            raise ErroreAnalisi(f"{url}: {errore.__class__.__name__}") from errore

    def chiudi(self):
        if self._chiudi:
            self._chiudi()
        self._chiudi = self._pagina = None


class _Scaricatore:
    """Adds to _scarica_grezzo the respect for robots.txt and the pause."""

    def __init__(
        self,
        url_iniziale: str,
        usa_curl: bool = False,
        browser: "_Browser | None" = None,
        ritenta_dopo_429: bool = True,
    ):
        self.usa_curl = usa_curl
        self.browser = browser
        self.ritenta_dopo_429 = ritenta_dopo_429
        parti = urlsplit(url_iniziale)
        self.origine = f"{parti.scheme}://{parti.netloc}"
        self.host = _host_base(url_iniziale)
        self.sitemap_dichiarate: list[str] = []
        self._robots = RobotFileParser()
        self._pausa = PAUSA_SECONDI
        self._ultima = 0.0

    def _scarica(self, url: str) -> _Risposta:
        # The transport functions are looked up at call time (the tests replace them).
        if self.browser:
            return self.browser.scarica(url, self.host)
        scarica = _scarica_grezzo_curl if self.usa_curl else _scarica_grezzo
        return scarica(url, self.host)

    def carica_robots(self) -> None:
        risposta = self._scarica(f"{self.origine}/robots.txt")
        if risposta.status >= 500:
            raise ErroreAnalisi(
                f"robots.txt not readable (HTTP {risposta.status}): "
                "out of caution I do not analyze the site."
            )
        # 4xx: no robots.txt, therefore no restriction.
        self._robots.parse(risposta.testo.splitlines() if risposta.status == 200 else [])
        self.sitemap_dichiarate = self._robots.site_maps() or []
        ritardo = self._robots.crawl_delay(USER_AGENT_TOKEN)
        if ritardo:
            self._pausa = max(self._pausa, min(float(ritardo), PAUSA_MASSIMA_SECONDI))

    def get(self, url: str) -> _Risposta:
        if not self._robots.can_fetch(USER_AGENT_TOKEN, url):
            raise ErroreAnalisi(f"{url}: vietato da robots.txt")
        attesa = self._pausa - (time.monotonic() - self._ultima)
        if attesa > 0:
            time.sleep(attesa)
        try:
            risposta = self._scarica(url)
            # If the site asks to slow down, we wait as indicated and
            # retry only once; if it insists, we do not go on (see _analizza).
            if (
                self.ritenta_dopo_429
                and risposta.status in (429, 503)
                and risposta.retry_after is not None
                and risposta.retry_after <= RETRY_AFTER_MASSIMO_SECONDI
            ):
                time.sleep(risposta.retry_after)
                risposta = self._scarica(url)
            return risposta
        finally:
            self._ultima = time.monotonic()


# --- extraction of the SEO fields from a page -------------------------------


# Text that is not content but debug or programming errors left on the page
# (method names like getAggregateRating, "undefined", PHP errors, stack traces):
# it does not count as words, vocabulary or excerpt.
_RE_TESTO_DI_DEBUG = re.compile(
    r"\b(?:get|set)[A-Z][a-z]+[A-Z]\w*"
    r"|\bbvseo\w*"
    r"|\[object Object\]|\bundefined\b|\bNaN\b"
    r"|\{\{.{0,80}?\}\}|<\?php|\bTraceback \(most recent"
    r"|\b(?:Fatal error|Parse error|Warning|Notice|Deprecated):.{0,200}?\bon line \d+"
    r"|\bStack trace:|\b(?:TypeError|ReferenceError|SyntaxError|NullPointerException)\b"
)
# Invisible metadata containers of external services (Bazaarvoice leaves a list of
# hidden debug lines in every product page): the whole container is outside the content.
_RE_CONTENITORE_DEBUG = re.compile(r"bvseo", re.IGNORECASE)
_TAG_VUOTI = frozenset("area base br col embed hr img input link meta source track wbr".split())


class _Estrattore(HTMLParser):
    _IGNORATI = frozenset(
        {"script", "style", "noscript", "template", "nav", "footer", "header", "aside"}
    )
    # Tags that close a text "block" (a paragraph, a list item, ...):
    # the text of inline tags (strong, a, span) stays in the same block.
    _BLOCCHI = frozenset(
        "p div li ul ol tr td th table br section article main h1 h2 h3 h4 h5 h6 dt dd dl "
        "blockquote button figcaption form option select optgroup label legend summary "
        "caption fieldset".split()
    )
    _MAX_BLOCCHI = 800
    _MAX_CARATTERI_BLOCCO = 1500

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.titolo = ""
        self.meta: dict[str, str] = {}
        self.canonical = ""
        self.lingua = ""
        self.h1: list[str] = []
        self.h2: list[str] = []
        self.n_h3 = 0
        self.json_ld: list[str] = []
        self.link: list[str] = []
        self.link_contenuto: list[str] = []  # i link fuori da menu, intestazione e piede
        self.immagini = 0
        self.immagini_senza_alt = 0
        self.parole = 0
        self.paragrafi = 0
        self.voci_elenco = 0
        self.tabelle = 0
        self.video = 0
        self.blocchi: list[str] = []
        self.blocchi_dopo_h1: list[str] = []
        self._in_titolo = False
        self._titolo_aperto: str | None = None
        self._buffer_titolo: list[str] = []
        self._buffer_titolo_h: list[str] = []
        self._json_ld_aperto = False
        self._buffer_json: list[str] = []
        self._buffer_blocco: list[str] = []
        self._profondita_ignorata = 0
        self._contenitore_debug: str | None = None  # tag of the open debug container
        self._profondita_debug = 0
        self._in_head = False
        self._h1_visto = False

    def _chiudi_blocco(self):
        testo = " ".join("".join(self._buffer_blocco).split())
        self._buffer_blocco = []
        if testo and _RE_TESTO_DI_DEBUG.search(testo):
            self.parole -= len(testo.split())  # handle_data had already counted it
            return
        if not testo or len(self.blocchi) >= self._MAX_BLOCCHI:
            return
        testo = testo[: self._MAX_CARATTERI_BLOCCO]
        self.blocchi.append(testo)
        if self._h1_visto:
            self.blocchi_dopo_h1.append(testo)

    def _nel_contenuto(self) -> bool:
        return (
            not self._in_head and not self._profondita_ignorata and self._contenitore_debug is None
        )

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag in self._BLOCCHI or tag in self._IGNORATI:
            self._chiudi_blocco()
        if self._contenitore_debug is not None:
            if tag == self._contenitore_debug:
                self._profondita_debug += 1
        elif tag not in _TAG_VUOTI and _RE_CONTENITORE_DEBUG.search(
            f"{a.get('id', '')} {a.get('class', '')}"
        ):
            self._contenitore_debug = tag
            self._profondita_debug = 1
        if self._nel_contenuto():
            if tag == "p":
                self.paragrafi += 1
            elif tag == "li":
                self.voci_elenco += 1
            elif tag in ("table", "dl"):
                self.tabelle += 1
            elif tag == "video" or (
                tag == "iframe" and re.search(r"youtube|vimeo", a.get("src", ""), re.I)
            ):
                self.video += 1
        if tag == "html":
            self.lingua = a.get("lang", "")
        elif tag == "title":
            self._in_titolo = True
        elif tag == "meta":
            chiave = (a.get("name") or a.get("property") or "").lower()
            if chiave and chiave not in self.meta:
                self.meta[chiave] = a.get("content", "").strip()
        elif tag == "link" and a.get("rel", "").lower() == "canonical":
            self.canonical = a.get("href", "").strip()
        elif tag == "a" and a.get("href"):
            self.link.append(a["href"].strip())
            if self._nel_contenuto():
                self.link_contenuto.append(a["href"].strip())
        elif tag == "img":
            self.immagini += 1
            if not a.get("alt", "").strip():
                self.immagini_senza_alt += 1
        elif tag in ("h1", "h2"):
            self._titolo_aperto = tag
            self._buffer_titolo_h = []
        elif tag == "h3":
            if self._nel_contenuto():  # menu and footer H3s are not part of the hierarchy
                self.n_h3 += 1
        elif tag == "head":
            self._in_head = True
        if tag == "script" and "ld+json" in a.get("type", "").lower():
            self._json_ld_aperto = True
            self._buffer_json = []
        if tag in self._IGNORATI:
            self._profondita_ignorata += 1

    def handle_endtag(self, tag):
        if tag in self._BLOCCHI or tag in self._IGNORATI:
            self._chiudi_blocco()
        if self._contenitore_debug is not None and tag == self._contenitore_debug:
            self._profondita_debug -= 1
            if self._profondita_debug <= 0:
                self._contenitore_debug = None
        if tag == "title":
            self._in_titolo = False
            if not self.titolo:
                self.titolo = " ".join("".join(self._buffer_titolo).split())
        elif tag in ("h1", "h2") and self._titolo_aperto == tag:
            testo = " ".join("".join(self._buffer_titolo_h).split())
            if testo:
                (self.h1 if tag == "h1" else self.h2).append(testo)
            self._titolo_aperto = None
            if tag == "h1":
                self._h1_visto = True
        elif tag == "head":
            self._in_head = False
        elif tag == "script" and self._json_ld_aperto:
            self._json_ld_aperto = False
            self.json_ld.append("".join(self._buffer_json))
        if tag in self._IGNORATI:
            self._profondita_ignorata = max(0, self._profondita_ignorata - 1)

    def handle_data(self, dati):
        if self._in_titolo:
            self._buffer_titolo.append(dati)
        if self._json_ld_aperto:
            self._buffer_json.append(dati)
        if self._titolo_aperto:
            self._buffer_titolo_h.append(dati)
        if self._nel_contenuto():
            self.parole += len(dati.split())
            self._buffer_blocco.append(dati)

    def close(self):
        super().close()
        self._chiudi_blocco()


def _tipi_schema(blocchi_json: list[str]) -> list[str]:
    tipi: set[str] = set()

    def visita(nodo):
        if isinstance(nodo, list):
            for elemento in nodo:
                visita(elemento)
        elif isinstance(nodo, dict):
            valore = nodo.get("@type")
            if isinstance(valore, str):
                tipi.add(valore)
            elif isinstance(valore, list):
                tipi.update(v for v in valore if isinstance(v, str))
            for figlio in nodo.values():
                if isinstance(figlio, (dict, list)):
                    visita(figlio)

    for blocco in blocchi_json:
        try:
            visita(json.loads(blocco))
        except ValueError:
            continue  # malformed JSON-LD: it happens, it is not an analysis error
    return sorted(tipi)


def _dati_prodotto(blocchi_json: list[str]) -> dict:
    """Description, brand, ratings and availability declared in the first
    JSON-LD of type Product (empty if there is none)."""

    def e_prodotto(nodo: dict) -> bool:
        tipo = nodo.get("@type")
        return tipo == "Product" or (isinstance(tipo, list) and "Product" in tipo)

    def cerca(nodo):
        if isinstance(nodo, list):
            for elemento in nodo:
                trovato = cerca(elemento)
                if trovato:
                    return trovato
        elif isinstance(nodo, dict):
            if e_prodotto(nodo):
                return nodo
            for figlio in nodo.values():
                if isinstance(figlio, (dict, list)):
                    trovato = cerca(figlio)
                    if trovato:
                        return trovato
        return None

    for blocco in blocchi_json:
        try:
            nodo = cerca(json.loads(blocco))
        except ValueError:
            continue
        if not nodo:
            continue
        marca = nodo.get("brand")
        if isinstance(marca, dict):
            marca = marca.get("name")
        offerte = nodo.get("offers")
        offerta = offerte[0] if isinstance(offerte, list) and offerte else offerte
        disponibilita = offerta.get("availability") if isinstance(offerta, dict) else ""
        descrizione = nodo.get("description")
        return {
            "descrizione": " ".join(descrizione.split()) if isinstance(descrizione, str) else "",
            "marca": marca if isinstance(marca, str) else "",
            "con_valutazioni": bool(nodo.get("aggregateRating") or nodo.get("review")),
            "disponibilita": str(disponibilita or "").rsplit("/", 1)[-1],
        }
    return {}


def _assoluto(href: str, url: str) -> str | None:
    if href.startswith(("#", "mailto:", "tel:", "javascript:")):
        return None
    assoluto = urljoin(url, href).split("#")[0]
    return assoluto if urlsplit(assoluto).scheme in ("http", "https") else None


def _link_interni(hrefs: list[str], url: str, host: str) -> list[str]:
    """Absolute addresses of the links to the same site, without repetitions."""
    trovati = (_assoluto(h, url) for h in hrefs)
    return list(dict.fromkeys(a for a in trovati if a and _host_base(a) == host))


def _conta_link_esterni(hrefs: list[str], url: str, host: str) -> int:
    trovati = (_assoluto(h, url) for h in hrefs)
    return sum(1 for a in trovati if a and _host_base(a) != host)


def _estrai_pagina(testo: str, url: str, tipo: str, host: str) -> tuple[dict, list[str]]:
    """SEO fields and text of a page and the URLs of its internal links (absolute,
    without anchors). The text stays in the internal field `_blocchi` (the content
    blocks, after the H1 if there is one), which competitor_text.analizza_testi consumes."""
    estrattore = _Estrattore()
    estrattore.feed(testo)
    estrattore.close()

    interni = _link_interni(estrattore.link, url, host)
    n_esterni = _conta_link_esterni(estrattore.link, url, host)

    meta_description = estrattore.meta.get("description", "")
    pagina = {
        "url": url,
        "tipo": tipo,
        "titolo": estrattore.titolo,
        "lunghezza_titolo": len(estrattore.titolo),
        "meta_description": meta_description,
        "lunghezza_meta": len(meta_description),
        "h1": estrattore.h1[:3],
        "h2": estrattore.h2[:30],  # the template ones are removed later; the report shows 5
        "n_h3": estrattore.n_h3,
        "dati_strutturati": _tipi_schema(estrattore.json_ld),
        "canonical": estrattore.canonical,
        "meta_robots": estrattore.meta.get("robots", ""),
        "og_url": estrattore.meta.get("og:url", ""),
        "open_graph": "og:title" in estrattore.meta,
        "lingua": estrattore.lingua,
        "n_parole": estrattore.parole,
        "immagini": estrattore.immagini,
        "immagini_senza_alt": estrattore.immagini_senza_alt,
        "link_interni": len(interni),
        "link_esterni": n_esterni,
        "struttura": {
            "paragrafi": estrattore.paragrafi,
            "voci_di_elenco": estrattore.voci_elenco,
            "tabelle_o_liste_specifiche": estrattore.tabelle,
            "video": estrattore.video,
        },
        "dati_prodotto": _dati_prodotto(estrattore.json_ld),
        # links outside menu and footer: used to choose the sample (later removed from the dict)
        "_link_contenuto": _link_interni(estrattore.link_contenuto, url, host),
        "_blocchi": estrattore.blocchi_dopo_h1 if estrattore.h1 else estrattore.blocchi,
        "_blocchi_tutti": estrattore.blocchi,
    }
    return pagina, interni


# --- sitemap and choice of the sample ---------------------------------------


def _estrai_loc(testo: str) -> list[str]:
    return [html.unescape(u).strip() for u in re.findall(r"<loc>\s*(.*?)\s*</loc>", testo, re.S)]


def _tipo_da_percorso(url: str) -> str | None:
    percorso = urlsplit(url).path.lower()
    if any(f in percorso for f in _FRAGMENT_PRODOTTO):
        return "prodotto"
    if any(f in percorso for f in _FRAGMENT_CATEGORIA + _FRAGMENT_COLLEZIONE):
        return "categoria"
    return None


def _tipo_da_nome_sitemap(url: str) -> str | None:
    nome = urlsplit(url).path.lower()
    if any(k in nome for k in ("product_cat", "product-cat", "categor", "collection")):
        return "categoria"
    if ("product" in nome or "prodott" in nome) and "tag" not in nome:
        return "prodotto"
    return None


_RE_PREFISSO_LINGUA = re.compile(r"^/([a-z]{2}(?:-[a-z]{2})?)(/.*)$")


def _senza_varianti_lingua(urls: list[str]) -> list[str]:
    """Remove the versions with a language prefix (/en/..., /fr/...) of a page
    that also exists without the prefix: they are the same page translated and
    would waste a place in the sample."""
    percorsi = {urlsplit(u).path for u in urls}
    return [
        u
        for u in urls
        if not ((m := _RE_PREFISSO_LINGUA.match(urlsplit(u).path)) and m.group(2) in percorsi)
    ]


def _campiona(urls: list[str], quanti: int) -> list[str]:
    """Deterministic choice spread over the whole list (not just the first
    elements, which in a sitemap are usually the oldest)."""
    if quanti <= 0:
        return []
    if len(urls) <= quanti:
        return list(urls)
    if quanti == 1:
        return [urls[0]]
    passo = (len(urls) - 1) / (quanti - 1)
    return [urls[round(i * passo)] for i in range(quanti)]


def _scarica_sitemap(scaricatore: _Scaricatore, url: str) -> str | None:
    if url.endswith(".gz") or _host_base(url) != scaricatore.host:
        return None
    try:
        risposta = scaricatore.get(url)
    except ErroreAnalisi:
        return None
    if risposta.status == 200 and "<loc>" in risposta.testo:
        return risposta.testo
    return None


_SEGMENTI_NON_PRODOTTO = frozenset(
    "blog news notizie articoli articolo post posts tag tags author autore pagina pagine page "
    "pages wp-content wp-json feed amp".split()
)
MIN_URL_GRUPPO_DOMINANTE = 5


def _gruppo_dominante(urls: list[str]) -> tuple[list[str], str]:
    """The addresses that share the first path segment (e.g. /scheda-auto/),
    if they are the largest group and large enough: for sites whose products
    have no recognizable address (cars, real estate, classifieds). Excludes blogs and
    the like. Returns (addresses, segment) or ([], "")."""
    gruppi: dict[str, list[str]] = {}
    for url in urls:
        segmenti = [x for x in urlsplit(url).path.lower().split("/") if x]
        # a single segment (e.g. /contatti.html) is a page, not a group
        if len(segmenti) >= 2 and segmenti[0] not in _SEGMENTI_NON_PRODOTTO:
            gruppi.setdefault(segmenti[0], []).append(url)
    if not gruppi:
        return [], ""
    nome, elenco = max(gruppi.items(), key=lambda voce: len(voce[1]))
    if len(elenco) < MIN_URL_GRUPPO_DOMINANTE or len(elenco) <= 0.3 * len(urls):
        return [], ""
    return elenco, f"/{nome}/"


def _e_archivio(url: str) -> bool:
    """Page listing the whole shop (e.g. /shop): a single path segment. It is not
    a product page, even if it is in the products sitemap."""
    return len([x for x in urlsplit(url).path.split("/") if x]) <= 1


def _urls_dalla_sitemap(
    scaricatore: _Scaricatore,
) -> tuple[dict[str, list[str]], str | None, list[str]]:
    """URLs of categories and products found in the sitemap (index or flat), address
    of the sitemap used (None if none is found) and the other addresses that
    are not recognized. Only addresses of the analyzed domain: sitemaps sometimes
    also list other domains."""
    trovati: dict[str, list[str]] = {"categoria": [], "prodotto": []}
    altri: list[str] = []

    def stesso_dominio(urls: list[str]) -> list[str]:
        return [u for u in urls if _host_base(u) == scaricatore.host]

    candidate = list(
        dict.fromkeys(
            scaricatore.sitemap_dichiarate
            + [
                f"{scaricatore.origine}{p}"
                for p in ("/sitemap.xml", "/wp-sitemap.xml", "/sitemap_index.xml")
            ]
        )
    )
    for indirizzo in candidate:
        testo = _scarica_sitemap(scaricatore, indirizzo)
        if testo is None:
            continue
        if "<sitemapindex" in testo:
            figlie: dict[str, list[str]] = {"categoria": [], "prodotto": []}
            for figlia in _estrai_loc(testo):
                tipo = _tipo_da_nome_sitemap(figlia)
                if tipo:
                    figlie[tipo].append(figlia)
            for tipo, elenco in figlie.items():
                for figlia in elenco[:MAX_SITEMAP_FIGLIE]:
                    contenuto = _scarica_sitemap(scaricatore, figlia)
                    if contenuto:
                        urls = stesso_dominio(_estrai_loc(contenuto))
                        if tipo == "prodotto":
                            urls = [u for u in urls if not _e_archivio(u)]
                        trovati[tipo].extend(urls)
        else:
            for url in stesso_dominio(_estrai_loc(testo)):
                tipo = _tipo_da_percorso(url)
                if tipo:
                    trovati[tipo].append(url)
                else:
                    altri.append(url)
        return trovati, indirizzo, altri
    return trovati, None, altri


# --- aggregazione -----------------------------------------------------------


def _percentuale(parte: int, totale: int) -> int:
    return round(100 * parte / totale) if totale else 0


def _media(valori: list[int | float]) -> int:
    return round(sum(valori) / len(valori)) if valori else 0


def _normalizza_testo(testo: str) -> str:
    return " ".join(testo.lower().split())


def _schema_titolo(titoli: list[str]) -> dict:
    """Most used separator and recurring final segment (usually the brand)."""
    titoli = [t for t in titoli if t]
    separatori = Counter(s.strip() for t in titoli for s in _SEPARATORI_TITOLO if s in t)
    suffissi: Counter = Counter()
    for titolo in titoli:
        for separatore in _SEPARATORI_TITOLO:
            if separatore in titolo:
                suffissi[_normalizza_testo(titolo.rsplit(separatore, 1)[1])] += 1
                break
    suffisso, volte = suffissi.most_common(1)[0] if suffissi else ("", 0)
    return {
        "lunghezza_media": _media([len(t) for t in titoli]),
        "percentuale_tra_30_e_60_caratteri": _percentuale(
            sum(30 <= len(t) <= 60 for t in titoli), len(titoli)
        ),
        "separatore_piu_comune": separatori.most_common(1)[0][0] if separatori else "",
        "suffisso_ricorrente": suffisso if volte >= max(2, len(titoli) // 2) else "",
    }


def _riepilogo_tipo(pagine: list[dict]) -> dict:
    n = len(pagine)
    h2: Counter = Counter()
    schema: Counter = Counter()
    for pagina in pagine:
        h2.update({_normalizza_testo(t) for t in pagina["h2"]})
        schema.update(pagina["dati_strutturati"])
    totale_immagini = sum(p["immagini"] for p in pagine)
    return {
        "pagine_analizzate": n,
        "titolo": _schema_titolo([p["titolo"] for p in pagine]),
        "meta_description": {
            "presente_percentuale": _percentuale(
                sum(bool(p["meta_description"]) for p in pagine), n
            ),
            "lunghezza_media": _media(
                [p["lunghezza_meta"] for p in pagine if p["meta_description"]]
            ),
        },
        "con_un_solo_h1_percentuale": _percentuale(sum(len(p["h1"]) == 1 for p in pagine), n),
        "h2_ricorrenti": [{"testo": t, "pagine": c} for t, c in h2.most_common(8) if c >= 2],
        "dati_strutturati": dict(schema.most_common()),
        "parole_medie": _media([p["n_parole"] for p in pagine]),
        "parole_proprie_medie": _media([p["parole_proprie"] for p in pagine]),
        "immagini_senza_alt_percentuale": _percentuale(
            sum(p["immagini_senza_alt"] for p in pagine), totale_immagini
        ),
        "link_interni_medi": _media([p["link_interni"] for p in pagine]),
    }


def _parole_ricorrenti(pagine: list[dict]) -> list[dict]:
    """Title, H1 and H2 terms present in at least 2 pages (counted once
    per page)."""
    per_pagina: Counter = Counter()
    for pagina in pagine:
        testo = " ".join([pagina["titolo"], *pagina["h1"], *pagina["h2"]]).lower()
        termini = {
            t
            for t in re.findall(r"[a-zàèéìòù0-9]{4,}", testo)
            if t not in competitor_text.PAROLE_VUOTE
        }
        per_pagina.update(termini)
    return [{"termine": t, "pagine": c} for t, c in per_pagina.most_common(15) if c >= 2]


def _vista_pagina(pagina: dict, max_caratteri: int) -> dict:
    """The page as it is in the report: only the fields useful to the reader, with the
    text limited to the excerpt."""
    dati_prodotto = dict(pagina["dati_prodotto"])
    if dati_prodotto:
        dati_prodotto["descrizione"] = dati_prodotto["descrizione"][:max_caratteri]
    return {
        "url": pagina["url"],
        "tipo": pagina["tipo"],
        "titolo": pagina["titolo"],
        "meta_description": pagina["meta_description"],
        "h1": pagina["h1"],
        "h2": pagina["h2"][:5],
        "dati_strutturati": pagina["dati_strutturati"],
        "n_parole": pagina["n_parole"],
        "parole_proprie": pagina["parole_proprie"],
        "struttura": pagina["struttura"],
        "dati_prodotto": dati_prodotto,
        "estratto": pagina["estratto"],
    }


def _costruisci_report(
    sito: str,
    pagine: list[dict],
    saltate: list[dict],
    sitemap: str | None,
    urls_in_sitemap: dict[str, int],
    avvisi: list[str],
    testo: dict,
    max_caratteri: int,
) -> dict:
    per_tipo = {
        tipo: {**_riepilogo_tipo([p for p in pagine if p["tipo"] == tipo]), **dettagli}
        for tipo, dettagli in testo["per_tipo"].items()
    }
    return {
        "sito": sito,
        "data": date.today().isoformat(),
        "campione": {
            "pagine_analizzate": len(pagine),
            "categorie": sum(p["tipo"] == "categoria" for p in pagine),
            "prodotti": sum(p["tipo"] == "prodotto" for p in pagine),
            "pagine_saltate": saltate,
        },
        "sitemap": {"indirizzo": sitemap, "url_trovati": urls_in_sitemap},
        "avvisi": avvisi,
        "riepilogo_per_tipo": per_tipo,
        "parole_nei_titoli": _parole_ricorrenti(pagine),
        "messaggi_ripetuti_sul_sito": testo["messaggi_ripetuti_sul_sito"],
        "pagine": [_vista_pagina(p, max_caratteri) for p in pagine],
        "nota_uso": (
            "The excerpts and the vocabulary serve to understand the intent, tone and way of "
            "describing the products of the analyzed site: analyze them and write original "
            "texts, in your own words. Do not reuse the competitor's sentences, titles or "
            "descriptions and write only true things about our products."
        ),
    }


def _avviso_pagine_identiche(pagine: list[dict]) -> str | None:
    """Report when most category/product pages have the
    same H1 and the same length: it is usually a placeholder page
    ("shop coming soon", maintenance) or an anti-bot challenge served in place
    of the content, and the report's numbers do not describe the real pages."""
    gruppi = Counter(
        (tuple(p["h1"]), p["n_parole"]) for p in pagine if p["tipo"] != "home" and p["h1"]
    )
    totale = sum(p["tipo"] != "home" for p in pagine)
    if not gruppi:
        return None
    (h1, _), uguali = gruppi.most_common(1)[0]
    if uguali < 3 or uguali < 0.6 * totale:
        return None
    return (
        f"{uguali} pages out of {totale} have the same H1 ('{h1[0]}') and the same length: "
        "the site is probably serving a placeholder page (shop 'coming soon', "
        "maintenance, anti-bot check) instead of the real content. Titles and meta "
        "descriptions remain valid, but structure, words and images do not."
    )


# --- entry point ------------------------------------------------------------


_SUGGERIMENTO_BROWSER = (
    "A real browser can be tried: turn on SEO_ANALISI_USA_BROWSER=1 (or use usa_browser=true "
    "for this analysis). Alternatively save the pages from your browser and use "
    "analizza_pagine_salvate."
)
_SUGGERIMENTO_PAGINE_SALVATE = (
    "Even with a browser the site does not let the pages be read: save them from your "
    "browser and use analizza_pagine_salvate."
)


def _motivo_http(status: int) -> str:
    if status in (403, 429):
        return f"HTTP {status}: the site does not accept automatic requests from this client"
    return f"HTTP {status}"


def _avviso_javascript(home: dict) -> list[str]:
    if home["h1"] or home["n_parole"] >= 50:
        return []
    return [
        "The home page has almost no text and no H1 in the downloaded HTML: the site "
        "probably builds its pages with JavaScript, and this analysis (which does not "
        "run JavaScript) sees only part of what Google sees."
    ]


def _chiudi_analisi(
    origine: str,
    pagine: list[dict],
    saltate: list[dict],
    sitemap: str | None,
    urls_in_sitemap: dict[str, int],
    avvisi: list[str],
    max_caratteri: int,
    in_rete: bool = True,
    sitemap_verificata: bool = True,
) -> dict:
    """Part common to analizza_seo_sito and analizza_pagine_salvate: analysis of the
    text, evaluation of the SEO structure, saving of the texts for
    controlla_somiglianza and construction of the report. `in_rete` is False for
    saved pages, where sitemap and HTTPS cannot be verified."""
    for pagina in pagine:
        pagina.pop("_link_contenuto", None)
    avviso_identiche = _avviso_pagine_identiche(pagine)
    if avviso_identiche:
        avvisi.append(avviso_identiche)
    testo = competitor_text.analizza_testi(pagine, max_caratteri)
    # The analyzed texts stay local for controlla_somiglianza.
    try:
        text_similarity.salva_corpus(origine, [{**p, "testo": p["_testo_proprio"]} for p in pagine])
        confronto = "Texts saved locally: use controlla_somiglianza on our texts."
    except OSError as errore:
        confronto = (
            f"Texts not saved ({errore.__class__.__name__}): controlla_somiglianza will lack them."
        )
    report = _costruisci_report(
        origine, pagine, saltate, sitemap, urls_in_sitemap, avvisi, testo, max_caratteri
    )
    report["controllo_somiglianza"] = confronto
    report["valutazione"] = seo_scorecard.valuta(
        pagine,
        sitemap is not None if in_rete and sitemap_verificata else None,
        origine.startswith("https://") if in_rete else None,
    )
    report["valutazione"]["nota"] = (
        "The score is only a reference for the user, it is not binding. Before "
        "proposing texts inspired by this site, show them the score and areas and ask "
        "whether they want to use it as inspiration, and for which areas."
    )
    return report


def _e_pagina(url: str) -> bool:
    """The address points to a page (e.g. /it/category/telefoni-1001.html) and not to a
    folder or the root: in that case the "section" is not a path prefix
    but what the page lists (subcategories and linked products)."""
    percorso = urlsplit(url).path
    return bool(percorso) and not percorso.endswith("/") and "." in percorso.rsplit("/", 1)[-1]


def _perimetro(url: str) -> str:
    """The path of the starting address if it points to a section (e.g. /telefonia),
    "" if it points to the site root or to a single page (see _e_pagina)."""
    return "" if _e_pagina(url) else urlsplit(url).path.lower().rstrip("/")


def _nel_perimetro(url: str, perimetro: str) -> bool:
    if not perimetro:
        return True
    percorso = urlsplit(url).path.lower().rstrip("/")
    return percorso == perimetro or percorso.startswith(perimetro + "/")


def _composizione(pagine: list[dict], perimetro: str) -> dict[str, dict[str, int]]:
    """Where the sample's pages come from: for each type, how many are in each
    subgroup (the first path segment after the perimeter). It shows right away whether the
    sample is unbalanced (e.g. almost all accessories)."""
    saltare = len([x for x in perimetro.split("/") if x])
    composizione: dict[str, dict[str, int]] = {}
    for pagina in pagine:
        if pagina["tipo"] not in ("categoria", "prodotto"):
            continue
        segmenti = [x for x in urlsplit(pagina["url"]).path.split("/") if x]
        if not perimetro and segmenti and re.fullmatch(r"[a-z]{2}(?:-[a-z]{2})?", segmenti[0]):
            segmenti = segmenti[1:]  # language prefix (/it/...)
        segmenti = segmenti[saltare:]
        gruppo = segmenti[0] if len(segmenti) > 1 else "(radice)"
        tipo = composizione.setdefault(pagina["tipo"], {})
        tipo[gruppo] = tipo.get(gruppo, 0) + 1
    return composizione


def _analizza(
    url: str,
    max_categorie: int,
    max_prodotti: int,
    max_caratteri: int,
    usa_curl: bool = False,
    browser: "_Browser | None" = None,
    ritenta_dopo_429: bool = True,
) -> dict:
    url = _normalizza_url(url)
    perimetro = _perimetro(url)
    modo_pagina = _e_pagina(url)
    campione_da_link = modo_pagina  # true even if we switch to the links later (see below)
    scaricatore = _Scaricatore(url, usa_curl, browser, ritenta_dopo_429)
    scaricatore.carica_robots()

    risposta_home = scaricatore.get(url)
    if risposta_home.status in (403, 429):
        raise SitoBloccato(
            f"Start page: {_motivo_http(risposta_home.status)}", risposta_home.retry_after
        )
    if risposta_home.status != 200:
        raise ErroreAnalisi(f"Start page: {_motivo_http(risposta_home.status)}")
    home, link_home = _estrai_pagina(
        risposta_home.testo,
        risposta_home.url,
        "sezione" if perimetro or modo_pagina else "home",
        scaricatore.host,
    )
    pagine = [home]
    avvisi: list[str] = []
    avvisi.extend(_avviso_javascript(home))

    if modo_pagina:
        # The sample comes from the page's links: the sitemap is not needed (and may be huge).
        trovati, sitemap, altri = {"categoria": [], "prodotto": []}, None, []
        avvisi.append(
            "The address is a category page: the sample is chosen among the subcategories and "
            "the products linked from that page, not from the sitemap."
        )
    else:
        trovati, sitemap, altri = _urls_dalla_sitemap(scaricatore)
    # When the sample comes from the page's links only those of the content count: the
    # links in menu, header and footer lead to other departments, not to the category.
    # (If the page has no links outside those areas, all are used.)
    link_tutti = home["_link_contenuto"] or list(link_home)
    if modo_pagina:
        link_home = link_tutti
    # The page we start from is not an element of the sample (the sitemap lists it, at times).
    iniziale = risposta_home.url.rstrip("/")
    trovati = {t: [u for u in v if u.rstrip("/") != iniziale] for t, v in trovati.items()}
    if perimetro:
        # Only the indicated section is analyzed: sitemap and links stay inside its path.
        trovati = {t: [u for u in v if _nel_perimetro(u, perimetro)] for t, v in trovati.items()}
        altri = [u for u in altri if _nel_perimetro(u, perimetro)]
        link_home = [u for u in link_home if _nel_perimetro(u, perimetro)]
        altri += [u for u in link_home if not _tipo_da_percorso(u) and u not in altri]
    if sitemap is None and not modo_pagina:
        avvisi.append("No sitemap found: the sample pages are chosen from the home page's links.")
    # The home page's links supplement the sitemap only where it gave nothing.
    da_home: dict[str, list[str]] = {"categoria": [], "prodotto": []}
    for link in link_home:
        tipo = _tipo_da_percorso(link)
        if tipo:
            da_home[tipo].append(link)
    for tipo in da_home:
        trovati[tipo] = _senza_varianti_lingua(trovati[tipo] or da_home[tipo])
    if perimetro and not trovati["prodotto"]:
        # Under the given path there are no products (they are elsewhere, e.g. /l/smartphone/...
        # with the products in /p/...): we sample among what the page itself links.
        da_pagina: dict[str, list[str]] = {"categoria": [], "prodotto": []}
        for link in link_tutti:
            tipo = _tipo_da_percorso(link)
            if tipo and link.rstrip("/") != iniziale:
                da_pagina[tipo].append(link)
        if da_pagina["prodotto"] or (da_pagina["categoria"] and not trovati["categoria"]):
            trovati["prodotto"] = _senza_varianti_lingua(da_pagina["prodotto"])
            if len(da_pagina["categoria"]) > len(trovati["categoria"]):
                # the sample is what the page links, unless the sitemap under the
                # path offers more categories
                trovati["categoria"] = _senza_varianti_lingua(da_pagina["categoria"])
            campione_da_link = True
            avvisi.append(
                "No product under the given path: the sample is chosen among those "
                "linked from that page."
            )
    if not trovati["prodotto"] and not campione_da_link:
        gruppo, tratto = _gruppo_dominante(altri)
        if gruppo:
            trovati["prodotto"] = gruppo
            avvisi.append(
                f"No product address recognized: I treated as products the pages "
                f"of the largest group in the sitemap ({tratto}, {len(gruppo)} addresses)."
            )
    urls_in_sitemap = {"categorie": len(trovati["categoria"]), "prodotti": len(trovati["prodotto"])}

    campione = [
        *((u, "categoria") for u in _campiona(trovati["categoria"], max_categorie)),
        *((u, "prodotto") for u in _campiona(trovati["prodotto"], max_prodotti)),
    ]
    saltate: list[dict] = []
    for indirizzo, tipo in campione:
        if indirizzo.rstrip("/") == risposta_home.url.rstrip("/"):
            continue
        try:
            risposta = scaricatore.get(indirizzo)
        except ErroreAnalisi as errore:
            saltate.append({"url": indirizzo, "motivo": str(errore)})
            continue
        if risposta.status != 200:
            saltate.append({"url": indirizzo, "motivo": _motivo_http(risposta.status)})
            if risposta.status == 429:
                avvisi.append(
                    "The site kept limiting requests (HTTP 429) even after the requested "
                    "wait: I stopped, the report covers only the pages already downloaded."
                )
                break
            continue
        pagina, _ = _estrai_pagina(risposta.testo, risposta.url, tipo, scaricatore.host)
        pagine.append(pagina)

    if len(pagine) == 1 and not saltate:
        avvisi.append(
            "I found no categories or products to analyze: the report covers only the home page."
        )
    non_trovate = sum(s["motivo"].startswith("HTTP 404") for s in saltate)
    if non_trovate:
        avvisi.append(
            f"{non_trovate} sitemap addresses out of {len(campione)} sampled answer 404: "
            "the sitemap is not up to date."
        )
    report = _chiudi_analisi(
        scaricatore.origine,
        pagine,
        saltate,
        sitemap,
        urls_in_sitemap,
        avvisi,
        max_caratteri,
        sitemap_verificata=not modo_pagina,
    )
    report["perimetro"] = (
        tr("page {percorso}", percorso=urlsplit(url).path)
        if campione_da_link
        else perimetro or None
    )
    report["campione"]["composizione"] = _composizione(
        pagine, "" if campione_da_link else perimetro
    )
    return report


def _sembra_costruito_con_js(report: dict) -> bool:
    return any(a.startswith("The home page has almost no text") for a in report.get("avvisi", []))


def _analizza_con_browser(
    url, max_categorie, max_prodotti, max_caratteri, motivo: str, visibile: bool = False
) -> dict:
    browser = _Browser(visibile)
    try:
        report = _analizza(
            url, max_categorie, max_prodotti, max_caratteri, browser=browser, ritenta_dopo_429=False
        )
    except SitoBloccato as errore:
        raise ErroreAnalisi(f"{errore}. {_SUGGERIMENTO_PAGINE_SALVATE}") from errore
    finally:
        browser.chiudi()
    report["metodo"] = "browser"
    finestra = ", with the window visible" if visibile else ""
    report["avvisi"].append(f"Pages loaded with a browser (Chromium{finestra}) because {motivo}.")
    return report


def analizza_seo_sito(
    url: str,
    max_categorie: int = MAX_CATEGORIE_DEFAULT,
    max_prodotti: int = MAX_PRODOTTI_DEFAULT,
    caratteri_per_pagina: int = CARATTERI_DEFAULT,
    usa_curl: bool = False,
    usa_browser: bool = False,
    browser_visibile: bool = False,
) -> dict:
    """Sample-based SEO analysis of the site `url`; see the module docstring.
    The limits are accepted within a maximum cap (`caratteri_per_pagina` is
    the length of each page's text excerpt, 0 = no excerpt).

    Methods, from the lightest: HTTP requests (or curl, if `usa_curl`); if the home page
    answers 403/429 or seems built with JavaScript and the browser is on
    (`usa_browser` or SEO_ANALISI_USA_BROWSER=1), it retries with a real Chromium,
    after waiting for the Retry-After; if that is not enough, there remain the saved pages
    (analizza_pagine_salvate). The report says the `metodo` used. In case of
    foreseeable problems it returns {"errore": ...} instead of raising."""
    max_categorie = max(0, min(max_categorie, TETTO_CATEGORIE))
    max_prodotti = max(0, min(max_prodotti, TETTO_PRODOTTI))
    caratteri_per_pagina = max(0, min(caratteri_per_pagina, TETTO_CARATTERI))
    visibile = browser_visibile or os.environ.get("SEO_ANALISI_BROWSER_VISIBILE") == "1"
    con_browser = visibile or usa_browser or os.environ.get("SEO_ANALISI_USA_BROWSER") == "1"
    try:
        try:
            report = _analizza(
                url,
                max_categorie,
                max_prodotti,
                caratteri_per_pagina,
                usa_curl,
                ritenta_dopo_429=not con_browser,
            )
        except SitoBloccato as bloccato:
            if not con_browser:
                raise ErroreAnalisi(f"{bloccato}. {_SUGGERIMENTO_BROWSER}") from bloccato
            # The site asked to wait: we do it before any other request.
            time.sleep(min(bloccato.retry_after or 0, RETRY_AFTER_MASSIMO_SECONDI))
            return _analizza_con_browser(
                url,
                max_categorie,
                max_prodotti,
                caratteri_per_pagina,
                "the site rejects plain automatic requests",
                visibile,
            )
        report["metodo"] = "curl" if usa_curl else "http"
        if con_browser and _sembra_costruito_con_js(report):
            try:
                return _analizza_con_browser(
                    url,
                    max_categorie,
                    max_prodotti,
                    caratteri_per_pagina,
                    "the pages seem to be built with JavaScript",
                    visibile,
                )
            except ErroreAnalisi as errore:
                report["avvisi"].append(f"Also tried with the browser, without success: {errore}")
        return report
    except ErroreAnalisi as errore:
        return {"errore": str(errore)}


# --- pages saved by the user ------------------------------------------------

_ESTENSIONI_HTML = (".html", ".htm", ".xhtml")
TETTO_PAGINE_SALVATE = 40


def _file_html(percorsi: list[str]) -> list[Path]:
    trovati: list[Path] = []
    for percorso in percorsi:
        voce = Path(percorso).expanduser()
        if voce.is_dir():
            trovati += sorted(
                f for f in voce.iterdir() if f.is_file() and f.suffix.lower() in _ESTENSIONI_HTML
            )
        elif voce.is_file() and voce.suffix.lower() in _ESTENSIONI_HTML:
            trovati.append(voce)
        else:
            raise ErroreAnalisi(f"{percorso}: not an .html/.htm file nor a folder containing any")
    unici = list(dict.fromkeys(trovati))
    if not unici:
        raise ErroreAnalisi("No .html file found in the given paths")
    return unici[:TETTO_PAGINE_SALVATE]


def _leggi_html(file: Path) -> str:
    with file.open("rb") as aperto:
        dati = aperto.read(MAX_BYTE)
    try:
        return dati.decode("utf-8")
    except UnicodeDecodeError:
        return dati.decode("cp1252", errors="replace")


def _tipo_pagina_salvata(pagina: dict) -> str:
    """Type deduced from the address the page declares and, if that is not enough, from
    its structured data."""
    percorso = urlsplit(pagina["url"]).path
    if urlsplit(pagina["url"]).scheme in ("http", "https") and percorso in ("", "/"):
        return "home"
    tipo = _tipo_da_percorso(pagina["url"])
    if tipo:
        return tipo
    schema = set(pagina["dati_strutturati"])
    if schema & {"Product", "ProductGroup"}:
        return "prodotto"
    if schema & {"CollectionPage", "OfferCatalog", "ItemList"}:
        return "categoria"
    return "altro"


def _analizza_salvate(percorsi: list[str], sito: str, max_caratteri: int) -> dict:
    pagine: list[dict] = []
    avvisi = [
        "Analysis of pages saved by the user: no request to the site, no sitemap; "
        "the sample is what was saved."
    ]
    senza_indirizzo = 0
    origine = ""
    for file in _file_html(percorsi):
        testo = _leggi_html(file)
        prima, _ = _estrai_pagina(testo, file.as_uri(), "altro", "")
        url = prima["canonical"] or prima["og_url"]
        if urlsplit(url).scheme not in ("http", "https"):
            url = file.as_uri()
            senza_indirizzo += 1
        host = _host_base(url)
        pagina, _ = _estrai_pagina(testo, url, "altro", host)
        pagina["tipo"] = _tipo_pagina_salvata(pagina)
        if host and not origine:
            parti = urlsplit(url)
            origine = f"{parti.scheme}://{parti.netloc}"
        pagine.append(pagina)

    if senza_indirizzo:
        avvisi.append(
            f"{senza_indirizzo} pages do not declare their own address (canonical/og:url): "
            "type deduced only from the structured data, and the home page cannot be recognized."
        )
    for home in (p for p in pagine if p["tipo"] == "home"):
        avvisi.extend(_avviso_javascript(home))
    origine = origine or sito.strip() or "pagine_salvate"
    return _chiudi_analisi(origine, pagine, [], None, {}, avvisi, max_caratteri, in_rete=False)


def analizza_pagine_salvate(
    percorsi: list[str],
    sito: str = "",
    caratteri_per_pagina: int = CARATTERI_DEFAULT,
) -> dict:
    """Same analysis as analizza_seo_sito on .html pages saved by the user
    from their own browser (single files or folders), with no network
    request at all. For sites that do not want to be read by automatic tools or that
    build their pages with JavaScript. The page type (home, categoria,
    prodotto) is deduced from the address the page declares; `sito` is only
    a label for pages that do not declare it."""
    caratteri_per_pagina = max(0, min(caratteri_per_pagina, TETTO_CARATTERI))
    try:
        return _analizza_salvate(percorsi, sito, caratteri_per_pagina)
    except (ErroreAnalisi, OSError) as errore:
        return {"errore": str(errore)}
