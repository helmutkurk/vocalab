#!/usr/bin/env python3
"""Build monolingual decks from local, untrusted Wiktextract JSONL.

Standard library only; never executes source data.
Default dates and seeded SHA-256 ordering make identical inputs reproducible.
Incomplete downloads require --allow-partial; final builds require LANG.done.
"""

import argparse
from collections import Counter
from datetime import date
import hashlib
import html
import json
from pathlib import Path
import re
import resource
import sys
import unicodedata
from urllib.parse import quote


DATE = "2026-12-14"
SOURCE = "Wiktionary via Wiktextract (kaikki.org), CC BY-SA"
POS = {
    "en": dict(noun="noun", verb="verb", adj="adjective", adv="adverb"),
    "es": dict(noun="sustantivo", verb="verbo", adj="adjetivo", adv="adverbio"),
    "de": dict(noun="Substantiv", verb="Verb", adj="Adjektiv", adv="Adverb"),
}
BAD_TAGS = {
    "form-of", "alt-of", "abbreviation", "acronym", "initialism", "proper-noun",
    "name", "given-name", "surname", "toponym", "impolite", "taboo", "profanity",
    "vulgar", "offensive", "derogatory", "pejorative", "slur", "ethnic-slur",
    "obsolete", "archaic", "dated", "outdated", "historical", "no-gloss",
    "misspelling", "error-unrecognized-form",
}
BAD_LABEL = re.compile(
    r"\b(vulgar\w*|offens\w*|derogator\w*|pejorativ\w*|despectiv\w*|"
    r"obsolet\w*|archaic\w*|arcaic\w*|dated|outdated|veraltet\w*|veraltend\w*|"
    r"abwertend\w*|beleidigend\w*|anstößig\w*|vulgär\w*|ungebräuchlich\w*|"
    r"desusad\w*|en desuso|anticuad\w*|malsonante\w*|acronyms?|initialisms?|abbreviations?|"
    r"siglas?|acrónimos?|abreviaturas?|abkürzungen?|kurzwörter|eigennamen?|"
    r"götternamen?|vornamen?|nachnamen?|familiennamen?|toponyme?|negative[nr]? Nebenbedeutung)\b", re.I)
REFERENCE = re.compile(
    r"^(?:\([^)]*\)\s*)?(?:(?:an?|the)\s+)?(?:"
    r"(?:alternative|obsolete|archaic|inflected|plural|singular|past|present|third-person|"
    r"comparative|superlative|female|feminine|masculine)\b.*\b(?:of|spelling)\b|"
    r"(?:synonym|ellipsis|short|clipping|abbreviation|initialism|acronym) of\b|"
    r"(?:see|see also|véase|ver|siehe|siehe auch)\b|"
    r"(?:forma|plural|femenino|masculino|participio|gerundio|diminutivo|aumentativo|"
    r"variante|apócope|grafía alternativa|abreviatura) (?:\w+\s+){0,7}de\b|"
    r"(?:sinónimo|sinonimo) de\b|"
    r"(?:flektierte form|konjugierte form|deklinierte form|alternative schreibweise|"
    r"nebenform|kurzform|abkürzung|mehrzahl|plural|partizip)\b)", re.I)
DEPENDENT_DEFINITION = re.compile(
    r"^(?:(?:acción|acto|efecto|proceso|calidad|cualidad|condición|estado) "
    r"(?:(?:y|o) (?:efecto|acción) )?de \w+(?:\s+\w+){0,3}|"
    r"(?:the )?(?:act|action|process|state|quality|condition) of (?:being )?\w+(?:\s+\w+){0,2}|"
    r"in an? \w+ manner)[.]?$", re.I)
# A small, explicit pedagogical stoplist supplements the subtitle surface rank.
# Excludes elementary vocabulary and known editorial defects; never supplies text.
BASIC = {
    "en": set("january february march april june july august september october november december monday tuesday wednesday thursday friday saturday sunday english french german spanish italian chinese japanese russian american canadian australian portuguese alphabet elephant giraffe rabbit monkey dolphin potato tomato carrot onion banana orange strawberry pineapple chocolate breakfast bathroom bedroom kitchen grandma grandpa mommy daddy textbook homework laptop keyboard tuesday internet website football basketball baseball tennis bicycle airplane airport policeman firefighter dentist umbrella sandwich teaspoon tablespoon centimetre centimeter kilometre kilometer kilogram".split()),
    "es": set("alemán japonés inglés español francés italiano ruso chino húngaro portugués catalán americano canadiense australiano argentino chileno colombiano mexicano peruano venezolano enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre lunes martes miércoles jueves viernes sábado domingo alumno profesor estudiante escuela elefante jirafa conejo mono delfín tomate patata papa zanahoria cebolla plátano banana naranja fresa piña chocolate desayuno dormitorio cocina abuela abuelo mamá papá tarea internet fútbol baloncesto bicicleta avión aeropuerto policía dentista paraguas sándwich cucharada cucharadita centímetro kilómetro kilogramo".split()),
    "de": set("januar februar märz april juni juli august september oktober november dezember montag dienstag mittwoch donnerstag freitag samstag sonntag deutsch englisch spanisch französisch italienisch russisch chinesisch japanisch alphabet elefant giraffe kaninchen affe delfin kartoffel tomate karotte zwiebel banane orange erdbeere ananas schokolade frühstück badezimmer schlafzimmer küche oma opa mutti papi schüler lehrer hausaufgabe internet fußball basketball fahrrad flugzeug flughafen polizist zahnarzt regenschirm sandwich teelöffel esslöffel zentimeter kilometer kilogramm".split()),
}
BASIC["es"].update("ladrar veintiuno veintidós veintitrés veinticuatro veinticinco veintiséis veintisiete veintiocho veintinueve treinta cuarenta cincuenta sesenta setenta ochenta noventa cien ciento mil millón mouse".split())
BASIC["es"].update("cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciséis diecisiete dieciocho diecinueve veinte".split())
BASIC["de"].update("million milliarde billion hundert tausend".split())
BASIC["es"].update("miau guau vinagre".split())
BASIC["en"].update("vinegar grandparents anus".split())
BASIC["de"].update("essig großeltern anus".split())
BASIC["es"].update("cuaderno teclado televisor comillas plural sinónimo tortilla pimienta perejil pañal panecillo rinoceronte piñata raqueta avispa algodón cesta europeo".split())
BASIC["de"].update("beep reisepass geburtstagsgeschenk apfelsaft wassermelone fußgänger gefrierschrank bettzeug klopapier kinderarzt kochbuch kleinigkeit schwiegereltern schlafzimmer strumpf italiener franzose afrikaner amerikaner amerikanisch brasilianer iraner norweger ägypter türkisch britisch spanier japaner chinesisch italienisch französisch russisch".split())
BASIC["en"].update("dictionary encyclopedia noun verb adjective adverb ostrich".split())
BASIC["en"].update("download upload".split())
BASIC["en"].update("deodorant biologist rapper feather beak cabbage meatball tablecloth octopus fireman firewood firework".split())
BASIC["es"].update("diccionario enciclopedia sustantivo adjetivo adverbio avestruz".split())
BASIC["de"].update("wörterbuch enzyklopädie substantiv adjektiv adverb strauß".split())
BASIC["es"].update("folleto comportarse adaptar abundante".split())
BASIC["de"].update("stoppuhr familienleben gefängniszelle lautstärke schublade rennwagen".split())
# Source defects encountered in the manual review. Exclusion, never rewriting.
BAD_SENSES = {
    ("es", "tipado", "Cualidad de los lenguajes de programación con la cual establecen el tipos de las variables."),
    ("en", "paydown", "The reissue of an unpaid debt for less than the initial issue."),
    ("en", "nettable", "Capable of producing a net profit on the books."),
    ("de", "Autorisierung", "Nachweis der Identität (die mit gewissen Rechten verknüpft ist)"),
    ("en", "wazoo", "A horrible person; an arsehole."),
    ("en", "pithy", "Of, like, or abounding in pith; spongy or having small holes or pits."),
    ("es", "beneficiarse", "(a alguien) tener relaciones sexuales con otra persona."),
    ("es", "pardo", "De clase social baja."),
    ("es", "caviar", "Persona que tiene ideas políticas de izquierda, o simpatiza con el izquierdismo, pero vive una vida acomodada o con lujos."),
    ("es", "mezquino", "Pobre, escaso, necesitado, falto de lo necesario."),
    ("es", "abundante", "Que posee en abundancia."),
    ("es", "pasivo", "Cosas que se compran que no generan ingresos y que muchas veces más bien generan gastos."),
    ("de", "Rivalität", "das Verhältnis von Rivalen zueinander"),
    ("de", "Cottage", "Villenviertel in Wien"),
    ("de", "Vorsatz", "etwas vor einer Sache"),
}
SWEARWORDS = set("fuck fucking fucked shit shitty bitch asshole nigger faggot cunt mierda coño joder jodido puta puto maricón cabrón cojones chingar scheiße scheisse ficken gefickt fickt wichser arschloch schlampe".split())
SWEARWORDS.update("neger negern negers negerin negerinnen niggers nigga niggas faggots kike kikes gook gooks".split())
SWEARWORDS.update("jodás jodas joda jodan joden jodía jodían jodió jodiste jodimos jodiendo jódete joderse joderte joderme jodidos jodidas jodida arsehole arseholes bollocks".split())
SWEARWORDS.update("pussy pussies cock dick slut sluts asshole assholes culo pendejo gilipollas carajo arsch arschlöcher beschissen scheißdreck".split())
EXCLUDED_WORDS = SWEARWORDS | set("wikipedia facebook instagram twitter whatsapp youtube tiktok google microsoft samsung linkedin netflix spotify telegram reddit github gitlab".split()) | set("picha glub panisse dunder disher bando electro anglo boludo hueón huevón weón pepsi platón tampa blowjob tunte holzkopf schlaumeier scheißdreck karibik cicero robinson cari gaga canalla madonna semi stealth mong moronic tosser hillbilly chink helluva drat".split())
WORD_HEADER = re.compile(r'^\s*\{\s*"word"\s*:\s*("(?:[^"\\]|\\.)*")')


def norm(text):
    return unicodedata.normalize("NFC", text).lower()


def clean(text):
    if not isinstance(text, str):
        return ""
    text = html.unescape(text)
    text = re.sub(r"<ref\b[^>]*>.*?</ref>|<ref\b[^>]*/>", "", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]*>", "", text)
    text = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"(?<!\w)\[\s*(?:\d+[a-z]?(?:\s*[,–-]\s*\d+)*|citation needed|nota \d+|Anm\. \d+)\s*\]", "", text)
    text = re.sub(r"^\[[^\]]{1,100}:\]\s*", "", text)
    text = text.replace("\u200b", "").replace("\ufeff", "").replace("\u00ad", "")
    text = re.sub(r"'{2,5}", "", text)
    text = re.sub(r",\s*:", ":", text)
    text = re.sub(r",\s*\.", ".", text)
    text = re.sub(r";\s*\.", ".", text)
    text = re.sub(r"\s+([,;:!?]|\.(?=\s|$))", r"\1", text)
    text = re.sub(r"\(\s+", "(", text)
    text = re.sub(r"\s+\)", ")", text)
    text = " ".join(text.split()).strip()
    # Strip only balanced outer quotation marks, including «sentence».
    pairs = {'"': ('"', '”', '“'), "'": ("'",), '«': ('»',), '“': ('”',),
             '„': ('“', '”', '"'), '‘': ('’',), '‚': ('‘',)}
    for _ in range(3):
        end = text[-1:] if text[-1:] not in '.!?' else text[-2:-1]
        suffix = "" if text[-1:] not in '.!?' else text[-1:]
        unique_wrapper = (text.count(text[:1]) == 2 if text[:1] == end
                          else text.count(text[:1]) == 1 and text.count(end) == 1)
        if text[:1] in pairs and end in pairs[text[0]] and unique_wrapper:
            text = text[1:len(text)-1-len(suffix)].strip() + suffix
        else:
            break
    return text.strip()


def labels(obj):
    values = list(obj.get("tags", [])) + list(obj.get("raw_tags", []))
    values += [c.get("name", "") if isinstance(c, dict) else c for c in obj.get("categories", [])]
    for gloss in obj.get("raw_glosses", []):
        match = re.match(r"^\(([^)]{1,150})\)", gloss)
        if match:
            values.append(match[1])
    return [str(x) for x in values]


def bad(obj):
    return bool(set(labels(obj)) & BAD_TAGS or BAD_LABEL.search(" ".join(labels(obj))))


def lexical(word, lang):
    return (len(word) >= 4 and word.isalpha() and not word.isupper()
            and (lang == "de" or word == word.lower()) and norm(word) not in BASIC[lang]
            and norm(word) not in EXCLUDED_WORDS)


def frequencies(path, rank_max):
    ranks = {}
    with path.open(encoding="utf-8") as stream:
        for rank, line in enumerate(stream, 1):
            if rank > rank_max:
                break
            fields = line.split()
            if len(fields) != 2 or not fields[1].isdigit():
                raise ValueError(f"Invalid frequency row {path}:{rank}")
            ranks.setdefault(norm(fields[0]), rank)
    return ranks


def transparent_compound(key, ranks, limit):
    """True for German nouns that merely join two common words (Kaffee+kanne)."""
    def common(part):
        return len(part) >= 4 and ranks.get(part, limit) < limit
    return any(common(key[i:]) and any(
        common(key[:i - len(link)]) for link in ("", "s", "es", "n", "en") if key[:i].endswith(link))
        for i in range(4, len(key) - 3))


def records(path, ranks, complete, stats):
    # Snapshot EOF: a concurrently appended, unterminated last line is ignored.
    limit = path.stat().st_size
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while stream.tell() < limit:
            line = stream.readline(limit - stream.tell())
            digest.update(line)
            stats["lines"] += 1
            if not line.endswith(b"\n") and not complete:
                stats["partial_tail"] += 1
                break
            try:
                text = line.decode("utf-8")
                header = WORD_HEADER.match(text)
                if ranks is not None and header and norm(json.loads(header[1])) not in ranks:
                    continue
                record = json.loads(text)
                if isinstance(record, dict) and (ranks is None or norm(record.get("word", "")) in ranks):
                    yield record
            except (json.JSONDecodeError, UnicodeDecodeError) as error:
                raise ValueError(f"Invalid JSONL {path}:{stats['lines']}") from error
    stats["input_bytes"] = limit
    stats["input_sha256"] = digest.hexdigest()


def ipa(entry):
    choices = []
    for sound in entry.get("sounds", []):
        if bad(sound):
            continue
        value = clean(sound.get("ipa", ""))
        if (len(value) > 2 and re.fullmatch(r"/[^/]+/|\[[^\[\]]+\]", value)
                and any(c.isalpha() for c in value) and not any(x in value for x in ("…", "...", "?"))):
            # Brackets are phonetic unless explicitly marked phonemic.
            if value.startswith("[") and "phonemic" in labels(sound):
                value = "/" + value[1:-1] + "/"
            choices.append(value)
    return next((x for x in choices if x.startswith("/")), choices[0] if choices else "")


def forms(entry):
    variants = {norm(entry["word"])} | {
        norm(f["form"]) for f in entry.get("forms", [])
        if isinstance(f.get("form"), str) and f["form"].isalpha()
        and "auxiliary" not in f.get("tags", []) and not bad(f)
    }
    if entry.get("lang_code") == "es" and entry.get("pos") == "verb":
        for form in entry.get("forms", []):
            match = re.fullmatch(r"(?:me|te|se|nos|os) ([^\W\d_]+)", form.get("form", ""))
            if match:
                variants.add(norm(match[1]))
    return variants


def glosses_of(sense):
    return list(dict.fromkeys(clean(g) for g in sense.get("glosses", []) if clean(g)))


def definition_of(glosses, lang):
    # A self-contained leaf avoids repeating a dictionary's list heading.
    return (glosses[-1] if lang == "en" and len(glosses) > 1
            and re.match(r"^(?:An?|The|To|One|Someone|Somebody|Something|Any|Having|Being|Without|Not)\b", glosses[-1])
            else " ".join(glosses))


# Artículo y plural (solo alemán). Nunca se deducen por la terminación.
ARTICLES = ("der", "die", "das")
GENDERS = {"masculine": "der", "feminine": "die", "neuter": "das"}


def record_noun(evidence, entry):
    """Anota artículo y plural de una entrada bajo cada una de sus definiciones.

    evidence[lema][definición] acumula (artículo, plural, solo_plural). Artículo None
    significa desconocido; plural None, desconocido; plural False, sin plural.
    """
    word = entry.get("word", "")
    entry_forms = entry.get("forms") or []
    nominative = lambda f, number: set(f.get("tags", [])) == {"nominative", number}
    plain = lambda f: not f.get("raw_tags") and not bad(f)
    articles = {GENDERS[t] for t in entry.get("tags") or [] if t in GENDERS}
    articles |= {f["article"] for f in entry_forms
                 if nominative(f, "singular") and plain(f) and f.get("article") in ARTICLES}
    # Adjetivos sustantivados: «Angestellter» es «der Angestellte», no «der Angestellter».
    declined = [f.get("form", "").split(" ", 1) for f in entry_forms if nominative(f, "singular")]
    if any(len(x) == 2 and x[0] in ARTICLES and x[1] != word for x in declined):
        articles = set()
    article = "/".join(a for a in ARTICLES if a in articles) or None
    plurals = list(dict.fromkeys(
        clean(f.get("form", "")) for f in entry_forms
        if nominative(f, "plural") and plain(f) and f.get("article") == "die"
        and re.fullmatch(r"[^\W\d_]+(?:[- ][^\W\d_]+)*", clean(f.get("form", "")))))
    plural_only = (not articles and plurals[:1] == [word]
                   and not any("singular" in f.get("tags", []) for f in entry_forms))
    if plural_only:
        article = "die"
    by_definition = evidence.setdefault(norm(word), {})
    for sense in entry.get("senses", []):
        definition = definition_of(glosses_of(sense), "de") if glosses_of(sense) else ""
        # Si la fuente indica «Plural »Bande«:» en la acepción, manda sobre el primero.
        stated = [x for x in re.findall(r"Plural(?:e)? »([^«]+)«", definition) if x in plurals]
        if "no-plural" in sense.get("tags", []):
            plural = False
        else:
            plural = stated[-1] if stated else plurals[0] if plurals else None
        by_definition.setdefault(definition, []).append((article, plural, plural_only))


def noun_fields(word, senses_shown, evidence):
    """Campos opcionales que valen para TODAS las acepciones mostradas."""
    by_definition = evidence.get(norm(word), {})
    infos = []
    for sense in senses_shown:
        found = by_definition.get(sense["definition"])
        if not found:
            return {}
        infos += found
    result = {}
    articles = {article for article, _, _ in infos}
    if len(articles) == 1 and None not in articles:
        result["article"] = articles.pop()
    plurals = {plural for _, plural, _ in infos if plural is not False}
    if len(plurals) == 1 and None not in plurals:
        result["plural"] = plurals.pop()
    if all(only for _, _, only in infos) and len(result) == 2:
        result["pluralOnly"] = True
    elif any(only for _, _, only in infos):
        return {}
    return result


def senses(entry, lang, references, scoped=False):
    variants = forms(entry)
    result = []
    for sense in entry.get("senses", []):
        if bad(sense) or sense.get("form_of") or sense.get("alt_of"):
            continue
        if any(re.search(r"\b(?:wie|unter|bei|siehe|sense|acepción|sentido|véase)\s*\[\d|\b(?:sense|acepción|Bedeutung)\s+\d", g, re.I)
               for g in sense.get("glosses", [])):
            continue
        glosses = glosses_of(sense)
        if not glosses or any(REFERENCE.search(g) for g in glosses):
            continue
        definition = definition_of(glosses, lang)
        if re.search(r"\b(?:particularly|especially|including|insbesondere|especialmente)\s*[:,;]?$", definition, re.I):
            continue
        if len(definition) < 120 and re.search(rf"\b{re.escape(norm(entry['word']))}\b", norm(definition)):
            continue
        if lang == "en" and (re.match(r"(?:Similarly|Same as|See|Such a)\b", definition, re.I)
                             or (len(definition) < 120 and re.search(r"\b(?:this|that|such|aforementioned) (?:food|plant|animal|substance|material|act|sense|word|term|process|way|manner|fashion)\b", definition, re.I))):
            continue
        if lang == "es" and len(definition) < 140 and re.search(r"\b(?:est[ea]|dich[oa]|es[ea]) (?:baile|planta|animal|especie|sustancia|material|objeto|lugar|acción|acepción|sentido|palabra|término)\b", definition, re.I):
            continue
        if ":" in definition and BAD_LABEL.search(definition.split(":", 1)[0][:80]):
            continue
        if DEPENDENT_DEFINITION.fullmatch(definition):
            continue
        if lang == "de" and re.match(r"(?:deutsche Entsprechung|(?:andere|andere?\s+)?Bezeichnung|Synonym|Kurzform) (?:zu|für)\b|das \w+ als (?:Vorgang|Tätigkeit)\b", definition, re.I):
            continue
        if re.search(r"\b(?:Sternbild|constellation|constelación)\b", definition, re.I):
            continue
        if (lang, entry["word"], definition) in BAD_SENSES:
            continue
        # Numbered intra-entry cross references depend on a sense we may omit.
        if any(re.search(r"[⁰¹²³⁴⁵⁶⁷⁸⁹₀₁₂₃₄₅₆₇₈₉]", g) for g in sense.get("glosses", [])):
            continue
        if scoped and lang == "es" and re.search(r"\b(?:onde|dize|dezides|oteaste|sopiste|ubiese|plaças|cibdad|fecho|fasta|fizo)\b|\be non\b", " ".join(str(e.get("text", "")) for e in sense.get("examples", []) if isinstance(e, dict)), re.I):
            continue
        if scoped and re.search(r"prostitu|Prostitu", definition):
            continue
        if scoped and len(definition.split()) == 1:
            continue
        if not 12 <= len(definition) <= 650 or any(x in definition for x in ("{{", "}}", "[[", "]]", "→", "↑", "http", "^(", "_(", "#92;", "#95;")):
            continue
        if re.search(r"\bsuch an? (?:arrangement|person|thing|object|entity|process)\b|\b(?:See Usage notes below|see above|see below|véase arriba|véase abajo)\b", definition, re.I):
            continue
        if re.search(r":\s*\.$", definition):
            continue
        examples = []
        for example in sense.get("examples", []):
            if not isinstance(example, dict) or bad(example):
                continue
            value = clean(example.get("text", ""))
            if scoped:
                if re.search(r"\b(?:thou|thee|thy|thine|hath|doth|shalt|wilt|dixo|fazer|ansí|desta|deste|nós|vezinos|monesterio|dela|fuerça|passión|obiera|estraños|quando|caydo|alcançado|bey|sey|thun|thut)\b", value, re.I):
                    continue
            if not 20 <= len(value) <= 400:
                continue
            if any(x in value for x in ("{{", "}}", "[[", "]]", "[…]", "[...]", "…", "..", "http", "→", "↑", "^(", "_(", "ſ", "#92;", "#95;")):
                continue
            if value.endswith((',', ';', ':', '..')) or re.search(r"\b(?:Ser|Es|El|La|Un|Eine|Ein|The|A|To)[.]$", value):
                continue
            if lang == "es" and value.count("'") % 2:
                continue
            if re.search(r"[⁰¹²³⁴⁵⁶⁷⁸⁹₀₁₂₃₄₅₆₇₈₉]", value):
                continue
            if value.startswith("Stomstärken oberhalb von"):
                continue
            if re.search(r"For quotations using this term|Citations:|Fehlender Parameter|ISBN:|ISSN:", value, re.I):
                continue
            if re.match(r"^(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4}\b", value):
                continue
            if scoped and value.startswith("Now that chatbots are going the way of Google"):
                continue
            if re.match(r"^\d{3,4}(?:\s*[A-Za-z]+)?\s*,", value):  # cita bibliográfica, no ejemplo
                continue
            if value.count('"') % 2 or value.count('«') != value.count('»'):
                continue
            if lang in {"en", "es"} and value.count('“') != value.count('”'):
                continue
            if lang == "de" and value.startswith('„') and value.count('„') > value.count('“') + value.count('”'):
                continue
            if re.search(r"\b(?:el|la|los|las|un|una|lo|de|del|en|con|para|por|the|an|of|to|and|und|oder|mit|zum|zur)\s*[.]$", value, re.I):
                continue
            # Full source-declared forms, never a stem substring or a translation.
            tokens = {norm(t) for t in re.findall(r"[^\W\d_]+", value, re.UNICODE)}
            mentioned = bool(tokens & variants)
            if scoped and not mentioned:
                mentioned = any(not variant.isalpha() and re.search(rf"(?<!\w){re.escape(variant)}(?!\w)", norm(value))
                                for variant in variants)
            if not mentioned or tokens & SWEARWORDS or re.search(r"\b(\w+)\s+\1\b", value, re.I):
                continue
            if value not in examples:
                examples.append(value)
                ref = clean(example.get("ref", ""))
                if ref:
                    references[(norm(entry["word"]), definition, value)] = ref
        examples.sort(key=lambda x: (len(x) > 200, abs(len(x) - 90), x))
        # Ámbitos: el Wikcionario español apenas trae ejemplos; la definición sola
        # se admite y la selección la deja detrás de las que sí tienen ejemplo.
        if examples or scoped:
            preferred = [e for e in examples if len(e) <= 200]
            item = dict(definition=definition, examples=preferred[:2] if preferred else examples[:1])
            if scoped:
                item["_source_sense"] = sense
            if item not in result:
                result.append(item)
    return result if scoped else result[:3]


# Match whole source labels, never substring "law" in
# unrelated categories or page-wide translation categories with _dis weights.
MODES = ("general", "refinado", "tecnologia", "negocios", "economia", "derecho", "medicina", "etiqueta")
MODE_LABELS = {
    "refinado": "formal|literary|poetic|gehoben|bildungssprachlich|culto|elevado|términos cultos|términos formales|términos literarios|términos poéticos",
    "tecnologia": "computing|computer|technology|engineering|electrical-engineering|electronics|programming|computer-science|computer-languages|computer-graphics|informatics|software|hardware|internet|telecommunications|robotics|edv|informatik|informationstechnik|informationstechnologie|elektrotechnik|elektronik|technik|digitaltechnik|netzwerktechnik|computertechnik|datenverarbeitung|datenbanken|programmiersprache|programmiersprachen|informática|tecnología|ingeniería|electrónica|telecomunicaciones|programación",
    "negocios": "business|management|marketing|commerce|advertising|logistics|business-management|betriebswirtschaft|betriebswirtschaftslehre|wirtschaftssprachlich|kaufmännisch|kaufmannssprache|kaufmannssprachlich|handel|handelswesen|unternehmensführung|personalwesen|comercio|administración|negocios|mercadotecnia|logística|gestión",
    "economia": "economics|finance|accounting|banking|investment|insurance|stock-market|securities|wirtschaft|wirtschaftswissenschaft|wirtschaftswissenschaften|volkswirtschaft|volkswirtschaftslehre|finanzwesen|finanzwirtschaft|finanzen|finanzmathematik|bankwesen|börsenwesen|börse|buchhaltung|rechnungswesen|steuerrecht|bilanzrecht|economía|finanzas|contabilidad|banca|economía y finanzas",
    "derecho": "law|legal|criminal-law|civil-law|contract-law|international-law|recht|rechtssprache|rechtswesen|rechtswissenschaft|rechtswissenschaften|rechtsprechung|zivilrecht|strafrecht|privatrecht|handelsrecht|arbeitsrecht|verwaltungsrecht|staatsrecht|völkerrecht|verfassungsrecht|steuerrecht|bilanzrecht|amtlich|derecho|jurídico|jurídica",
    "medicina": "medicine|anatomy|pathology|pharmacology|medical|physiology|psychiatry|psychotherapy|dentistry|immunology|epidemiology|medicina|anatomía|patología|farmacología|enfermedades|medizinsprache|medizin|anatomie|pathologie|pharmakologie|physiologie|psychiatrie|psychotherapie|zahnmedizin|immunologie|epidemiologie",
    "etiqueta": "etiquette|courtesy|politeness|etiqueta|protocolo|höflichkeit|umgangsformen|etikette",
}
MODE_LABELS = {mode: set(values.split("|")) for mode, values in MODE_LABELS.items()}
ACCEPTED_LABELS = set().union(*MODE_LABELS.values())
# Curated lemmas are editorial choices, not a licence to use an unrelated sense.
# Definition cues disambiguate unlabelled polysemy; they never supply card text.
CUES = {
 "tecnologia": r"comput|softwar|hardwar|program|informát|informat|daten|rechen|netzwerk|algorithm|algorit|digital|encrypt|decrypt|cifrad|verschlüssel|crypt|cript|telecom|tecnol|technol|technik|technisch|ingenier|engineer|elektr|electr|transistor|semiconductor|halbleiter|internet|server|protocol|protokoll|database|virtual|automat|robot|sensor|schaltung|circuit|memory|memoria|speicher|packet|paquete|paket|statistic|estadíst|statistik|mathemat|matemát|neural|neuronal|machine.learning|maschinell|aprendizaje|intelligence|inteligencia|intelligenz",
 "negocios": r"business|manag|market|commerc|compan|enterprise|\bemploy(?:ee|er|ment|ing)s?\b|supplier|customer|client|organization|organisation|negoci|empres|comerci|mercad|gesti|administra|emplea|proveedor|cliente|organizaci|logíst|wirtschaft|betrieb|unternehmen|geschäft|handel|firma|kunde|arbeit|liefer|vertrieb|marketing|mitarbeiter|belegschaft|angestellt|beschäftig|verkauf|beschaff|umsatz|contract|contrat|vertrag|account|financ|profit|\bcost(?:s|ing)?\b|coste|costo|kosten|capital|kapital|revenue|ingreso|beneficio|gewinn|rendit|budget|budget|innovation|innovación|invest|invers|producci|production|leader|director|directivo|direkt|leitung|führen|führung|responsib|responsab|verantwort|collabor|colabor|zusammenarbeit",
 "economia": r"econom|économ|ökonom|wirtschaft|financ|finanz|money|monet|diner|geld|currency|währung|divisa|banc|bank|account|contab|buchhalt|rechnungswesen|credit|crédit|kredit|debt|deud|schuld|capital|kapital|invest|invers|wertpapier|securit|valor|asset|activo|vermögen|liabilit|pasivo|bilanz|balance.sheet|balance.of.payments|balance.contable|bilan|profit|beneficio|gewinn|\bloss(?:es)?\b|pérdida|verlust|tax|tribut|impuest|steuer|zins|interest|interés|dividend|rendit|rendim|yield|renta|markt|market|mercado|price|precio|preis|cost|income|ingreso|einkommen|burs|börse|fond|stock|share|accionist|accionarial|acciones.de|aktie|insurance|seguro|versicher|collateral|garant|treuhand|fiduc|demand|nachfrage|demanda|oferta|supply|inflation|inflación|kaufkraft|purchas|compra|volatil|arbitrag|arbitraj|derivativ|derivado|anleihe|mortgage|hipoteca|hypothek|liquid|indemni|entschädig|ledger|blockchain|criptomoneda|cryptocurrency|kryptowährung|token",
 "derecho": r"law|legal|right|juris|judic|court|tribunal|judge|juríd|derecho|juzga|juici|gesetz|recht|gericht|justiz|verfahr|klage|haftung|anspruch|pflicht|schuldner|gläubiger|contract|contrat|vertrag|oblig|heren|suces|erbe|erbrecht|testament|inheritan|probate|usufruct|nießbrauch|eigentu|ownership|propiedad.(?:privada|intelectual|industrial|inmueble|mueble)|derecho.de.propiedad|titularidad|dominio|possess|posesión|besitz|liabil|responsabilidad|offen[cs]e|crime|criminal|delit|straf|convict|condena|arrest|detain|ha[fv]t|prison|prisión|gefängnis|eviden|prueba|beweis|witness|testigo|zeuge|notar|notary|notario|penalt|sanci|sankti|consent|consentimiento|einwillig|verjähr|prescrip|limitation|covenant|fiduci|trust|treuhand|arbitr|schied|treaty|tratado|abkommen|sovereign|soberan|souverän|title|título|guardian|tutor|vormund|parent|progenitor|eltern|cónyuge|spouse|ehe|marriage|matrimonio|patent|copyright|urheber|indemni|entschädig|garant|guarantee|certif|beglaub|beurkund|urkund",
 "medicina": r"medic|médic|medizin|health|salud|gesund|disease|illness|disorder|syndrome|síndrome|enfermedad|krank|patholog|patolog|pharm|farm|anatom|anatom|fisiolog|physiolog|symptom|síntoma|síntom|blood|sangr|blut|organ|órgan|körper|body|cuerpo|human|humano|mensch|patient|paciente|diagn|progn|pronóst|therap|terap|treat|tratamiento|behand|heil|cure|cura|nerv|nerve|muscl|múscul|muskel|tissue|tejido|gewebe|cell|célula|zell|bone|hueso|knochen|joint|articul|gelenk|inflamm|inflam|entzünd|pain|dolor|schmerz|inmun|immun|infection|infecci|infekt|bacter|bakter|virus|viro|respir|breath|atem|digest|metabol|stoffwechsel|surg|cirug|chirurg|drug|fármaco|arznei|plasma|enzyme|enzima|enzym|allerg|alerg|psych|psic|secretion|secreción|sekret|wound|herida|wunde",
 "etiqueta": r"courtes|polite|etiquette|manner|decorum|digni|hospital|host|guest|social|dress|cloth|garment|formal|dining|table|meal|wine|food|honou?r|greet|compliment|ceremon|friend|respect|graci|genero|virtue|charit|kind|tact|proprie|elegan|refin|upbring|cort[eé]s|cortesía|educa|caballer|galan|gentil|anfitri|huésped|comensal|mesa|comida|vino|prenda|vesti|traje|salud|brind|honor|honra|amistad|respeto|graci|genero|virtud|filan|amab|discre|noble|linaje|heráld|tratamiento|dama|hombre|persona|gesellschaft|anstand|benehmen|höflich|umgang|gast|gesellig|kleid|anzug|gewand|tisch|speis|mahl|wein|ehr[ef]|freund|respekt|würde|großmut|großzüg|tugend|wohltät|rücksicht|manier|takt|\bstil\w*|geschmack|bildung|kultiv|feier|zeremon|schmuck|adlig|adelig|wappen|corps|studentenverbindung|korporation|geste|gesto|gesture|attitude|haltung|conduct|comport|verhalten",
}
CUES = {mode: re.compile(pattern, re.I) for mode, pattern in CUES.items()}
SPECIALIZED = re.compile(r"\b(?:horseback|show jumping|equestrian|equitación|Reitsport|in the (?:[A-Z][a-z]+ )?programming language|taxonom(?:y|ic)|genus|species|subspecies|binomial|IUPAC|chemical compound|organic compound|molecular formula|género taxonómico|especie de|familia de|compuesto químico|Gattung|Unterart|Spezies|Pflanzenart|Tierart|chemische Verbindung|chemische Formel)\b", re.I)
EXOTIC_LABELS = {"taxonomy", "taxonomic", "organic-chemistry", "inorganic-chemistry", "biochemistry", "zoology", "botany", "mycology", "entomology", "ornithology", "mineralogy", "veterinary", "veterinary-medicine", "veterinärmedizin", "equestrianism", "equestrian", "horse-racing", "sports", "music", "religion", "geology", "nautical", "military"}


def scope_labels(sense):
    values = []
    for field in ("topics", "tags", "raw_tags", "categories"):
        for value in sense.get(field, []):
            if isinstance(value, dict):
                if value.get("_dis") or value.get("langcode", "") not in ("", "en", "es", "de"):
                    continue
                value = value.get("name", "")
            value = norm(str(value)).strip()
            value = re.sub(r"^(?:en|es|de):", "", value)
            values.append(value)
            if field == "raw_tags":
                values += re.findall(r"\b(?:gehoben|bildungssprachlich|formal|literary|culto|elevado)\b", value)
                values.append(re.sub(r"^(?:deutsches?|österreichisches?|schweizerisches?)\s+", "", value))
    return set(values)


def load_curated(directory, lang):
    result = {}
    for mode in MODES[1:]:
        path = directory / f"{lang}_{mode}.txt"
        lemmas = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#")]
        if len(set(map(norm, lemmas))) != len(lemmas):
            raise ValueError(f"Duplicate curated lemmas in {path}")
        result[mode] = set(map(norm, lemmas))
    return result


def scope_lexical(word, lang, curated):
    # V1 elementary stoplist can be overridden only by explicit curation.
    if lexical(word, lang):
        return True
    safe = re.fullmatch(r"[^\W\d_]+(?:[- ][^\W\d_]+)*", word, re.UNICODE)
    return bool(curated and safe and len(word) >= 4 and not word.isupper()
                and (lang == "de" or word == word.lower())
                and norm(word) not in EXCLUDED_WORDS)


SCOPED_SENSE_EXCLUDES = {
    ("de", "Unsicherheit", "Zustand, in dem jemand oder etwas unentschlossen ist"),
    ("de", "Reichweite", "Wirkungsbereich des Handelns, Aktionsradius"),
    ("es", "caries", "Destrucción o daño localizado del tejido óseo y otros tejidos duros."),
    ("en", "apposite", "Positioned at rest in respect to another, be it side-to-side, front-to-front, back-to-back, or even three-dimensionally: in apposition."),
    ("en", "discretion", "The freedom to make one's own judgements."),
    ("en", "disequilibrium", "The loss of equilibrium or stability, especially due to an imbalance of forces."),
    ("de", "Bekleidung", "Verkleidung von Gegenständen, beispielsweise von Wänden"),
}
# Familiar technical vocabulary for a fluent TUM computing professional is not
# rescued by topic labels or by curation. Other senses remain available elsewhere.
MODE_BASIC = {
    "en": {"tecnologia": set("computer laptop keyboard mouse monitor printer software hardware internet website database folder file server client install uninstall application password username email download upload smartphone screen touchscreen loudspeaker camera programmer programming compiler algorithm router modem wifi wireless browser search-engine hyperlink binary byte digital pixel television".split())},
    "es": {"tecnologia": set("computadora computador ordenador portátil teclado ratón pantalla impresora software hardware internet sitio base carpeta archivo fichero directorio servidor cliente instalar desinstalar aplicación contraseña usuario correo descargar subir teléfono móvil altavoz cámara programador programación compilador algoritmo rúter router módem navegador buscador hipervínculo binario byte digital píxel televisión radar cálculo".split())},
    "de": {"tecnologia": set("computer laptop tastatur maus bildschirm drucker software hardware internet webseite website datenbank ordner datei verzeichnis server client installieren deinstallieren installation anwendung passwort benutzername benutzer email herunterladen hochladen smartphone lautsprecher antenne kamera aufnahmegerät programmierer programmierung compiler algorithmus router modem browser suchmaschine hyperlink binär byte digital pixel fernsehen kabelfernsehen navigationssystem".split())},
}
SCOPED_EXCLUDED = {"flete", "heces", "envirar", "envirular", "portear", "lime", "darkly", "gaze", "outshine", "zaffaronismo", "clástico", "selar", "sartorio", "osteotomía", "ancap", "micro", "estable", "contraer", "cobrar", "cobrador", "transferir", "pobreza", "lingote", "vagina", "womb", "penis", "busen", "banklike", "nonfutures", "flexdollar", "remargin", "undermargin", "recaption", "venireperson", "nacarar", "magnificentísimo", "homolateral"}


def scoped_senses(entry, lang, curated, references):
    key = norm(entry["word"])
    if key in SCOPED_EXCLUDED:
        return []
    result = []
    for sense in senses(entry, lang, references, scoped=True):
        source_sense = sense.pop("_source_sense")
        if (lang, entry["word"], sense["definition"]) in SCOPED_SENSE_EXCLUDES:
            continue
        tags = scope_labels(source_sense)
        if tags & (EXOTIC_LABELS | {"slang", "jargon"}) or SPECIALIZED.search(sense["definition"]):
            continue
        thematic = {mode for mode, accepted in MODE_LABELS.items()
                    if mode not in {"refinado", "etiqueta"} and tags & accepted}
        modes = {mode for mode, accepted in MODE_LABELS.items() if tags & accepted
                 and (mode in {"refinado", "medicina", "derecho"} or CUES[mode].search(sense["definition"]))}
        if key not in curated["refinado"] and (thematic or CUES["medicina"].search(sense["definition"])):
            modes.discard("refinado")
        # Pure curation of register needs no domain keyword; other curated terms
        # choose relevant definitions where source edition has no domain label.
        for mode, lemmas in curated.items():
            compatible = (not thematic or mode in thematic
                          or (mode in {"negocios", "economia", "derecho"}
                              and thematic <= {"negocios", "economia", "derecho"}))
            if key in lemmas and compatible and (
                (mode == "refinado" and not any(tags & accepted for m, accepted in MODE_LABELS.items()
                                                if m not in {"refinado", "etiqueta"}))
                or (mode != "refinado" and (mode != "etiqueta" or not thematic)
                    and not (mode == "medicina" and "medicina" not in thematic
                             and tags & {"chemistry", "química", "chemie", "physics", "física", "physik"})
                    and CUES[mode].search(sense["definition"]))):
                modes.add(mode)
        if "medicina" in modes and re.search(r"\b(?:ovejas|ovino|sheep|cattle|Schafkrankheit|Schafe)\b", sense["definition"], re.I):
            modes.discard("medicina")
        if modes:
            sense["_modes"] = modes
            result.append(sense)
    return result


ATTRIBUTION = """# Atribución de los mazos de vocabulario

Definiciones y ejemplos pertenecen a los autores de las fuentes indicadas.

## Fuentes y licencias

| Mazo | Edición y autores | Extracción local suministrada |
| --- | --- | --- |
| en | [English Wiktionary y sus colaboradores](https://en.wiktionary.org/) | [kaikki.org: English](https://kaikki.org/dictionary/English/) |
| es | [Wikcionario en español y sus colaboradores](https://es.wiktionary.org/) | [kaikki.org: Español, edición española](https://kaikki.org/eswiktionary/Espa%C3%B1ol/) |
| de | [Wiktionary auf Deutsch y sus colaboradores](https://de.wiktionary.org/) | [kaikki.org: Deutsch, edición alemana](https://kaikki.org/dewiktionary/Deutsch/) |

Extracción: [Wiktextract, Tatu Ylonen y colaboradores](https://github.com/tatuylonen/wiktextract),
distribuida por [kaikki.org](https://kaikki.org/dictionary/rawdata.html).
El código de Wiktextract tiene licencia MIT; esa licencia no sustituye la del contenido.
Los textos de Wiktionary se reutilizan bajo [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
Consúltese la [política de copyright inglesa](https://en.wiktionary.org/wiki/Wiktionary:Copyrights),
los [términos de Wikimedia](https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use#7._Licensing_of_Content)
y las condiciones e historial de cada entrada enlazada abajo. Las citas de obras
externas conservan los derechos de sus autores; se registran las referencias
bibliográficas disponibles, sin atribuirles automáticamente la licencia del diccionario.

Frecuencia: [FrequencyWords, Hermit Dave](https://github.com/hermitdave/FrequencyWords),
listas de 2018 de [OpenSubtitles/OPUS](https://opus.nlpl.eu/OpenSubtitles.php),
archivos `content/2018/{en,es,de}/{en,es,de}_50k.txt` suministrados como `freq_LANG.txt`.
El contenido de FrequencyWords es [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)
(el código del proyecto es MIT). Son frecuencias de formas superficiales de subtítulos,
no frecuencias de lemas ni una clasificación del nivel de aprendizaje.
Los JSON derivados se distribuyen bajo CC BY-SA 4.0, con las salvedades de las citas externas.

## Modificaciones y regeneración

Los datos fueron filtrados y modificados: selección de lemas por frecuencia,
exclusión de flexiones, homógrafos detectables, vocabulario elemental explícito,
etiquetas vulgares/ofensivas/despectivas y antiguas; omisión de acepciones sin
ejemplo utilizable; limpieza de markup, referencias numéricas y comillas exteriores.
La revisión editorial también descarta glosas circulares y usos vulgares o nombres
propios detectados sin etiqueta suficiente; las exclusiones están en el script.
Los compuestos alemanes transparentes se excluyen únicamente de `general`.
La revisión v2 amplió las exclusiones de usos vulgares no etiquetados, referencias
bibliográficas presentadas como ejemplos y defectos puntuales de la fuente. Esto
puede sustituir algún lema de `general`, manteniendo el algoritmo y los IDs de los
lemas conservados. No se inventaron ni tradujeron definiciones o ejemplos. Se conservan 1–3 acepciones
y 1–2 ejemplos íntegros por acepción. Se prefieren 20–200 caracteres; si una acepción
no tiene ninguno de esa longitud, se admite un solo ejemplo íntegro de hasta 400.
IPA entre corchetes sigue siendo fonética; solo se transforma a barras si la fuente
la etiqueta expresamente como fonémica. Se omiten otras notaciones ambiguas.
Las formas declaradas por la fuente ayudan a excluir lemas básicos y homógrafos;
el filtro es conservador y no desambigua semánticamente los subtítulos.

El formato v2 añade `version: 2`, las pertenencias `modes` de cada lema y los
conteos por modo en la cabecera; los identificadores siguen siendo `{lang}-{word}`
en minúsculas. `general` conserva el algoritmo v1, su semilla, la banda 15.000–50.000
y 500 lemas por idioma. Las acepciones pueden reordenarse cuando un lema comparte
un modo de ámbito: primero se muestra una acepción válida para todos sus ámbitos.
La limitación de tres acepciones y un único orden compartido puede excluir una
pertenencia si corresponde a otra acepción o categoría gramatical del mismo lema.

Los otros siete modos combinan etiquetas de las acepciones seleccionadas
(`topics`, `tags`, `raw_tags`, `categories`) con listas editoriales de lemas en
`tools/curated/{lang}_{mode}.txt`. Las categorías con pesos de desambiguación
`_dis` se omiten para evitar propagar temas de toda la página a un sentido ajeno.
Las listas son elecciones editoriales de vocabulario profesional, culto y social,
no extractos de definiciones ni una fuente alternativa de ejemplos. Se distribuyen
con este conjunto derivado bajo CC BY-SA 4.0. Los lemas sin definición y ejemplo
utilizables se omiten. En las acepciones curadas sin etiqueta de ámbito se usan
indicios léxicos de la definición para evitar homónimos y sentidos ajenos;
las etiquetas de tecnología, negocios y economía también requieren estos
indicios para descartar categorías jerárquicas demasiado amplias; las etiquetas
explícitas de medicina y derecho se aceptan como evidencia de ámbito; estos
indicios no generan ni reescriben textos. La curación no permite reasignar
un sentido etiquetado a otro ámbito incompatible (por ejemplo inmunidad
jurídica a medicina). `refinado` acepta registro culto vivo,
con los mismos filtros de usos antiguos que v1. En los modos de ámbito se
omiten además ejemplos con marcas textuales inequívocas de lengua antigua; también se excluye jerga
etiquetada como slang/jargon. No se recortan ni modernizan las citas.

En tecnología se excluye además vocabulario instrumental elemental para un
profesional de informática fluido (por ejemplo teclado, instalación o carpeta),
incluso si está etiquetado o curado. Los nombres de plataformas identificables
se excluyen explícitamente cuando la fuente los clasifica como sustantivos comunes.
Los ámbitos excluyen rango efectivo inferior a 5.000 salvo elección curada expresa.
Se priorizan los lemas con frecuencia conocida; dentro de ellos, los curados y los
más frecuentes. Se permiten lemas ausentes de la frecuencia si están etiquetados
o curados, descartando taxonomía, nomenclatura química y áreas hiperespecializadas
identificables. Si un lema no tiene frecuencia ni selección curada en un modo,
se requieren al menos dos ejemplos válidos en su primera acepción; este filtro
reduce terminología incidental, derivados ocasionales y especialidades marginales.
Se excluyen además acepciones propias de un lenguaje de programación concreto.
La meta predeterminada es 250 palabras por modo; la disponibilidad
real y cualquier déficit se registran por idioma sin inventar ejemplos ni relajar
los filtros de calidad. La frecuencia y los indicios semánticos son aproximaciones.

Requiere Python 3.9+ y solo su biblioteca estándar. Colocar los JSONL y frecuencias
en el directorio indicado; crear `en.done`, `es.done`, `de.done` únicamente cuando
el archivo correspondiente esté íntegro. Este programa no descarga las entradas.

```sh
python3 tools/build_decks.py --raw-dir ~/.cache/vocab-trilingue/raw --out-dir data --lang all --rank-min 15000 --rank-max 50000 --count 500 --seed vocab-trilingue-2026-12-14 --generated-at 2026-12-14
```

`--lang en`, `--lang es` o `--lang de` regenera un solo mazo.
`--allow-partial` sirve exclusivamente para desarrollo: procesa una instantánea,
omite la cola truncada y devuelve estado 2. No reemplaza una ejecución final.
Sin esa opción se omiten fuentes sin marcador `.done` y se devuelve estado 2.
Una fuente completa con menos candidatos de los solicitados en `general` falla
sin relajar filtros; los déficits de ámbito se informan con su conteo real.
Mismos archivos, parámetros y fecha explícita producen los mismos bytes.
El proceso valida el contrato de PLAN.md §5 y §12 antes de escribir cada JSON e informa
conteos y máximo RSS (Linux, MiB). Solo escribe los JSON pedidos y esta atribución.

## Revisión editorial y límites

Durante las iteraciones de revisión v2 se examinaron 25 entradas por modo e
idioma (600 selecciones), además de muestras adicionales tras las correcciones.
La muestra se obtiene ordenando los IDs por SHA-256 de
`review-v2-20261214:LANG:MODE:ID` y tomando los primeros 25; es independiente
de la selección del mazo. Se revisan definición, ejemplos, registro y pertenencia
al ámbito, y se regeneran los mazos tras corregir los problemas sistemáticos. No se utiliza contenido inventado ni traducido.
Pueden persistir erratas aisladas, ortografía histórica de citas y usos regionales
sin una etiqueta visible en el esquema de la app. Algunos ejemplos conservan
contextos veterinarios, estadísticas clínicas, metáforas o comentarios
metalingüísticos de la fuente; no todos son situaciones profesionales cotidianas.
La dificultad es desigual y algunos sentidos etiquetados pueden resultar ya
conocidos para un hablante fluido. La revisión es una muestra, no una certificación
editorial o científica de todas las entradas. Las glosas y ejemplos se conservan
como contenido de diccionario, sin verificar sus afirmaciones científicas o históricas.
La frecuencia de subtítulos y la lista explícita de exclusiones aproximan el nivel;
no certifican dificultad ni resuelven todos los homógrafos. Algunos ejemplos completos
superan los 200 caracteres (límite de reserva: 400); nunca se recortan para ajustarlos.

## Procedencia de las entradas seleccionadas

Cada enlace lleva a la entrada de la edición original; el historial identifica a sus
colaboradores. Las referencias de ejemplos se copian de `ref` cuando está disponible,
en el orden de las acepciones y ejemplos del JSON. Sin `ref`, el ejemplo es el que
figura en Wiktionary y no se le inventa una procedencia bibliográfica adicional.
"""


def attribution(args, lang, deck, stats, complete, references):
    destination = args.out_dir / "ATTRIBUTION.md"
    existing = destination.read_text(encoding="utf-8") if destination.exists() else ""
    blocks = dict(re.findall(r"<!-- BEGIN (en|es|de) -->\n(.*?)<!-- END \1 -->", existing, re.S))
    lines = [f"### {lang}", "", f"Estado: {'completo' if complete else 'PROVISIONAL, descarga incompleta'}; {len(deck['words'])} lemas.",
             f"{sum(len(w['senses']) for w in deck['words'])} acepciones; {sum(len(s['examples']) for w in deck['words'] for s in w['senses'])} ejemplos.",
             f"JSONL: {stats['input_bytes']} bytes; SHA-256 `{stats['input_sha256']}`.",
             f"Frecuencias SHA-256 `{hashlib.sha256((args.raw_dir / f'freq_{lang}.txt').read_bytes()).hexdigest()}`.",
             f"Parámetros: rango {args.rank_min}–{args.rank_max}; general {args.count}; objetivo de ámbito {args.mode_count}; semilla `{args.seed}`; fecha {args.generated_at}.", "",
             "| Modo | Lemas | Estado |", "| --- | ---: | --- |"]
    for mode, count in deck["modes"].items():
        state = "completo" if mode == "general" or count >= 200 else ("por debajo del objetivo" if count >= 150 else "INFERIOR AL MÍNIMO de 150")
        lines.append(f"| {mode} | {count} | {state} |")
    lines += ["", "Muestras reproducibles de 12 lemas por modo:", ""]
    for mode in MODES:
        sample = sorted((w for w in deck["words"] if mode in w["modes"]),
                        key=lambda w: hashlib.sha256(f"sample-v2:{lang}:{mode}:{w['id']}".encode()).digest())[:12]
        lines.append(f"- **{mode}**: " + ", ".join(w["word"] for w in sample))
    lines += ["", "Listas curadas (SHA-256):", ""]
    for mode in MODES[1:]:
        path = args.curated_dir / f"{lang}_{mode}.txt"
        lines.append(f"- `{path.name}`: `{hashlib.sha256(path.read_bytes()).hexdigest()}`")
    lines.append("")
    for word in deck["words"]:
        url = f"https://{lang}.wiktionary.org/wiki/{quote(word['word'], safe='')}"
        history = f"https://{lang}.wiktionary.org/w/index.php?title={quote(word['word'], safe='')}&action=history"
        refs = []
        for si, sense in enumerate(word["senses"], 1):
            for ei, example in enumerate(sense["examples"], 1):
                ref = references.get((norm(word["word"]), sense["definition"], example))
                if ref:
                    ref = ref.replace("[", "\\[").replace("]", "\\]").replace("<", "&lt;")
                    refs.append(f"acepción {si}, ejemplo {ei}: {ref}")
        lines.append(f"- [{word['word']}]({url}) ([historial]({history}))" + (" — " + " · ".join(refs) if refs else ""))
    blocks[lang] = "\n".join(lines) + "\n"
    destination.write_text(ATTRIBUTION + "\n" + "\n".join(
        f"<!-- BEGIN {code} -->\n{blocks[code]}<!-- END {code} -->\n" for code in POS if code in blocks), encoding="utf-8")


def validate(deck, lang, count):
    if set(deck) != {"version", "lang", "source", "generatedAt", "modes", "words"} or deck["lang"] != lang or deck["version"] != 2:
        raise ValueError("Invalid deck header")
    assert set(deck["modes"]) == set(MODES)
    actual = {mode: sum(mode in w["modes"] for w in deck["words"]) for mode in MODES}
    assert deck["modes"] == actual and actual["general"] == count
    assert all(type(n) is int and n >= 0 for n in actual.values())
    date.fromisoformat(deck["generatedAt"])
    assert deck["source"] == SOURCE
    ids = set()
    for word in deck["words"]:
        extra = {"article", "plural", "pluralOnly"} if lang == "de" and word["pos"] == "Substantiv" else set()
        assert set(word) - extra == {"id", "word", "ipa", "pos", "senses", "modes"}
        assert "article" not in word or re.fullmatch(r"der(/die)?(/das)?|die(/das)?|das", word["article"])
        assert "plural" not in word or word["plural"].strip()
        assert "pluralOnly" not in word or (word["pluralOnly"] is True and word["article"] == "die"
                                            and word["plural"] == word["word"])
        assert 1 <= len(word["modes"]) == len(set(word["modes"])) <= len(MODES)
        assert set(word["modes"]) <= set(MODES)
        assert word["id"] == f"{lang}-{word['word'].lower()}" and word["id"] not in ids
        ids.add(word["id"])
        assert word["pos"] in POS[lang].values()
        assert scope_lexical(word["word"], lang, True)
        assert lang != "de" or word["pos"] != "Substantiv" or word["word"][0].isupper()
        assert not word["ipa"] or re.fullmatch(r"/[^/]+/|\[[^\[\]]+\]", word["ipa"])
        assert 1 <= len(word["senses"]) <= 3
        for sense in word["senses"]:
            assert set(sense) == {"definition", "examples"}
            assert isinstance(sense["definition"], str) and sense["definition"].strip()
            assert len(sense["examples"]) <= 2
            assert all(isinstance(e, str) and 20 <= len(e) <= 400 for e in sense["examples"])
        assert word["modes"] != ["general"] or all(s["examples"] for s in word["senses"])


def build(args, lang):
    path = args.raw_dir / f"{lang}.jsonl"
    complete = (args.raw_dir / f"{lang}.done").exists()
    if not path.exists() or (not complete and not args.allow_partial):
        print(f"{lang}: skipped; waiting for {path} and {lang}.done", file=sys.stderr)
        return False
    ranks = frequencies(args.raw_dir / f"freq_{lang}.txt", args.rank_max)
    pool = {}
    homographs = set()
    common_lemmas = set()
    proper_homographs = set()
    references = {}
    stats = Counter()
    scoped_pool = {}
    scoped_common = set()
    scoped_homographs = set()
    scoped_proper = set()
    nouns = {}
    curated = load_curated(args.curated_dir, lang)
    curated_all = set().union(*curated.values())
    for entry in records(path, None, complete, stats):
        if entry.get("lang_code") != lang:
            continue
        word = entry.get("word", "")
        key = norm(word)
        rank = ranks.get(key, args.rank_max + 1)
        pos = entry.get("pos")
        if pos == "name" or set(labels(entry)) & {"name", "given-name", "surname", "toponym"}:
            scoped_proper.add(key)
        if pos in POS[lang] and not bad(entry):
            effective = min(ranks.get(form, args.rank_max + 1) for form in forms(entry))
            if effective < 5000:
                scoped_common.add(key)
            for form in entry.get("forms", []):
                if "auxiliary" in form.get("tags", []) or bad(form):
                    continue
                inflected = norm(form.get("form", ""))
                if inflected in ranks and inflected != key and (ranks[inflected] > rank or pos == "verb"):
                    scoped_homographs.add(inflected)
        for sense in entry.get("senses", []):
            for link in sense.get("form_of", []) + sense.get("alt_of", []):
                base = norm(link.get("word", ""))
                if base != key and ranks.get(base, args.rank_max + 1) < rank:
                    scoped_homographs.add(key)
        if (lang == "de" and pos == "noun" and not bad(entry)
                and (key in ranks or key in curated_all or any(
                    scope_labels(sense) & ACCEPTED_LABELS for sense in entry.get("senses", [])))):
            record_noun(nouns, entry)
        if (pos in POS[lang] and not bad(entry)
                and scope_lexical(word, lang, key in curated_all)
                and (lang != "de" or pos != "noun" or word[0].isupper())
                and (key in curated_all or any(
                    scope_labels(sense) & ACCEPTED_LABELS
                    for sense in entry.get("senses", [])))):
            selected = scoped_senses(entry, lang, curated, references)
            if selected:
                # All scoped memberships must be supported by the FIRST sense.
                # This also resolves the shared-senses limitation of the v2 schema.
                selected.sort(key=lambda sense: (
                    -sum(key in curated[m] for m in sense["_modes"]),
                    -len(sense["_modes"])))
                first = selected[0]
                item = dict(id=f"{lang}-{word.lower()}", word=word, ipa=ipa(entry),
                            pos=POS[lang][pos], senses=[x for x in selected if first["_modes"] <= x["_modes"]][:3],
                            _modes=first["_modes"])
                old_scoped = scoped_pool.get(key)
                score = (sum(key in curated[m] for m in item["_modes"]), len(item["_modes"]))
                if old_scoped is None or score > old_scoped["_score"]:
                    item["_score"] = score
                    scoped_pool[key] = item
        # The original v1 frequency window and ambiguity calculation starts here.
        if key not in ranks:
            continue
        if pos == "name" or set(labels(entry)) & {"name", "given-name", "surname", "toponym"}:
            proper_homographs.add(key)
        # Even basic lemmas contribute their inflections to the ambiguity filter.
        if pos in POS[lang] and not bad(entry):
            effective_rank = min(ranks.get(form, args.rank_max + 1) for form in forms(entry))
            if effective_rank < args.rank_min:
                common_lemmas.add(key)
            for form in entry.get("forms", []):
                if "auxiliary" in form.get("tags", []) or bad(form):
                    continue
                inflected = norm(form.get("form", ""))
                if inflected in ranks and inflected != key and (ranks[inflected] > rank or pos == "verb"):
                    homographs.add(inflected)
        for sense in entry.get("senses", []):
            for link in sense.get("form_of", []) + sense.get("alt_of", []):
                base = norm(link.get("word", ""))
                if base != key and ranks.get(base, args.rank_max + 1) < rank:
                    homographs.add(key)
        if rank < args.rank_min or pos not in POS[lang] or not lexical(word, lang) or bad(entry):
            continue
        if lang == "de" and re.fullmatch(r"(?:montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag)(?:abend|morgen|mittag|nachmittag|vormittag|nacht)s?", key):
            continue
        if lang == "de" and pos == "noun" and (
                not word[0].isupper() or transparent_compound(key, ranks, args.rank_min)):
            continue
        selected = senses(entry, lang, references)
        if not selected:
            continue
        item = dict(id=f"{lang}-{word.lower()}", word=word, ipa=ipa(entry),
                    pos=POS[lang][pos], senses=selected)
        old = pool.get(key)
        if old and old["pos"] == item["pos"]:
            for sense in selected:
                if sense not in old["senses"] and len(old["senses"]) < 3:
                    old["senses"].append(sense)
            if not old["ipa"]:
                old["ipa"] = item["ipa"]
        elif not old:
            pool[key] = item
    eligible = sorted(set(pool) - homographs - common_lemmas - proper_homographs)
    eligible.sort(key=lambda w: int.from_bytes(hashlib.sha256(f"{args.seed}:{lang}:{w}".encode()).digest(), "big") / ranks[w] ** 2)
    general = eligible[:args.count]
    if complete and len(general) < args.count:
        raise ValueError(f"{lang}: only {len(general)} general lemmas; requested {args.count}; no filter was relaxed")
    memberships = {key: {"general"} for key in general}
    mode_eligible = {}
    for mode in MODES[1:]:
        candidates = [key for key, item in scoped_pool.items()
                      if mode in item["_modes"]
                      and key not in MODE_BASIC[lang].get(mode, set())
                      and key not in scoped_proper and key not in scoped_homographs
                      and (key in ranks or key in curated[mode]
                           or len(item["senses"][0]["examples"]) >= 2)
                      and (key not in scoped_common or key in curated[mode])
                      and (any(s["examples"] for s in item["senses"]) or key in curated[mode])]
        # Source-frequency candidates first, editorial terms next, and only then
        # unranked specialist labels. Seeded ties are stable across Python versions.
        candidates.sort(key=lambda key: (
            not any(s["examples"] for s in scoped_pool[key]["senses"]), key not in ranks, key not in curated[mode], ranks.get(key, args.rank_max + 1),
            hashlib.sha256(f"{args.seed}:{lang}:{mode}:{key}".encode()).digest()))
        mode_eligible[mode] = len(candidates)
        for key in candidates[:args.mode_count]:
            memberships.setdefault(key, set()).add(mode)
    words = []
    for key, modes in memberships.items():
        if modes == {"general"}:
            item = dict(pool[key])
        else:
            item = {k: v for k, v in scoped_pool[key].items() if not k.startswith("_")}
            item["senses"] = [{k: v for k, v in sense.items() if not k.startswith("_")}
                              for sense in item["senses"]]
            if "general" in modes and pool[key]["pos"] == item["pos"]:
                for sense in pool[key]["senses"]:
                    if sense not in item["senses"] and len(item["senses"]) < 3:
                        item["senses"].append(sense)
        item["modes"] = [mode for mode in MODES if mode in modes]
        if lang == "de" and item["pos"] == POS[lang]["noun"]:
            item.update(noun_fields(item["word"], item["senses"], nouns))
        words.append(item)
    words.sort(key=lambda w: norm(w["word"]))
    counts = {mode: sum(mode in word["modes"] for word in words) for mode in MODES}
    deck = dict(version=2, lang=lang, source=SOURCE, generatedAt=args.generated_at,
                modes=counts, words=words)
    validate(deck, lang, len(general))
    # Validate selection evidence without adding implementation fields to cards.
    for word in words:
        for mode in set(word["modes"]) - {"general"}:
            assert mode in scoped_pool[norm(word["word"])]["senses"][0]["_modes"]
    args.out_dir.mkdir(parents=True, exist_ok=True)
    destination = args.out_dir / f"{lang}.json"
    destination.write_text(json.dumps(deck, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    attribution(args, lang, deck, stats, complete, references)
    stats.update(eligible=len(eligible), excluded_homographs=len(set(pool) & homographs), written=len(words),
                 senses=sum(len(w["senses"]) for w in words),
                 examples=sum(len(s["examples"]) for w in words for s in w["senses"]),
                 long_examples=sum(len(e) > 200 for w in words for s in w["senses"] for e in s["examples"]))
    print(json.dumps(dict(lang=lang, complete=complete, stats=dict(stats), modes=counts,
                          eligible_modes=mode_eligible,
                          curated_matches={m: sum(norm(w["word"]) in curated[m] and m in w["modes"] for w in words) for m in MODES[1:]},
                          general_ids_sha256=hashlib.sha256("\n".join(w["id"] for w in words if "general" in w["modes"]).encode()).hexdigest(),
                          max_rss_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)), ensure_ascii=False), flush=True)
    for mode, count in counts.items():
        if mode != "general" and count < 200:
            print(f"{lang}/{mode}: {count} words (target 200–350; minimum 150); source/filters not relaxed", file=sys.stderr)
    return complete and len(general) == args.count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=Path.home() / ".cache/vocab-trilingue/raw")
    parser.add_argument("--out-dir", type=Path, default=Path(__file__).resolve().parents[1] / "data")
    parser.add_argument("--lang", choices=["en", "es", "de", "all"], default="all")
    parser.add_argument("--rank-min", type=int, default=15000)
    parser.add_argument("--rank-max", type=int, default=50000)
    parser.add_argument("--count", type=int, default=500)
    parser.add_argument("--mode-count", type=int, default=250, help="Target per scoped mode (200–350)")
    parser.add_argument("--curated-dir", type=Path, default=Path(__file__).resolve().parent / "curated")
    parser.add_argument("--seed", default="vocab-trilingue-2026-12-14")
    parser.add_argument("--generated-at", default=DATE, help="Fixed provenance date, not the wall clock")
    parser.add_argument("--allow-partial", action="store_true", help="Development only: permit a snapshot without LANG.done")
    args = parser.parse_args()
    if not 200 <= args.mode_count <= 350:
        parser.error("Require 200 <= mode-count <= 350")
    if not 1 <= args.rank_min <= args.rank_max or args.count < 1:
        parser.error("Require 1 <= rank-min <= rank-max and count >= 1")
    try:
        results = [build(args, lang) for lang in (POS if args.lang == "all" else [args.lang])]
    except (ValueError, OSError, AssertionError) as error:
        parser.exit(1, f"Build failed: {error}\n")
    return 0 if all(results) else 2


if __name__ == "__main__":
    sys.exit(main())
