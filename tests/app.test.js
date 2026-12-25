"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const app = require("../js/app.js");

const DAY = 86400000;
const NOW = Date.UTC(2026, 0, 10);
const state = (extra) => ({ ease: 2.5, interval: 1, reps: 1, lapses: 0, due: NOW, last: NOW - DAY, ...extra });
const word = (id, extra) => ({
  id, word: id.slice(3), ipa: "", pos: "noun",
  senses: [{ definition: "Una definición.", examples: [] }], ...extra,
});

test("planificación: Bien 1 → 3 días y Otra vez a los diez minutos", () => {
  const first = app.scheduleReview(undefined, 3, NOW);
  assert.equal(first.interval, 1);
  assert.equal(app.scheduleReview(first, 3, NOW).interval, 3);
  const again = app.scheduleReview(first, 1, NOW);
  assert.equal(again.due, NOW + 600000);
  assert.equal(again.lapses, 1);
  assert.equal(app.intervalLabel(again), "10 min");
  assert.throws(() => app.scheduleReview(first, 5, NOW));
});

test("selección: vencidas primero, de más antigua a más reciente, y luego nuevas", () => {
  const deck = [word("en-new"), word("en-recent"), word("en-old"), word("en-later")];
  const progress = {
    "en-recent": state({ due: NOW - 1 }),
    "en-old": state({ due: NOW - DAY }),
    "en-later": state({ due: NOW + DAY }),
  };
  assert.deepEqual(app.selectSession(deck, progress, "general", 10, NOW).map((w) => w.id), ["en-old", "en-recent", "en-new"]);
  assert.deepEqual(app.selectSession(deck, progress, "pending", 1, NOW).map((w) => w.id), ["en-old"]);
  assert.deepEqual(app.selectSession(deck, progress, "difficult", 10, NOW), []);
});

test("validación: mazo con y sin artículo y plural", () => {
  const deck = (extra) => ({ lang: "de", words: [word("de-Kosten", extra)] });
  for (const extra of [{}, { article: "der" }, { article: "der/das", plural: "Viren" },
    { article: "die", plural: "Kosten", pluralOnly: true }]) {
    assert.equal(app.validateDeck(deck(extra), "de").length, 1);
  }
  for (const extra of [{ article: "le" }, { article: "das/der" }, { plural: "" }, { plural: 3 },
    { pluralOnly: true }, { article: "die", plural: "Kost", pluralOnly: true }]) {
    assert.throws(() => app.validateDeck(deck(extra), "de"), undefined, JSON.stringify(extra));
  }
});

test("artículo y plural para el reverso", () => {
  assert.deepEqual(app.grammarLabels({ word: "Vertragsbruch", article: "der", plural: "Vertragsbrüche" }),
    { headword: "der Vertragsbruch", plural: "Pl. Vertragsbrüche" });
  assert.deepEqual(app.grammarLabels({ word: "Kosten", article: "die", plural: "Kosten", pluralOnly: true }),
    { headword: "die Kosten", plural: "Solo plural" });
  assert.deepEqual(app.grammarLabels({ word: "house" }), { headword: "house", plural: "" });
});

test("los tres mazos reales pasan la validación", () => {
  for (const lang of ["en", "es", "de"]) {
    assert.ok(app.validateDeck(require(`../data/${lang}.json`), lang).length > 500, lang);
  }
});

test("máscara del lema: inglés, español y alemán", () => {
  const mask = app.maskLemma;
  assert.equal(mask("House rules: the household, a warehouse.", ["house"], "en"), "____ rules: the ____, a warehouse.");
  assert.equal(mask("Acción de ARRAIGAR o arraigarse.", ["arraigar"], "es"), "Acción de ____ o ____.");
  // Forma precompuesta en el lema y descompuesta en el texto.
  assert.equal(mask("Un árbol y los a\u0301rboles.", ["árbol"], "es"), "Un ____ y los ____.");
  assert.equal(mask("Ärger, ärgerlich; nicht verärgert.", ["Ärger"], "de"), "____, ____; nicht verärgert.");
  assert.equal(mask("Die Straße, STRASSE, Straßenbau.", ["Straße"], "de"), "Die ____, ____, ____.");
  assert.equal(mask("Plural »Bänder«: ein Band", ["Band", "Bänder"], "de"), "Plural »____«: ein ____");
  assert.equal(mask("Übergröße", ["Größe"], "de"), "Übergröße");
  assert.equal(mask("a (b) a.m.", ["a.m."], "en"), "a (b) ____");
  assert.equal(mask("sin cambios", [""], "es"), "sin cambios");
});

test("pista: primera letra, también con diacríticos", () => {
  assert.equal(app.firstLetter("Übermut"), "Ü");
  assert.equal(app.firstLetter("a\u0301rbol"), "á");
});
