"""Images of the product categories: thin client of the push_contempt plugin's REST API
(see includes/Rest/CategorieImmaginiController.php) plus the upload of a local file.

Three actions, never mixed: set (or replace) the image, remove it, rewrite only its ALT
text. Preview by default: nothing changes. The previous image always stays in the media
library and the preview says its id, so going back is setting it again: that is why no
confirmation code is needed (unlike publishing or moving a category).
"""

from pathlib import Path

from push_contempt_mcp import blog_tools, rest

_PASSO = (
    "Nothing has been changed. Show the user the category's `percorso`, the image before "
    "and after (`prima` / `dopo`) and the `avvisi`, and ask whether it is what they want; "
    "then call again with anteprima=False."
)


def lista_immagini_categorie(solo_senza_immagine: bool = False) -> list[dict] | dict:
    """The product categories with their image (`allegato_id`, `url`, `file`, `alt`) or
    `immagine: null`, and `alt_mancante` when the image has no ALT text."""
    risposta = rest.get(
        "categorie/immagini",
        params={"solo_senza_immagine": "true" if solo_senza_immagine else "false"},
        timeout=30,
    )
    risposta.raise_for_status()
    return risposta.json()


def _chiama_plugin(corpo: dict, anteprima: bool) -> dict:
    risposta = rest.post("categorie/immagine", json=corpo, timeout=30)
    if risposta.status_code in (400, 404, 409, 500):
        return {"errore": rest.messaggio(risposta)}
    risposta.raise_for_status()
    dati = risposta.json()
    if anteprima:
        dati["prossimo_passo"] = _PASSO
    return dati


def _anteprima_file(categoria_id: int, file: Path, alt: str) -> dict:
    """Preview of a local file, made here: nothing is uploaded before the real action."""
    righe = lista_immagini_categorie()
    if isinstance(righe, dict):
        return righe
    categoria = next((r for r in righe if r["id"] == categoria_id), None)
    if categoria is None:
        return {"errore": f"No category with ID {categoria_id}."}
    attuale = categoria["immagine"] or {"allegato_id": 0, "url": None, "file": None, "alt": ""}
    avvisi = []
    if attuale["allegato_id"]:
        avvisi.append(
            f"The previous image ({attuale['allegato_id']}) stays in the media library: to go "
            "back, set it again."
        )
    return {
        "solo_anteprima": True,
        "id": categoria_id,
        "percorso": categoria["percorso"],
        "azione": "imposta",
        "prima": attuale,
        "dopo": {"file": file.name, "alt": alt, "nota": "the file is uploaded when you apply"},
        "avvisi": avvisi,
        "prossimo_passo": _PASSO,
    }


def imposta_immagine_categoria(
    categoria_id: int,
    percorso_file: str | None = None,
    allegato_id: int | None = None,
    alt: str | None = None,
    anteprima: bool = True,
) -> dict:
    """Set or replace a category's image with a local file (`percorso_file`, on the
    computer where this server runs; `alt` is then mandatory) or with an image already
    in the media library (`allegato_id`, `alt` optional)."""
    if (percorso_file is None) == (allegato_id is None):
        return {"errore": "Give exactly one of `percorso_file` and `allegato_id`."}

    if allegato_id is not None:
        corpo = {"id": categoria_id, "allegato_id": allegato_id, "solo_anteprima": anteprima}
        if alt is not None:
            corpo["alt"] = alt
        return _chiama_plugin(corpo, anteprima)

    file = Path(percorso_file)
    if not file.is_file():
        return {
            "errore": f"Image not found: {percorso_file}. Paths must be given as they are on "
            "the computer where the MCP server runs."
        }
    if not alt or not alt.strip():
        return {"errore": "The image's ALT text is required (it says what the image shows)."}
    if anteprima:
        return _anteprima_file(categoria_id, file, alt.strip())

    caricata = blog_tools.carica_immagine_blog(str(file), alt)
    if "errore" in caricata:
        return caricata
    esito = _chiama_plugin(
        {
            "id": categoria_id,
            "allegato_id": caricata["id"],
            "alt": alt,
            "solo_anteprima": False,
        },
        False,
    )
    if "errore" in esito:
        esito["nota"] = (
            f"The file was uploaded to the media library (id {caricata['id']}) but was not "
            "set on the category."
        )
    return esito


def rimuovi_immagine_categoria(categoria_id: int, anteprima: bool = True) -> dict:
    """Remove a category's image (the file stays in the media library)."""
    return _chiama_plugin(
        {"id": categoria_id, "rimuovi": True, "solo_anteprima": anteprima}, anteprima
    )


def aggiorna_alt_immagine_categoria(categoria_id: int, alt: str, anteprima: bool = True) -> dict:
    """Rewrite only the ALT text of a category's current image (empty = removes it)."""
    if not isinstance(alt, str):
        return {"errore": "The ALT text must be a string."}
    return _chiama_plugin({"id": categoria_id, "alt": alt, "solo_anteprima": anteprima}, anteprima)
