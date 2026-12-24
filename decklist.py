"""Parse pasted text without merging entries or silently dropping bad quantities."""

import re


_HEADER = re.compile(
    r"\[?(?:deck|main(?:board| deck)?|sideboard|maybeboard|considering|"
    r"commanders?|companion|tokens?|creatures|artifacts|enchantments|"
    r"instants|sorceries|planeswalkers|battles|lands|nonlands|other|"
    r"mazo|principal|banquillo|reserva|comandante|compañero)\]?"
    r"\s*:?\s*(?:\(?\d+\)?)?\s*:?",
    re.I,
)
_QUANTITY = re.compile(
    r"^(?:x\s*)?(-?\d+(?:[.,]\d+)?)(?:[x×]\s*|\s+[x×]\s+|\s+|$)", re.I
)
# A leading bracket is common in Deckstats exports. The suffix covers Moxfield,
# Arena and the project's original "Beast [tfdn]" token notation.
_BRACKET = r"\[([a-zA-Z0-9]{2,6})(?:[:#]([^\s\]]+))?\]"
_PREFIX = re.compile(r"^" + _BRACKET + r"(?:\s+|$)")
_PRINT = re.compile(
    r"(?:^|\s)(?:\(([a-zA-Z0-9]{2,6})\)|" + _BRACKET + r")"
    r"(?:\s+#?([^\s\[\]()]+))?"
    r"(?:\s+\[[^\]]+\])*(?:\s+//.*)?$"
)


def parse_decklist(text: str) -> list:
    """Return rows in input order, retaining original one-based line numbers.

    Zone headings are skipped, but cards from every pasted zone are included.
    A missing quantity means one. Unknown names are resolved by the caller.
    """
    rows = []
    about = False
    for number, raw in enumerate(text.splitlines(), 1):
        line = " ".join(raw.lstrip("\ufeff").split())
        if not line or line.startswith(("#", "//", ";")):
            continue
        if line.casefold() == "about":
            about = True
            continue
        if about and re.match(r"^(name|format)\s+", line, re.I):
            continue
        about = False

        # Keep " // " inside split and double-faced card names.
        line = re.sub(r"\s+(?:#(?!\d)|;).*", "", line).rstrip()
        if _HEADER.fullmatch(line):
            continue
        line = re.sub(r"^(?:SB|MB|CMDR|Commander|Sideboard):\s*", "", line, flags=re.I)
        line = re.sub(r"\s+\*[a-zA-Z]+\*(?=\s|$)", "", line).strip()
        line = re.sub(r"\s+\[[^\]]*\{[^\]]*\]\s*$", "", line)

        qty = 1
        match = _QUANTITY.match(line)
        if match:
            amount = match[1]
            qty = int(amount) if amount.isdecimal() and len(amount) <= 9 else 0
            line = line[match.end():].strip()
        else:
            trailing = re.search(r"\s+[x×](\d+)$", line, re.I)
            if trailing:
                qty = int(trailing[1]) if len(trailing[1]) <= 9 else 0
                line = line[:trailing.start()].strip()

        code = collector = None
        prefix = _PREFIX.match(line)
        suffix = _PRINT.search(line)
        if prefix:
            code, collector = prefix.groups()
            line = line[prefix.end():].strip()
        elif suffix:
            parens, bracket, inside, after = suffix.groups()
            code, collector = parens or bracket, inside or after
            line = line[:suffix.start()].strip()

        row = dict(qty=qty, name=line, set=code, collector=collector, line=number)
        if not qty:
            row["error"] = "La cantidad debe ser un número entero positivo."
        elif not line:
            row["error"] = "Falta el nombre de la carta."
        rows.append(row)
    return rows
