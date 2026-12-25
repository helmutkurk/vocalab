"""Extracción de artículo y plural (entradas mínimas con la forma de Wiktextract)."""

from pathlib import Path
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import build_decks as b  # noqa: E402


def form(value, number, article=None, **extra):
    result = dict(form=value, tags=["nominative", number], **extra)
    if article:
        result["article"] = article
    return result


def noun(word, tags, forms, *glosses, sense_tags=()):
    return dict(word=word, tags=tags, forms=forms,
                senses=[dict(glosses=[g], tags=list(sense_tags)) for g in glosses])


def fields(word, definitions, *entries):
    evidence = {}
    for entry in entries:
        b.record_noun(evidence, entry)
    return b.noun_fields(word, [dict(definition=d) for d in definitions], evidence)


class NounFields(unittest.TestCase):
    def test_masculine(self):
        entry = noun("Vertragsbruch", ["masculine"], [
            form("Vertragsbruch", "singular", "der"), form("Vertragsbrüche", "plural", "die")],
            "Nichterfüllung eines Vertrags")
        self.assertEqual(fields("Vertragsbruch", ["Nichterfüllung eines Vertrags"], entry),
                         {"article": "der", "plural": "Vertragsbrüche"})

    def test_several_genders_and_first_unmarked_plural(self):
        entry = noun("Joghurt", ["neuter", "feminine", "masculine"], [
            form("Joghurt", "singular", "das"), form("Jogurte", "plural", "die", raw_tags=["selten"]),
            form("Joghurts", "plural", "die"), form("Joghurte", "plural", "die")], "Dickmilchprodukt")
        self.assertEqual(fields("Joghurt", ["Dickmilchprodukt"], entry),
                         {"article": "der/die/das", "plural": "Joghurts"})

    def test_plural_only(self):
        entry = noun("Kosten", None, [form("Kosten", "plural", "die")], "finanzielle Ausgaben")
        self.assertEqual(fields("Kosten", ["finanzielle Ausgaben"], entry),
                         {"article": "die", "plural": "Kosten", "pluralOnly": True})

    def test_no_data(self):
        entry = noun("Ehrwürden", None, [form("Ehrwürden", "singular")], "Anrede für Geistliche")
        self.assertEqual(fields("Ehrwürden", ["Anrede für Geistliche"], entry), {})
        self.assertEqual(fields("Ehrwürden", ["unbekannte Bedeutung"], entry), {})

    def test_no_plural_sense_omits_plural(self):
        entry = noun("Obst", ["neuter"], [form("Obst", "singular", "das")], "essbare Früchte",
                     sense_tags=["no-plural"])
        self.assertEqual(fields("Obst", ["essbare Früchte"], entry), {"article": "das"})

    def test_homograph_follows_the_shown_sense(self):
        book = noun("Band", ["masculine"], [
            form("Band", "singular", "der"), form("Bände", "plural", "die")], "gebundenes Buch")
        ribbon = noun("Band", ["neuter"], [
            form("Band", "singular", "das"), form("Bänder", "plural", "die"),
            form("Bande", "plural", "die")], "Plural »Bänder«: Stoffstreifen", "Plural »Bande«: Bindung")
        self.assertEqual(fields("Band", ["gebundenes Buch"], book, ribbon), {"article": "der", "plural": "Bände"})
        self.assertEqual(fields("Band", ["Plural »Bande«: Bindung"], book, ribbon),
                         {"article": "das", "plural": "Bande"})
        # Acepciones de géneros distintos en la misma tarjeta: no se puede elegir.
        self.assertEqual(fields("Band", ["gebundenes Buch", "Plural »Bänder«: Stoffstreifen"], book, ribbon), {})

    def test_identical_definition_with_conflicting_gender_is_omitted(self):
        one = noun("Teil", ["masculine"], [form("Teile", "plural", "die")], "Stück eines Ganzen")
        two = noun("Teil", ["neuter"], [form("Teile", "plural", "die")], "Stück eines Ganzen")
        self.assertEqual(fields("Teil", ["Stück eines Ganzen"], one, two), {"plural": "Teile"})

    def test_nominalised_adjective_omits_misleading_article(self):
        weak = dict(raw_tags=["schwache Deklination mit bestimmtem Artikel"])
        male = noun("Angestellter", ["masculine"], [form("der Angestellte", "singular", **weak)], "Arbeitnehmer")
        female = noun("Angestellte", ["feminine"], [form("die Angestellte", "singular", **weak)], "Arbeitnehmerin")
        self.assertEqual(fields("Angestellter", ["Arbeitnehmer"], male), {})
        self.assertEqual(fields("Angestellte", ["Arbeitnehmerin"], female), {"article": "die"})


if __name__ == "__main__":
    unittest.main()
