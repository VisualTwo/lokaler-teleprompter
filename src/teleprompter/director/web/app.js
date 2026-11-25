"use strict";
(() => {
  const TEXT = {
    de: {
      title: "Fernsteuerung", pairHint: "Dieses Gerät einmalig mit dem Teleprompter verbinden.",
      connect: "Verbinden", sentenceBack: "⏮ Satz", sentenceNext: "Satz ⏭",
      markerBack: "⏪ Marke", markerNext: "Marke ⏩", mode: "Betriebsart",
      modeWord: "Wortverfolgung", modeClassic: "Feste Geschwindigkeit", modeVoice: "Sprachaktiviert",
      speed: "Tempo", jump: "Zu Marke springen", edit: "Skript bearbeiten oder ersetzen",
      reload: "Neu laden", apply: "Übernehmen", end: "Sitzung beenden", running: "läuft",
      paused: "angehalten", rest: "Sitzung endet in", lost: "Verbindung getrennt.",
      failed: "Verbinden nicht möglich. Bitte am Teleprompter eine neue Sitzung starten.",
      choose: "– wählen –", words: "Wörter/s", confirmEnd: "Sitzung wirklich beenden?"
    },
    en: {
      title: "Remote control", pairHint: "Pair this device with the teleprompter (one time).",
      connect: "Connect", sentenceBack: "⏮ Sentence", sentenceNext: "Sentence ⏭",
      markerBack: "⏪ Marker", markerNext: "Marker ⏩", mode: "Mode",
      modeWord: "Word tracking", modeClassic: "Fixed speed", modeVoice: "Voice activated",
      speed: "Speed", jump: "Jump to marker", edit: "Edit or replace script",
      reload: "Reload", apply: "Apply", end: "End session", running: "running",
      paused: "paused", rest: "Session ends in", lost: "Disconnected.",
      failed: "Cannot connect. Please start a new session on the teleprompter.",
      choose: "– choose –", words: "words/s", confirmEnd: "End this session?"
    }
  };
  const $ = (id) => document.getElementById(id);
  let language = "de";
  let socket = null;
  let markerKey = "";
  const t = (key) => TEXT[language][key];

  function translate(next) {
    language = TEXT[next] ? next : "de";
    document.documentElement.lang = language;
    document.querySelectorAll("[data-t]").forEach((el) => { el.textContent = t(el.dataset.t); });
    markerKey = "";
  }

  function send(type, value) {
    if (socket && socket.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify(value === undefined ? { type } : { type, value }));
    }
  }

  function render(state) {
    if (state.lang !== language) translate(state.lang);
    $("docTitle").textContent = state.title;
    const minutes = Math.floor(state.remaining / 60);
    const seconds = String(state.remaining % 60).padStart(2, "0");
    $("status").textContent =
      `${state.playing ? t("running") : t("paused")} · ${t("rest")} ${minutes}:${seconds}`;
    $("progress").value = state.progress;
    $("before").textContent = state.before;
    $("after").textContent = state.after;
    $("toggle").textContent = state.playing ? "⏸" : "▶";
    if (document.activeElement !== $("mode")) $("mode").value = state.mode;
    if (document.activeElement !== $("speed")) $("speed").value = state.speed;
    $("speedValue").textContent = `${Number(state.speed).toFixed(1)} ${t("words")}`;
    const key = JSON.stringify(state.markers);
    if (key !== markerKey && document.activeElement !== $("markers")) {
      markerKey = key;
      const options = [new Option(t("choose"), "")];
      state.markers.forEach(([token, label]) => options.push(new Option(label, token)));
      $("markers").replaceChildren(...options);
    }
  }

  function open() {
    let opened = false;
    socket = new WebSocket(`ws://${location.host}/ws`);
    socket.addEventListener("open", () => {
      opened = true;
      $("pairing").hidden = true;
      $("control").hidden = false;
    });
    socket.addEventListener("message", (event) => {
      const data = JSON.parse(event.data);
      if (data.type === "state") render(data);
      if (data.type === "script") $("script").value = data.value;
    });
    socket.addEventListener("close", () => {
      if (opened) $("status").textContent = t("lost");
    });
  }

  $("connect").addEventListener("click", async () => {
    $("pairError").textContent = "";
    const token = new URLSearchParams(location.search).get("t") || "";
    const response = await fetch("/api/connect", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token })
    });
    if (!response.ok) {
      $("pairError").textContent = t("failed");
      return;
    }
    // Token aus Adresszeile und Verlauf entfernen.
    history.replaceState(null, "", "/");
    open();
  });

  $("toggle").addEventListener("click", () => send("toggle"));
  document.querySelectorAll("[data-cmd]").forEach((button) => {
    button.addEventListener("click", () => send(button.dataset.cmd, Number(button.dataset.value)));
  });
  $("mode").addEventListener("change", (e) => send("mode", e.target.value));
  $("speed").addEventListener("input", (e) => send("speed", Number(e.target.value)));
  $("markers").addEventListener("change", (e) => {
    if (e.target.value !== "") send("seek", Number(e.target.value));
    e.target.value = "";
    e.target.blur();
  });
  $("editor").addEventListener("toggle", () => {
    if ($("editor").open && !$("script").value) send("get_script");
  });
  $("reload").addEventListener("click", () => send("get_script"));
  $("apply").addEventListener("click", () => send("set_script", $("script").value));
  $("end").addEventListener("click", () => { if (confirm(t("confirmEnd"))) send("end"); });

  // Nach einem Neuladen ist das Gerät bereits gekoppelt.
  if (!new URLSearchParams(location.search).get("t")) open();
})();
