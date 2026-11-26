"""Vergleichsformen für Skript- und Erkennungswörter (PLAN § 5.3 Nr. 1)."""

from __future__ import annotations

import re
import unicodedata

from . import numbers

# Schlüssel: klein geschrieben, ohne Leerzeichen. Werte: gesprochene Wörter.
ABBREVIATIONS: dict[str, dict[str, tuple[str, ...]]] = {
    "de": {
        "z.b.": ("zum", "beispiel"),
        "d.h.": ("das", "heißt"),
        "u.a.": ("unter", "anderem"),
        "z.t.": ("zum", "teil"),
        "u.u.": ("unter", "umständen"),
        "i.d.r.": ("in", "der", "regel"),
        "bzw.": ("beziehungsweise",),
        "ca.": ("circa",),
        "dr.": ("doktor",),
        "prof.": ("professor",),
        "usw.": ("und", "so", "weiter"),
        "etc.": ("et", "cetera"),
        "nr.": ("nummer",),
        "ggf.": ("gegebenenfalls",),
        "inkl.": ("inklusive",),
        "exkl.": ("exklusive",),
        "evtl.": ("eventuell",),
        "vgl.": ("vergleiche",),
        "mio.": ("millionen",),
        "mrd.": ("milliarden",),
        "str.": ("straße",),
        "bspw.": ("beispielsweise",),
        "sog.": ("sogenannt",),
        "&": ("und",),
        "%": ("prozent",),
        "€": ("euro",),
        "$": ("dollar",),
        "§": ("paragraf",),
    },
    "en": {
        "e.g.": ("for", "example"),
        "i.e.": ("that", "is"),
        "etc.": ("et", "cetera"),
        "dr.": ("doctor",),
        "mr.": ("mister",),
        "mrs.": ("missus",),
        "vs.": ("versus",),
        "no.": ("number",),
        "approx.": ("approximately",),
        "&": ("and",),
        "%": ("percent",),
        "€": ("euros",),
        "$": ("dollars",),
        "£": ("pounds",),
    },
}

# Häufige Wörter tragen wenig zur Ortsbestimmung bei.
STOPWORDS: dict[str, frozenset[str]] = {
    "de": frozenset(
        "der die das den dem des ein eine einer einen einem eines und oder aber ist sind war "
        "zu zum zur in im an am auf mit von vom für es er sie wir ihr ich du man nicht auch "
        "so wie als dass bei nach aus um noch nur schon hier da dann doch sich uns hat haben "
        "wird werden kann können".split()
    ),
    "en": frozenset(
        "the a an and or but is are was were to of in on at with for from it he she we you i "
        "they not also so as that this by after out then there here has have will can be".split()
    ),
}

_EDGE_PUNCT = "\"'„“”‚‘’«»‹›()[]{}<>.,;:!?…–—-*_/|+=~^`´#"
_NUMBER_RE = re.compile(r"^(?P<sign>[-−–+]?)(?P<num>\d[\d.,'’]*\d|\d)$")
_TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})$")
_DOTTED_TIME_RE = re.compile(r"^([01]?\d|2[0-3])\.([0-5]\d)$")
# Wort, das mit einer Uhrzeit endet (auch „14:30–15:00“).
_ENDS_WITH_TIME_RE = re.compile(r"(?<!\d)(?:\d{1,2}:\d{2}|(?:[01]?\d|2[0-3])\.[0-5]\d)$")
_SPLIT_RE = re.compile(r"[-‐‑/–—]+")
_LETTERS_DIGITS_RE = re.compile(r"\d+|[^\W\d_]+")


def clean(word: str) -> str:
    """Vergleichsform: NFKC, Kleinschreibung, nur Buchstaben und Ziffern."""
    folded = unicodedata.normalize("NFKC", word).casefold()
    return "".join(ch for ch in folded if ch.isalnum())


def _number_words(token: str, lang: str, ordinal: bool) -> list[str] | None:
    match = _NUMBER_RE.match(token)
    if not match:
        return None
    raw = match.group("num")
    thousands, decimal = (".", ",") if lang == "de" else (",", ".")
    integer, found, fraction = raw.replace("'", "").replace("’", "").partition(decimal)
    if thousands in integer:
        groups = integer.split(thousands)
        if not all(len(g) == 3 for g in groups[1:]):
            # Z. B. Versionsnummer oder Datum: Gruppen einzeln lesen.
            words: list[str] = []
            joiner = "punkt" if lang == "de" else "point"
            for i, group in enumerate(g for g in re.split(r"[.,]", raw) if g):
                if i:
                    words.append(joiner)
                words += _cardinal(int(group), lang)
            return words
        integer = "".join(groups)
    if not integer.isdigit() or (found and not fraction.isdigit()):
        return None
    value = int(integer)
    words = []
    if match.group("sign") in ("-", "−"):
        words.append("minus")
    if ordinal and not found:
        words += numbers.german_ordinal(value) if lang == "de" else numbers.english_ordinal(value)
        return words
    if len(integer) == 4 and not found and 1100 <= value <= 2099 and thousands not in raw:
        words += numbers.german_year(value) if lang == "de" else numbers.english_year(value)
    else:
        words += _cardinal(value, lang)
    if found:
        words.append("komma" if lang == "de" else "point")
        table = numbers.german_cardinal if lang == "de" else numbers.english_cardinal
        for digit in fraction:
            words += table(int(digit))
    return words


def _cardinal(value: int, lang: str) -> list[str]:
    return numbers.german_cardinal(value) if lang == "de" else numbers.english_cardinal(value)


def _time_words(match: re.Match, lang: str) -> list[str]:
    """„14:30“ wird „vierzehn Uhr dreißig“ bzw. „fourteen thirty“ gelesen."""
    hours, minutes = int(match.group(1)), int(match.group(2))
    words = _cardinal(hours, lang)
    if lang == "de":
        words = (["ein"] if hours == 1 else words) + ["uhr"]
    if minutes:
        words += _cardinal(minutes, lang)
    return [clean(w) for w in words]


def spoken_words(
    token: str, lang: str = "de", next_token: str = "", previous_token: str = ""
) -> list[str]:
    """Erwartete gesprochene Wörter (bereinigt) für ein Skript-Token."""
    table = ABBREVIATIONS.get(lang, {})
    stripped = unicodedata.normalize("NFKC", token).strip()
    key = re.sub(r"\s+", "", stripped).casefold().strip("\"'„“”‚‘’«»()[]{}!?;:,")
    # In „14:30 Uhr“ steckt das „Uhr“ schon in der Aussprache der Zeit; ein Satzzeichen
    # dazwischen („… um 14:30. Uhren …“) trennt die beiden Wörter dagegen.
    if lang == "de" and clean(stripped) == "uhr":
        if _ENDS_WITH_TIME_RE.search(previous_token.rstrip("\"'“”»)]")):
            return []
    for candidate in (key, key.rstrip(".") + "."):
        if candidate in table and (candidate == key or len(candidate) > 3):
            return [clean(w) for w in table[candidate]]

    core = stripped.strip(_EDGE_PUNCT.replace("-", "").replace("+", ""))
    if not core:
        return []

    # Angehängte Zeichen wie „15%“ oder „20€“ getrennt lesen.
    suffix: list[str] = []
    while core and core[-1] in "%€$£":
        suffix = [clean(w) for w in table.get(core[-1], ())] + suffix
        core = core[:-1].strip()
    prefix_symbol: list[str] = []
    if core[:1] in ("€", "$", "£"):
        prefix_symbol = [clean(w) for w in table.get(core[0], ())]
        core = core[1:]
    if core[:1] == "§":
        suffix_before = [clean(w) for w in table.get("§", ())]
        return suffix_before + spoken_words(core[1:], lang) if core[1:] else suffix_before
    if not core:
        return prefix_symbol + suffix

    time = _TIME_RE.match(core.rstrip(".,"))
    # Schreibweise „14.30“ ist nur vor „Uhr“ sicher eine Uhrzeit.
    if not time and lang == "de" and clean(next_token) == "uhr":
        time = _DOTTED_TIME_RE.match(core)
    if time:
        return _time_words(time, lang)

    # Ordinalzahl: deutsche Schreibweise „3.“ mitten im Satz.
    ordinal = False
    dotted = stripped.lstrip(_EDGE_PUNCT).rstrip("\"'“”»«,;:!?)")
    if lang == "de" and dotted.endswith(".") and dotted[:-1].isdigit() and len(dotted) <= 3:
        ordinal = bool(next_token) and next_token[:1].isalpha()
    trimmed = core.rstrip(".,;:!?")
    english = re.match(r"^(\d+)(?:st|nd|rd|th)$", trimmed.casefold())
    if lang == "en" and english:
        return [clean(w) for w in numbers.english_ordinal(int(english.group(1)))]

    number = _number_words(core.rstrip(".,"), lang, ordinal)
    if number is not None:
        return [clean(w) for w in prefix_symbol + number + suffix]

    words: list[str] = []
    for part in _SPLIT_RE.split(core):
        piece = clean(part)
        if not piece:
            continue
        in_range = _TIME_RE.match(part)  # „14:30–15:00“, „14:30-Uhr-Termin“
        if in_range:
            words += _time_words(in_range, lang)
        elif any(ch.isdigit() for ch in piece):
            # Mischformen wie „A4“ oder „5G“ in Buchstaben und Zahlen zerlegen.
            for chunk in _LETTERS_DIGITS_RE.findall(piece):
                if chunk.isdigit():
                    words += [clean(w) for w in _cardinal(int(chunk), lang)]
                else:
                    words.append(chunk)
        else:
            words.append(piece)
    return prefix_symbol + words + suffix


def normalize_recognized(words: list[str], lang: str = "de") -> list[str]:
    """Erkennungsergebnis in dieselbe Vergleichsform bringen."""
    result: list[str] = []
    for word in words:
        if word.startswith("[") and word.endswith("]"):
            continue  # z. B. „[unk]“ oder „[Musik]“
        if any(ch.isdigit() for ch in word):
            # Whisper liefert Ziffern; Vosk liefert Zahlwörter.
            result.extend(spoken_words(word, lang))
        else:
            for part in _SPLIT_RE.split(word):
                piece = clean(part)
                if piece:
                    result.append(piece)
    return result
