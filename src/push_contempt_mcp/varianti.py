"""The "varianti:" line in a product's text file, read deterministically.

Format (a single line, attributes separated by "|", values separated by commas):

    varianti: Colore: Nero, Bianco | Memoria: 256 GB, 512 GB

"variants:" and "variations:" are accepted as aliases of "varianti:".

There is no interpretation here: either the line is written like this and it is
read, or clear errors are returned. When the variations are not on this line but
described in the free text, the assistant works them out (and the user checks them
in the preview of crea_prodotto_variabile): this module does not try.
"""

import re

_RIGA = re.compile(
    r"^[ \t]*(?:varianti|variants|variations)[ \t]*:[ \t]*(?P<contenuto>.*?)[ \t]*$",
    re.IGNORECASE | re.MULTILINE,
)


def trova_riga_varianti(testo: str | None) -> str | None:
    """The content of the first line that starts with "varianti:" (or the aliases
    "variants:" / "variations:"; without the word), or None if there is none.
    The word inside a sentence does not count: the line must start with "varianti:"."""
    if not testo:
        return None
    trovata = _RIGA.search(testo)
    return trovata.group("contenuto") if trovata else None


def analizza_riga_varianti(riga: str) -> dict:
    """Attributes and values of a variations line.

    Returns `{"attributi": [{"nome": ..., "valori": [...]}], "errori": [...]}`.
    With non-empty errors the attributes must be ignored. It only checks the shape:
    duplicate values, too many combinations and the rest are checked by the plugin.
    """
    errori: list[str] = []
    attributi: list[dict] = []
    if not riga or not riga.strip():
        return {"attributi": [], "errori": ["The variations line is empty."]}

    for posizione, parte in enumerate(riga.split("|"), start=1):
        if ":" not in parte:
            errori.append(
                f"Attribute no. {posizione} («{parte.strip()}»): the colon between the name "
                "and the values is missing (format «Colore: Nero, Bianco»)."
            )
            continue
        nome, _, elenco = parte.partition(":")
        nome = " ".join(nome.split())
        valori = [" ".join(valore.split()) for valore in elenco.split(",")]
        if not nome:
            errori.append(f"Attribute no. {posizione}: the name before the colon is missing.")
            continue
        if any(valore == "" for valore in valori):
            errori.append(
                f"Attribute «{nome}»: there is an empty value (extra comma or missing list)."
            )
            continue
        attributi.append({"nome": nome, "valori": valori})

    if errori:
        return {"attributi": [], "errori": errori}
    return {"attributi": attributi, "errori": []}


def varianti_dal_testo(testo: str | None) -> dict | None:
    """A text's variations line, already parsed: `{"riga", "attributi",
    "errori"}`, or None if the text has no "varianti:" line."""
    riga = trova_riga_varianti(testo)
    if riga is None:
        return None
    return {"riga": riga, **analizza_riga_varianti(riga)}
