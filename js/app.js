"use strict";

// Repaso y selección: funciones puras, compartidas con las comprobaciones de Node.
const DAY = 86400000;
const MODE_NAMES = Object.freeze({
  general: "Vocabulario culto",
  refinado: "Elegante y refinado",
  tecnologia: "Tecnología e informática",
  negocios: "Negocios y gestión",
  economia: "Economía y finanzas",
  derecho: "Derecho",
  medicina: "Medicina general",
  etiqueta: "Caballerosidad y etiqueta",
});
const RATING_NAMES = ["Otra vez", "Difícil", "Bien", "Fácil"];
const PROGRESS_KEY = "vocalab-progress-v1";
const ARTICLE_PATTERN = /^(?:der(?:\/die)?(?:\/das)?|die(?:\/das)?|das)$/u;

function scheduleReview(previous, rating, now) {
  if (![1, 2, 3, 4].includes(rating)) throw new Error("Calificación incorrecta.");
  const state = previous || { ease: 2.5, interval: 0, reps: 0, lapses: 0 };
  let { ease, interval, reps, lapses } = state;
  if (rating === 1) {
    ease = Math.max(1.3, ease - 0.2);
    interval = 0;
    reps = 0;
    lapses = Math.min(Number.MAX_SAFE_INTEGER, lapses + 1);
  } else {
    if (rating === 2) {
      interval = Math.max(1, Math.round(interval * 1.2));
      ease = Math.max(1.3, ease - 0.15);
    } else if (rating === 3) {
      interval = reps === 0 ? 1 : reps === 1 ? 3 : Math.max(1, Math.round(interval * ease));
    } else {
      interval = interval === 0 ? 4 : Math.max(1, Math.round(interval * ease * 1.3));
      ease += 0.15;
    }
    reps = Math.min(Number.MAX_SAFE_INTEGER, reps + 1);
  }
  // Limitar a fechas representables también al recibir una copia importada extrema.
  interval = Math.min(interval, Math.floor((8640000000000000 - now) / DAY));
  return { ease, interval, reps, lapses, due: now + (rating === 1 ? 600000 : interval * DAY), last: now };
}

function intervalLabel(state) {
  if (state.interval === 0) return "10 min";
  if (state.interval < 30) return `${state.interval} d`;
  if (state.interval < 365) return `${Math.round(state.interval / 30)} mes`;
  return `${Math.round(state.interval / 365)} a`;
}

function wordModes(word) {
  return word.modes || ["general"];
}

function isDifficult(state) {
  return Boolean(state && (state.lapses > 0 || state.ease < 2.5));
}

function modeCounts(deck, progress, mode, now) {
  const counts = { new: 0, due: 0, learned: 0 };
  for (const word of deck.filter((entry) => wordModes(entry).includes(mode))) {
    const state = progress[word.id];
    if (!state) counts.new += 1;
    else {
      if (state.due <= now) counts.due += 1;
      if (state.interval > 0) counts.learned += 1;
    }
  }
  return counts;
}

function selectSession(deck, progress, scope, size, now) {
  const dueFirst = (a, b) => progress[a.id].due - progress[b.id].due || a.id.localeCompare(b.id);
  if (scope === "difficult") {
    return deck.filter((word) => isDifficult(progress[word.id])).sort((a, b) =>
      progress[b.id].lapses - progress[a.id].lapses || progress[a.id].ease - progress[b.id].ease || dueFirst(a, b)
    ).slice(0, size);
  }
  const pool = scope === "pending" ? deck : deck.filter((word) => wordModes(word).includes(scope));
  const due = pool.filter((word) => progress[word.id]?.due <= now).sort(dueFirst);
  const fresh = scope === "pending" ? [] : pool.filter((word) => !progress[word.id]);
  // Las nuevas salen al azar: el mazo viene ordenado alfabéticamente.
  for (let i = fresh.length - 1; i > 0; i -= 1) {
    const j = Math.floor(Math.random() * (i + 1));
    [fresh[i], fresh[j]] = [fresh[j], fresh[i]];
  }
  return [...due, ...fresh].slice(0, size);
}

function validateProgress(value) {
  if (!value || typeof value !== "object" || Array.isArray(value)) throw new Error("Se esperaba progreso por id.");
  const result = Object.create(null);
  const finite = (n) => typeof n === "number" && Number.isFinite(n);
  for (const [id, state] of Object.entries(value)) {
    if (!/^(en|es|de)-.+$/u.test(id) || !state || typeof state !== "object" || Array.isArray(state) ||
        !finite(state.ease) || state.ease < 1.3 ||
        !Number.isSafeInteger(state.interval) || state.interval < 0 || state.interval > 100000000 ||
        !Number.isSafeInteger(state.reps) || state.reps < 0 ||
        !Number.isSafeInteger(state.lapses) || state.lapses < 0 ||
        !finite(state.due) || state.due < 0 || state.due > 8640000000000000 ||
        !finite(state.last) || state.last < 0 || state.last > 8640000000000000) {
      throw new Error("Una entrada de progreso no es válida.");
    }
    const { ease, interval, reps, lapses, due, last } = state;
    result[id] = { ease, interval, reps, lapses, due, last };
  }
  return result;
}

function mergeProgress(current, incoming) {
  const merged = Object.assign(Object.create(null), current);
  for (const [id, state] of Object.entries(incoming)) {
    if (!merged[id] || state.last > merged[id].last) merged[id] = { ...state };
  }
  return merged;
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
          !Array.isArray(sense.examples) || !sense.examples.every(validText))) {
      throw new Error("Una entrada no cumple el formato del vocabulario.");
    }
    if (word.modes !== undefined && (!Array.isArray(word.modes) || !word.modes.length ||
        word.modes.some((mode) => !Object.hasOwn(MODE_NAMES, mode)))) {
      throw new Error("Ámbito de vocabulario incorrecto.");
    }
    if ((word.article !== undefined && !ARTICLE_PATTERN.test(word.article)) ||
        (word.plural !== undefined && !validText(word.plural)) ||
        (word.pluralOnly !== undefined && (word.pluralOnly !== true || word.article !== "die" || word.plural !== word.word))) {
      throw new Error("Artículo o plural incorrecto.");
    }
    const lemma = word.word.trim().normalize("NFC").toLocaleLowerCase(lang);
    if (ids.has(word.id) || lemmas.has(lemma)) throw new Error("El mazo contiene palabras repetidas.");
    ids.add(word.id);
    lemmas.add(lemma);
  }
  return data.words;
}

// Campos opcionales del mazo alemán; sin datos se muestra solo la palabra.
function grammarLabels(word) {
  return {
    headword: word.article ? `${word.article} ${word.word}` : word.word,
    plural: word.pluralOnly ? "Solo plural" : word.plural ? `Pl. ${word.plural}` : "",
  };
}

// Práctica inversa: oculta el lema (y las palabras que empiecen por él) en una definición.
const MASK = "____";
function maskLemma(text, forms, lang) {
  const patterns = forms.filter(Boolean).map((form) => form.normalize("NFC")
    .replace(/[.*+?^${}()|[\]\\]/g, "\\$&")
    // En mayúsculas, ß suele escribirse SS.
    .replace(/ß/g, lang === "de" ? "(?:ß|ss)" : "ß"));
  if (!patterns.length) return text;
  const regex = new RegExp(`(?<![\\p{L}\\p{M}\\p{N}])(?:${patterns.join("|")})[\\p{L}\\p{M}\\p{N}]*`, "giu");
  return text.normalize("NFC").replace(regex, MASK);
}

function firstLetter(word) {
  return [...word.normalize("NFC")][0];
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = { scheduleReview, intervalLabel, wordModes, modeCounts, selectSession, validateProgress, mergeProgress, validateDeck, grammarLabels, maskLemma, firstLetter };
} else {
(() => {
  const LANGUAGE_NAMES = { en: "inglés", es: "español", de: "alemán" };
  const STORAGE_KEY = "vocalab-language";
  const $ = (id) => document.getElementById(id);
  const ui = Object.fromEntries([
    "home", "session", "finished", "language", "retry", "load-status",
    "home-title", "modes", "pending", "difficult", "session-size", "direction", "ratings", "prompt", "clue", "back-ipa", "history-status",
    "storage-status", "export-progress", "import-progress", "reset-progress", "reset-confirmation",
    "cancel-reset", "confirm-reset", "rating-summary", "back-to-modes",
    "rate-1", "rate-2", "rate-3", "rate-4", "interval-1", "interval-2", "interval-3", "interval-4",
    "card", "front", "back", "headword", "ipa", "pos", "back-headword", "grammar", "senses",
    "counter", "side-label", "previous", "flip", "next", "exit", "session-language",
    "finished-title", "finished-message", "action-bar",
    "announcement", "offline-status",
  ].map((id) => [id, $(id)]));
  const decks = new Map();
  let language = "en";
  let words = [];
  let history = [];
  let index = 0;
  let summary = [0, 0, 0, 0];
  let sessionTotal = 0;
  let progress = Object.create(null);
  let deckReady = false;
  let reversed = false;
  let screen = "home";
  let loadSequence = 0;
  let pendingRequest;

  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (Object.hasOwn(LANGUAGE_NAMES, saved)) language = saved;
  } catch { /* El almacenamiento puede estar bloqueado o lleno. */ }
  ui.language.value = language;
  try {
    const size = localStorage.getItem("vocalab-session-size");
    if (["10", "20", "30"].includes(size)) ui["session-size"].value = size;
    if (localStorage.getItem("vocalab-direction") === "recall") ui.direction.value = "recall";
    const saved = localStorage.getItem(PROGRESS_KEY);
    if (saved) progress = validateProgress(JSON.parse(saved));
  } catch {
    ui["storage-status"].textContent = "No se pudo leer el progreso guardado. Puedes importar una copia; el repaso sigue disponible.";
  }

  function saveProgress() {
    try {
      localStorage.setItem(PROGRESS_KEY, JSON.stringify(progress));
      ui["storage-status"].textContent = "Progreso guardado en este dispositivo.";
      return true;
    } catch {
      ui["storage-status"].textContent = "No se pudo guardar el progreso. Solo se conserva mientras la app esté abierta; exporta una copia.";
      return false;
    }
  }

  async function requestPersistence() {
    try {
      if (navigator.storage?.persist) await navigator.storage.persist();
    } catch { /* La denegación no impide repasar ni guardar en localStorage. */ }
  }

  function announce(message) {
    ui.announcement.textContent = message;
  }

  function showScreen(name) {
    screen = name;
    for (const id of ["home", "session", "finished"]) ui[id].hidden = id !== name;
    document.documentElement.classList.toggle("in-session", name === "session");
    window.scrollTo(0, 0);
  }

  async function loadDeck() {
    const sequence = ++loadSequence;
    const requestedLanguage = language;
    if (pendingRequest) pendingRequest.abort();
    const controller = new AbortController();
    pendingRequest = controller;
    deckReady = false;
    ui.modes.replaceChildren();
    ui.pending.disabled = true;
    ui.difficult.disabled = true;
    ui.pending.textContent = "Repaso pendiente (0)";
    ui.difficult.textContent = "Difíciles (0)";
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
      deckReady = true;
      renderModes();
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

  function renderModes() {
    if (!deckReady) return;
    const deck = decks.get(language);
    const now = Date.now();
    // Conservar el foco al actualizar los conteos por vencimientos o importación.
    const focusedMode = document.activeElement?.dataset.mode;
    ui.modes.replaceChildren();
    for (const [mode, name] of Object.entries(MODE_NAMES)) {
      if (!deck.some((word) => wordModes(word).includes(mode))) continue;
      const counts = modeCounts(deck, progress, mode, now);
      const button = document.createElement("button");
      button.type = "button";
      button.className = "mode-button secondary";
      button.dataset.mode = mode;
      const title = document.createElement("span");
      title.textContent = name;
      const detail = document.createElement("small");
      detail.textContent = `${counts.new} nuevas · ${counts.due} vencidas · ${counts.learned} aprendidas`;
      button.append(title, detail);
      button.disabled = counts.new + counts.due === 0;
      button.addEventListener("click", () => startSession(mode));
      ui.modes.append(button);
      if (mode === focusedMode && !button.disabled) button.focus({ preventScroll: true });
    }
    const pending = deck.filter((word) => progress[word.id]?.due <= now).length;
    const difficult = deck.filter((word) => isDifficult(progress[word.id])).length;
    ui.pending.textContent = `Repaso pendiente (${pending})`;
    ui.pending.disabled = pending === 0;
    ui.difficult.textContent = `Difíciles (${difficult})`;
    ui.difficult.disabled = difficult === 0;
  }

  const currentWord = () => (index < history.length ? history[index] : words[0]);
  const recalling = () => ui.direction.value === "recall";

  function appendText(element, text) {
    // Los guiones bajos no se leen: dar un texto equivalente al lector de pantalla.
    text.split(MASK).forEach((part, i) => {
      if (i) {
        const blank = document.createElement("span");
        blank.setAttribute("aria-hidden", "true");
        blank.textContent = MASK;
        const spoken = document.createElement("span");
        spoken.className = "visually-hidden";
        spoken.textContent = " (palabra oculta) ";
        element.append(blank, spoken);
      }
      element.append(part);
    });
  }

  function senseItem(text, examples = []) {
    const item = document.createElement("li");
    const definition = document.createElement("p");
    definition.className = "definition";
    appendText(definition, text);
    item.append(definition);
    for (const example of examples) {
      const paragraph = document.createElement("p");
      paragraph.className = "example";
      const emphasis = document.createElement("em");
      emphasis.textContent = example;
      paragraph.append(emphasis);
      item.append(paragraph);
    }
    return item;
  }

  function setOptional(element, text) {
    element.textContent = text;
    element.hidden = text.trim() === "";
  }

  // El reverso solo existe mientras se muestra: al recordar, el anverso no contiene la palabra.
  function fillBack(word) {
    const grammar = word ? grammarLabels(word) : { headword: "", plural: "" };
    ui["back-headword"].textContent = grammar.headword;
    setOptional(ui["back-ipa"], word && recalling() ? word.ipa : "");
    setOptional(ui.grammar, grammar.plural);
    ui.senses.replaceChildren(...(word ? word.senses.map((sense) => senseItem(sense.definition, sense.examples)) : []));
  }

  function fillFront(word) {
    const recall = recalling();
    setOptional(ui.headword, recall ? "" : word.word);
    setOptional(ui.ipa, recall ? "" : word.ipa);
    ui.pos.textContent = word.pos;
    ui.prompt.replaceChildren(...(recall ? word.senses.map((sense) =>
      senseItem(maskLemma(sense.definition, [word.word, word.plural], language))) : []));
    ui.prompt.hidden = !recall;
    setOptional(ui.clue, recall ? `Empieza por «${firstLetter(word.word)}»` : "");
    ui.front.classList.toggle("recall", recall);
  }

  function showFace(isReversed) {
    reversed = isReversed;
    // Ocultar primero: nunca se expone el reverso al cambiar de palabra.
    ui.front.hidden = true;
    ui.back.hidden = true;
    ui.front.inert = isReversed;
    ui.back.inert = !isReversed;
    fillBack(isReversed ? currentWord() : null);
    ui[isReversed ? "back" : "front"].hidden = false;
    const recall = recalling();
    ui["side-label"].textContent = isReversed ? (recall ? "Palabra" : "Acepciones y ejemplos") : (recall ? "Definición" : "Palabra");
    const canRate = isReversed && index === history.length;
    ui.ratings.hidden = !canRate;
    ui.flip.className = isReversed ? "secondary" : "primary";
    for (let rating = 1; rating <= 4; rating += 1) ui[`rate-${rating}`].disabled = !canRate;
    ui.flip.setAttribute("aria-label", isReversed
      ? `Voltear: mostrar ${recall ? "la definición" : "la palabra"}`
      : `Voltear: mostrar ${recall ? "la palabra" : "acepciones y ejemplos"}`);
  }

  function renderCard() {
    const word = currentWord();
    ui.front.lang = language;
    ui.back.lang = language;
    showFace(false);
    fillFront(word);
    const viewingHistory = index < history.length;
    ui.counter.textContent = `${words.length} restantes · ${history.length} respuestas`;
    ui["history-status"].textContent = viewingHistory ? "Consulta de una tarjeta ya calificada. No se puede volver a calificar aquí." : "";
    ui.previous.disabled = index === 0;
    ui.next.disabled = !viewingHistory;
    ui.next.setAttribute("aria-label", "Siguiente: volver hacia la tarjeta pendiente");
    const now = Date.now();
    for (let rating = 1; rating <= 4; rating += 1) {
      ui[`interval-${rating}`].textContent = intervalLabel(scheduleReview(progress[word.id], rating, now));
    }
    announce(`${words.length} restantes. ${viewingHistory ? "Consulta del historial." : "Tarjeta pendiente."} Anverso.`);
  }

  function startSession(scope) {
    const deck = decks.get(language);
    if (!deckReady || !deck) return;
    words = selectSession(deck, progress, scope, Number(ui["session-size"].value), Date.now());
    if (!words.length) {
      renderModes();
      announce("No hay palabras pendientes en esta selección.");
      return;
    }
    history = [];
    summary = [0, 0, 0, 0];
    sessionTotal = words.length;
    index = 0;
    ui["session-language"].textContent = `${language.toUpperCase()} · ${MODE_NAMES[scope] || (scope === "pending" ? "Repaso pendiente" : "Difíciles")}`;
    showScreen("session");
    renderCard();
    focusCard();
    void requestPersistence();
  }

  function rateCard(rating) {
    if (screen !== "session" || !reversed || index !== history.length) return;
    const word = words.shift();
    progress[word.id] = scheduleReview(progress[word.id], rating, Date.now());
    saveProgress();
    summary[rating - 1] += 1;
    history.push(word);
    if (rating === 1) words.push(word);
    index = history.length;
    if (!words.length) {
      showScreen("finished");
      ui["finished-message"].textContent = `Has repasado ${sessionTotal} palabras en ${LANGUAGE_NAMES[language]} con ${history.length} respuestas.`;
      ui["rating-summary"].replaceChildren();
      summary.forEach((count, i) => {
        const item = document.createElement("li");
        item.textContent = `${RATING_NAMES[i]}: ${count}`;
        ui["rating-summary"].append(item);
      });
      ui["finished-title"].focus();
      announce("Sesión completada.");
    } else {
      renderCard();
      focusCard();
    }
  }

  // Cada tarjeta (y cada cara) empieza arriba; los controles están en la barra fija.
  function focusCard() {
    ui.card.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }

  function flipCard() {
    if (screen !== "session") return;
    showFace(!reversed);
    window.scrollTo(0, 0);
    announce(!reversed ? "Anverso." : recalling() ? "Reverso: la palabra y sus acepciones." : "Reverso: acepciones y ejemplos.");
  }

  function navigate(direction) {
    if (screen !== "session" || index + direction < 0 || index + direction > history.length) return;
    index += direction;
    renderCard();
    focusCard();
  }

  function goHome() {
    showScreen("home");
    renderModes();
    announce("Inicio. Elige un idioma o un ámbito.");
    ui["home-title"].focus();
  }

  ui.language.addEventListener("change", () => {
    language = ui.language.value;
    try { localStorage.setItem(STORAGE_KEY, language); } catch { /* No es imprescindible. */ }
    void loadDeck();
  });
  ui.retry.addEventListener("click", () => { void loadDeck(); });
  ui.pending.addEventListener("click", () => startSession("pending"));
  ui.difficult.addEventListener("click", () => startSession("difficult"));
  ui["session-size"].addEventListener("change", () => {
    try { localStorage.setItem("vocalab-session-size", ui["session-size"].value); } catch {
      ui["storage-status"].textContent = "No se pudo guardar el tamaño de sesión.";
    }
  });
  ui.direction.addEventListener("change", () => {
    try { localStorage.setItem("vocalab-direction", ui.direction.value); } catch {
      ui["storage-status"].textContent = "No se pudo guardar el modo de práctica.";
    }
  });
  for (let rating = 1; rating <= 4; rating += 1) {
    ui[`rate-${rating}`].addEventListener("click", () => rateCard(rating));
  }
  ui.flip.addEventListener("click", flipCard);
  ui.card.addEventListener("click", () => {
    // Permitir seleccionar y copiar definiciones sin voltear la tarjeta.
    if (!window.getSelection()?.toString()) flipCard();
  });
  ui.previous.addEventListener("click", () => navigate(-1));
  ui.next.addEventListener("click", () => navigate(1));
  ui.exit.addEventListener("click", () => goHome());
  ui["back-to-modes"].addEventListener("click", goHome);

  ui["export-progress"].addEventListener("click", () => {
    const blob = new Blob([JSON.stringify({ version: 1, exportedAt: new Date().toISOString(), progress }, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `vocalab-progress-${new Date().toISOString().slice(0, 10)}.json`;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    ui["storage-status"].textContent = "Copia de progreso preparada para descargar.";
  });

  ui["import-progress"].addEventListener("change", async () => {
    const file = ui["import-progress"].files[0];
    if (!file) return;
    try {
      if (file.size > 10 * 1024 * 1024) throw new Error("El archivo supera 10 MB.");
      const data = JSON.parse(await file.text());
      if (!data || data.version !== 1 || !Object.hasOwn(data, "progress")) throw new Error("Formato de copia desconocido.");
      const incoming = validateProgress(data.progress);
      progress = mergeProgress(progress, incoming);
      const saved = saveProgress();
      renderModes();
      if (saved) ui["storage-status"].textContent = "Progreso importado. Se conservó la fecha más reciente por palabra.";
      void requestPersistence();
    } catch {
      ui["storage-status"].textContent = "No se pudo importar: selecciona una copia válida de vocaLab de hasta 10 MB. El progreso no ha cambiado.";
    } finally {
      ui["import-progress"].value = "";
    }
  });

  function closeReset() {
    ui["reset-confirmation"].hidden = true;
    ui["reset-progress"].focus();
  }
  ui["reset-progress"].addEventListener("click", () => {
    ui["reset-confirmation"].hidden = false;
    ui["cancel-reset"].focus();
  });
  ui["cancel-reset"].addEventListener("click", closeReset);
  ui["confirm-reset"].addEventListener("click", () => {
    progress = Object.create(null);
    const saved = saveProgress();
    renderModes();
    closeReset();
    if (saved) ui["storage-status"].textContent = "Progreso reiniciado en este dispositivo.";
  });
  ui["reset-confirmation"].addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeReset();
  });

  window.addEventListener("storage", (event) => {
    if (event.key !== PROGRESS_KEY) return;
    try {
      progress = validateProgress(JSON.parse(event.newValue || "{}"));
      if (screen === "home") renderModes();
      else if (screen === "session") {
        const word = index < history.length ? history[index] : words[0];
        for (let rating = 1; rating <= 4; rating += 1) {
          ui[`interval-${rating}`].textContent = intervalLabel(scheduleReview(progress[word.id], rating, Date.now()));
        }
      }
    } catch { /* Un cambio inválido de otra pestaña no sustituye el progreso. */ }
  });
  setInterval(() => { if (screen === "home") renderModes(); }, 60000);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && screen === "home") renderModes();
  });

  document.addEventListener("keydown", (event) => {
    if (screen !== "session" || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || event.isComposing) return;
    const target = event.target;
    if (target instanceof Element && target.closest("input, select, textarea, [contenteditable='true']")) return;
    if (/^[1-4]$/.test(event.key)) {
      event.preventDefault();
      if (!event.repeat) rateCard(Number(event.key));
    } else if (event.key === " " || event.code === "Space") {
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

  // La altura de la barra varía (calificaciones, tamaño de letra): reservarla para no tapar texto.
  new ResizeObserver(() => {
    document.documentElement.style.setProperty("--bar-height", `${ui["action-bar"].offsetHeight}px`);
  }).observe(ui["action-bar"]);

  void loadDeck();
  void prepareOffline();
})();

}
