"use strict";

(() => {
  const LANGUAGE_NAMES = { en: "inglés", es: "español", de: "alemán" };
  const STORAGE_KEY = "vocalab-language";
  const $ = (id) => document.getElementById(id);
  const ui = Object.fromEntries([
    "home", "session", "finished", "language", "start", "retry", "load-status",
    "card", "front", "back", "headword", "ipa", "pos", "back-headword", "senses",
    "counter", "side-label", "previous", "flip", "next", "exit", "session-language",
    "finished-title", "finished-message", "repeat", "new-session", "change-language",
    "announcement", "offline-status",
  ].map((id) => [id, $(id)]));
  const decks = new Map();
  let language = "en";
  let words = [];
  let index = 0;
  let reversed = false;
  let screen = "home";
  let loadSequence = 0;
  let pendingRequest;

  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (Object.hasOwn(LANGUAGE_NAMES, saved)) language = saved;
  } catch { /* El almacenamiento puede estar bloqueado o lleno. */ }
  ui.language.value = language;

  function announce(message) {
    ui.announcement.textContent = message;
  }

  function showScreen(name) {
    screen = name;
    for (const id of ["home", "session", "finished"]) ui[id].hidden = id !== name;
  }

  function validateDeck(data, lang) {
    if (!data || data.lang !== lang || !Array.isArray(data.words) || !data.words.length) {
      throw new Error("Mazo vacío o formato incorrecto.");
    }
    const ids = new Set();
    const lemmas = new Set();
    const validText = (value) => typeof value === "string" && value.trim().length > 0;
    for (const word of data.words) {
      if (!word || !validText(word.id) || !validText(word.word) ||
          typeof word.ipa !== "string" || !validText(word.pos) ||
          !Array.isArray(word.senses) || word.senses.length < 1 || word.senses.length > 3 ||
          word.senses.some((sense) => !sense || !validText(sense.definition) ||
            !Array.isArray(sense.examples) || !sense.examples.length || !sense.examples.every(validText))) {
        throw new Error("Una entrada no cumple el formato del vocabulario.");
      }
      const lemma = word.word.trim().normalize("NFC").toLocaleLowerCase(lang);
      if (ids.has(word.id) || lemmas.has(lemma)) throw new Error("El mazo contiene palabras repetidas.");
      ids.add(word.id);
      lemmas.add(lemma);
    }
    return data.words;
  }

  async function loadDeck() {
    const sequence = ++loadSequence;
    const requestedLanguage = language;
    if (pendingRequest) pendingRequest.abort();
    const controller = new AbortController();
    pendingRequest = controller;
    ui.start.disabled = true;
    ui.retry.hidden = true;
    ui["load-status"].classList.remove("error");
    ui["load-status"].textContent = `Cargando vocabulario en ${LANGUAGE_NAMES[language]}…`;
    let timeout;
    try {
      if (!decks.has(requestedLanguage)) {
        timeout = setTimeout(() => controller.abort(), 20000);
        const response = await fetch(`./data/${requestedLanguage}.json`, { signal: controller.signal });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const deck = validateDeck(await response.json(), requestedLanguage);
        if (sequence !== loadSequence) return;
        decks.set(requestedLanguage, deck);
      }
      if (sequence !== loadSequence) return;
      ui["load-status"].textContent = `Vocabulario en ${LANGUAGE_NAMES[requestedLanguage]} listo.`;
      ui.start.disabled = false;
    } catch {
      if (sequence !== loadSequence) return;
      ui["load-status"].textContent = `No se pudo cargar el vocabulario en ${LANGUAGE_NAMES[requestedLanguage]}. Comprueba la conexión y vuelve a intentarlo.`;
      ui["load-status"].classList.add("error");
      ui.retry.hidden = false;
    } finally {
      clearTimeout(timeout);
      if (sequence === loadSequence) pendingRequest = undefined;
    }
  }

  function shuffledSelection(deck) {
    const shuffled = deck.slice();
    for (let i = shuffled.length - 1; i > 0; i -= 1) {
      const j = Math.floor(Math.random() * (i + 1));
      [shuffled[i], shuffled[j]] = [shuffled[j], shuffled[i]];
    }
    return shuffled.slice(0, 10);
  }

  function showFace(isReversed) {
    reversed = isReversed;
    // Ocultar primero: nunca se expone el reverso al cambiar de palabra.
    ui.front.hidden = true;
    ui.back.hidden = true;
    ui.front.inert = isReversed;
    ui.back.inert = !isReversed;
    ui[isReversed ? "back" : "front"].hidden = false;
    ui["side-label"].textContent = isReversed ? "Acepciones y ejemplos" : "Palabra";
    ui.flip.setAttribute("aria-label", isReversed ? "Voltear: mostrar la palabra" : "Voltear: mostrar acepciones y ejemplos");
  }

  function renderCard() {
    showFace(false);
    const word = words[index];
    ui.front.lang = language;
    ui.back.lang = language;
    ui.headword.textContent = word.word;
    ui.ipa.textContent = word.ipa;
    ui.ipa.hidden = word.ipa.trim() === "";
    ui.pos.textContent = word.pos;
    ui["back-headword"].textContent = word.word;
    ui.senses.replaceChildren();
    for (const sense of word.senses) {
      const item = document.createElement("li");
      const definition = document.createElement("p");
      definition.className = "definition";
      definition.textContent = sense.definition;
      item.append(definition);
      for (const example of sense.examples) {
        const paragraph = document.createElement("p");
        paragraph.className = "example";
        const emphasis = document.createElement("em");
        emphasis.textContent = example;
        paragraph.append(emphasis);
        item.append(paragraph);
      }
      ui.senses.append(item);
    }
    ui.counter.textContent = `${index + 1} / ${words.length}`;
    ui.previous.disabled = index === 0;
    ui.next.setAttribute("aria-label", index === words.length - 1 ? "Siguiente: terminar la sesión" : "Siguiente palabra");
    announce(`Palabra ${index + 1} de ${words.length}. Anverso.`);
  }

  function startSession(repeat = false) {
    const deck = decks.get(language);
    if (!deck) return;
    if (!repeat) words = shuffledSelection(deck);
    index = 0;
    ui["session-language"].textContent = language.toUpperCase();
    showScreen("session");
    renderCard();
    focusCard();
  }

  function focusCard() {
    ui.card.focus({ preventScroll: true });
    ui.card.scrollIntoView({ block: "nearest", behavior: "instant" });
  }

  function flipCard() {
    if (screen !== "session") return;
    showFace(!reversed);
    announce(`Palabra ${index + 1} de ${words.length}. ${reversed ? "Reverso: acepciones y ejemplos." : "Anverso."}`);
  }

  function navigate(direction) {
    if (screen !== "session" || index + direction < 0) return;
    if (index + direction >= words.length) {
      showScreen("finished");
      ui["finished-message"].textContent = `Has recorrido ${words.length} palabras en ${LANGUAGE_NAMES[language]}. Puedes volver a ver las mismas o empezar otra selección.`;
      ui["finished-title"].focus();
      announce("Sesión completada.");
      return;
    }
    index += direction;
    renderCard();
    focusCard();
  }

  function goHome(changeLanguage = false) {
    showScreen("home");
    announce("Inicio. Elige un idioma o empieza una nueva sesión.");
    (changeLanguage ? ui.language : ui.start).focus();
  }

  ui.language.addEventListener("change", () => {
    language = ui.language.value;
    try { localStorage.setItem(STORAGE_KEY, language); } catch { /* No es imprescindible. */ }
    void loadDeck();
  });
  ui.retry.addEventListener("click", () => { void loadDeck(); });
  ui.start.addEventListener("click", () => startSession());
  ui.flip.addEventListener("click", flipCard);
  ui.card.addEventListener("click", () => {
    // Permitir seleccionar y copiar definiciones sin voltear la tarjeta.
    if (!window.getSelection()?.toString()) flipCard();
  });
  ui.previous.addEventListener("click", () => navigate(-1));
  ui.next.addEventListener("click", () => navigate(1));
  ui.exit.addEventListener("click", () => goHome());
  ui.repeat.addEventListener("click", () => startSession(true));
  ui["new-session"].addEventListener("click", () => startSession());
  ui["change-language"].addEventListener("click", () => goHome(true));

  document.addEventListener("keydown", (event) => {
    if (screen !== "session" || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || event.isComposing) return;
    const target = event.target;
    if (target instanceof Element && target.closest("input, select, textarea, [contenteditable='true']")) return;
    if (event.key === " " || event.code === "Space") {
      // Un botón enfocado conserva su activación nativa de Espacio (un solo clic).
      if (target instanceof Element && target.closest("button, a")) return;
      event.preventDefault();
      if (!event.repeat) flipCard();
    } else if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
      event.preventDefault();
      if (!event.repeat) navigate(event.key === "ArrowLeft" ? -1 : 1);
    } else if (event.key === "Enter" && target === ui.card) {
      event.preventDefault();
      if (!event.repeat) flipCard();
    }
  });

  async function prepareOffline() {
    if (!("serviceWorker" in navigator)) {
      ui["offline-status"].textContent = "Este navegador no permite preparar el modo sin conexión.";
      return;
    }
    ui["offline-status"].textContent = "Preparando acceso sin conexión…";
    try {
      const registration = await navigator.serviceWorker.register("./sw.js", { scope: "./", updateViaCache: "none" });
      const observe = (worker) => {
        const update = () => {
          if (worker.state === "activated") ui["offline-status"].textContent = "Disponible sin conexión.";
          if (worker.state === "redundant" && !registration.active) {
            ui["offline-status"].textContent = "No se pudo preparar el modo sin conexión. Vuelve a abrir la app con conexión para reintentarlo.";
          }
        };
        worker.addEventListener("statechange", update);
        update();
      };
      if (registration.active) ui["offline-status"].textContent = "Disponible sin conexión.";
      if (registration.installing) observe(registration.installing);
      registration.addEventListener("updatefound", () => {
        if (registration.installing) observe(registration.installing);
      });
      window.addEventListener("online", () => { void registration.update().catch(() => {}); });
    } catch {
      ui["offline-status"].textContent = "El modo sin conexión no está disponible. Puedes seguir usando la app con conexión.";
    }
  }

  void loadDeck();
  void prepareOffline();
})();
