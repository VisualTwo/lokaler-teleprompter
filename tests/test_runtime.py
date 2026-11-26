"""Session, Audio-Pipeline, Mikrofon, Erkennung, Plattform, Einstellungen, Modelle."""

import json
import math
import sys
import time
from array import array

import pytest

from teleprompter.asr import models
from teleprompter.asr.base import SAMPLE_RATE, AsrEngine, AsrResult, AsrUnavailable
from teleprompter.asr.vosk_engine import VoskEngine
from teleprompter.asr.whisper_engine import LocalAgreement, WhisperEngine
from teleprompter.audio.capture import MicrophoneCapture
from teleprompter.audio.pipeline import Processor, RecognitionPipeline, SpeechEvent
from teleprompter.audio.vad import FRAME_BYTES, EnergyDetector, SpeechGate, create_detector
from teleprompter.core import paths, settings
from teleprompter.core.cues import apply_cues
from teleprompter.core.model import Block, Document
from teleprompter.core.session import PrompterSession
from teleprompter.platforms.base import CONFIRMED, OFF, REQUESTED, UNAVAILABLE, get_adapter
from teleprompter.platforms.windows import WindowsAdapter

# ----- Session -------------------------------------------------------------------


def make_session(text, **kwargs):
    return PrompterSession(Document(blocks=apply_cues([Block("paragraph", text)])), **kwargs)


def test_classic_speed_counts_spoken_words():
    session = make_session("eins zwei drei vier fünf sechs sieben acht", mode="classic", speed_wps=2.0)
    session.play()
    for _ in range(100):
        session.tick(0.01)
    assert session.token == 2
    assert session.playing


def test_classic_pause_holds_and_ends():
    session = make_session("eins zwei\n[Pause 2s]\ndrei vier", mode="classic", speed_wps=2.0)
    session.play()
    for _ in range(105):  # gut 1 s: zwei Wörter, dann Pause
        session.tick(0.01)
    position = session.position
    assert session.rendered.tokens[session.token].text == "‖"
    for _ in range(150):
        session.tick(0.01)
    assert session.position == position
    for _ in range(300):
        session.tick(0.01)
    assert session.finished and not session.playing


def test_voice_mode_moves_only_while_speaking():
    session = make_session("eins zwei drei vier fünf", mode="voice", speed_wps=2.0)
    session.play()
    assert not session.tick(0.5, speaking=False)
    assert session.tick(0.5, speaking=True)
    assert session.token == 1


def test_word_mode_ignores_ticks_and_follows_speech():
    session = make_session("Heute beginnen wir mit einem kurzen Überblick über alles.", mode="word")
    assert session.hear(["heute"]) is None  # angehalten
    session.play()
    assert not session.tick(1.0)
    session.hear(["heute", "beginnen", "wir", "mit"], final=True)
    assert session.token == 4


def test_navigation():
    session = make_session("Satz eins ist hier. Satz zwei folgt.\n>>> Teil\nSatz drei am Ende.")
    session.step_sentence(1)
    assert session.rendered.tokens[session.token].text == "Satz" and session.token == 4
    session.next_marker()
    assert session.rendered.tokens[session.token].text == "▶"
    session.step_words(0)
    session.previous_marker()
    assert session.token == 0
    session.step_words(3)
    assert session.rendered.tokens[session.token].text == "hier."
    session.step_words(-100)
    assert session.token == 0
    session.set_speed(100)
    assert session.speed_wps == 8.0


def test_empty_document_session():
    session = PrompterSession(Document(blocks=[]))
    session.play()
    assert session.progress == 0 and not session.tick(1.0)
    session.step_words(1)
    session.step_sentence(1)


# ----- Sprachtor und Pipeline ------------------------------------------------------


def tone(seconds, amplitude=12000, frequency=220):
    count = int(seconds * SAMPLE_RATE)
    return array(
        "h", (int(amplitude * math.sin(2 * math.pi * frequency * i / SAMPLE_RATE)) for i in range(count))
    ).tobytes()


def silence(seconds):
    return bytes(int(seconds * SAMPLE_RATE) * 2)


class FakeEngine(AsrEngine):
    def __init__(self):
        self.received = bytearray()
        self.finished = 0

    def accept(self, pcm):
        self.received += pcm
        return AsrResult(["wort"], False)

    def finish(self):
        self.finished += 1
        return AsrResult(["wort"], True)

    def reset(self):
        self.received.clear()


def test_gate_and_preroll():
    engine = FakeEngine()
    processor = Processor(engine, SpeechGate(EnergyDetector(), hangover_ms=300))
    events = []
    for chunk in (silence(1.0), tone(1.0), silence(1.0)):
        events += processor.feed(chunk)
    assert [e.speaking for e in events if isinstance(e, SpeechEvent)] == [True, False]
    assert engine.finished == 1
    # Vorlauf und Nachlauf enthalten, lange Stille nicht an die Erkennung geschickt.
    seconds = len(engine.received) / 2 / SAMPLE_RATE
    assert 1.2 < seconds < 1.8


def test_webrtc_detector_rejects_silence():
    detector = create_detector()
    assert not detector.is_speech(bytes(FRAME_BYTES))


def test_pipeline_thread_survives_engine_errors():
    class Broken(FakeEngine):
        def accept(self, pcm):
            raise RuntimeError("kaputt")

    errors = []
    pipeline = RecognitionPipeline(Broken(), lambda e: None, errors.append,
                                   SpeechGate(EnergyDetector()))
    pipeline.start()
    for _ in range(40):
        pipeline.push(tone(0.1))
    deadline = time.monotonic() + 3
    while len(errors) < 5 and time.monotonic() < deadline:
        time.sleep(0.02)
    pipeline.stop()
    assert errors and "kaputt" in errors[0]


def test_pipeline_never_blocks_audio_callback():
    pipeline = RecognitionPipeline(None, lambda e: None, lambda m: None)
    for _ in range(1000):
        pipeline.push(bytes(960))
    assert pipeline.dropped_blocks > 0


# ----- Mikrofon mit nachgebildeter Schnittstelle ------------------------------------


class FakeStream:
    def __init__(self, owner, callback):
        self.owner, self.callback, self.active = owner, callback, False

    def start(self):
        self.active = True
        self.callback(bytes(960), 480, None, None)

    def abort(self):
        self.active = False

    def close(self):
        self.owner.closed += 1


class FakeSound:
    def __init__(self, fail_first=0):
        self.fail_first, self.opened, self.closed = fail_first, 0, 0
        self.streams = []

        class Default:
            hostapi = 0

        self.default = Default()

    def query_devices(self, index=None, kind=None):
        device = {"name": "Testmikro", "max_input_channels": 1, "hostapi": 0}
        return device if kind else [device]

    def query_hostapis(self, index):
        return {"name": "MME"}

    def RawInputStream(self, callback, **kwargs):
        assert kwargs["samplerate"] == 16000 and kwargs["channels"] == 1
        if self.fail_first:
            self.fail_first -= 1
            raise OSError("Gerät belegt")
        self.opened += 1
        stream = FakeStream(self, callback)
        self.streams.append(stream)
        return stream


def wait_for(condition, seconds=6.0):
    deadline = time.monotonic() + seconds
    while not condition() and time.monotonic() < deadline:
        time.sleep(0.02)
    return condition()


def test_microphone_reconnects_after_failure_and_loss():
    backend, states = FakeSound(fail_first=1), []
    capture = MicrophoneCapture(lambda b: None, lambda s, m: states.append(s), "Fehlt", backend)
    capture.start()
    assert wait_for(lambda: backend.opened == 1)
    backend.streams[0].active = False  # Gerät abgezogen
    assert wait_for(lambda: backend.opened == 2)
    capture.stop()
    assert "error" in states and "fallback" in states and "reconnect" in states
    assert backend.closed >= 2


# ----- Erkennung -------------------------------------------------------------------


def test_vosk_requires_local_model(tmp_path):
    with pytest.raises(AsrUnavailable):
        VoskEngine(tmp_path / "gibt-es-nicht")


def test_vosk_binding_never_imports_download_code():
    model = models.find_model("vosk", "de")
    if model is None:
        pytest.skip("Kein Vosk-Modell vorhanden")
    sys.modules.pop("vosk", None)
    engine = VoskEngine(model)
    assert engine.accept(silence(1.0)) is None
    engine.set_vocabulary(["hallo", "welt"])
    engine.accept(silence(0.3))
    engine.set_vocabulary(None)
    engine.finish()
    engine.close()
    assert "vosk" not in sys.modules


def test_whisper_requires_model_file(tmp_path):
    with pytest.raises(AsrUnavailable):
        WhisperEngine(tmp_path / "base")  # ein Name darf nie zum Download führen


def test_whisper_audio_context_covers_buffer():
    from teleprompter.asr.whisper_engine import audio_context

    assert audio_context(1) == 384 and audio_context(60) == 1500
    for seconds in (2, 5, 8):
        assert audio_context(seconds) >= seconds * 50


def test_local_agreement():
    agreement = LocalAgreement()
    assert agreement.update(["Hallo", "Welt"]) == 0
    assert agreement.update(["hallo", "Welt,", "wie"]) == 2
    assert agreement.update(["Hallo", "anders"]) == 2  # Bestätigtes bleibt


def test_whisper_streaming_wrapper():
    calls = []

    def transcribe(pcm):
        seconds = len(pcm) / 2 / SAMPLE_RATE
        calls.append(seconds)
        words = "eins zwei drei vier fünf sechs".split()[: int(seconds)]
        return [(seconds, " ".join(words)), (seconds, "[Musik]")]

    engine = WhisperEngine("", transcriber=transcribe, step_seconds=1.0, max_buffer_seconds=3.5)
    results = [engine.accept(silence(0.5)) for _ in range(8)]
    produced = [r for r in results if r]
    assert [r.words for r in produced[:3]] == [["eins"], ["eins", "zwei"], ["eins", "zwei", "drei"]]
    assert produced[3].final and produced[3].words == ["eins", "zwei", "drei", "vier"]
    assert engine.finish() is None  # Puffer ist geleert


# ----- Modellpakete ------------------------------------------------------------------


def test_catalog_and_unknown_package(tmp_path):
    entries = models.catalog()
    assert {e.key for e in entries} >= {"vosk-de-small", "vosk-en-small"}
    assert all(len(e.sha256) == 64 and e.license for e in entries)
    fake = tmp_path / entries[0].package
    fake.write_bytes(b"manipuliert")
    with pytest.raises(models.ModelError):
        models.install(fake, tmp_path / "ziel")


def test_install_rejects_traversal(tmp_path, monkeypatch):
    import zipfile

    package = tmp_path / "p.zip"
    with zipfile.ZipFile(package, "w") as archive:
        archive.writestr("vosk-model-x-de/../../boese", "x")
    info = models.ModelInfo("k", "vosk", "de", "vosk-model-x-de", "p.zip",
                            models.sha256_of(package), 1, "Apache-2.0", "")
    monkeypatch.setattr(models, "catalog", lambda: [info])
    with pytest.raises(models.ModelError):
        models.install(package, tmp_path / "ziel")
    assert not (tmp_path / "boese").exists()


def test_install_and_find(tmp_path, monkeypatch):
    import zipfile

    package = tmp_path / "p.zip"
    with zipfile.ZipFile(package, "w") as archive:
        archive.writestr("vosk-model-x-de/am/final.mdl", "x")
    info = models.ModelInfo("k", "vosk", "de", "vosk-model-x-de", "p.zip",
                            models.sha256_of(package), 1, "Apache-2.0", "")
    monkeypatch.setattr(models, "catalog", lambda: [info])
    target = models.install(package, tmp_path / "m")
    assert (target / "am" / "final.mdl").is_file()
    assert models.find_model("vosk", "de", [tmp_path / "m"]) == target
    assert models.find_model("vosk", "en", [tmp_path / "m"]) is None


# ----- Plattform ------------------------------------------------------------------


class FakeUser32:
    def __init__(self, accept=True, report=None):
        self.accept, self.report, self.value = accept, report, 0

    def SetWindowDisplayAffinity(self, handle, value):
        if self.accept:
            self.value = value
        return self.accept

    def GetWindowDisplayAffinity(self, handle, pointer):
        pointer._obj.value = self.value if self.report is None else self.report
        return True


def test_windows_capture_status():
    adapter = WindowsAdapter(FakeUser32(), build=26100)
    assert adapter.set_capture_exclusion(1, True).state == CONFIRMED
    assert adapter.set_capture_exclusion(1, False).state == OFF
    assert WindowsAdapter(FakeUser32(accept=False), 26100).set_capture_exclusion(1, True).state == UNAVAILABLE
    assert WindowsAdapter(FakeUser32(report=1), 26100).set_capture_exclusion(1, True).state == REQUESTED
    old = WindowsAdapter(FakeUser32(), build=18363)
    assert old.set_capture_exclusion(1, True).state == UNAVAILABLE


def test_windows_keeps_screen_on_only_while_active():
    class Kernel:
        calls = []

        def SetThreadExecutionState(self, flags):
            self.calls.append(flags)

    adapter = WindowsAdapter(FakeUser32(), build=26100, kernel32=Kernel())
    adapter.keep_awake(True)
    adapter.keep_awake(False)
    assert Kernel.calls == [0x80000003, 0x80000000]


@pytest.mark.parametrize("platform", ["darwin", "linux"])
def test_no_capture_promise_elsewhere(platform):
    adapter = get_adapter(platform)
    assert adapter.set_capture_exclusion(1, True).state == UNAVAILABLE
    assert adapter.camera_anchor(100, 0, 1000, 400) [0] == 400


# ----- Einstellungen ------------------------------------------------------------------


def test_settings_are_validated(tmp_path):
    path = tmp_path / "s.json"
    path.write_text(
        json.dumps({"speed_wps": 99, "mode": "x", "font_size": "gross", "unbekannt": 1,
                    "text_color": "url(http://example.invalid)", "mirrored": 1}),
        encoding="utf-8",
    )
    loaded = settings.load(path)
    assert loaded.speed_wps == 8.0 and loaded.mode == "word" and loaded.font_size == 36
    assert loaded.text_color == "#f4f4f4" and loaded.mirrored is False
    loaded.speed_wps = 3
    settings.save(loaded, path)
    assert settings.load(path).speed_wps == 3.0
    path.write_text("[1,2", encoding="utf-8")
    assert settings.load(path) == settings.Settings()


def test_old_engine_setting_is_ignored(tmp_path):
    path = tmp_path / "s.json"
    path.write_text(json.dumps({"engine": "whisper", "font_size": 40}), encoding="utf-8")
    loaded = settings.load(path)
    assert loaded.font_size == 40 and not hasattr(loaded, "engine")


def test_data_dir_override(tmp_path, monkeypatch):
    monkeypatch.setenv("TELEPROMPTER_HOME", str(tmp_path / "heim"))
    assert paths.data_dir() == tmp_path / "heim"
