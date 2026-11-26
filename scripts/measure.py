"""Messung für Phase 0: Erkennung + Wortverfolgung gegen den Testkorpus.

Die Audiodaten erzeugt die lokale Windows-Sprachausgabe aus den Testskripten,
*einschließlich* Auslassungen, Wiederholungen, Einschüben und Versprechern.
Das ersetzt keine Messung mit echter Stimme und echtem Mikrofon, ist aber
wiederholbar und liefert wortgenaue Sollzeiten.

    python scripts/measure.py audio                     # Audio erzeugen
    python scripts/measure.py run --engine vosk         # eine Konfiguration
    python scripts/measure.py text                      # Tracker ohne Erkennung
    python scripts/measure.py report                    # Tabelle schreiben
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import platform
import random
import statistics
import subprocess
import sys
import time
import wave
from array import array
from bisect import bisect_right
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from teleprompter.importers.registry import load_in_process  # noqa: E402
from teleprompter.tracking.tracker import Tracker, TrackerConfig  # noqa: E402

SCRIPTS = ROOT / "testskripte"
DATA = ROOT / "messdaten"
AUDIO = DATA / "audio"
RESULTS = DATA / "ergebnisse"
RATE = 16000
STALL_SECONDS = 60
VOICES = {"de": "Microsoft Hedda Desktop", "en": "Microsoft Zira Desktop"}
SPEECH_RATE = {"de": -2, "en": -2}

INSERTIONS = {
    "de": ["Moment, ich schaue kurz auf meine Unterlagen.",
           "Übrigens, das hat mich selbst überrascht.",
           "Entschuldigung, ich fange noch einmal an.",
           "Können Sie mich hinten gut verstehen?"],
    "en": ["Sorry, let me just check my notes for a second.",
           "By the way, that surprised me too.",
           "Can everyone at the back hear me?",
           "Right, where was I going with this."],
}
FILLERS = {"de": ["äh", "also", "ähm", "sozusagen"], "en": ["um", "well", "uh", "basically"]}
SLIPS = {"de": ["Dings", "Sache", "gerade", "vielleicht", "Nummer"],
         "en": ["thing", "stuff", "maybe", "really", "number"]}


def script_files() -> list[Path]:
    return sorted(SCRIPTS.glob("*.txt"))


def language_of(path: Path) -> str:
    return "en" if path.name.startswith("en") else "de"


def load_script(path: Path):
    document = load_in_process(path, {"language": language_of(path)})
    return document, document.render()


def sentences_of(rendered) -> list[list[int]]:
    """Gesprochene Token je Satz."""
    result: list[list[int]] = []
    block = -1
    new = True
    for token in rendered.spoken_tokens():
        if new or token.block != block:
            result.append([])
        result[-1].append(token.index)
        block = token.block
        new = token.text.rstrip("\"'”“)").endswith((".", "!", "?"))
        if token.text in ("z. B.", "Dr.", "Prof.", "Mrs.") or token.text[:-1].isdigit():
            new = False
    return result


def spoken_plan(path: Path, seed: int = 7) -> list[dict]:
    """Was „gesprochen“ wird: Skript mit eingebauten Abweichungen."""
    language = language_of(path)
    _, rendered = load_script(path)
    rng = random.Random(f"{path.stem}-{seed}")
    pieces: list[dict] = []

    def add(text, token=None, kind="script"):
        pieces.append({"text": text, "token": token, "kind": kind})

    for number, sentence in enumerate(sentences_of(rendered)):
        if number and number % 11 == 7:
            continue  # Satz ausgelassen
        if number and number % 7 == 4:
            for word in rng.choice(INSERTIONS[language]).split():
                add(word, kind="insert")
        repeats = 2 if number and number % 13 == 9 else 1
        for repeat in range(repeats):
            for index in sentence:
                text = rendered.tokens[index].text
                draw = rng.random()
                if draw < 0.03:
                    continue  # Wort verschluckt
                if draw < 0.055 and text.isalpha():
                    add(rng.choice(SLIPS[language]), kind="slip")
                    continue
                if draw > 0.975:
                    add(rng.choice(FILLERS[language]), kind="insert")
                add(text, index, "repeat" if repeat else "script")
    return pieces


def make_audio() -> None:
    AUDIO.mkdir(parents=True, exist_ok=True)
    for path in script_files():
        language = language_of(path)
        pieces = spoken_plan(path)
        position = 0
        for piece in pieces:
            piece["char"] = position
            position += len(piece["text"]) + 1
        text_file = AUDIO / f"{path.stem}.spoken.txt"
        text_file.write_text(" ".join(p["text"] for p in pieces), encoding="utf-8")
        wav = AUDIO / f"{path.stem}.wav"
        timing = AUDIO / f"{path.stem}.timing.json"
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
             str(ROOT / "scripts" / "tts_wav.ps1"), "-TextFile", str(text_file), "-WavFile", str(wav),
             "-TimingFile", str(timing), "-Voice", VOICES[language],
             "-Rate", str(SPEECH_RATE[language])],
            check=True,
        )
        events = json.loads(timing.read_text(encoding="utf-8"))
        samples, duration = read_wav(wav)
        starts = [p["char"] for p in pieces]
        for time_s, char, _ in events:
            index = bisect_right(starts, char) - 1
            if "start" not in pieces[index]:
                pieces[index]["start"] = time_s
        timed = [p for p in pieces if "start" in p]
        for current, following in zip(timed, timed[1:] + [{"start": duration}]):
            current["end"] = speech_end(samples, current["start"], following["start"])
        (AUDIO / f"{path.stem}.plan.json").write_text(
            json.dumps({"duration": duration, "pieces": timed}, ensure_ascii=False), encoding="utf-8"
        )
        print(f"{path.stem}: {duration / 60:.1f} min, {len(timed)} Wörter")


def read_wav(path: Path) -> tuple[array, float]:
    with wave.open(str(path), "rb") as stream:
        assert (stream.getframerate(), stream.getnchannels(), stream.getsampwidth()) == (RATE, 1, 2)
        samples = array("h")
        samples.frombytes(stream.readframes(stream.getnframes()))
    return samples, len(samples) / RATE


def speech_end(samples: array, start: float, limit: float) -> float:
    """Letzter hörbarer Zeitpunkt zwischen Wortbeginn und nächstem Wort."""
    step = RATE // 100
    position = min(int(limit * RATE), len(samples))
    floor = int(start * RATE) + step
    while position > floor:
        window = samples[position - step : position]
        if window and max(map(abs, window)) > 350:
            break
        position -= step
    return max(position / RATE, start + 0.05)


# ----- Auswertung ----------------------------------------------------------------


class Truth:
    def __init__(self, rendered, pieces) -> None:
        self.sentence_of: dict[int, int] = {}
        sentences = sentences_of(rendered)
        for number, sentence in enumerate(sentences):
            for token in sentence:
                self.sentence_of[token] = number
        self.spoken = sorted(self.sentence_of)
        self.count = len(sentences)
        self.script = [p for p in pieces if p["token"] is not None]
        self.ends = [p["end"] for p in self.script]

    def position(self, when: float) -> int:
        """Erstes noch nicht gesprochene Token zum Zeitpunkt ``when``."""
        index = bisect_right(self.ends, when) - 1
        return self.script[index]["token"] + 1 if index >= 0 else 0

    def sentence(self, position: int) -> int:
        """Satz, in dem als Nächstes gelesen wird."""
        index = bisect_right(self.spoken, position - 1)
        return self.sentence_of[self.spoken[index]] if index < len(self.spoken) else self.count


def evaluate(rendered, pieces, duration, moves) -> dict:
    """``moves``: Liste (Zeitpunkt, Cursor-Token) nach jeder Bewegung."""
    truth = Truth(rendered, pieces)
    times = [m[0] for m in moves]

    def cursor(when: float) -> int:
        index = bisect_right(times, when) - 1
        return moves[index][1] if index >= 0 else 0

    latencies, missed, considered = [], 0, 0
    for piece in truth.script:
        if piece["kind"] != "script":
            continue
        considered += 1
        first = bisect_right(times, piece["start"])
        reached = None
        for when, token in moves[max(first - 1, 0) :]:
            if when > piece["end"] + 5:
                break
            if when >= piece["start"] and token > piece["token"]:
                reached = when
                break
        if reached is None:
            if cursor(piece["end"]) <= piece["token"]:
                missed += 1
        else:
            latencies.append(reached - piece["end"])

    false_jumps = 0
    previous = 0
    for when, token in moves:
        if token > previous:
            # Kleiner Vorgriff erlaubt: Teilerkennung kann dem Wortende vorauseilen.
            ahead = truth.sentence(token) - truth.sentence(truth.position(when + 0.6))
            if ahead > 1:
                false_jumps += 1
        previous = token

    lost, since, counted = 0, None, False
    errors = []
    step = 0.1
    when = 0.0
    while when < duration:
        real, shown = truth.position(when), cursor(when)
        errors.append(abs(real - shown))
        off = abs(truth.sentence(real) - truth.sentence(shown)) >= 2 or real - shown > 12
        if off:
            since = when if since is None else since
            if not counted and when - since > 3.0:
                lost, counted = lost + 1, True
        else:
            since, counted = None, False
        when += step

    per_ten = 600.0 / duration
    ordered = sorted(latencies)
    return {
        "dauer_s": round(duration, 1),
        "woerter": considered,
        "latenz_median_ms": round(statistics.median(ordered) * 1000) if ordered else None,
        "latenz_p90_ms": round(ordered[int(len(ordered) * 0.9)] * 1000) if ordered else None,
        "nicht_erreicht_prozent": round(100 * missed / max(considered, 1), 1),
        "falsche_spruenge": false_jumps,
        "falsche_spruenge_je_10min": round(false_jumps * per_ten, 2),
        "stelle_verloren": lost,
        "stelle_verloren_je_10min": round(lost * per_ten, 2),
        "abweichung_median_token": statistics.median(errors),
        "ende_erreicht": cursor(duration) >= truth.position(duration) - 3,
    }


# ----- Prozessprofil (Windows) --------------------------------------------------


def efficiency_cores(count: int) -> list[int]:
    """Logische Prozessoren der sparsamen Kerne (ohne die Stromspar-Insel)."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    size = ctypes.c_ulong(0)
    kernel32.GetSystemCpuSetInformation(None, 0, ctypes.byref(size), None, 0)
    buffer = ctypes.create_string_buffer(size.value)
    kernel32.GetSystemCpuSetInformation(buffer, size, ctypes.byref(size), None, 0)
    classes: dict[int, list[int]] = {}
    offset = 0
    while offset < size.value:
        length = int.from_bytes(buffer.raw[offset : offset + 4], "little")
        logical = buffer.raw[offset + 14]
        efficiency = buffer.raw[offset + 18]
        classes.setdefault(efficiency, []).append(logical)
        offset += length
    for key in sorted(classes):
        if len(classes[key]) >= 4:
            return classes[key][:count]
    return list(range(count))


def apply_profile(profile: str) -> dict:
    """„normal“, „eco2“ oder „eco4“: Kerne begrenzen und Windows-EcoQoS einschalten."""
    if profile == "normal" or sys.platform != "win32":
        return {"kerne": "alle", "ecoqos": False}
    count = int(profile[-1])
    cores = efficiency_cores(count)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    kernel32.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
    kernel32.SetProcessInformation.argtypes = [
        ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong,
    ]
    handle = kernel32.GetCurrentProcess()
    mask = sum(1 << c for c in cores)
    pinned = bool(kernel32.SetProcessAffinityMask(handle, mask))
    state = (ctypes.c_ulong * 3)(1, 1, 1)  # Version, ControlMask, StateMask: Takt drosseln
    eco = bool(kernel32.SetProcessInformation(handle, 4, state, ctypes.sizeof(state)))
    return {"kerne": cores if pinned else "nicht gesetzt", "ecoqos": eco}


def peak_memory_mb() -> float:
    if sys.platform != "win32":
        import resource

        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024

    class Counters(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong)] + [
            (name, ctypes.c_size_t)
            for name in ("PeakWorkingSetSize", "WorkingSetSize", "a", "b", "c", "d", "e", "f")
        ]

    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    psapi = ctypes.WinDLL("psapi")
    psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    psapi.GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb)
    return counters.PeakWorkingSetSize / 1024 / 1024


# ----- Lauf mit Erkennung --------------------------------------------------------


def create_engine(args, language: str, threads: int):
    from teleprompter.asr import models

    if args.engine == "vosk":
        from teleprompter.asr.vosk_engine import VoskEngine

        return VoskEngine(models.find_model("vosk", language))
    from teleprompter.asr.whisper_engine import WhisperEngine

    model = ROOT / "models" / "whisper" / f"ggml-{args.size}.bin"
    return WhisperEngine(model, language, threads=threads, step_seconds=args.step)


def stay_awake() -> None:
    """Windows bitten, nicht in den Ruhezustand zu gehen.

    Den „modernen Standby“ verhindert das nicht zuverlässig; Läufe mit sehr langen
    Einzelschritten werden deshalb als ungültig markiert.
    """
    if sys.platform == "win32":
        ctypes.WinDLL("kernel32").SetThreadExecutionState(0x80000000 | 0x00000001)


def run(args) -> None:
    stay_awake()
    profile = apply_profile(args.profile)
    from teleprompter.asr.base import AsrResult
    from teleprompter.audio.pipeline import Processor
    from teleprompter.audio.vad import FRAME_BYTES, FRAME_MS

    threads = int(args.profile[-1]) if args.profile.startswith("eco") else args.threads
    paths = [p for p in script_files() if not args.only or p.stem.startswith(tuple(args.only))]
    runs = []
    for path in paths:
        language = language_of(path)
        _, rendered = load_script(path)
        plan = json.loads((AUDIO / f"{path.stem}.plan.json").read_text(encoding="utf-8"))
        samples, duration = read_wav(AUDIO / f"{path.stem}.wav")
        limit = min(duration, args.limit) if args.limit else duration
        pcm = samples.tobytes()[: int(limit * RATE) * 2] + bytes(RATE * 2)
        started = time.perf_counter()
        engine = create_engine(args, language, threads)
        load_seconds = time.perf_counter() - started
        processor = Processor(engine)
        tracker = Tracker(rendered, language)
        if args.grammar:
            engine.set_vocabulary(tracker.window_vocabulary())
        moves: list[tuple[float, int]] = []
        free = 0.0
        cpu_before = time.process_time()
        wall = 0.0
        worst = 0.0
        for number in range(len(pcm) // FRAME_BYTES):
            arrival = (number + 1) * FRAME_MS / 1000
            frame = pcm[number * FRAME_BYTES : (number + 1) * FRAME_BYTES]
            before = time.perf_counter()
            events = processor.feed(frame)
            moved = False
            for event in events:
                if isinstance(event, AsrResult):
                    update = tracker.update(event.words, event.final)
                    if update.moved:
                        moved = True
                        if args.grammar:
                            engine.set_vocabulary(tracker.window_vocabulary())
            used = time.perf_counter() - before
            wall += used
            worst = max(worst, used)
            free = max(arrival, free) + used  # Rückstau wie im Echtbetrieb
            if moved:
                moves.append((free, tracker.token))
        cpu = time.process_time() - cpu_before
        pieces = [p for p in plan["pieces"] if p["end"] <= limit]
        result = evaluate(rendered, pieces, limit, moves)
        result.update(
            skript=path.stem,
            modell_laden_s=round(load_seconds, 2),
            echtzeitfaktor=round(wall / limit, 3),
            cpu_kerne=round(cpu / limit, 3),
            cpu_prozent_von_4_kernen=round(100 * cpu / limit / 4, 1),
            laengste_verarbeitung_ms=round(worst * 1000),
        )
        engine.close()
        if worst > STALL_SECONDS:
            result["ungueltig"] = "einzelner Schritt dauerte ungewöhnlich lange (Standby?)"
        runs.append(result)
        print(json.dumps(result, ensure_ascii=False), flush=True)
    name = args.engine + (f"-{args.size}" if args.engine == "whisper" else "")
    name += "-grammatik" if args.grammar else ""
    output = {
        "konfiguration": name, "profil": args.profile, "profil_details": profile,
        "threads": threads if args.engine == "whisper" else None,
        "begrenzung_s": args.limit, "ram_spitze_mb": round(peak_memory_mb()),
        "rechner": machine(), "zeit": time.strftime("%Y-%m-%d %H:%M"), "laeufe": runs,
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"{name}_{args.profile}.json").write_text(
        json.dumps(output, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print("RAM-Spitze:", output["ram_spitze_mb"], "MB")


def machine() -> dict:
    return {
        "system": platform.platform(), "prozessor": platform.processor(),
        "logische_kerne": os.cpu_count(), "python": platform.python_version(),
    }


# ----- Tracker ohne Erkennung -----------------------------------------------------


def noisy(word: str, rng: random.Random) -> str:
    if len(word) < 3:
        return rng.choice(["und", "die", "der"])
    position = rng.randrange(len(word) - 1)
    return word[:position] + rng.choice("aeinrst") + word[position + 2 :]


def text_simulation(error_rate: float, seed: int, config: TrackerConfig | None = None) -> list[dict]:
    """Ideale Zeitachse (0,4 s je Wort), Erkennungsfehler mit Rate ``error_rate``."""
    from teleprompter.tracking.normalize import spoken_words

    results = []
    for path in script_files():
        language = language_of(path)
        _, rendered = load_script(path)
        pieces = spoken_plan(path)
        rng = random.Random(f"{path.stem}-{seed}-{error_rate}")
        tracker = Tracker(rendered, language, config)
        moves, heard, clock = [], [], 0.0
        for piece in pieces:
            piece["start"], piece["end"] = clock, clock + 0.35
            clock += 0.4
            for word in spoken_words(piece["text"], language) or [piece["text"]]:
                draw = rng.random()
                if draw < error_rate * 0.25:
                    continue
                if draw < error_rate:
                    word = noisy(word, rng)
                heard.append(word)
            final = piece["text"].endswith((".", "!", "?"))
            if tracker.update(list(heard), final).moved:
                moves.append((piece["end"] + 0.05, tracker.token))
            if final:
                heard = []
        result = evaluate(rendered, pieces, clock, moves)
        result["skript"] = path.stem
        results.append(result)
    return results


def summarize(runs: list[dict]) -> dict:
    duration = sum(r["dauer_s"] for r in runs)
    per_ten = 600.0 / duration

    def median(key):
        values = [r[key] for r in runs if r.get(key) is not None]
        return statistics.median(values) if values else None

    return {
        "skripte": len(runs), "minuten": round(duration / 60, 1),
        "latenz_median_ms": median("latenz_median_ms"),
        "latenz_p90_ms": median("latenz_p90_ms"),
        "nicht_erreicht_prozent": median("nicht_erreicht_prozent"),
        "falsche_spruenge_je_10min": round(sum(r["falsche_spruenge"] for r in runs) * per_ten, 2),
        "stelle_verloren_je_10min": round(sum(r["stelle_verloren"] for r in runs) * per_ten, 2),
        "echtzeitfaktor": median("echtzeitfaktor"),
        "cpu_prozent_von_4_kernen": median("cpu_prozent_von_4_kernen"),
    }


def report() -> None:
    columns = ["latenz_median_ms", "latenz_p90_ms", "falsche_spruenge_je_10min",
               "stelle_verloren_je_10min", "nicht_erreicht_prozent", "cpu_prozent_von_4_kernen"]
    print("| Konfiguration | Profil | Sprache | min | " + " | ".join(columns) + " | RAM MB |")
    print("|---" * (len(columns) + 5) + "|")
    for path in sorted(RESULTS.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for language in ("de", "en"):
            runs = [r for r in data["laeufe"]
                    if r["skript"].startswith(language) and not r.get("ungueltig")]
            if not runs:
                continue
            total = summarize(runs)
            cells = [str(total[c]) for c in columns]
            print(f"| {data['konfiguration']} | {data['profil']} | {language} | {total['minuten']} | "
                  + " | ".join(cells) + f" | {data['ram_spitze_mb']} |")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("audio")
    commands.add_parser("report")
    commands.add_parser("text")
    runner = commands.add_parser("run")
    runner.add_argument("--engine", choices=("vosk", "whisper"), default="vosk")
    runner.add_argument("--size", choices=("base", "small"), default="base")
    runner.add_argument("--profile", choices=("normal", "eco2", "eco4"), default="normal")
    runner.add_argument("--threads", type=int, default=6)
    runner.add_argument("--step", type=float, default=1.0)
    runner.add_argument("--grammar", action="store_true")
    runner.add_argument("--only", nargs="*", help="Skriptnamen (Anfang)")
    runner.add_argument("--limit", type=float, help="nur die ersten N Sekunden")
    args = parser.parse_args()
    if args.command == "audio":
        make_audio()
    elif args.command == "run":
        run(args)
    elif args.command == "report":
        report()
    else:
        for rate in (0.0, 0.15, 0.3):
            runs = text_simulation(rate, 1)
            for language in ("de", "en"):
                subset = [r for r in runs if r["skript"].startswith(language)]
                print(f"Fehlerrate {rate:.0%} {language}:", json.dumps(summarize(subset), ensure_ascii=False))


if __name__ == "__main__":
    main()
