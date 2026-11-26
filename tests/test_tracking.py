import pytest

from teleprompter.core.cues import apply_cues
from teleprompter.core.model import Block, Document
from teleprompter.tracking.normalize import normalize_recognized, spoken_words
from teleprompter.tracking.numbers import english_cardinal, german_cardinal, german_ordinal
from teleprompter.tracking.tracker import Tracker

TEXT = (
    "Guten Morgen und herzlich willkommen zu unserer kleinen Vorführung. "
    "Heute zeigen wir Ihnen, wie der neue Teleprompter arbeitet. "
    "Er hört aufmerksam zu und folgt jedem gesprochenen Satz. "
    "Wenn Sie eine Pause machen, wartet die Anzeige geduldig auf Sie. "
    "Danach geht es genau an der richtigen Stelle weiter. "
    "Am Ende bleibt genügend Zeit für Ihre Fragen und Anregungen."
)


def make_tracker(text=TEXT, language="de"):
    document = Document(blocks=apply_cues([Block("paragraph", text)]), language=language)
    rendered = document.render()
    return Tracker(rendered, language), rendered


def words(text):
    return text.split()


def speak(tracker, sentence, chunk=1):
    """Wie eine laufende Teilerkennung: der Text wächst wortweise."""
    heard = words(sentence)
    for end in range(chunk, len(heard) + chunk, chunk):
        tracker.update(heard[:end])
    tracker.update(heard, final=True)


def word_at(tracker):
    return tracker.units[tracker.cursor].word if tracker.cursor < len(tracker.units) else None


def test_follows_reading():
    tracker, _ = make_tracker()
    speak(tracker, "guten morgen und herzlich willkommen zu unserer kleinen vorführung")
    assert word_at(tracker) == "heute"
    speak(tracker, "heute zeigen wir ihnen wie der neue teleprompter arbeitet")
    assert word_at(tracker) == "er"


def test_tolerates_omissions_and_insertions():
    tracker, _ = make_tracker()
    speak(tracker, "guten morgen herzlich willkommen äh zu unserer also kleinen vorführung")
    assert word_at(tracker) == "heute"


def test_does_not_move_on_unrelated_speech():
    tracker, _ = make_tracker()
    speak(tracker, "guten morgen und herzlich willkommen")
    before = tracker.cursor
    speak(tracker, "moment ich hole kurz einen kaffee aus der küche")
    assert tracker.cursor <= before + 1


def test_single_common_word_far_away_does_not_jump():
    tracker, _ = make_tracker()
    speak(tracker, "guten morgen")
    tracker.update(["guten", "morgen", "fragen"])
    assert tracker.cursor == 2


def test_jumps_forward_only_on_clear_evidence():
    tracker, _ = make_tracker()
    speak(tracker, "guten morgen und herzlich willkommen")
    speak(tracker, "danach geht es genau an der richtigen stelle weiter")
    assert word_at(tracker) == "am"


def test_repeating_a_sentence_goes_back_after_confirmation():
    tracker, _ = make_tracker()
    speak(tracker, "guten morgen und herzlich willkommen zu unserer kleinen vorführung")
    speak(tracker, "heute zeigen wir ihnen wie der neue teleprompter arbeitet")
    speak(tracker, "er hört aufmerksam zu und folgt jedem gesprochenen satz")
    tracker.reset_hearing()
    speak(tracker, "heute zeigen wir ihnen wie der neue teleprompter arbeitet")
    assert word_at(tracker) == "er"


def test_recovers_after_large_skip():
    long_text = TEXT + " " + " ".join(f"Füllsatz Nummer {n} ohne besonderen Inhalt." for n in range(12))
    long_text += " Schließlich verabschieden wir uns mit einem herzlichen Dankeschön an alle Beteiligten."
    tracker, _ = make_tracker(long_text)
    speak(tracker, "guten morgen und herzlich willkommen")
    speak(
        tracker,
        "schließlich verabschieden wir uns mit einem herzlichen dankeschön an alle beteiligten",
    )
    assert tracker.cursor == len(tracker.units)
    assert tracker.state == "done"


def test_manual_position():
    tracker, rendered = make_tracker()
    target = next(t.index for t in rendered.tokens if t.text == "Heute")
    tracker.set_token(target)
    assert word_at(tracker) == "heute"


def test_cues_are_skipped():
    tracker, _ = make_tracker("Hallo zusammen [lächeln und kurz warten] schön dass ihr da seid.")
    assert [u.word for u in tracker.units] == [
        "hallo", "zusammen", "schön", "dass", "ihr", "da", "seid",
    ]


def test_numbers_in_script_match_spoken_words():
    tracker, _ = make_tracker("Im Jahr 2026 wuchs der Umsatz um 15 % auf 3,5 Mio. Euro.")
    speak(tracker, "im jahr zweitausendsechsundzwanzig wuchs der umsatz um fünfzehn prozent")
    assert word_at(tracker) == "auf"
    speak(tracker, "auf drei komma fünf millionen euro")
    assert tracker.state == "done"


def test_split_compound_numbers_are_joined():
    tracker, _ = make_tracker("Wir zählen 2026 Teilnehmende und freuen uns.")
    speak(tracker, "wir zählen zwei tausend sechsundzwanzig teilnehmende")
    assert word_at(tracker) == "und"


def unit_words(text, language="de"):
    tracker, _ = make_tracker(text, language)
    return [u.word for u in tracker.units]


@pytest.mark.parametrize(
    "written, spoken",
    [
        ("um 14:30 Uhr", "um vierzehn uhr dreissig"),
        ("um 14.30 Uhr.", "um vierzehn uhr dreissig"),
        ("um 14:00 Uhr,", "um vierzehn uhr"),
        ("um 1:15 Uhr", "um ein uhr fünfzehn"),
        ("um 14:30 beginnt", "um vierzehn uhr dreissig beginnt"),
        ("14:30–15:00 Uhr", "vierzehn uhr dreissig fünfzehn uhr"),
        ("der 14:30-Uhr-Termin", "der vierzehn uhr dreissig uhr termin"),
        ("um 14 Uhr", "um vierzehn uhr"),
        ("bis 14:30. Uhren ticken", "bis vierzehn uhr dreissig uhren ticken"),
        ("bis 14:30. Uhr kaputt", "bis vierzehn uhr dreissig uhr kaputt"),
        ("die Uhr tickt", "die uhr tickt"),
        ("Version 14.30 ist da", "version vierzehn punkt dreissig ist da"),
    ],
)
def test_clock_times_read_the_word_uhr_only_once(written, spoken):
    assert unit_words(written) == spoken.split()


def test_follows_reading_over_a_clock_time():
    tracker, rendered = make_tracker("Wir treffen uns um 14:30 Uhr im Besprechungsraum.")
    speak(tracker, "wir treffen uns um vierzehn uhr dreißig")
    # Direkt nach „dreißig“ ist als Nächstes „im“ dran – nicht noch ein „Uhr“.
    assert word_at(tracker) == "im"
    assert rendered.tokens[tracker.token].text == "im"
    speak(tracker, "im besprechungsraum")
    assert tracker.state == "done"


def test_german_numbers():
    assert german_cardinal(0) == ["null"]
    assert german_cardinal(1) == ["eins"]
    assert german_cardinal(21) == ["einundzwanzig"]
    assert german_cardinal(101) == ["einhunderteins"]
    assert german_cardinal(1_000_000) == ["eine", "million"]
    assert german_cardinal(2026) == ["zweitausendsechsundzwanzig"]
    assert german_ordinal(3) == ["dritte"]
    assert german_ordinal(21) == ["einundzwanzigste"]
    assert spoken_words("1999", "de") == ["neunzehnhundertneunundneunzig"]
    assert spoken_words("3.", "de", "Quartal") == ["dritte"]
    assert spoken_words("14:30", "de") == ["vierzehn", "uhr", "dreissig"]
    assert spoken_words("z. B.", "de") == ["zum", "beispiel"]
    assert spoken_words("E-Mail", "de") == ["e", "mail"]
    assert spoken_words("1.000.000", "de") == ["eine", "million"]
    assert spoken_words("§12", "de") == ["paragraf", "zwölf"]


def test_english_numbers():
    assert english_cardinal(342) == ["three", "hundred", "forty", "two"]
    assert spoken_words("2026", "en") == ["twenty", "twenty", "six"]
    assert spoken_words("e.g.", "en") == ["for", "example"]
    assert spoken_words("3rd", "en") == ["third"]
    assert spoken_words("1,500", "en") == ["one", "thousand", "five", "hundred"]
    assert spoken_words("$20", "en") == ["dollars", "twenty"]


def test_recognized_digits_are_normalized():
    assert normalize_recognized(["[unk]", "2026"], "de") == ["zweitausendsechsundzwanzig"]
