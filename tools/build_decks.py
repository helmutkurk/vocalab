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
    r"anticuad\w*|malsonante\w*|acronyms?|initialisms?|abbreviations?|"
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
SWEARWORDS.update("pussy pussies cock dick slut sluts asshole assholes culo pendejo gilipollas carajo arsch arschlöcher beschissen scheißdreck".split())
EXCLUDED_WORDS = SWEARWORDS | set("picha glub panisse dunder disher bando electro anglo boludo hueón huevón weón pepsi platón tampa blowjob tunte holzkopf schlaumeier scheißdreck karibik cicero robinson cari gaga canalla madonna semi stealth mong moronic tosser hillbilly chink helluva drat".split())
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
                if header and norm(json.loads(header[1])) not in ranks:
                    continue
                record = json.loads(text)
                if isinstance(record, dict) and norm(record.get("word", "")) in ranks:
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


def senses(entry, lang, references):
    variants = forms(entry)
    result = []
    for sense in entry.get("senses", []):
        if bad(sense) or sense.get("form_of") or sense.get("alt_of"):
            continue
        if any(re.search(r"\b(?:wie|unter|bei|siehe|sense|acepción|sentido|véase)\s*\[\d|\b(?:sense|acepción|Bedeutung)\s+\d", g, re.I)
               for g in sense.get("glosses", [])):
            continue
        glosses = list(dict.fromkeys(clean(g) for g in sense.get("glosses", []) if clean(g)))
        if not glosses or any(REFERENCE.search(g) for g in glosses):
            continue
        # A self-contained leaf avoids repeating a dictionary's list heading.
        definition = (glosses[-1] if lang == "en" and len(glosses) > 1
                      and re.match(r"^(?:An?|The|To|One|Someone|Somebody|Something|Any|Having|Being|Without|Not)\b", glosses[-1])
                      else " ".join(glosses))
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
        if not 12 <= len(definition) <= 650 or any(x in definition for x in ("{{", "}}", "[[", "]]", "→", "↑", "http", "^(", "_(")):
            continue
        if re.search(r":\s*\.$", definition):
            continue
        examples = []
        for example in sense.get("examples", []):
            if not isinstance(example, dict) or bad(example):
                continue
            value = clean(example.get("text", ""))
            if not 20 <= len(value) <= 400:
                continue
            if any(x in value for x in ("{{", "}}", "[[", "]]", "[…]", "[...]", "…", "..", "http", "→", "↑", "^(", "_(", "ſ")):
                continue
            if value.endswith((',', ';', ':', '..')) or re.search(r"\b(?:Ser|Es|El|La|Un|Eine|Ein|The|A|To)[.]$", value):
                continue
            if lang == "es" and value.count("'") % 2:
                continue
            if re.search(r"[⁰¹²³⁴⁵⁶⁷⁸⁹₀₁₂₃₄₅₆₇₈₉]", value):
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
            if not tokens & variants or tokens & SWEARWORDS or re.search(r"\b(\w+)\s+\1\b", value, re.I):
                continue
            if value not in examples:
                examples.append(value)
                ref = clean(example.get("ref", ""))
                if ref:
                    references[(norm(entry["word"]), definition, value)] = ref
        examples.sort(key=lambda x: (len(x) > 200, abs(len(x) - 90), x))
        if examples:
            preferred = [e for e in examples if len(e) <= 200]
            item = dict(definition=definition, examples=preferred[:2] if preferred else examples[:1])
            if item not in result:
                result.append(item)
    return result[:3]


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
exclusión de flexiones, homógrafos detectables, compuestos alemanes transparentes, vocabulario elemental explícito,
etiquetas vulgares/ofensivas/despectivas y antiguas; omisión de acepciones sin
ejemplo utilizable; limpieza de markup, referencias numéricas y comillas exteriores.
La revisión editorial también descarta glosas circulares y usos vulgares o nombres
propios detectados sin etiqueta suficiente; las exclusiones están en el script.
No se inventaron ni tradujeron definiciones o ejemplos. Se conservan 1–3 acepciones
y 1–2 ejemplos íntegros por acepción. Se prefieren 20–200 caracteres; si una acepción
no tiene ninguno de esa longitud, se admite un solo ejemplo íntegro de hasta 400.
IPA entre corchetes sigue siendo fonética; solo se transforma a barras si la fuente
la etiqueta expresamente como fonémica. Se omiten otras notaciones ambiguas.
Las formas declaradas por la fuente ayudan a excluir lemas básicos y homógrafos;
el filtro es conservador y no desambigua semánticamente los subtítulos.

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
Una fuente completa con menos candidatos de los solicitados falla sin relajar filtros.
Mismos archivos, parámetros y fecha explícita producen los mismos bytes.
El proceso valida el contrato de PLAN.md §5 antes de escribir cada JSON e informa
conteos y máximo RSS (Linux, MiB). Solo escribe los JSON pedidos y esta atribución.

## Revisión editorial y límites

Se revisaron manualmente 40 entradas por idioma y se regeneraron los mazos tras
corregir problemas sistemáticos. La muestra se obtiene ordenando los IDs por
SHA-256 de `review-20261214:LANG:ID` y tomando los primeros 40; es independiente
de la selección del mazo. No se utiliza contenido inventado ni traducido.
Pueden persistir erratas aisladas, ortografía histórica de citas y usos regionales
sin una etiqueta visible en el esquema de la app. Las glosas y ejemplos se conservan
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
             f"Parámetros: rango {args.rank_min}–{args.rank_max}; cantidad {args.count}; semilla `{args.seed}`; fecha {args.generated_at}.", ""]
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
    if set(deck) != {"lang", "source", "generatedAt", "words"} or deck["lang"] != lang:
        raise ValueError("Invalid deck header")
    if len(deck["words"]) != count:
        raise ValueError(f"{lang}: wanted {count} words, got {len(deck['words'])}")
    date.fromisoformat(deck["generatedAt"])
    assert deck["source"] == SOURCE
    ids = set()
    for word in deck["words"]:
        assert set(word) == {"id", "word", "ipa", "pos", "senses"}
        assert word["id"] == f"{lang}-{word['word'].lower()}" and word["id"] not in ids
        ids.add(word["id"])
        assert word["pos"] in POS[lang].values()
        assert lexical(word["word"], lang)
        assert lang != "de" or word["pos"] != "Substantiv" or word["word"][0].isupper()
        assert not word["ipa"] or re.fullmatch(r"/[^/]+/|\[[^\[\]]+\]", word["ipa"])
        assert 1 <= len(word["senses"]) <= 3
        for sense in word["senses"]:
            assert set(sense) == {"definition", "examples"}
            assert isinstance(sense["definition"], str) and sense["definition"].strip()
            assert 1 <= len(sense["examples"]) <= 2
            assert all(isinstance(e, str) and 20 <= len(e) <= 400 for e in sense["examples"])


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
    for entry in records(path, ranks, complete, stats):
        if entry.get("lang_code") != lang:
            continue
        word = entry.get("word", "")
        key = norm(word)
        rank = ranks[key]
        pos = entry.get("pos")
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
    # Stable cross-version selection, independent of Python hash/random versions.
    eligible.sort(key=lambda w: int.from_bytes(hashlib.sha256(f"{args.seed}:{lang}:{w}".encode()).digest(), "big") / ranks[w] ** 2)
    words = [pool[w] for w in eligible[:args.count]]
    words.sort(key=lambda w: norm(w["word"]))
    deck = dict(lang=lang, source=SOURCE, generatedAt=args.generated_at, words=words)
    validate(deck, lang, min(args.count, len(eligible)))
    if complete and len(words) < args.count:
        raise ValueError(f"{lang}: only {len(words)} eligible lemmas; requested {args.count}; no filter was relaxed")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    destination = args.out_dir / f"{lang}.json"
    destination.write_text(json.dumps(deck, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    attribution(args, lang, deck, stats, complete, references)
    stats.update(eligible=len(eligible), excluded_homographs=len(set(pool) & homographs), written=len(words),
                 senses=sum(len(w["senses"]) for w in words),
                 examples=sum(len(s["examples"]) for w in words for s in w["senses"]),
                 long_examples=sum(len(e) > 200 for w in words for s in w["senses"] for e in s["examples"]))
    print(json.dumps(dict(lang=lang, complete=complete, stats=dict(stats),
                          max_rss_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)), ensure_ascii=False))
    return complete and len(words) == args.count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=Path.home() / ".cache/vocab-trilingue/raw")
    parser.add_argument("--out-dir", type=Path, default=Path(__file__).resolve().parents[1] / "data")
    parser.add_argument("--lang", choices=["en", "es", "de", "all"], default="all")
    parser.add_argument("--rank-min", type=int, default=15000)
    parser.add_argument("--rank-max", type=int, default=50000)
    parser.add_argument("--count", type=int, default=500)
    parser.add_argument("--seed", default="vocab-trilingue-2026-12-14")
    parser.add_argument("--generated-at", default=DATE, help="Fixed provenance date, not the wall clock")
    parser.add_argument("--allow-partial", action="store_true", help="Development only: permit a snapshot without LANG.done")
    args = parser.parse_args()
    if not 1 <= args.rank_min <= args.rank_max or args.count < 1:
        parser.error("Require 1 <= rank-min <= rank-max and count >= 1")
    try:
        results = [build(args, lang) for lang in (POS if args.lang == "all" else [args.lang])]
    except (ValueError, OSError, AssertionError) as error:
        parser.exit(1, f"Build failed: {error}\n")
    return 0 if all(results) else 2


if __name__ == "__main__":
    sys.exit(main())
