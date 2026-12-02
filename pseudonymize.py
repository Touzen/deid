from dateutil.parser import parse
import datetime as dt
import re
import os
import random
import unicodedata  # UPPDATERING 7 (ny): för att göra namn till a–z i e-postadresser

base_dir = os.path.dirname(__file__) + '/'

d = {
    'Y': r'(20|1[0-9])[0-9]{2}',  # OBS! 1000-talet och framåt
    'y': r'([0-9]{2})',
    'M': r'(0[0-9]|1[0-2])',
    'm': r'(0?[0-9]|1[0-2])',
    'D': r'([0-2][0-9]|3[0-1])',
    'd': r'([0-2]?[0-9]|3[0-1])',
}

date_expressions = {
    '%Y%m%d': d['Y'] + d['M'] + d['D'],
    '%y%m%d': d['y'] + d['M'] + d['D'],
    '%Y-%m-%d': d['Y'] + r' *- *' + d['M'] + r' *- *' + d['D'],
    '%y-%m-%d': d['y'] + r' *- *' + d['M'] + r' *- *' + d['D'],
    '%Y.%m.%d': d['Y'] + r'\.' + d['m'] + r'\.' + d['d'],
    '%y.%m.%d': d['y'] + r'\.' + d['m'] + r'\.' + d['d'],
    '%Y/%m %d': d['Y'] + r'/' + d['m'] + r' ' + d['d'],
    '%y/%m %d': d['y'] + r'/' + d['m'] + r' ' + d['d'],
    '%Y.%-m.%-D': d['Y'] + r'\.' + d['M'] + r'\.' + d['D'],
    '%y.%-m.%-D': d['y'] + r'\.' + d['M'] + r'\.' + d['D'],
    '%Y %-m %-D': d['Y'] + r' +' + d['M'] + r' +' + d['D'],
    '%y %-m %-D': d['y'] + r' +' + d['M'] + r' +' + d['D'],
    '%d%m%Y': d['d'] + d['m'] + d['Y'],
    '%d%m%y': d['d'] + d['m'] + d['y'],
    '%d-%m%--%Y': d['d'] + '-' + d['m'] + '-' + d['Y'],
    '%d-%m%--%y': d['d'] + '-' + d['m'] + '-' + d['y'],
    '%d.%m%.%Y': d['d'] + r'\.' + d['m'] + r'\.' + d['Y'],
    '%d.%m%.%y': d['d'] + r'\.' + d['m'] + r'\.' + d['y'],
    '%d/%m%--%Y': d['d'] + r'/' + d['m'] + r'-' + d['Y'],
    '%d/%m%--%y': d['d'] + r'/' + d['m'] + r'-' + d['y'],  # TODO: Verkar krångla
    '%d/%m%/%Y': d['d'] + r'/' + d['m'] + r'/' + d['Y'],
    '%d/%m%/%y': d['d'] + r'/' + d['m'] + r'/' + d['y'],
    '%d/%m% -%Y': d['d'] + r'/' + d['m'] + r' *-' + d['Y'],
    '%d/%m% -%y': d['d'] + r'/' + d['m'] + r' *-' + d['y'],
    '%Y?%-m?%-D': d['Y'] + r'.' + d['M'] + r'.' + d['D'],
    '%y?%-m?%-D': d['y'] + r'.' + d['M'] + r'.' + d['D'],

}

# =====================================================================
# UPPDATERING 3 (ny): datum hittas med mönstren nedan, flyttas day_diff dagar
# (samma för alla datum, alltid hela veckor) och skrivs tillbaka i samma
# format som originalet. Med seed 5 (-56 dagar) blir t.ex.
#   20 juli -> 25 maj         5 aug. -> 10 jun.          sept 18 -> jul 24
#   2020 07 30 -> 2020 06 04  2011/10/18 -> 2011/08/23   20111018 -> 20110823
#   1:a mars -> 5:e januari   20–22 juli 2029 -> 25–27 maj 2029
#   den 5 juli kl. 14 -> den 10 maj kl. 14
# date_expressions ovan används inte längre.
# =====================================================================

SV_FULL = ['januari', 'februari', 'mars', 'april', 'maj', 'juni', 'juli',
           'augusti', 'september', 'oktober', 'november', 'december']
EN_FULL = ['january', 'february', 'march', 'april', 'may', 'june', 'july',
           'august', 'september', 'october', 'november', 'december']
SV_ABBR = ['jan', 'feb', 'mar', 'apr', 'maj', 'jun', 'jul', 'aug', 'sep', 'okt', 'nov', 'dec']
EN_ABBR = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec']

# månadsord -> (månadsnummer, listan som det nya månadsnamnet ska tas från)
MONTH_WORDS = {}
for _words in (EN_ABBR, SV_ABBR, EN_FULL, SV_FULL):  # svenska vinner när orden är lika
    for _i, _w in enumerate(_words):
        MONTH_WORDS[_w] = (_i + 1, _words)
MONTH_WORDS['febr'] = (2, SV_ABBR)
MONTH_WORDS['sept'] = (9, SV_ABBR)

_MON = r'(?P<mon>' + '|'.join(sorted(MONTH_WORDS, key=len, reverse=True)) + r')\.?'
_SUF = r'(?::?[ae]|st|nd|rd|th)'                    # 5:e, 1:a, 18e, 18th
_DAY = r'(?P<d>\d{1,2})(?P<ds>' + _SUF + r')?'
_RANGE = r'(?:\s*[-–]\s*(?P<d2>\d{1,2})(?P<d2s>' + _SUF + r')?)?'   # 20–22 juli
_SEP = r'(?:\s*[-./–]\s*|\s+)'

# Prövas i tur och ordning. Det första mönstret som ger ett giltigt datum vinner.
DATE_PATTERNS = [re.compile(p, re.IGNORECASE) for p in [
    # --- med månadsnamn ---
    _DAY + _RANGE + r'(?:\s+|-)' + _MON
    + r"(?:(?:,?\s+|-)(?P<Y>\d{4})|(?:\s*[-'’]|\s+)(?P<y>\d{2}))?",   # 20 juli (2029), 5 maj -45, 18-sep-29
    _MON + r'-(?P<y>\d{2})',                                        # sep-18 (september 2018, som i Excel)
    _MON + r'(?:\s*|-)(?P<Y>\d{4})',                                # juli 2029
    _MON + r"\s*[-'’](?P<y>\d{2})",                                 # sept -18, sept '18
    _MON + r'\s*' + _DAY + _RANGE + r'(?:,?\s+(?P<Y>\d{4}))?',      # sept 18, Sept. 18, 2029
    _MON + r'\s+(?P<y>\d{2})',                                      # sept 45
    # --- bara siffror ---
    r'(?P<Y>\d{4})(?P<m>\d{2})(?P<d>\d{2})',                         # 20111018
    r'(?P<d>\d{2})(?P<m>\d{2})(?P<Y>\d{4})',                         # 18102011
    r'(?P<y>\d{2})(?P<m>\d{2})(?P<d>\d{2})',                         # 111018
    r'(?P<d>\d{2})(?P<m>\d{2})(?P<y>\d{2})',                         # 181011
    r'(?P<Y>\d{4})' + _SEP + r'(?P<m>\d{1,2})' + _SEP + r'(?P<d>\d{1,2})',   # 2011/10/18, 2020 07 30
    r'(?P<d>\d{1,2})' + _SEP + r'(?P<m>\d{1,2})' + _SEP + r'(?P<Y>\d{4})',   # 18/10/2011, 18.10.2011
    r'(?P<d>\d{1,2})\s*[./]\s*(?P<m>\d{1,2})' + _SEP + r'(?P<y>\d{2})',     # 18/10-11, 18.10.11
    r'(?P<y>\d{2})' + _SEP + r'(?P<m>\d{1,2})' + _SEP + r'(?P<d>\d{1,2})',   # 11-10-18
    r'(?P<d>\d{1,2})' + _SEP + r'(?P<m>\d{1,2})' + _SEP + r'(?P<y>\d{2})',   # 18-10-11
    r'(?P<Y>\d{4})\s*[-./]\s*(?P<m>\d{1,2})',                        # 2011-10
    r'(?P<m>\d{1,2})\s*[-./]\s*(?P<Y>\d{4})',                        # 10/2011
    r'(?P<d>\d{1,2})\s*[./]\s*(?P<m>\d{1,2})',                       # 18/10, 18.10
]]


# Samma mönster, men de får stå mitt i en text (t.ex. "den 5 juli kl. 14")
DATE_SEARCH = [re.compile(r'(?<!\w)(?:' + p.pattern + r')(?!\w)', re.IGNORECASE)
               for p in DATE_PATTERNS]


def _date_from_match(m):
    """Returnerar (startdatum, slutdatum eller None) för en träff, eller None
    om träffen inte är ett giltigt datum."""
    g = m.groupdict()
    if g.get('Y'):
        year = int(g['Y'])
        if not 1800 <= year <= 2099:
            return None
    elif g.get('y'):
        yy = int(g['y'])
        year = yy + (2000 if yy <= dt.date.today().year % 100 else 1900)
    else:
        year = 2020  # inget år: skottår, så att 29 februari fungerar
    month = int(g['m']) if g.get('m') else MONTH_WORDS[g['mon'].lower()][0]
    try:
        start = dt.date(year, month, int(g['d']) if g.get('d') else 15)  # utan dag: mitten av månaden
        end = None
        if g.get('d2'):
            if int(g['d2']) <= start.day:
                return None
            end = dt.date(year, month, int(g['d2']))
    except ValueError:  # t.ex. 31 februari eller månad 13
        return None
    return start, end


def find_dates(text):
    """Alla datum i texten som [(träff, startdatum, slutdatum eller None), ...].
    Längsta träffen vinner, och vid lika långa träffar mönstret som står först."""
    cands = []
    for prio, pattern in enumerate(DATE_SEARCH):
        for m in pattern.finditer(text):
            dates = _date_from_match(m)
            if dates:
                cands.append((m.start() - m.end(), prio, m.start(), m, dates))
    found, taken = [], []
    for _, _, _, m, (start, end) in sorted(cands, key=lambda c: c[:3]):
        if all(m.end() <= s or e <= m.start() for s, e in taken):
            taken.append(m.span())
            found.append((m, start, end))
    return found


def month_word(month, orig, english=False):
    """Månadsnamn i samma stil som orig: svenska/engelska, helt/förkortat, versaler."""
    words = MONTH_WORDS[orig.lower()][1]
    if english:  # September 18th -> July 24th, inte Juli 24th
        words = EN_FULL if words in (SV_FULL, EN_FULL) else EN_ABBR
    word = words[month - 1]
    if orig.lower() in ('sept', 'febr') and month in (2, 9):
        word = {2: 'febr', 9: 'sept'}[month]
    if orig.isupper() and len(orig) > 1:
        return word.upper()
    if orig[0].isupper():
        return word.capitalize()
    return word


def ordinal(day, orig):
    """Ordningsändelse i samma stil som orig: 1:a, 3:e, 21a, 18th ..."""
    if not orig:
        return ''
    if orig.lower() in ('st', 'nd', 'rd', 'th'):
        suf = 'th' if 11 <= day <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(day % 10, 'th')
    else:
        suf = ('a' if day % 10 in (1, 2) and day not in (11, 12) else 'e')
        suf = (':' if orig.startswith(':') else '') + suf
    return suf.upper() if orig.isupper() else suf


def render_date(full_text, m, new, new2):
    """Byter datumet som träffen m hittade i full_text mot new (och new2 för intervall),
    i samma format som originalet."""
    g = m.groupdict()
    last = new2 or new
    numbers = [g[k] for k in ('m', 'd') if g.get(k)]
    year_key = 'Y' if g.get('Y') else 'y' if g.get('y') else None
    if any(n.startswith('0') for n in numbers) or m.group().isdigit():
        zero = True                                   # 05.07.2020, 20111018
    elif any(len(n) == 1 for n in numbers):
        zero = False                                  # 5/7 2020, 2020-7-5
    else:                                             # 2011/10/18 -> 2011/08/23
        zero = bool(g.get('m') and year_key and m.start(year_key) < m.start('m'))

    def num(value):
        return f'{value:02d}' if zero else str(value)

    month_first = bool(g.get('mon') and g.get('d') and m.start('mon') < m.start('d'))
    english = (g.get('ds') or '').lower() in ('st', 'nd', 'rd', 'th')
    crosses = new2 is not None and (new2.month, new2.year) != (new.month, new.year)
    parts = []  # (start, slut, ny text)
    if g.get('Y'):
        parts.append((m.start('Y'), m.end('Y'), f'{last.year:04d}'))
    if g.get('y'):
        parts.append((m.start('y'), m.end('y'), f'{last.year % 100:02d}'))
    if g.get('m'):
        parts.append((m.start('m'), m.end('m'), num(new.month)))
    if g.get('mon'):
        parts.append((m.start('mon'), m.end('mon'),
                      month_word(new2.month if crosses and not month_first else new.month, g['mon'], english)))
    if g.get('d'):
        text = num(new.day) + ordinal(new.day, g.get('ds'))
        if crosses and not month_first:               # 20–22 juli -> 29 juni–1 juli
            text += ' ' + month_word(new.month, g['mon'], english)
            if year_key and new.year != new2.year:
                text += ' ' + (str(new.year) if year_key == 'Y' else f'{new.year % 100:02d}')
        parts.append((m.start('d'), m.end('ds') if g.get('ds') else m.end('d'), text))
    if g.get('d2'):
        text = num(new2.day) + ordinal(new2.day, g.get('d2s'))
        if crosses and month_first:                   # sept 18–19 -> aug 31–sept 1
            text = month_word(new2.month, g['mon'], english) + ' ' + text
        parts.append((m.start('d2'), m.end('d2s') if g.get('d2s') else m.end('d2'), text))

    out = full_text
    for start, end, new_text in sorted(parts, reverse=True):
        out = out[:start] + new_text + out[end:]
    return out

# =====================================================================
# Slut på UPPDATERING 3
# =====================================================================


# =====================================================================
# UPPDATERING 7 (ny): e-postadresser byts mot påhittade adresser i samma
# form, t.ex. anna.svensson@firma.se -> karin.lindberg@exempelbolaget.se
#   - namn byts mot namn, initialer mot bokstäver och siffror mot siffror.
#     Namnen tas från förnamns- och efternamnslistorna i pseudo_lexicons,
#     eller från listorna nedan om de saknas
#   - funktionsadresser som info@ och kontakt@ behåller delen före @
#   - adresser hos vanliga e-posttjänster (gmail.com, hotmail.se ...) får en
#     annan sådan tjänst, andra domäner byts mot en av FAKE_ORG_DOMAINS.
#     Samma domän får alltid samma ersättning
#   - omskrivna adresser som anna(at)firma.se behåller sitt (at)
#   - med consistent=True får samma adress samma ersättning i hela körningen
# =====================================================================

FALLBACK_LAST_NAMES = ['andersson', 'johansson', 'karlsson', 'nilsson', 'eriksson', 'larsson',
                       'olsson', 'persson', 'svensson', 'gustafsson', 'pettersson', 'jonsson',
                       'hansson', 'bengtsson', 'lindberg', 'lindqvist', 'berg', 'holm', 'ek',
                       'sandberg']
PUBLIC_MAIL_DOMAINS = ['gmail.com', 'hotmail.com', 'hotmail.se', 'outlook.com', 'live.se',
                       'yahoo.com', 'yahoo.se', 'icloud.com', 'telia.com', 'msn.com']
FAKE_ORG_DOMAINS = ['exempel.se', 'exempelbolaget.se', 'exempelkliniken.se',
                    'exempelregionen.se', 'exempelkommun.se', 'example.com']
ROLE_ADDRESSES = {'info', 'kontakt', 'support', 'admin', 'noreply', 'no-reply', 'registrator',
                  'registratur', 'kansli', 'reception', 'expedition', 'mottagning', 'post',
                  'mail', 'kundtjanst', 'kundservice', 'order', 'faktura', 'webmaster',
                  'hr', 'ekonomi', 'office', 'sales'}

EMAIL_PARTS_RE = re.compile(
    r"(?P<local>[\w.%+'’-]+)"
    r'(?P<at>@|\s?[(\[{]\s?(?:at|snabel-?a)\s?[)\]}]\s?)'
    r'(?P<domain>[\w-]+(?:\.[\w-]+)*\.[^\W\d_]{2,})',
    re.IGNORECASE)


# =====================================================================
# UPPDATERING 8 (ny): förnamn byts mot ett förnamn av samma kön.
# Könet på originalnamnet avgörs så här, i tur och ordning:
#   1. vilken förnamnslista i pseudo_lexicons namnet finns i. Listor vars
#      filnamn innehåller t.ex. female, kvinnor eller flicknamn räknas som
#      kvinnonamn, male, män eller pojknamn som mansnamn, övriga som unisex
#   2. listorna FEMALE_NAMES, MALE_NAMES och UNISEX_NAMES nedan
#   3. namnets slut: svenska kvinnonamn slutar ofta på -a, -ina, -ie, -grid ...
#      (utom mansnamnen i MALE_A_NAMES, t.ex. Ola och Luca)
# Går könet inte att avgöra blir det ett unisexnamn, som förut.
# Det nya namnet tas från pseudo_lexicons om där finns listor för kvinnor och
# män, annars från listorna nedan.
# =====================================================================

FEMALE_NAMES = {
    'agnes', 'alice', 'amanda', 'anna', 'annika', 'astrid', 'birgitta', 'camilla', 'carina',
    'caroline', 'ebba', 'elin', 'elisabeth', 'ella', 'elsa', 'emelie', 'emma', 'eva', 'freja',
    'frida', 'gunilla', 'hanna', 'helena', 'ida', 'ingegerd', 'ingrid', 'jenny', 'johanna',
    'josefin', 'julia', 'karin', 'kerstin', 'klara', 'kristina', 'lena', 'linda', 'linnea',
    'linnéa', 'lisa', 'maja', 'malin', 'margareta', 'maria', 'marie', 'matilda', 'moa', 'monica',
    'olivia', 'saga', 'sandra', 'sanna', 'sara', 'selma', 'sofia', 'stina', 'susanne', 'therese',
    'ulla', 'vera', 'wilma', 'åsa',
}
MALE_NAMES = {
    'adam', 'albin', 'alexander', 'anders', 'andreas', 'anton', 'axel', 'bengt', 'björn', 'bo',
    'christer', 'daniel', 'david', 'elias', 'emil', 'erik', 'filip', 'fredrik', 'gustav', 'göran',
    'hans', 'henrik', 'hugo', 'isak', 'jan', 'joakim', 'johan', 'jonas', 'karl', 'kjell',
    'kristoffer', 'lars', 'leif', 'liam', 'lucas', 'ludvig', 'magnus', 'marcus', 'martin', 'mats',
    'mattias', 'mikael', 'niklas', 'nils', 'noah', 'olof', 'oskar', 'patrik', 'per', 'peter',
    'robert', 'rolf', 'simon', 'stefan', 'sven', 'theo', 'thomas', 'ulf', 'viktor', 'william',
}
UNISEX_NAMES = {'alex', 'billie', 'charlie', 'jamie', 'kelly', 'kim', 'love', 'mika', 'robin',
                'sam', 'toni'}
MALE_A_NAMES = {'ola', 'luca', 'joshua', 'nikola', 'elia', 'sasha', 'juha', 'jona', 'ilja',
                'mustafa', 'isa', 'musa', 'hamza', 'yahya', 'zakaria', 'attila', 'kosta'}
FEMALE_END_RE = re.compile(r'(a|ie|ine|ina|elle|ette|grid|trid|rud|hild)$')

FEMALE_LIST_WORDS = {'female', 'females', 'f', 'woman', 'women', 'girl', 'girls', 'kvinna',
                     'kvinnor', 'kvinnonamn', 'kvinnliga', 'flicka', 'flickor', 'flicknamn', 'tjej'}
MALE_LIST_WORDS = {'male', 'males', 'm', 'man', 'män', 'men', 'boy', 'boys', 'mansnamn', 'manliga',
                   'pojke', 'pojkar', 'pojknamn', 'kille'}


def list_gender(sub_label):
    """Könet för en förnamnslista utifrån filnamnet, t.ex. female_names -> female."""
    words = set(re.split(r'[^a-zåäö]+', sub_label.lower()))
    if words & FEMALE_LIST_WORDS:
        return 'female'
    if words & MALE_LIST_WORDS:
        return 'male'
    return 'unisex'


def is_first_name_label(label):
    return any(k in label.lower() for k in ('first_name', 'firstname', 'förnamn'))

# =====================================================================
# Slut på UPPDATERING 8
# =====================================================================


def ascii_name(name):
    """Åsa -> asa, Söderström -> soderstrom."""
    name = unicodedata.normalize('NFKD', name.lower()).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z]', '', name)


def same_case(new, orig):
    """Skriver new med stora/små bokstäver som i orig."""
    if not orig.isalpha():
        return new
    if orig.isupper() and len(orig) > 1:
        return new.upper()
    if orig[0].isupper():
        return new.capitalize()
    return new.lower()

# =====================================================================
# Slut på UPPDATERING 7
# =====================================================================


class Pseudonymizer:
    def __init__(self, seed: int = 5, consistent: bool = True):
        if seed != 0:
            random.seed(seed)
        else:
            random.seed()
        self.salt = str(random.randint(0, 50))
        # UPPDATERING 4: med 0 dagar blev datumen oförändrade, då flyttas de 140 dagar.
        # Övriga seeds ger samma förskjutning som förut.
        # self.day_diff = random.choice([-7 * i for i in range(20)])
        self.day_diff = random.choice([-7 * i for i in range(20)]) or -140
        self.consistent = consistent
        self.word_lists = self.get_word_lists()

    @staticmethod
    def get_word_lists() -> dict:
        lexicons = {}
        for subdir, dirs, files in os.walk(base_dir + './pseudo_lexicons'):
            dirs.sort()
            for file in sorted(files):
                if not re.match(r'^\.', file):
                    phi_label = re.sub(r'.*/pseudo_lexicons/([^/]+)(/.*)?', r'\1', subdir)
                    sub_phi_label = re.sub(r'([0-9][a-z]?_)?(.*)(\.txt)', r'\2', file)
                    if phi_label not in lexicons:
                        lexicons[phi_label] = {}
                    with open(os.path.join(subdir, file), 'r') as f:
                        lexicons[phi_label].update({sub_phi_label: set(line.strip().lower() for line in f.readlines())})
        return lexicons

    def pseudonymize_by_label(self, entity, label):
        new_entity = entity
        # UPPDATERING 5: re.match gav träff när entiteten bara *började* med ett
        # skiljetecken, så t.ex. +46 8 10 39 04 och (08) 10 39 04 lämnades orörda.
        # Nu lämnas bara entiteter som helt består av skiljetecken.
        # if re.match(r'[^\wåäö]+', entity, flags=re.IGNORECASE):
        if re.fullmatch(r'[^\wåäö]+', entity, flags=re.IGNORECASE):
            return entity

        # UPPDATERING 1: personnummer ersätts med ordet Personnummer. Fungerar med
        # taggarna Personal_Number, Personnummer, Pnr och SSN.
        elif any(k in label.lower() for k in ('personal_number', 'personnummer', 'pnr', 'ssn')):
            new_entity = 'Personnummer'

        # UPPDATERING 7: e-postadresser byts mot påhittade adresser. Fungerar
        # med taggarna Email, E-mail, Mail, Epost och E-post.
        elif any(k in label.lower() for k in ('mail', 'epost', 'e-post', 'e_post')):
            new_entity = self.change_email(entity)

        # UPPDATERING 2: även taggen Datum (inte bara Date_Part, Full_Date osv.)
        # elif 'date' in label.lower():
        elif 'date' in label.lower() or 'datum' in label.lower():
            try:
               new_entity = self.change_date(entity)
            except:
               new_entity = entity
        elif 'century' in label.lower():
               new_entity = entity
        # UPPDATERING 2: även taggen Telefonnummer
        # elif 'phone_number' in label.lower():
        elif 'phone' in label.lower() or 'telefon' in label.lower():
            new_entity = Pseudonymizer.change_phone_number(entity)
        elif 'age' in label.lower():
            new_entity = Pseudonymizer.change_age(entity)
        # UPPDATERING 1: flyttad upp och ersätts nu med ordet Personnummer
        # elif 'personal_number' in label.lower():
        #     new_entity = '191212-1212'
        else:
            fallback_wordlist = ''
            # UPPDATERING 8: även taggarna Förnamn och Firstname
            # if 'first_name' in label.lower():
            if is_first_name_label(label):
                fallback_wordlist = 'a_unisex_names'
                default = 'Hen'
            elif ('last_name' or 'per') in label.lower():
                fallback_wordlist = 'last_names'
                default = 'Hen'
            elif 'unit' in label.lower():
                default = 'en vårdenhet'
            else:
                default = entity

            if entity == new_entity:
                # UPPDATERING 8: förnamn får ett förnamn av samma kön
                if is_first_name_label(label):
                    new_entity = self.change_first_name(entity)
                # if ('name' or 'per') in label.lower():
                elif ('name' or 'per') in label.lower():
                    new_entity = self.change_entity_by_lexicon(entity, label + 's', fallback_wordlist)
                elif 'loc' in label.lower():
                    new_entity = self.change_location(entity)
                elif 'unit' in label.lower():
                    new_entity = self.change_health_care_unit(entity)
                if entity == new_entity:
                    return default


            new_entity = new_entity.title() if entity.istitle() else new_entity.upper() if entity.isupper() else new_entity
            return new_entity
        return new_entity

    def change_location(self, entity):
        safe_values = self.word_lists['locations']['irreplacables']

        for token in entity.split():
            if token.lower() in safe_values:
                return token

        if re.match('.*(vägen|gatan)( [0-9]+)', entity):
            new_entity = self.change_entity_by_lexicon(entity, 'locations', 'stockholm_streets')
            return new_entity + ' ' + str(random.randint(1, 200))
        else:
            new_entity = self.change_entity_by_lexicon(entity, 'locations')
            return new_entity

    def find_appropriate_word_list(self, entity, phi_label):
        entity_sub_phi_label = ''
        genitive = False
        phi_label = phi_label.lower()
        for sub_phi_label in self.word_lists[phi_label]:
            word_list = self.word_lists[phi_label][sub_phi_label]
            if entity.lower() in word_list:
                entity_sub_phi_label = sub_phi_label
                return entity_sub_phi_label, genitive
            elif entity.lower().rstrip('s') in word_list:
                entity_sub_phi_label = sub_phi_label
                genitive = True
                return entity_sub_phi_label, genitive
        return entity_sub_phi_label, genitive

    def change_entity_by_lexicon(self, entity, phi_label, backup_word_list=''):
        entity_sub_phi_label, genitive = self.find_appropriate_word_list(entity, phi_label)

        if entity_sub_phi_label != '':
            new_entity = self.generate_new_phi(phi_label, entity_sub_phi_label, entity, genitive=genitive)
            return new_entity
        else:
            for i in range(1, len(entity.split())):
                entity_part = ' '.join(entity[0:len(entity.split()) - i])
                entity_sub_phi_label, genitive = self.find_appropriate_word_list(entity_part, phi_label)
                if entity_sub_phi_label != '':
                    entity_part = self.generate_new_phi(phi_label, entity_sub_phi_label, entity_part, genitive=genitive)
                    return entity_part

            if backup_word_list:
                new_entity = self.generate_new_phi(phi_label, backup_word_list, entity, genitive=entity[-1] == 's')
                return new_entity
            else:
                return entity

    def generate_hashed_seed(self, temp: str) -> object:
        temp = re.sub(r'[\-h]|s$', '', temp)
        temp = re.sub('[ck]+', 'k', temp)
        temp = re.sub(r'[eé]', 'e', temp)
        temp = re.sub('v', 'f', temp)
        return abs(hash(temp.lower() + self.salt)) % (10 ** 8)

    def generate_new_phi(self, phi_label, entity_sub_phi_label, phi, genitive: bool = False):
        if self.consistent:
            random.seed(self.generate_hashed_seed(phi))

        phi_label = phi_label.lower()
        word_list = self.word_lists[phi_label][entity_sub_phi_label]
        new_phi = random.choice(tuple(word_list))
        new_phi += 's' if genitive and new_phi[-1] != 's' else ''

        # UPPDATERING 8: när samma namn slumpades fram blev det nya namnet tomt
        # (eller bara 's'), eftersom raden nedan skrev över namnet.
        # if new_phi != phi:
        #     salt = 1
        #     max_iteration = 10
        #     while (phi.lower() == new_phi.lower()) and salt < max_iteration:
        #         new_phi = random.choice(tuple(word_list))
        #         new_phi = 's' if genitive and new_phi[-1] != 's' else ''
        #         salt += 1
        for _ in range(10):
            if new_phi.lower() != phi.lower():
                break
            new_phi = random.choice(tuple(word_list))
            new_phi += 's' if genitive and new_phi[-1] != 's' else ''
        return new_phi

    # UPPDATERING 6: den gamla versionen tappade +46 och delar av numret, t.ex.
    # +46 8 10 39 04 -> 17 3 11 32 11 och 0771-123 456 -> 0775.
    # Nu behålls landsnummer, riktnummer och formatet, och övriga siffror slumpas.
    # Gamla versionen:
    # @staticmethod
    # def change_phone_number(entity):
    #     try:
    #         split_number = re.findall(r'((\+46|0)[1-9][0-9]?-?)?([0-9 ]+)', entity)[0]
    #     except:
    #         print(entity)
    #         raise BaseException(entity)
    #     if split_number:
    #         area_code = split_number[0]
    #         dir_number = split_number[-1]
    #         for number in set(dir_number):
    #             if number != ' ':
    #                 diff = str(random.randrange(9))
    #                 dir_number = re.sub(number, diff, dir_number)
    #         new_number = area_code + dir_number
    #         return new_number
    #     else:
    #         return entity

    @staticmethod
    def change_phone_number(entity):
        prefix = re.match(r'\s*(?:(?:\+|00)\s?46[\s-]*(?:\(0\)[\s-]*)?0?|\(?0)'
                          r'(?:8|[1-79]\d{1,2})\)?[\s/–-]*', entity)
        prefix = prefix.group() if prefix else ''
        out = []
        for ch in entity[len(prefix):]:
            if ch.isdigit():  # ett abonnentnummer börjar aldrig med 0
                out.append(str(random.randint(0 if out and any(c.isdigit() for c in out) else 1, 9)))
            else:
                out.append(ch)
        return prefix + ''.join(out)

    # UPPDATERING 8 (ny)
    def first_name_pools(self):
        """Förnamn att välja nya namn från, per kön: female, male och unisex."""
        if not hasattr(self, '_first_name_pools'):
            lex = {'female': set(), 'male': set(), 'unisex': set()}
            for phi_label, lists in self.word_lists.items():
                if 'first' in phi_label.lower():
                    for sub_label, words in lists.items():
                        lex[list_gender(sub_label)].update(w for w in words if w)
            if not lex['female'] or not lex['male']:
                print('Hittade inga förnamnslistor för kvinnor och män i pseudo_lexicons. '
                      'Förnamn byts mot namn ur listorna i pseudonymize.py.')
            self._lexicon_first = lex
            # Namn som finns i både kvinno- och manslistan räknas som unisex
            both = lex['female'] & lex['male']
            self._first_name_pools = {
                'female': sorted(lex['female'] - both or FEMALE_NAMES),
                'male': sorted(lex['male'] - both or MALE_NAMES),
                'unisex': sorted(lex['unisex'] | both or UNISEX_NAMES),
            }
        return self._first_name_pools

    # UPPDATERING 8 (ny)
    def name_gender(self, name):
        """'female', 'male', 'unisex' eller None om könet inte går att avgöra."""
        self.first_name_pools()
        lex = self._lexicon_first
        n = name.lower()
        in_f, in_m = n in lex['female'], n in lex['male']
        if in_f or in_m:
            return 'unisex' if in_f and in_m else 'female' if in_f else 'male'
        if n in lex['unisex'] and lex['female'] and lex['male']:
            return 'unisex'
        if n in FEMALE_NAMES:
            return 'female'
        if n in MALE_NAMES:
            return 'male'
        if n in UNISEX_NAMES:
            return 'unisex'
        if n in MALE_A_NAMES:
            return 'male'
        if FEMALE_END_RE.search(n):
            return 'female'
        return None

    # UPPDATERING 8 (ny)
    def change_first_name(self, entity):
        """Anna -> Karin, Annas -> Karins, Anna-Maria -> Sofia-Elin, Erik -> Johan."""
        pools = self.first_name_pools()
        parts = re.split(r'([^\wåäö]+)', entity)   # namnen och det som står mellan dem
        idx = [i for i in range(0, len(parts), 2) if parts[i]]
        if not idx:
            return entity
        # Genitiv på sista namnet: Annas -> Karins. Lars och Agnes är inga genitiv.
        last = parts[idx[-1]]
        genitive = (last[-1:].lower() == 's' and self.name_gender(last) is None
                    and self.name_gender(last[:-1]) is not None)
        if genitive:
            parts[idx[-1]] = last[:-1]
        # Det första namnet med känt kön bestämmer könet för alla namnen
        gender = next((g for g in (self.name_gender(parts[i]) for i in idx) if g), None)
        pool = pools[gender or 'unisex']
        for i in idx:
            name = parts[i]
            rng = random.Random(self.generate_hashed_seed(name)) if self.consistent else random
            new = rng.choice(pool)
            for _ in range(10):  # aldrig samma namn som i originalet
                if new.lower() != name.lower():
                    break
                new = rng.choice(pool)
            parts[i] = same_case(new, name)
        if genitive and not parts[idx[-1]].lower().endswith(('s', 'x', 'z')):
            parts[idx[-1]] += 's'
        return ''.join(parts)

    # UPPDATERING 7 (ny)
    # UPPDATERING 8: förnamnen i e-postadresser har kön, och efternamnen som förut
    def email_names(self):
        """Förnamn per kön och efternamn (a–z) att bygga e-postadresser av."""
        if not hasattr(self, '_email_names'):
            def clean(words):
                names = {ascii_name(w) for w in words if re.fullmatch(r'[^\W\d_]+', w)}
                return sorted(n for n in names if 2 <= len(n) <= 12)
            first = {g: clean(pool) for g, pool in self.first_name_pools().items()}
            first['female'] = first['female'] or clean(FEMALE_NAMES)
            first['male'] = first['male'] or clean(MALE_NAMES)
            first['unisex'] = first['unisex'] or clean(UNISEX_NAMES)
            last = set()
            for phi_label, lists in self.word_lists.items():
                if 'last' in phi_label.lower():
                    for words in lists.values():
                        last.update(words)
            self._email_names = (first, clean(last) or FALLBACK_LAST_NAMES)
        return self._email_names

    # UPPDATERING 7 (ny)
    def change_email(self, entity):
        first_names, last_names = self.email_names()

        def rng_for(text):
            if self.consistent:
                return random.Random(abs(hash(text.lower() + self.salt)))
            return random

        m = EMAIL_PARTS_RE.search(entity)
        if not m:  # taggat som e-post men ser inte ut som en adress
            rng = rng_for(entity)
            return (rng.choice(first_names['unisex']) + '.' + rng.choice(last_names)
                    + '@' + rng.choice(FAKE_ORG_DOMAINS))
        local, at, domain = m.group('local', 'at', 'domain')

        # Delen före @: namn -> namn, initial -> bokstav, siffror -> siffror
        if local.lower() in ROLE_ADDRESSES:
            new_local = local
        else:
            rng = rng_for(local)
            for _ in range(10):
                parts, had_name = [], False
                for tok in re.findall(r'[^\W\d_]+|\d+|.', local):
                    if tok.isdigit():
                        new = ''.join(str(rng.randint(0, 9)) for _ in tok)
                    elif tok.isalpha():
                        if len(tok) == 1:
                            new = rng.choice('abcdefghijklmnopqrstuvwxyz')
                        else:  # aldrig samma namn som i originalet
                            # UPPDATERING 8: förnamnet får ett förnamn av samma kön
                            # pool = last_names if had_name else first_names
                            if had_name:
                                pool = last_names
                            else:
                                pool = first_names[self.name_gender(tok) or 'unisex']
                            new = rng.choice(pool)
                            for _ in range(10):
                                if new != ascii_name(tok):
                                    break
                                new = rng.choice(pool)
                        had_name = True
                    else:
                        new = tok
                    parts.append(same_case(new, tok))
                new_local = ''.join(parts)
                if new_local.lower() != local.lower():
                    break

        # Domänen: samma domän får alltid samma ersättning
        rng = rng_for(domain)
        if domain.lower() in PUBLIC_MAIL_DOMAINS:
            new_domain = rng.choice(PUBLIC_MAIL_DOMAINS)
        else:
            new_domain = rng.choice(FAKE_ORG_DOMAINS)
        if domain.isupper():
            new_domain = new_domain.upper()

        return entity[:m.start()] + new_local + at + new_domain + entity[m.end():]

    @staticmethod
    def change_age(age):
        for year in re.findall(r'[0-9]+', age):
            diff = random.choice([-1,-2,-3,+1,+2,+3])
            age = re.sub(year, str(int(year) + diff), age)
        return age

    # UPPDATERING 3: change_date hittar datumen med find_dates, flyttar dem
    # day_diff dagar och skriver dem i samma format som originalet.
    # Gamla versionen:
    # def change_date(self, entity):
    #     if re.match(r'(20|1[0-9])[0-9]{2}$', entity):
    #         return entity  # TODO: Take last full date and use that to figure out potential shift in year - or do shift for 2020-06-15
    #     elif re.match(r'([0-9]{1,2} )?[a-zåäö]+( [0-9]{2,4})?', entity):
    #         new_date = self.convert_from_written_date(entity)  # TODO: Renaming - reverse
    #         new_date = self.change_by_expression(new_date)
    #         new_date = self.convert_to_written_date(new_date)
    #         return new_date
    #     else:
    #         new_date = self.change_by_expression(entity)
    #         if new_date == entity:
    #             for number in entity:
    #                 if number.isdigit() and int(number) > 1:
    #                     new_number = str(random.randint(1, int(number)))
    #                     new_date = re.sub(number, new_number, new_date)
    #         return new_date

    def change_date(self, entity):
        if re.fullmatch(r'\s*(20|1[0-9])[0-9]{2}\s*', entity):
            return entity  # bara ett årtal lämnas som förut
        found = find_dates(entity)
        if not found:
            # Okänt format: siffrorna byts ut som förut, så att datumet ändå inte läcker
            new_date = entity
            for number in entity:
                if number.isdigit() and int(number) > 1:
                    new_number = str(random.randint(1, int(number)))
                    new_date = re.sub(number, new_number, new_date)
            return new_date
        shift = dt.timedelta(days=self.day_diff)
        new_date = entity
        for m, start, end in sorted(found, key=lambda f: f[0].start(), reverse=True):
            new_date = render_date(new_date, m, start + shift, end + shift if end else None)
        return new_date

    # UPPDATERING 3: change_by_expression, get_month_list, convert_from_written_date
    # och convert_to_written_date används inte längre av change_date.
    def change_by_expression(self, date):
        new_date = date
        if len(date) < 6:  # TODO: Other way to check if year is missing
            new_date += date + '-20'
        for expression in date_expressions:
            full_expression = r'^[^\wåäö]*' + date_expressions[expression] + r'[^\wåäö]*'

            if re.match(full_expression, new_date):
                year_first = re.match(r'^%y', expression, flags=re.IGNORECASE) is not None
                new_date = parse(date, yearfirst=year_first)
                new_date = new_date + dt.timedelta(days=self.day_diff)
                new_date = new_date.strftime(expression)

                if len(date) < 6:  # TODO: Other way to check if year is missing
                    new_date = new_date.replace('-20', '')
                return new_date
        return date

    def get_month_list(self):
        return ['jan', 'feb', 'mar', 'apr', 'maj', 'jun', 'jul', 'aug', 'sep', 'okt', 'nov', 'dec']

    def convert_from_written_date(self, date):
        for potential_month in re.findall(r'[a-zåäö]+', date, re.IGNORECASE):
            for i, month in enumerate(self.get_month_list()):
                if month in date:
                    converted_month = '0' + str(i + 1) if i < 10 else str(i + 1)
                    date = re.sub(potential_month, converted_month, date)
                    date = re.sub(r'[\W]+', '-', date)
        return date

    def convert_to_written_date(self, date):
        months = self.get_month_list()
        new_date = date.split('-')
        if len(new_date) > 1:
            month = new_date[1]  # TODO: Consider fixing, creates errors for january 2020 et cetera? Use strftime info?
            month_index = int(new_date[1].lstrip('0')) - 1

            if month_index <= len(months):
                converted_month = months[month_index]
                date = re.sub(r'([0-9]{1,2})-*' + month + r'-([0-9]{2,4})', r'\1 ' + converted_month + r' \2', date)

        return date

    def change_health_care_unit(self, entity):
        new_entity = self.change_entity_by_lexicon(entity, 'health_care_units')
        if new_entity == entity:
            new_entity = self.change_entity_by_lexicon(entity, 'locations')
        return new_entity
