"""Identity, tax, bank and insurance papers, the person's own or anybody's. They aren't closed, but offline.py suggests no cloud for them until the person says so.

Clear signs only: words that hardly mean anything else, in the name of a file or a folder or in what was read. A word that means more than one thing, such as "bank" or "visa", counts
for documents, and for a folder only when it is the folder's whole name. In a folder with such a name documents and scans count, and no camera's raw photos or films.
What lies in a photo library doesn't count: it is copied as one, and a single picture would keep all of it out.
Languages: English, German, French, Spanish, Portuguese, Italian, Dutch, and a few words of Polish, Russian, Chinese and Japanese.
"""
import re
import unicodedata

from .naming import KIND_OF, extension

DOCUMENTS = {"document", "sheet", "email", "web", "archive"}
SCANS = {"jpg", "jpeg", "jpe", "heic", "heif", "png", "gif", "bmp", "tif", "tiff", "webp"}
_EDGE = r"(?<![^\W\d_])(?:%s)(?![^\W\d_])"


def _fold(text):
    """Small letters without accents, whichever way a system stores them, and with spaces between the words."""
    text = re.sub(r"(?<=[a-z])(?=[A-Z][a-z])|[_.-]+", " ", text)
    if not text.isascii():
        text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).replace("\u00df", "ss").replace("\u2019", "'")
    return text.lower().replace("'", " ")


def _words(*patterns):
    return re.compile(_EDGE % "|".join(patterns))


# Clear by themselves, also as the name of a picture.
_CLEAR = _words(
    # identity
    r"(?<!js )passports?(?! (?:to|control|office|party|holder|cover|case|wallet|stamps?|health|js|strategy|local|oauth|jwt)\b)", r"passport (?:scan|copy|photo|page|renewal|application)s?",
    r"(?:reise|kinder)pass(?:e|kopie|scan|foto|antrag)?", r"pasaportes?", r"passeports?", r"passaport[eoi]", r"paspoort(?:en)?", r"paszport", r"(?:personal|kinder|schwerbehinderten)ausweise?(?:kopie|scan)?", r"ausweis(?:kopien?|scan)s?",
    r"aufenthaltstitel|aufenthaltserlaubnis|meldebescheinigung", r"(?:national |photo )?(?:id|identity|identification) cards?(?! (?:template|design|game)s?\b)", r"identity (?:documents?|papers?|proof)|proof of identity",
    r"cartes? (?:nationale )?d identite|titres? de sejour", r"carta d identita|codice fiscale", r"documentos? de identidad|cedula de (?:identidad|ciudadania)", r"cartao de cidadao|carteira de identidade|bilhete de identidade", r"identiteitskaart|identiteitsbewijs", r"dowod osobisty",
    r"driv(?:er s|er|ers|ing) ?licen[cs]es?(?! (?:agreement|terms|file|manager|server|key)s?\b)", r"(?:fuhrer|fuehrer)schein(?:kopie|scan)?", r"permis de conduire", r"(?:carnet|licencia|permiso) de conducir", r"patente di guida", r"carta de conducao|carteira de motorista", r"rijbewijs",
    r"(?:birth|marriage|death|adoption|naturali[sz]ation|citizenship) ?cert(?:ificates?|s)?(?: translations?)?|certificates? of (?:birth|marriage|naturali[sz]ation|citizenship)|(?:certified |sworn )translations? of (?:birth|marriage|passport)\w*", r"(?:geburts|heirats|ehe|sterbe|einburgerungs|einbuergerungs)urkunden?", r"(?:actes?|extraits?) de naissance", r"(?:acta|partida|certificado) de (?:nacimiento|matrimonio|defuncion)",
    r"certidao de (?:nascimento|casamento|obito)", r"(?:certificato|atto) di (?:nascita|matrimonio)", r"geboorteakte", r"social security (?:cards?|numbers?|statements?)", r"residence permits?|permanent resident cards?|work permits?|employment authori[sz]ation", r"permesso di soggiorno|permiso de residencia|verblijfsvergunning",
    r"green ?cards?(?! (?:games?|template|design|issued|shown)\b)|uscis|immigration (?:papers|documents|docs|forms?|case|petition|application|interview|status|medical|lawyer|attorney)|naturali[sz]ation (?:application|interview)|(?:adjustment of|immigration) status",
    r"visas?(?! (?:pour|run|trip|ban|bans|rules|polic(?:y|ies)|waivers?|program(?:me)?|lottery|logos?|icons?|cards?|debit|credit|gift|statements?)\b)|visumantrag|visado|visto de \w+",
    # tax
    r"taxes", r"(?:income |property |federal |state |sales |estate )?tax (?:returns?|refunds?|forms?|documents?|docs|papers|statements?|assessments?|bills?|notices?|files?|records?|receipts|id|identification|filings?|[12]\d{3})(?! (?:policy|law)\b)", r"[12]\d{3} tax",
    r"(?:einkommen(?:s)?|lohn|umsatz|gewerbe|grund|erbschafts?|kirchen)?steuer(?:n|erklarung(?:en)?|erklaerung(?:en)?|bescheide?|bescheinigung(?:en)?|unterlagen|nummer|id|voranmeldung)", r"(?:einkommen(?:s)?|lohn|umsatz|gewerbe|grund)?steuer [12]\d{3}", r"finanzamt",
    r"declaration(?:s)? (?:de |des |d )?(?:revenus?|impots?)|avis d impot|avis d imposition|impots", r"declaracion(?:es)? (?:de (?:la )?renta|de impuestos)|impuestos", r"imposto de renda|declaracao de (?:irs|imposto|rendimentos)|impostos",
    r"dichiarazion[ei] dei redditi|modello (?:730|unico)", r"belastingaangiftes?|belastingdienst", r"zeznanie podatkowe",
    # bank
    r"(?:bank|bank account|current account|checking account|savings account|credit card|brokerage|mortgage) statements?", r"bank (?:accounts?|details|letters?|transfers?|confirmations?|papers|documents)", r"konto(?:auszuge?|auszuege|auszugen|daten|eroffnung|eroeffnung)", r"kreditkartenabrechnung(?:en)?", r"depotauszuge?",
    r"releves? (?:de compte|d identite|bancaire)s?(?: bancaires?)?", r"extractos? (?:bancarios?|de cuenta|del banco)|estados? de cuenta", r"extratos? (?:bancarios?|de conta|do banco)", r"estratt[oi] (?:conto|bancari[oi])", r"(?:rekening|bank)afschrift(?:en)?", r"wyciag bankowy",
    # money otherwise
    r"credit (?:reports?|scores?|history|file)|schufa(?:auskunft)?|bonitatsauskunft", r"financial (?:statements?|records?|documents?|docs|papers|affidavits?|aid|accounts?)|finanzunterlagen|net worth",
    r"pay ?(?:stubs?|slips?|checks?)|(?:gehalts|lohn)(?:abrechnung(?:en)?|zettel|nachweise?)|verdienstbescheinigung(?:en)?|(?:fiches?|bulletins?) de (?:paie|salaire)|recibos? de (?:nomina|salario|vencimento)|holerites?|contracheques?|bust[ae] paga|loonstro(?:ok|ken)",
    # insurance
    r"\w*versicherungsnummer", r"(?:health|car|auto|home|house|life|travel|dental|renters?|homeowners?|medical|property|liability) insurances?(?! (?:industry|market|law|company)\b)", r"insurance (?:polic(?:y|ies)|cards?|claims?|certificates?|renewals?|premiums?|papers|documents?|docs|statements?|quotes?|letters?)|certificate of insurance",
    r"\w*versicherungs(?:scheine?|police[n]?|karte|unterlagen|nachweis|vertrag|bestatigung|bestaetigung)", r"(?:kranken|haftpflicht|hausrat|lebens|renten|unfall|auto|kfz|reise|rechtsschutz|sozial)versicherung(?:en)?", r"krankenkasse",
    r"(?:attestation|contrat|police|carte) d assurances?|assurances? (?:auto|habitation|maladie|vie|voiture|sante)|carte vitale", r"polizas?(?: de seguros?)?|seguro (?:medico|de (?:vida|coche|salud|hogar|viaje|saude|carro|viagem))", r"apolices?(?: de seguros?)?",
    r"polizz[ae]|assicurazion[ei]", r"(?:zorg|auto|reis|inboedel)?verzekering(?:en|spolis|sbewijs)?", r"polisa")
# Words without spaces around them.
_UNSPACED = re.compile("|".join(unicodedata.normalize("NFKD", w).replace("\u3099", "").replace("\u309a", "") for w in (
    "\u043f\u0430\u0441\u043f\u043e\u0440\u0442", "\u0441\u0432\u0438\u0434\u0435\u0442\u0435\u043b\u044c\u0441\u0442\u0432\u043e \u043e \u0440\u043e\u0436\u0434\u0435\u043d\u0438\u0438", "\u043d\u0430\u043b\u043e\u0433\u043e\u0432", "\u0432\u044b\u043f\u0438\u0441\u043a\u0430 \u043f\u043e \u0441\u0447\u0435\u0442\u0443",
    "\u62a4\u7167", "\u8b77\u7167", "\u8eab\u4efd\u8bc1", "\u8eab\u5206\u8b49", "\u94f6\u884c\u5bf9\u8d26\u5355", "\u7eb3\u7a0e", "\u4fdd\u9669\u5355", "\u30d1\u30b9\u30dd\u30fc\u30c8", "\u65c5\u5238", "\u904b\u8ee2\u514d\u8a31\u8a3c", "\u30de\u30a4\u30ca\u30f3\u30d0\u30fc", "\u78ba\u5b9a\u7533\u544a", "\u4fdd\u967a\u8a3c")))
# The same for documents only: a photo with such a name can be of anything.
_DOCUMENT = _words(r"visum|nominas?|remittance", r"iban", r"personnummer", r"account statements?")
_FORM = re.compile(r"\b(?:DNI|NIF|SSN|IRS|IRPF|HMRC)\b|(?i:\bform (?:1040|1099|w-?[2489]|p45|p60|i-?\d{1,3}[a-z]?)\b)|\bI-(?:9|20|90|94|129F?|130|131|140|485|539|551|589|751|765|797[A-C]?|821D?|864|924)\b|\bN-(?:400|600)\b|\bEAD\b|^(?:(?:19|20)\d\d[ _-]+)?(?:1040|1099)(?:[ _-]?[A-Z]{1,4})?(?:[ _-]+(?:19|20)\d\d)?$|\bW-[29]\b")
# The whole name of a folder, apart from a year or a word such as "papers".
_FOLDER = re.compile(r"(?:my |our |old |meine? |mes |mis )?(?:tax|irs|steuern?|tasse|belasting(?:en)?|fisco|impots|bank|banks|banking|banken|banque|banques|bancos?|banca|bankunterlagen|insurances?|versicherung(?:en)?|assurances?|seguros?|visas?|immigra(?:tion|nts?)|financ(?:es?|ials?|ien|eiro)|financial|finanzen|finanz|finanzas|financas|finanza|finanze|payroll|gehalt|lohn)"
                     r"(?: (?:papers|documents|docs|stuff|files|records|scans|unterlagen|dokumente))?(?: ?(?:19|20)\d\d(?: (?:19|20)?\d\d)?)?|(?:19|20)\d\d (?:tax|bank|insurance|finances?|steuern?)")
_SCANNED = _words(r"(?:my |your |his |her )?ids?(?: (?:card|scan|copy|front|back|photo))+")
# Finance programs: everything in a folder of theirs is data about money, whatever its ending. Some keep it in a folder with an ending of its own.
_PROGRAM = re.compile(r"(?:my |old )?(?:quicken|quick ?books|turbo ?tax|tax ?cut|tax ?act|gnu ?cash|microsoft money|ms money|money ?dance|money ?wiz|banktivity|ynab|wiso|elster|star ?money|lexware|sage 50)(?: (?:data|files?|backups?|documents|archive|steuer|(?:19|20)\d\d))*")
_PROGRAM_FOLDER = {"quicken", "moneydance", "ynab4", "bank8", "ibank", "quickbooks"}
_PROGRAM_FILE = re.compile(r"(?i)\.(?:qdf|qdb|qel|qph|qsd|qfx|qif|ofx|qbw|qbb|qbm|qbo|qba|tlg|mny|mbf|gnucash|kmy|ynab|tax(?:19|20)?\d*|elfo|bank8|moneydancearchive)(?:[ _-]?(?:backup|bak))?$")
# Something about such papers for everybody: a saved article, a guide. A folder of the person's papers outweighs that.
_ABOUT = _words("news", "newsweek", "new york times", "nyt", "nytimes(?: com)?", "washington post", "wall street journal", "wsj", "guardian", "reuters", "bbc", "cnn", "npr", "bloomberg", "economist", "spiegel", "le monde", "el pais", "magazine", "blog", "wikipedia", "opinion",
                "editorial", "explained", "how", "why", "what", "when", "who", "guide", "tips", "history of", "faq", "lecture", "novel", "essay", "wie", "warum", "comment", "pourquoi", "como", "por que")
# What a reader calls something that only tells of such papers.
_TELLS_OF = _words("novels?", "stor(?:y|ies)", "poems?", "songs?", "essays?", "articles?", "lectures?", "scripts?", "scenes?", "chapters?", "lyrics", "screenplays?", "news", "blog", "guides?", "brochures?", "books?", "web ?pages?", "columns?", "press releases?")
_PICTURE = _words("photos?", "photographs?", "pictures?", "snapshots?", "portraits?", "landscapes?", "selfies?")
_MACHINE_LINE = re.compile(r"\bP[<A-Z][A-Z]{3}[A-Z<]{5,}<<|\bI[D<A-Z][A-Z<]{3}[A-Z0-9<]{9,}<<")          # the lines at the foot of a passport or an identity card
_NUMBER = re.compile(r"\[number\]|\d{6}")

# Quick: every name with one of the signs above has one of these.
_STEMS = re.compile(r"pas+[ap]|reisep|kinderp|ausweis|aufenth|melde|id|codice|carta|cedula|carte|bilhete|dowod|driv|schein|permi|licenc|patente|rijbew|certi|urkund|acte|extrait|acta|partida|atto|geboort|social|resident"
                    r"|green|uscis|immigr|adjust|translation|vergunning|perme|visum|visad|visto|work|employ|credit|schufa|bonit|financ|net worth|pay|gehalt|lohn|verdienst|fiche|bullet|recibo|holer|contrach|bust|loon|nomin|remit|tax|steuer|finanz|impo|impu|avis|declar|dichiar|modello|belast|podatk|bank|statement|konto|kredit|depot|releve|extra|estad|estrat|rekening|insur|versich|kranken|assur|poli|apoli|segur|assic|verzek|visa|iban|personn|[^\x00-\x7f]")


# Less clear, or less private: offline.py asks the person about the folders that hold them (cloudlook.py).
_ASKED = (
    ("work", _words(r"cvs?", r"curriculum(?: vitae)?", r"resumes?(?! (?:de|du|des|d|del|do|da)\b)", r"lebenslauf|lebenslaufe|lebenslaeufe", r"cover ?letters?", r"job (?:applications?|offers?|interviews?|search)", r"(?:application|motivation|offer|reference|recommendation|interest) letters?",
                    r"(?:signed|completed|submitted) applications?|applications? (?:signed|submitted|forms?|essays?|materials|package)|applications? .{1,60} signed|signed .{1,60} applications?",
                    r"(?:fellowship|residency|school|college|university|graduate|scholarship|grant|membership|internship|rental|admissions?) applications?", r"(?:expression|statement)s? of (?:interest|purpose|intent)|personal statements?|interessensbekundung(?:en)?",
                    r"letters? of (?:application|intent|interest|motivation|recommendation|reference)", r"bewerbung(?:en|s\w+)?", r"anschreiben", r"arbeitszeugnis(?:se)?", r"lettres? de (?:motivation|recommandation)", r"candidatures?", r"cartas? de (?:presentacion|motivacion|recomendacion|apresentacao|motivacao|recomendacao)",
                    r"curriculos?", r"lettera di presentazione", r"sollicitati(?:e|es|ebrief)")),
    ("contracts", _words(r"contracts?(?! (?:bridge|theory|law)\b)", r"(?<!licen[cs]e )agreements?", r"nda", r"leases?", r"\w*vertr(?:ag|age|aege|ags)", r"contrats?", r"contratos?", r"contratt[oi]", r"overeenkomst(?:en)?", r"umow[ay]")),
    ("money", _words(r"budgets?", r"haushalts(?:plan|buch|budget)", r"presupuestos?", r"orcamentos?", r"bilancio familiare", r"begroting(?:en)?")),
)
_ASKED_STEMS = re.compile(r"cv|applic|interes|statement|expression|curric|resum|lebensl|letter|job|bewerb|anschr|zeugnis|lettre|candidat|carta|sollic|contra|agreem|nda|lease|vertr|overeen|umow|budget|haushal|presup|orcam|bilanc|begrot")
# "CV" joined to a name or a number. Other short forms end in the same letters, so capitals before it or a small letter after it don't count.
_JOINED = re.compile(r"(?<![A-Z])(?<![Oo]pen)CV(?=$|[^A-Za-z]|[A-Z][a-z])|(?<![A-Za-z])cv(?=\d)")
# Endings that a program puts behind a name for a copy of its own. They hide what kind of file it is.
_COPY = re.compile(r"(?i)(?:\.(?:tmp|temp|bak\d*|back|backup|old|orig|sav|save|wbk|asd|autosave|swp|part|partial|crdownload|download)|\.(?=[^.\s]*[$#~%!@&])(?![a-z0-9]+~\d*$)[^.\s]{1,6}|~\d*)$")


def bare(name):
    """The name without the endings of a temporary or a backup copy, and without the sign that such a copy can begin with."""
    while True:
        short = _COPY.sub("", name)
        if short == name or not short.strip(".~$# "):
            return re.sub(r"^[~$#]+(?=\w)", "", name)
        name = short


def _hidden(name):
    short = bare(name)
    return short != name and extension(short) not in KIND_OF


def document(name, kind=""):
    """Whether a file can be a paper of a kind that asked() knows: a document, a spreadsheet, an archive, or a temporary copy that doesn't say what it is. Contracts are often photographed too."""
    ext = extension(bare(name))
    return KIND_OF.get(ext) in ("document", "sheet", "archive") or _hidden(name) or kind == "contracts" and ext in SCANS


def asked(name, folder=False):
    """Which kind of paper this is that the person should be asked about: "work", "contracts", "money", or "" for none."""
    if not folder and not document(name, "contracts"):
        return ""
    short = bare(name)
    stem = name if folder else short.rpartition(".")[0] if extension(short) in KIND_OF else short
    text = _fold(stem)
    if not _ASKED_STEMS.search(text) or _ABOUT.search(text):
        return ""
    kind = next((kind for kind, words in _ASKED if words.search(text)), "") or ("work" if _JOINED.search(stem) else "")
    return kind if folder or document(name, kind) else ""


def _clear(text):
    text = _fold(text)
    return bool(_STEMS.search(text)) and bool(_CLEAR.search(text) or _SCANNED.search(text) or not text.isascii() and _UNSPACED.search(text))


def _open(name):
    """0 for a kind of file that never counts, 1 for a picture that can be a scan, 2 for a document."""
    ext = extension(bare(name))
    return 2 if KIND_OF.get(ext) in DOCUMENTS or bare(name) != name and ext not in KIND_OF else 1 if ext in SCANS else 0


def folder(name):
    """What in a folder of this name counts as such papers: 0 nothing, 1 documents and scans, 2 everything, since a finance program keeps its data there."""
    if extension(name) in _PROGRAM_FOLDER or _PROGRAM.fullmatch(_fold(name).strip()):
        return 2
    name = re.sub(r"(?i)\bmy ?passport\b(?! (?:scan|cop|photo|page))", "", name)          # what a well-known make of drives calls itself
    return int(bool(_FOLDER.fullmatch(_fold(name).strip())) or _clear(name))


def file(name, inside=0):
    """Whether a file is such a paper by its name. `inside` is what folder() says of the folders around it."""
    if inside > 1 or _PROGRAM_FILE.search(name) or _PROGRAM_FILE.search(bare(name)):
        return True
    kind = _open(name)
    if not kind or inside:
        return bool(kind)
    name = bare(name)
    stem = name.rpartition(".")[0] if extension(name) in KIND_OF else name
    if KIND_OF.get(extension(name)) == "web" or _ABOUT.search(_fold(stem)):
        return False
    if _clear(stem):
        return True
    return kind == 2 and bool(_FORM.search(stem) or _DOCUMENT.search(_fold(stem)))


def told(facts):
    """What a reader's answer says: True for such a paper, False for something that only tells of one, None if neither is clear."""
    kind, title = str(facts.get("type") or ""), str(facts.get("title") or "")
    if not kind and not title:
        return None
    plain = _fold(kind)
    if _TELLS_OF.search(plain):
        return False
    if _clear(kind) or _FOLDER.fullmatch(plain) or _DOCUMENT.search(plain):
        return True
    return True if not _PICTURE.search(plain) and _clear(title) else None


def read(text):
    """Whether the first page of a file is such a paper: the foot of a passport, or a short line at the top that says so, with a number of the kind that people keep to themselves."""
    if _MACHINE_LINE.search(text):
        return True
    lines = [x.strip() for x in text[:1500].splitlines() if x.strip()][:8]
    return any(len(x) <= 50 and _clear(x) for x in lines) and bool(_NUMBER.search(text))
