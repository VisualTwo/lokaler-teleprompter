"""Zahlwörter Deutsch/Englisch für den Abgleich (PLAN § 5.3 Nr. 1).

Liefert die Wortfolge, die beim Vorlesen einer Ziffernfolge zu erwarten ist.
"""

from __future__ import annotations

_DE_SMALL = (
    "null eins zwei drei vier fünf sechs sieben acht neun zehn elf zwölf dreizehn vierzehn "
    "fünfzehn sechzehn siebzehn achtzehn neunzehn"
).split()
_DE_TENS = {
    2: "zwanzig", 3: "dreißig", 4: "vierzig", 5: "fünfzig",
    6: "sechzig", 7: "siebzig", 8: "achtzig", 9: "neunzig",
}
_EN_SMALL = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen"
).split()
_EN_TENS = {
    2: "twenty", 3: "thirty", 4: "forty", 5: "fifty",
    6: "sixty", 7: "seventy", 8: "eighty", 9: "ninety",
}
_EN_ORDINAL_IRREGULAR = {
    "one": "first", "two": "second", "three": "third", "five": "fifth",
    "eight": "eighth", "nine": "ninth", "twelve": "twelfth",
}

MAX_NUMBER = 999_999_999_999


def _de_compound(n: int, final: bool = True) -> str:
    """Zahl unter einer Million als ein zusammengesetztes Wort."""
    if n < 20:
        return "ein" if n == 1 and not final else _DE_SMALL[n]
    if n < 100:
        tens, unit = divmod(n, 10)
        if not unit:
            return _DE_TENS[tens]
        return ("ein" if unit == 1 else _DE_SMALL[unit]) + "und" + _DE_TENS[tens]
    if n < 1000:
        hundreds, rest = divmod(n, 100)
        word = ("ein" if hundreds == 1 else _DE_SMALL[hundreds]) + "hundert"
        return word + (_de_compound(rest, final) if rest else "")
    thousands, rest = divmod(n, 1000)
    word = _de_compound(thousands, final=False) + "tausend"
    return word + (_de_compound(rest, final) if rest else "")


def german_cardinal(n: int) -> list[str]:
    if not 0 <= n <= MAX_NUMBER:
        return [w for digit in str(abs(n)) for w in (_DE_SMALL[int(digit)],)]
    words: list[str] = []
    billions, n_rest = divmod(n, 1_000_000_000)
    millions, rest = divmod(n_rest, 1_000_000)
    if billions:
        words += ["eine", "milliarde"] if billions == 1 else [_de_compound(billions), "milliarden"]
    if millions:
        words += ["eine", "million"] if millions == 1 else [_de_compound(millions), "millionen"]
    if rest or not words:
        words.append(_de_compound(rest))
    return words


def german_year(n: int) -> list[str]:
    if 1100 <= n <= 1999:
        century, rest = divmod(n, 100)
        return [_DE_SMALL[century] + "hundert" + (_de_compound(rest) if rest else "")]
    return german_cardinal(n)


def german_ordinal(n: int) -> list[str]:
    words = german_cardinal(n)
    last = words[-1]
    tail = n % 100
    if tail == 1:
        last = last[: -len("eins")] + "erste"
    elif tail == 3:
        last = last[: -len("drei")] + "dritte"
    elif tail == 7:
        last = last[: -len("sieben")] + "siebte"
    elif tail == 8:
        last = last + "e"
    elif 0 < tail < 20:
        last = last + "te"
    else:
        last = last + "ste"
    return words[:-1] + [last]


def english_cardinal(n: int) -> list[str]:
    if not 0 <= n <= MAX_NUMBER:
        return [_EN_SMALL[int(digit)] for digit in str(abs(n))]
    if n < 20:
        return [_EN_SMALL[n]]
    if n < 100:
        tens, unit = divmod(n, 10)
        return [_EN_TENS[tens]] + ([_EN_SMALL[unit]] if unit else [])
    if n < 1000:
        hundreds, rest = divmod(n, 100)
        return [_EN_SMALL[hundreds], "hundred"] + (english_cardinal(rest) if rest else [])
    for size, name in ((1_000_000_000, "billion"), (1_000_000, "million"), (1000, "thousand")):
        if n >= size:
            high, rest = divmod(n, size)
            return english_cardinal(high) + [name] + (english_cardinal(rest) if rest else [])
    raise AssertionError("unerreichbar")


def english_year(n: int) -> list[str]:
    if 1100 <= n <= 1999 or 2010 <= n <= 2099:
        century, rest = divmod(n, 100)
        if not rest:
            return english_cardinal(century) + ["hundred"]
        middle = ["oh"] if rest < 10 else []
        return english_cardinal(century) + middle + english_cardinal(rest)
    return english_cardinal(n)


def english_ordinal(n: int) -> list[str]:
    words = english_cardinal(n)
    last = words[-1]
    if last in _EN_ORDINAL_IRREGULAR:
        last = _EN_ORDINAL_IRREGULAR[last]
    elif last.endswith("y"):
        last = last[:-1] + "ieth"
    else:
        last = last + "th"
    return words[:-1] + [last]
