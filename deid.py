import argparse
import bisect  # UPPDATERING 9 (ny): för att hitta orden som en regelträff täcker
import json  # UPPDATERING 1 (ny): för att läsa unique_tags.json
import os    # UPPDATERING 1 (ny)
import re    # UPPDATERING 1 (ny): för ordindelning och datum-/personnummerregler

import torch
from spacy.lang.sv import Swedish
from tqdm import tqdm
# UPPDATERING 1: pipeline ersätts av tokeniserare och modell som laddas direkt.
# Pipelinen räknade med alla subtokens och saknade etikettnamnen (LABEL_34 osv.).
# from transformers import pipeline
from transformers import BertTokenizerFast, BertForTokenClassification

# UPPDATERING 1: post_process och convert_to_sgml behövs inte längre,
# SGML skapas av to_sgml nedan på samma sätt som i predict.py.
# from common import convert_to_sgml, post_process

SPECIAL_TOKENS = {'[SEP]', '[CLS]', '[PAD]', '[UNK]', '[MASK]'}


# =====================================================================
# UPPDATERING 2 (ny): Allt mellan de här två linjerna är nytt och gör
# samma sak som predict.py, så att taggningen blir likadan:
#   - texten delas i ord, och varje ord får taggen från sin första subtoken
#   - långa meningar delas i bitar om högst 60 ord (max 128 subtokens)
#   - datum och personnummer taggas dessutom med reguljära uttryck
# =====================================================================

CHUNK = 60  # långa meningar delas i bitar så de ryms i 128 subtokens
TOKEN_RE = re.compile(r"\d{6}\+\d{4}(?!\d)|\w+(?:[-'’]\w+)*|[^\w\s]")

# Datum som 2020-07-30 och 20200730. Personnummer matchar inte, eftersom
# hela ordet måste vara ett datum.
import re

DATE_RE = re.compile(
    r'(?<!\d)'                     # ingen siffra före
    r'(?:19|20)\d\d'               # år
    r'[- ]?'                       # bindestreck, mellanslag eller inget
    r'(?:0[1-9]|1[0-2])'           # månad
    r'[- ]?'
    r'(?:0[1-9]|[12]\d|3[01])'     # dag
    r'(?!\d)'                      # ingen siffra efter
)


# UPPDATERING 9: personnummerregeln är ersatt av PNR_RE längre ned, som
# klarar fler varianter.
# PNR_RE = re.compile(
#     r'(19|20)?\d\d(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01]|6[1-9]|[78]\d|9[01])[-+]?\d{4}'
# )


# =====================================================================
# UPPDATERING 9 (ny): Regler för telefonnummer, e-postadresser och fler
# varianter av personnummer.
#
# Reglerna körs nu på originaltexten och inte på enskilda ord, eftersom
# t.ex. 08-10 39 04 blir tre ord och anna.berg@firma.se blir sju ord med
# TOKEN_RE. Varje träff taggas sedan som en entitet över alla ord den
# täcker (B-/I-/E-/S- beroende på modellens taggschema).
#
# Om två regler träffar samma text vinner den som kommer först:
#   e-post, personnummer, datum, telefonnummer
# Då blir t.ex. 050101-1234 ett personnummer och inte telefonnummer 0501-01 1234.
# =====================================================================

# UPPDATERING 14: alla sorters mellanslag (även smala och hårda), men aldrig radbrytning
# SP = r'[ \t\u00a0]'   # mellanslag, tabb eller hårt mellanslag (aldrig radbrytning)
SP = r'[^\S\r\n]'
DASH = r'[-–]'        # bindestreck eller tankstreck

# Gränser så att en träff inte börjar eller slutar mitt i ett ord eller tal.
# "Ord" följer TOKEN_RE, där t.ex. 04-tal och abc-08 är ett ord.
START = r"(?<![\w+])(?<!\w[-'’–])(?<!\d[.,:/])"
END = r"(?!\w)(?![-'’–]\w)(?![.,:/]\d)"

# Datum, samma format som DATE_RE men med gränser så att regeln kan köras på texten
DATE_SPAN_RE = re.compile(START + '(?:' + DATE_RE.pattern + ')' + END)

# UPPDATERING 12, 13 och 14: datum med månadsnamn. Klarar bl.a.
#   Dagen först:   20 juli 2029   5 juli   5:e juli   1:a maj   18e sept
#                  20 jul. 2029   18 Sept   20–22 juli 2029   5 maj -45
#                  5 maj '45   18-sep   18-sep-29   18 March 2029
#   Månaden först: sept 18   Sept. 18   sept.18   sept 18, 2029   sept 18–19
#                  juli 5:e   sept -18   sept '18   sep-18   Sept 2029
#                  juli 2029   September 18th   May 5
# Månadsnamn och förkortningar matchar oavsett stor eller liten bokstav.
# Skyddsregler mot felträffar:
#   - "5 Jan Svensson": en förkortning med stor bokstav följd av ett ord med
#     stor bokstav räknas inte som datum när dagen står först
#   - "i juli 2 veckor", "Maj 45 år": ingen träff när ett mått eller antal följer
#     (listan NOT_AMOUNT)
# "Den", veckodagar och klockslag tas inte med.
DAY = r'(?:0?[1-9]|[12]\d|3[01])(?::?[ae]|st|nd|rd|th)?'   # 5, 05, 5:e, 1:a, 18e, 18th
YEAR = r'(?:1[89]\d\d|20\d\d)'
MONTH_FULL = (r'januari|februari|mars|april|maj|juni|juli|augusti|september'
              r'|oktober|november|december'
              r'|january|february|march|may|june|july|august|october')  # engelska
MONTH_ABBR = r'jan|febr?|mar|apr|jun|jul|aug|sept?|okt|oct|nov|dec'
# Dagen först (20 juli, 18 Sept)
MONTH = (r'(?:(?i:' + MONTH_FULL + r')'
         r'|(?:' + MONTH_ABBR + r')(?!\w)'                                  # jan
         r'|(?i:' + MONTH_ABBR + r')(?!\w)(?!' + SP + r'+[A-ZÅÄÖ])'         # Jan, men inte Jan Svensson
         r')(?:\.(?=' + SP + r'+' + YEAR + r'))?(?!\w)')
# Månaden först (sept 18, sept.18, sep-18)
MONTH_FIRST = (r'(?i:(?:' + MONTH_FULL + r')(?=[-\s])'
               r'|(?:' + MONTH_ABBR + r')(?=[-.\s])\.?)'
               r'(?:' + SP + r'+|-|(?<=\.))')
# "i juli 2 veckor" och "Maj 45 år" ska inte bli datum
NOT_AMOUNT = (r'(?!' + SP + r'*(?:%|(?i:veckor?|dagar?|dygn|gånger?|ggr|st|år|månader?'
              r'|timmar?|tim|min|minuter|kg|mg|g|km|m|cm|procent|personer|pers|barn|kr)(?!\w)))')
DATE_TEXT_RE = re.compile(
    START
    + r'(?:'
    # --- dagen först ---
    + DAY + r'(?:' + SP + r'*[-–]' + SP + r'*' + DAY + r')?'          # 20 eller 20–22
    + r'(?:' + SP + r'+|-)' + MONTH                                     # juli, -sep
    + r'(?:' + SP + r'+' + YEAR + r'|' + SP + r"+[-'’]\d\d"            # 2029, -45, '45
    + r'|-(?:' + YEAR + r'|\d\d))?'                                     # 18-sep-2029, 18-sep-29
    # --- månaden först ---
    + r'|' + MONTH_FIRST                                                # sept
    + r'(?:' + YEAR                                                     # sept 2029
    + r'|' + DAY + r'(?:' + SP + r'*[-–]' + SP + r'*' + DAY + r')?'    # sept 18, sept 18–19
    + r'(?:,?' + SP + r'+' + YEAR + r')?'                               # sept 18, 2029
    + r"|\d\d|[-'’]\d\d)"                                               # sept 45, sept -18
    + NOT_AMOUNT
    + r')'
    + END
)

# --- Personnummer och samordningsnummer ---------------------------------
# Klarar bl.a.
#   800101-1234   800101+1234 (100 år eller äldre)   8001011234
#   19800101-1234 198001011234  19800101+1234
#   800101 1234   800101 - 1234   800101–1234 (tankstreck)
#   samordningsnummer med dag 61–91, t.ex. 800161-1234
#   reservnummer med bokstav, t.ex. 19800101-T123
#   maskerade nummer, t.ex. 800101-XXXX och 19800101-****
# Utan bindestreck/plustecken (8001011234, 800101 1234, 198001011234) krävs
# att kontrollsiffran stämmer, annars blir det för många felträffar på
# ordernummer, tidsstämplar o.d.
PNR_RE = re.compile(
    START
    + r'(?P<cent>18|19|20)?'
    + r'(?P<date>\d\d(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01]|6[1-9]|[78]\d|9[01]))'
    + r'(?P<sep>' + SP + r'*[-+–]' + SP + r'*|' + SP + r')?'
    + r'(?P<serial>\d{4}|[A-ZÅÄÖ]\d{3}|[Xx]{4}|\*{4})'
    + r'(?![\w*])(?![-+–]\d)(?![.,:/]\d)'
)

# Ord före ett tal som tyder på att det är ett telefonnummer, t.ex. "Tel:", "mobil", "ring"
PHONE_CONTEXT_RE = re.compile(
    r'\b(?:tel|tfn|telefon|mobil|mob|sms|fax|växel|ring)\w*[^\n\d]{0,20}$', re.IGNORECASE)

# --- Telefonnummer -----------------------------------------------------
# Riktnummer är 08 eller 0 + 2–3 siffror (031, 0171, 070, 010, 020, 0771 ...).
# Abonnentnumret börjar aldrig med 0 och har minst PHONE_MIN_SUB siffror.
# Klarar bl.a.
#   08-10 39 04   08 - 10 39 04   08–10 39 04   08/10 39 04   (08) 10 39 04
#   08-103904     08 10 39 04     010-123 45 67  031-12 34 56  0171-123 45
#   070-123 45 67 0701-23 45 67   0701234567     020-12 34 56  0771-123 456
#   +46 8 10 39 04   +46 (0)8-10 39 04   +46-8-10 39 04   0046 8 10 39 04
#   +46 70 123 45 67 +46701234567    +46 08-10 39 04 (felaktig men vanlig)
PHONE_MIN_SUB = 5      # minsta antal siffror efter riktnumret
PHONE_MAX_DIGITS = 10  # högsta antal siffror inklusive den inledande nollan

PHONE_RE = re.compile(
    START
    + r'(?:'
    + r'(?:\+|00)' + SP + r'?46'                       # +46 eller 0046
    + r'(?:[ \t\u00a0-]*\(0\))?'                        # +46 (0)8
    + r'[ \t\u00a0-]*0?'                                # +46 8, +46-8, +46 08
    + r'(?P<iarea>8|[1-79]\d{1,2})'
    + r'|\((?P<parea>0(?:8|[1-79]\d{1,2}))\)'           # (08), (031)
    + r'|(?P<area>0(?:8|[1-79]\d{1,2}))'                # 08, 031, 0171, 070, 010
    + r')'
    + r'(?P<sep>' + SP + r'*[-–/]' + SP + r'*|' + SP + r'+)?'   # 08-  08 -  08/  08
    + r'(?P<sub>[1-9]\d{1,7}(?:[ \t\u00a0-]\d{2,4}){0,3})'      # 10 39 04, 123 45 67
    + END
)

# --- E-postadresser ----------------------------------------------------
# anna.svensson@firma.se, Åsa.Öberg@region.skane.se, anna+nyhetsbrev@gmail.com,
# o'brien@firma.co.uk och omskrivna adresser som anna(at)firma.se,
# anna [at] firma.se och anna(snabel-a)firma.se
EMAIL_RE = re.compile(
    r"(?<![\w.%+'’-])"
    r"[\w%+'’-]+(?:\.[\w%+'’-]+)*"                               # namnet före @
    + r'(?:@|' + SP + r'?[(\[{]' + SP + r'?(?:at|snabel-?a)' + SP + r'?[)\]}]' + SP + r'?)'
    + r'[\w-]+(?:\.[\w-]+)*\.[^\W\d_]{2,}'                         # firma.se, mail.region.se
    + r'(?![\w-])(?!\.\w)',
    re.IGNORECASE
)


def luhn_ok(digits):
    """Kontrollsiffran i ett personnummer (10 siffror, ÅÅMMDDNNNK)."""
    total = 0
    for i, ch in enumerate(digits):
        d = int(ch) * (2 if i % 2 == 0 else 1)
        total += d - 9 if d > 9 else d
    return total % 10 == 0


def find_dates(text):
    # UPPDATERING 12: även datum med månadsnamn (DATE_TEXT_RE)
    # return [m.span() for m in DATE_SPAN_RE.finditer(text)]
    spans = sorted([m.span() for m in DATE_SPAN_RE.finditer(text)]
                   + [m.span() for m in DATE_TEXT_RE.finditer(text)])
    result = []
    for s, e in spans:
        if not result or s >= result[-1][1]:
            result.append((s, e))
    return result


def find_emails(text):
    return [m.span() for m in EMAIL_RE.finditer(text)]


def find_pnr(text):
    spans = []
    for m in PNR_RE.finditer(text):
        sep = (m.group('sep') or '').strip()
        serial = m.group('serial')
        if not sep:  # inget bindestreck eller plustecken
            if not serial.isdigit() or not luhn_ok(m.group('date') + serial):
                continue
            # 0701234567 kan vara både ett mobilnummer och ett personnummer
            if (not m.group('cent') and m.group('date')[0] == '0'
                    and PHONE_CONTEXT_RE.search(text[max(0, m.start() - 40):m.start()])):
                continue
        spans.append(m.span())
    return spans


def find_phones(text):
    spans = []
    for m in PHONE_RE.finditer(text):
        area = m.group('iarea') or m.group('parea') or m.group('area')
        n_area = len(area.lstrip('0')) + 1  # siffror i riktnumret med inledande 0
        sub = m.group('sub')
        # 0830-1000 är en tid och inte 08-30 10 00: utan skiljetecken efter
        # riktnumret ska det inte heller finnas bindestreck i numret
        if not m.group('sep') and '-' in sub:
            continue
        # Är numret för långt tas sista sifferguppen bort, så att
        # "070-123 45 67 12 st" blir 070-123 45 67
        while True:
            n_sub = sum(c.isdigit() for c in sub)
            if n_area + n_sub <= PHONE_MAX_DIGITS:
                if n_sub >= PHONE_MIN_SUB:
                    spans.append((m.start(), m.start('sub') + len(sub)))
                break
            shorter = re.sub(r'[ \t\u00a0-]+\d+$', '', sub)
            if shorter == sub:
                break
            sub = shorter
    return spans


def find_type(tag_list, wanted, keywords, exact, fallback=None):
    """Tar reda på vilken taggtyp en regel ska sätta, t.ex. 'Date_Part'.
    UPPDATERING 9: ersätter find_label och returnerar typen utan B-/S-."""
    types = sorted({t.split('-', 1)[1] if '-' in t else t for t in tag_list if t != 'O'})
    if wanted != 'auto':
        return wanted
    cands = [t for t in types if any(k in t.lower() for k in keywords)]
    if not cands:
        if fallback is None:
            print(f'Hittade ingen passande tagg bland {types}. Regeln är avstängd.')
        else:  # UPPDATERING 14: säger till när reservnamnet används
            print(f'Hittade ingen passande tagg bland {types}, använder {fallback}.')
        return fallback
    ex = [t for t in cands if t.lower() in exact]
    etype = (ex or cands)[0]
    if len(cands) > 1:
        print(f'Flera möjliga taggar {cands}, använder {etype}.')
    return etype


def tag_scheme(tag_list):
    """BIOES, BIO eller taggar utan prefix (samma test som förut i find_label)."""
    if any(t.startswith('S-') for t in tag_list):
        return 'BIOES'
    if any(t.startswith('B-') for t in tag_list):
        return 'BIO'
    return 'IO'


def span_tags(etype, n, scheme):
    """Taggar för en entitet som består av n ord."""
    if scheme == 'BIOES':
        if n == 1:
            return ['S-' + etype]
        return ['B-' + etype] + ['I-' + etype] * (n - 2) + ['E-' + etype]
    if scheme == 'BIO':
        return ['B-' + etype] + ['I-' + etype] * (n - 1)
    return [etype] * n


def build_word_index(per_text):
    """För varje text: ordens startpositioner, och var varje ord finns i all_tags."""
    index, k = [], 0
    for sents in per_text:
        starts, words = [], []
        for si, sent in enumerate(sents):
            for wi, (_, s, e) in enumerate(sent):
                starts.append(s)
                words.append((s, e, k + si, wi))
        index.append((starts, words))
        k += len(sents)
    return index


def apply_span_rule(texts, index, all_tags, finder, etype, scheme, claimed):
    """Taggar alla ord som en regelträff täcker. Ersätter apply_rule.
    claimed håller reda på text som en tidigare regel redan har tagit.
    Returnerar antal träffar."""
    n = 0
    for ti, text in enumerate(texts):
        starts, words = index[ti]
        mask = claimed[ti]
        for s, e in finder(text):
            if mask.find(1, s, e) != -1:
                continue
            i = bisect.bisect_right(starts, s) - 1
            if i < 0 or words[i][1] <= s:
                i += 1
            groups = {}
            while i < len(words) and words[i][0] < e:
                groups.setdefault(words[i][2], []).append(words[i][3])
                i += 1
            if not groups:
                continue
            mask[s:e] = b'\x01' * (e - s)
            n += 1
            for si, wis in groups.items():
                tags = all_tags[si]
                for wi, tag in zip(wis, span_tags(etype, len(wis), scheme)):
                    tags[wi] = tag
                # Om modellen fortsatte entiteten efter träffen börjar den nu om,
                # så att den inte slås ihop med träffen
                nxt = wis[-1] + 1
                if nxt < len(tags):
                    if tags[nxt] == 'I-' + etype:
                        tags[nxt] = 'B-' + etype
                    elif tags[nxt] == 'E-' + etype:
                        tags[nxt] = 'S-' + etype
    return n

# =====================================================================
# Slut på UPPDATERING 9
# =====================================================================


def is_sentence_end(text, i):
    """En punkt avslutar bara en mening om den följs av radbrytning, eller av
    mellanslag och stor bokstav. Då delas inte 15.03.2024, kl. 14.30 eller t.ex."""
    rest = text[i:]
    if not rest.strip():
        return True
    m = re.match(r'(\s+)(\S)', rest)
    if not m:
        return False
    return '\n' in m.group(1) or m.group(2).isupper()


def split_text(text):
    """Delar texten i meningar. Varje ord sparas med sin position i texten,
    så att taggarna kan sättas in i originaltexten efteråt."""
    sentences, cur, prev_end = [], [], 0
    for m in TOKEN_RE.finditer(text):
        if cur and re.search(r'\n\s*\n', text[prev_end:m.start()]):
            sentences.append(cur)
            cur = []
        cur.append((m.group(), m.start(), m.end()))
        prev_end = m.end()
        if m.group() in ('.', '!', '?') and is_sentence_end(text, m.end()):
            sentences.append(cur)
            cur = []
    if cur:
        sentences.append(cur)
    return sentences


def load_labels(model_dir, model):
    """Etikettnamn i samma ordning som vid träningen."""
    path = os.path.join(model_dir, 'unique_tags.json')
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            id2tag = dict(enumerate(json.load(f)))
    else:
        id2tag = {int(i): t for i, t in model.config.id2label.items()}
        if all(t.startswith('LABEL_') for t in id2tag.values()):
            raise SystemExit(f'Hittar inga etikettnamn: {path} saknas och '
                             'config.json innehåller bara LABEL_0, LABEL_1, ...')
    if len(id2tag) != model.config.num_labels:
        raise SystemExit(f'Etikettlistan har {len(id2tag)} etiketter men modellen '
                         f'har {model.config.num_labels}. Fel unique_tags.json?')
    return id2tag


def predict(chunks, tokenizer, model, id2tag, device, batch_size=16):
    """Returnerar en lista med taggar per ord för varje bit."""
    results = []
    for i in tqdm(range(0, len(chunks), batch_size), desc='Taggar', unit='batch'):
        batch = chunks[i:i + batch_size]
        enc = tokenizer(batch, is_split_into_words=True, padding=True,
                        truncation=True, max_length=128, return_tensors='pt')
        inputs = {k: v.to(device) for k, v in enc.items()}
        with torch.no_grad():
            preds = model(**inputs).logits.argmax(-1).tolist()
        for b, words in enumerate(batch):
            tags = ['O'] * len(words)
            seen = set()
            for pos, wid in enumerate(enc.word_ids(b)):
                if wid is not None and wid not in seen:   # första subtoken per ord
                    seen.add(wid)
                    tags[wid] = id2tag[preds[b][pos]]
            results.append(tags)
    return results


# UPPDATERING 9: find_label och apply_rule är ersatta av find_type,
# tag_scheme och apply_span_rule ovan, som klarar träffar över flera ord.


def entity_spans(tokens):
    """tokens: [(start, end, tagg), ...] -> [(typ, start, end), ...]
    Fungerar med BIO, BIOES och taggar utan prefix."""
    spans, cur = [], None
    for start, end, tag in tokens:
        if tag == 'O':
            prefix, etype = 'O', None
        elif '-' in tag:
            prefix, etype = tag.split('-', 1)
        else:
            prefix, etype = 'I', tag
        if cur and (tag == 'O' or prefix in ('B', 'S') or etype != cur[0]):
            spans.append(tuple(cur))
            cur = None
        if tag != 'O':
            if cur is None:
                cur = [etype, start, end]
            else:
                cur[2] = end
            if prefix in ('E', 'S'):
                spans.append(tuple(cur))
                cur = None
    if cur:
        spans.append(tuple(cur))
    return spans


def esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def to_sgml(text, sentences, all_tags):
    spans = []
    for sent, tags in zip(sentences, all_tags):
        spans += entity_spans([(s, e, t) for (_, s, e), t in zip(sent, tags)])
    out, pos = [], 0
    for etype, s, e in spans:
        out.append(esc(text[pos:s]))
        out.append(f'<{etype}>{esc(text[s:e])}</{etype}>')
        pos = e
    out.append(esc(text[pos:]))
    return ''.join(out)


# UPPDATERING 10: nya parametrar phone_tag och email_tag
def tag_texts(texts, tokenizer, model, id2tag, device,
              date_tag='auto', pnr_tag='auto', batch_size=16,
              phone_tag='auto', email_tag='auto'):
    """Taggar en lista med texter och returnerar SGML för varje text."""
    per_text = [split_text(t) for t in texts]
    sentences = [s for sents in per_text for s in sents]

    # Dela långa meningar i bitar, tagga, och sätt ihop igen
    chunks, owner = [], []
    for si, sent in enumerate(sentences):
        words = [w for w, _, _ in sent]
        for j in range(0, len(words), CHUNK):
            chunks.append(words[j:j + CHUNK])
            owner.append(si)
    chunk_tags = predict(chunks, tokenizer, model, id2tag, device, batch_size)
    all_tags = [[] for _ in sentences]
    for si, tags in zip(owner, chunk_tags):
        all_tags[si].extend(tags)

    # UPPDATERING 10: reglerna körs på originaltexten, i prioritetsordning.
    # (namn, inställning, sökfunktion, nyckelord, exakta namn, reservnamn)
    # Reservnamnet används om modellen saknar en passande tagg; None stänger av regeln.
    rules = [
        ('E-post', email_tag, find_emails,
         ('mail', 'epost', 'e-post', 'e_post'),
         ('email', 'e-mail', 'e_mail', 'mail', 'epost', 'e-post', 'e_post'), 'Epost'),
        ('Personnummer', pnr_tag, find_pnr,
         ('pnr', 'person_n', 'personn', 'ssn'),
         ('pnr', 'personnummer'), 'Personnummer'),
        # UPPDATERING 14: reservnamn 'Datum', så att regeln inte stängs av
        # om modellen saknar en datumtagg
        # ('Datum', date_tag, find_dates,
        #  ('dat',), ('date', 'datum'), None),
        ('Datum', date_tag, find_dates,
         ('dat',), ('date', 'datum'), 'Datum'),
        ('Telefonnummer', phone_tag, find_phones,
         ('phone', 'telefon', 'tfn', 'tel'),
         ('phone', 'phone_number', 'telefon', 'telefonnummer', 'tel', 'tfn'), 'Telefonnummer'),
    ]
    tag_list = list(id2tag.values())
    scheme = tag_scheme(tag_list)
    index = build_word_index(per_text)
    claimed = [bytearray(len(t)) for t in texts]
    for name, wanted, finder, keywords, exact, fallback in rules:
        if wanted == 'none':
            continue
        etype = find_type(tag_list, wanted, keywords, exact, fallback)
        if etype is None:
            continue
        n = apply_span_rule(texts, index, all_tags, finder, etype, scheme, claimed)
        print(f'{name}regler: {n} träffar taggade som {etype}')

    # SGML för varje text
    result, k = [], 0
    for text, sents in zip(texts, per_text):
        result.append(to_sgml(text, sents, all_tags[k:k + len(sents)]))
        k += len(sents)
    return result

# =====================================================================
# Slut på UPPDATERING 2
# =====================================================================


def generate_sentences(file_location, length=None):
    sentencizer = Swedish()
    sentencizer.add_pipe('sentencizer')

    length = length or sum(1 for _ in open(file_location, 'r', encoding='utf-8'))

    for line in tqdm(open(file_location, 'r', encoding='utf-8'), total=length):
        sentences = list(sentencizer(line.strip()).sents)
        for sentence in sentences:
            yield str(sentence).strip()


def generate_lines(file_location, length=None):
    length = length or sum(1 for _ in open(file_location, 'r', encoding='utf-8'))

    for line in tqdm(open(file_location, 'r', encoding='utf-8'), total=length):
        yield line.strip()


# UPPDATERING 3: nya parametrar tokenizer_location, date_tag, pnr_tag och batch_size
# UPPDATERING 11: nya parametrar phone_tag och email_tag
# def main(model_location, file_location, out_location, total_lines, sentencize):
# UPPDATERING 15: ny parameter text
def main(model_location, file_location, out_location, total_lines, sentencize,
         tokenizer_location, date_tag, pnr_tag, batch_size,
         phone_tag='auto', email_tag='auto', text=None):
    # UPPDATERING 4: i stället för pipelinen laddas tokeniserare, modell och
    # etikettnamn var för sig, precis som i predict.py.
    #   - tokeniseraren kommer från grundmodellen och gör inte om texten till gemener
    #   - etikettnamnen läses från unique_tags.json i modellmappen
    # ner = pipeline('ner', model=model_location, ignore_labels=[], aggregation_strategy='simple')

    if torch.cuda.is_available():
        device = torch.device('cuda:0')
    elif torch.backends.mps.is_available():
        device = torch.device('mps')
    else:
        device = torch.device('cpu')
# tar bort varningar
    tokenizer = BertTokenizerFast.from_pretrained(tokenizer_location, do_lower_case=False,clean_up_tokenization_spaces=False)
#    tokenizer = BertTokenizerFast.from_pretrained(tokenizer_location, do_lower_case=False)
    model = BertForTokenClassification.from_pretrained(model_location).to(device).eval()
    id2tag = load_labels(model_location, model)

    # UPPDATERING 15 (ny): med --text taggas bara den texten, och resultatet
    # skrivs ut i terminalen i stället för till en fil
    if text is not None:
        sgml_texts = tag_texts([text], tokenizer, model, id2tag, device,
                               date_tag, pnr_tag, batch_size, phone_tag, email_tag)
        print(sgml_texts[0])
        return

    if sentencize:
        data = generate_sentences(file_location, total_lines)
    else:
        data = generate_lines(file_location, total_lines)

    # UPPDATERING 6: raderna taggas inte längre en och en med pipelinen.
    # Utan --sentencize taggas hela filen som en text, precis som predict.py,
    # så att en mening kan fortsätta över en radbrytning.
    # Med --sentencize taggas varje mening för sig och skrivs på en egen rad.
    # Utfilen skrivs nu som UTF-8.
    # with open(out_location, 'w') as f:
    #     for line in data:
    #         classification = ner(line)
    #         post_processed = post_process(classification)
    #         sgml = convert_to_sgml(post_processed, line)
    #         f.write(sgml + '\n')
    lines = list(data)
    if sentencize:
        texts = lines
    else:
        texts = ['\n'.join(lines)]
    sgml_texts = tag_texts(texts, tokenizer, model, id2tag, device,
                           date_tag, pnr_tag, batch_size, phone_tag, email_tag)

    with open(out_location, 'w', encoding='utf-8') as f:
        for sgml in sgml_texts:
            f.write(sgml + '\n')


if __name__ == '__main__':
    if torch.cuda.is_available():
        print('Using cuda device #0...')
        torch.cuda.set_device(0)

    parser = argparse.ArgumentParser()
    # UPPDATERING 14: --model och --input behövs inte med --test_rules
    # parser.add_argument('--model', dest='model_location', type=str, required=True)
    # parser.add_argument('--input', dest='file_location', type=str, required=True)
    parser.add_argument('--model', dest='model_location', type=str)
    parser.add_argument('--input', dest='file_location', type=str)
    parser.add_argument('--test_rules', dest='test_rules', type=str,
                        help='Visar vad reglerna hittar i en text, utan modell. '
                             'T.ex. --test_rules "Hon kom sept 18."')
    # UPPDATERING 15 (ny): tagga en textsträng direkt med modellen
    parser.add_argument('--text', dest='text', type=str,
                        help='Taggar en text med modellen och skriver ut resultatet, '
                             'utan in- och utfil. T.ex. --text "Anna ringde 070-123 45 67."')
    parser.add_argument('--output', dest='output_location', type=str, required=False)
    # UPPDATERING 7: --lines är ett antal rader och ska vara ett heltal.
    # parser.add_argument('--lines', dest='total_lines', type=str, required=False)
    parser.add_argument('--lines', dest='total_lines', type=int, required=False)
    # UPPDATERING 7: type=bool gjorde att "--sentencize False" blev True.
    # Nu slås det bara på när flaggan finns med: --sentencize
    # parser.add_argument('--sentencize', dest='sentencize', type=bool, required=False, default=False)
    parser.add_argument('--sentencize', dest='sentencize', action='store_true')
    # UPPDATERING 7 (ny): tokeniserare, regler och batchstorlek, samma som i predict.py
    # UPPDATERING 15: utan --tokenizer används tokeniseraren i modellmappen
    # parser.add_argument('--tokenizer', dest='tokenizer_location', type=str,
    #                     default='model',
    #                     help='Grundmodellens tokeniserare (samma som vid träningen)')
    parser.add_argument('--tokenizer', dest='tokenizer_location', type=str,
                        default=None,
                        help='Grundmodellens tokeniserare (samma som vid träningen). '
                             'Utan --tokenizer används den i modellmappen (--model)')
    parser.add_argument('--date_tag', dest='date_tag', default='auto',
                        help="Taggtyp för datumregeln. 'auto' gissar, 'none' stänger av")
    parser.add_argument('--pnr_tag', dest='pnr_tag', default='auto',
                        help="Taggtyp för personnummerregeln. 'auto' gissar, 'none' stänger av")
    # UPPDATERING 11 (ny): regler för telefonnummer och e-post
    parser.add_argument('--phone_tag', dest='phone_tag', default='auto',
                        help="Taggtyp för telefonnummerregeln. 'auto' gissar, 'none' stänger av")
    parser.add_argument('--email_tag', dest='email_tag', default='auto',
                        help="Taggtyp för e-postregeln. 'auto' gissar, 'none' stänger av")
    parser.add_argument('--batch_size', dest='batch_size', type=int, default=16)

    args = parser.parse_args()

    # UPPDATERING 14 (ny): testa reglerna utan att ladda modellen
    if args.test_rules is not None:
        for name, finder in [('E-post', find_emails), ('Personnummer', find_pnr),
                             ('Datum', find_dates), ('Telefonnummer', find_phones)]:
            for s, e in finder(args.test_rules):
                print(f'{name}: {args.test_rules[s:e]}')
        raise SystemExit
    # UPPDATERING 15: med --text behövs inte --input
    # if not args.model_location or not args.file_location:
    #     parser.error('--model och --input behövs')
    if not args.model_location:
        parser.error('--model behövs')
    if not args.file_location and args.text is None:
        parser.error('--input eller --text behövs')

    # output_location = args.output_location or args.file_location + '.out'
    output_location = args.output_location or (
        args.file_location + '.out' if args.file_location else None)

    # UPPDATERING 15: utan --tokenizer används tokeniseraren i modellmappen
    tokenizer_location = args.tokenizer_location or args.model_location

    with torch.no_grad():
        # UPPDATERING 8: skickar med de nya argumenten
        # UPPDATERING 11: även phone_tag och email_tag
        # main(args.model_location, args.file_location, output_location, args.total_lines, args.sentencize)
        # UPPDATERING 15: tokenizer_location och text
        main(args.model_location, args.file_location, output_location, args.total_lines, args.sentencize,
             tokenizer_location, args.date_tag, args.pnr_tag, args.batch_size,
             args.phone_tag, args.email_tag, args.text)