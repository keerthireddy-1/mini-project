import re
from datetime import datetime, timezone, timedelta
from urllib.parse import urlparse, quote_plus, unquote

import requests
import feedparser
import trafilatura


HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
    )
}

# ---------------------------------------------------------------
# SOURCE LISTS
# ---------------------------------------------------------------

TRUSTED = {
    "thehindu.com": "The Hindu",
    "indianexpress.com": "The Indian Express",
    "timesofindia.indiatimes.com": "Times of India",
    "hindustantimes.com": "Hindustan Times",
    "ndtv.com": "NDTV",
    "indiatoday.in": "India Today",
    "news18.com": "News18",
    "deccanherald.com": "Deccan Herald",
    "telegraphindia.com": "The Telegraph India",
    "livemint.com": "Mint",
    "business-standard.com": "Business Standard",
    "economictimes.indiatimes.com": "Economic Times",
    "thehindubusinessline.com": "BusinessLine",
    "theprint.in": "ThePrint",
    "scroll.in": "Scroll",
    "thewire.in": "The Wire",
    "firstpost.com": "Firstpost",
    "businesstoday.in": "Business Today",
    "prajavani.net": "Prajavani",
    "vijaykarnataka.com": "Vijay Karnataka",
    "udayavani.com": "Udayavani",
    "bhaskar.com": "Dainik Bhaskar",
    "amarujala.com": "Amar Ujala",
    "jagran.com": "Dainik Jagran",
    "pib.gov.in": "PIB",
    "rbi.org.in": "Reserve Bank of India",
    "ptinews.com": "PTI",
    "aninews.in": "ANI",
    "imd.gov.in": "India Meteorological Department",
    "mausam.imd.gov.in": "India Meteorological Department",
    "reuters.com": "Reuters",
    "apnews.com": "Associated Press",
    "bbc.com": "BBC",
    "bbc.co.uk": "BBC",
}

FACT_CHECKERS = {
    "boomlive.in": "BOOM",
    "altnews.in": "Alt News",
    "factly.in": "Factly",
    "newschecker.in": "Newschecker",
    "vishvasnews.com": "Vishvas News",
    "factchecker.in": "FactChecker.in",
    "factcrescendo.com": "Fact Crescendo",
    "newsmeter.in": "NewsMeter",
    "logicallyfacts.com": "Logically Facts",
}

INDIAN_DOMAINS = {
    "thehindu.com", "indianexpress.com",
    "timesofindia.indiatimes.com", "hindustantimes.com",
    "ndtv.com", "indiatoday.in", "news18.com",
    "deccanherald.com", "telegraphindia.com",
    "livemint.com", "business-standard.com",
    "economictimes.indiatimes.com",
    "thehindubusinessline.com", "theprint.in",
    "scroll.in", "thewire.in", "firstpost.com",
    "businesstoday.in", "prajavani.net", "vijaykarnataka.com",
    "udayavani.com", "bhaskar.com", "amarujala.com", "jagran.com",
    "pib.gov.in", "rbi.org.in", "ptinews.com", "aninews.in",
}

IMD_DOMAINS = {"imd.gov.in", "mausam.imd.gov.in"}

STOP_WORDS = set("""
the and for that this with from have has had was were are will would
could should into over after before about their they them his her its
our your you not but all any can out new says said say amid more than
been also who what when where which while per via published article
today india latest news report according across
""".split())

QUERY_STOP = {
    "the", "is", "are", "was", "were", "has", "have", "had", "and", "or",
    "of", "to", "in", "on", "for", "from", "by", "with", "a", "an", "all",
    "this", "that", "will", "would", "can", "could", "should", "it", "its",
    "as", "at", "be", "been", "being", "said", "new", "today", "people",
    "their", "they", "them", "he", "she", "we", "you", "not", "able",
    "announced", "issued", "according", "must", "government", "india",
    "indian", "after", "over", "also", "but", "which", "who", "what",
    "when", "where", "there", "these", "those", "than", "then", "into",
}

CURRENT_PHRASES = [
    "today", "right now", "currently", "at present", "tomorrow",
    "tonight", "breaking news", "just announced", "this morning",
    "this evening", "latest update", "live update", "happening now",
]

WEATHER_TERMS = [
    "cyclone", "storm", "heavy rain", "rainfall", "flood", "heatwave",
    "heat wave", "weather warning", "imd alert", "red alert",
    "orange alert", "yellow alert", "thunderstorm", "landfall",
]

FALSE_HEADLINE_TERMS = [
    "false claim", "claim is false", "fake claim", "fake news",
    "false information", "false rumour", "false rumor",
    "misleading claim", "fabricated claim", "hoax", "debunked",
    "proven false", "fact check", "fact-check", "not true",
    "no, ", "viral message", "viral post",
    # Kannada
    "ಸುಳ್ಳು", "ನಕಲಿ", "ಸತ್ಯಾಸತ್ಯತೆ",
    # Hindi
    "फर्जी", "झूठ", "अफवाह", "भ्रामक", "फेक",
]

# Words that make a headline a fact-check, but not by themselves "false".
# (kept out of FALSE_HEADLINE_TERMS on purpose)

HOAX_RULES = [
    (r"\b(from today|starting today|with immediate effect|"
     r"effective immediately|immediately|urgent)\b",
     "Urgent timing language ('from today', 'immediately')"),
    (r"\ball (the )?(people|citizens|banks|accounts|customers)\b|\beveryone\b",
     "Sweeping claim about everyone or all banks"),
    (r"\b(permanently|forever|for good)\b",
     "Extreme permanence ('permanently')"),
    (r"\b(closed|blocked|banned|frozen|cancelled|suspended|seized)\b",
     "Drastic penalty or restriction"),
    (r"\b(must|mandatory|compulsory|compulsorily)\b",
     "Forceful compliance wording"),
    (r"\b(forward|share (this|it)|share with (everyone|all))\b",
     "Asks readers to forward or share"),
    (r"\b(free (of cost)?|100% (free|true|guaranteed)|guaranteed)\b",
     "Too-good-to-be-true wording"),
]

AUTHORITY = (
    r"\b(rbi|reserve bank|government|ministry|supreme court|sebi|"
    r"prime minister|finance minister|uidai|election commission)\b"
)

SOURCE_CUES = (
    r"\b(according to|press release|circular|notification|"
    r"notified|gazette|pib|said in a statement)\b|https?://"
)

ATTRIBUTION_PATTERNS = [
    r"\baccording to\b",
    r"\b(?:officials|police|researchers|experts|scientists|ministry|"
    r"government|authorities|spokesperson|governor|minister|the report|"
    r"the study)\s+(?:have\s+|has\s+|had\s+)?"
    r"(?:said|say|stated|state|announced|confirm|confirmed|reported|"
    r"report|revealed|found|emphasised|emphasized)\b",
    r"\b(?:said|stated|announced|confirmed|reported)\s+"
    r"(?:the|a|an)?\s*(?:official|spokesperson|minister|governor|researcher)\b",
    r"\b(?:announced|said|stated)\s+after\s+the\b",
]

DATE_PATTERNS = [
    r"(?:published(?:\s+on)?|date|posted|updated)\s*[:\-]?\s*"
    r"(\d{1,2}\s+[A-Za-z]+\s+\d{4})",
    r"(?:published(?:\s+on)?|date|posted|updated)\s*[:\-]?\s*"
    r"([A-Za-z]+\s+\d{1,2},?\s+\d{4})",
    r"(?:published(?:\s+on)?|date|posted|updated)\s*[:\-]?\s*"
    r"(\d{1,2}[/-]\d{1,2}[/-]\d{4})",
    r"(?:published(?:\s+on)?|date|posted|updated)\s*[:\-]?\s*"
    r"(\d{4}-\d{2}-\d{2})",
]


# ---------------------------------------------------------------
# SMALL HELPERS
# ---------------------------------------------------------------

def domain_of(url):
    host = urlparse(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def lookup(domain, table):
    if not domain:
        return None

    for key, name in table.items():
        if domain == key or domain.endswith("." + key):
            return name

    return None


def is_indian_domain(domain):
    return any(
        domain == item or domain.endswith("." + item)
        for item in INDIAN_DOMAINS
    )


def words(value):
    return {
        word for word in re.findall(
            r"[\w\u0900-\u097F\u0C80-\u0CFF]+",
            str(value).lower(),
            flags=re.UNICODE,
        )
        if len(word) > 1 and word not in STOP_WORDS
    }


def fmt(value):
    if not value:
        return "Date unknown"
    return value.strftime("%d %b %Y, %H:%M IST")


# ---------------------------------------------------------------
# LANGUAGE DETECTION + TRANSLATION
# ---------------------------------------------------------------

def detect_lang(text):
    kn = hi = other = latin = 0

    for ch in text:
        if "\u0C80" <= ch <= "\u0CFF":
            kn += 1
        elif "\u0900" <= ch <= "\u097F":
            hi += 1
        elif ch.isascii():
            if ch.isalpha():
                latin += 1
        elif ch.isalpha():
            other += 1

    total = kn + hi + other + latin

    if total == 0:
        return "en"
    if kn / total > 0.2:
        return "kn"
    if hi / total > 0.2:
        return "hi"
    if other / total > 0.2:
        return "auto"

    return "en"


def split_chunks(text, size=700, max_chunks=4):
    parts = re.split(r"(?<=[.!?\u0964])\s+", text)

    chunks = []
    current = ""

    for part in parts:
        if current and len(current) + len(part) + 1 > size:
            chunks.append(current)
            current = part
        else:
            current = (current + " " + part).strip()

    if current:
        chunks.append(current)

    final = []

    for chunk in chunks:
        while len(chunk) > size:
            final.append(chunk[:size])
            chunk = chunk[size:]
        final.append(chunk)

    return final[:max_chunks]


def translate_to_english(text, lang):
    """Returns (english_text, ok)."""

    if not text or not text.strip():
        return "", True

    url = "https://translate.googleapis.com/translate_a/single"
    out = []

    try:
        for chunk in split_chunks(text):
            params = {"client": "gtx", "sl": lang, "tl": "en", "dt": "t"}

            try:
                response = requests.post(
                    url, params=params, data={"q": chunk},
                    headers=HEADERS, timeout=15,
                )
                response.raise_for_status()
            except requests.RequestException:
                params["q"] = chunk
                response = requests.get(
                    url, params=params, headers=HEADERS, timeout=15,
                )
                response.raise_for_status()

            data = response.json()

            out.append(" ".join(
                part[0] for part in data[0] if part and part[0]
            ))

    except Exception as exc:
        print("Translation failed:", exc)
        return "", False

    return " ".join(out).strip(), True


# ---------------------------------------------------------------
# DATES
# ---------------------------------------------------------------

def parse_article_date(value):
    if not value:
        return None

    value = str(value).strip()

    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo:
            parsed = parsed.astimezone().replace(tzinfo=None)
        return parsed
    except ValueError:
        pass

    formats = [
        "%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d %b %Y", "%d %B %Y",
        "%B %d, %Y", "%B %d %Y", "%d-%m-%Y", "%d/%m/%Y", "%m/%d/%Y",
    ]

    for date_format in formats:
        try:
            return datetime.strptime(value, date_format)
        except ValueError:
            continue

    return None


def extract_date_from_text(text):
    if not text:
        return ""

    for pattern in DATE_PATTERNS:
        match = re.search(pattern, text, re.IGNORECASE)

        if match:
            candidate = match.group(1).strip()

            if parse_article_date(candidate):
                return candidate

    return ""


def check_article_age(date_string):
    published = parse_article_date(date_string)

    if published is None:
        return {
            "published_date": "Unknown",
            "age_days": None,
            "status": "Date unavailable",
        }

    age = (datetime.now().date() - published.date()).days

    if age < 0:
        status = "Future-dated article"
    elif age <= 1:
        status = "Very recent"
    elif age <= 7:
        status = "Recent"
    else:
        status = "Historical article"

    return {
        "published_date": published.strftime("%d %B %Y"),
        "age_days": age,
        "status": status,
    }


def detect_outdated_claim(text, date_info):
    phrases = [p for p in CURRENT_PHRASES if p in text.lower()]
    age = date_info.get("age_days")

    if age is not None and age > 7 and phrases:
        return {
            "is_outdated": True,
            "reason": (
                "The article is more than 7 days old and contains "
                "time-sensitive wording: " + ", ".join(phrases)
            ),
        }

    if age is None and phrases:
        return {
            "is_outdated": False,
            "reason": (
                "Time-sensitive wording was found, but the publication "
                "date is unavailable."
            ),
        }

    return {
        "is_outdated": False,
        "reason": "No clear outdated-claim signal detected",
    }


# ---------------------------------------------------------------
# TEXT EXTRACTION / QUERIES
# ---------------------------------------------------------------

def extract_headline(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]

    if not lines:
        return ""

    first = lines[0]

    if len(first) > 180:
        return ""

    if extract_date_from_text(first):
        return ""

    if first.lower().startswith(("published:", "date:", "updated:")):
        return ""

    return first


def remove_date_metadata(text):
    cleaned = text or ""

    for pattern in DATE_PATTERNS:
        cleaned = re.sub(pattern, " ", cleaned, flags=re.IGNORECASE)

    cleaned = re.sub(
        r"\b(published|publication date|updated|posted)\b\s*[:\-]?",
        " ", cleaned, flags=re.IGNORECASE,
    )

    return re.sub(r"\s+", " ", cleaned).strip()


def native_query(title, text):
    """Query in the original script (used for Kannada / Hindi news)."""

    base = title or extract_headline(text)

    if not base:
        sentences = re.split(r"(?<=[.!?\u0964])\s+", text)
        base = " ".join(sentences[:1])

    base = re.sub(
        r"[^\w\s\u0900-\u097F\u0C80-\u0CFF'-]", " ", base,
        flags=re.UNICODE,
    )

    return " ".join(base.split()[:14])


def keywords(text, limit=12):
    out = []

    for word in re.findall(r"[A-Za-z0-9]+", str(text).lower()):
        if word in QUERY_STOP or word in out:
            continue

        if len(word) < 2 and not word.isdigit():
            continue

        out.append(word)

        if len(out) >= limit:
            break

    return out


def entity_keywords(text, limit=10):
    out = []

    for word in re.findall(
        r"\b[A-Z][A-Za-z]{2,}\b|\b\d[\d,.]*%?", str(text)[:800]
    ):
        word = word.lower().strip(".,")

        if not word or word in QUERY_STOP or word in out:
            continue

        out.append(word)

        if len(out) >= limit:
            break

    return out


def first_sentences(text, count=2):
    sentences = re.split(r"(?<=[.!?])\s+", str(text).strip())
    return " ".join(sentences[:count])


# ---------------------------------------------------------------
# FETCH + SEARCH
# ---------------------------------------------------------------

def fetch_article(url):
    try:
        response = requests.get(url, headers=HEADERS, timeout=20)
        response.raise_for_status()

    except requests.RequestException as exc:
        return None, f"Could not open article: {exc.__class__.__name__}"

    content = trafilatura.extract(
        response.text, include_comments=False,
    ) or ""

    metadata = trafilatura.extract_metadata(response.text)

    title = ""
    published = ""

    if metadata:
        title = metadata.title or ""
        published = metadata.date or ""

    if len(content) < 80 and not title:
        return None, "Could not extract readable article content"

    return {
        "title": title.strip(),
        "text": content.strip(),
        "date": published,
    }, None


def search_news(query, lang="en", limit=30, qref=None):
    if not query or len(query.strip()) < 3:
        return None

    if lang not in ("en", "hi", "kn"):
        lang = "en"

    url = (
        "https://news.google.com/rss/search?q="
        + quote_plus(query)
        + f"&hl={lang}&gl=IN&ceid=IN:{lang}"
    )

    try:
        response = requests.get(url, headers=HEADERS, timeout=20)
        response.raise_for_status()

    except requests.RequestException:
        return None

    feed = feedparser.parse(response.content)
    results = []

    for entry in feed.entries[:limit]:
        source_info = entry.get("source", {}) or {}

        source_name = source_info.get("title", "") or ""
        source_url = source_info.get("href", "") or ""
        title = entry.get("title", "") or ""

        suffix = " - " + source_name

        if source_name and title.endswith(suffix):
            title = title[:-len(suffix)]

        published = None

        if entry.get("published_parsed"):
            try:
                published = datetime(
                    *entry.published_parsed[:6], tzinfo=timezone.utc,
                ).astimezone().replace(tzinfo=None)
            except (TypeError, ValueError):
                pass

        domain = domain_of(source_url)

        results.append({
            "title": title.strip(),
            "link": entry.get("link", ""),
            "source": source_name or domain or "Unknown",
            "domain": domain,
            "published": published,
            "is_indian": is_indian_domain(domain),
            "qref": qref or query,
        })

    return results


def classify_relevance(query, article_title):
    stop_words = {
        "the", "is", "are", "was", "were", "has", "have", "had", "and",
        "or", "of", "to", "in", "on", "for", "from", "by", "with", "a",
        "an", "all", "this", "that", "will", "would", "can", "could",
        "should", "it", "its", "as", "at", "be", "been", "being",
        "said", "new", "today", "india", "indian",
    }

    query_words = words(query) - stop_words
    title_words = words(article_title) - stop_words

    if not query_words or not title_words:
        return "none", 0.0

    common = query_words & title_words

    title_coverage = len(common) / len(title_words)
    query_coverage = len(common) / len(query_words)

    score = title_coverage * 0.65 + query_coverage * 0.35

    if len(common) >= 3 and title_coverage >= 0.35:
        return "direct", score

    if len(common) >= 2 and title_coverage >= 0.20:
        return "related", score

    return "none", score


# ---------------------------------------------------------------
# SIGNALS
# ---------------------------------------------------------------

def style_signals(text):
    hits = []
    tokens = text.split()

    capital_words = [
        word for word in tokens
        if len(re.sub(r"[^A-Za-z]", "", word)) >= 4
        and re.sub(r"[^A-Za-z]", "", word).isupper()
    ]

    if len(tokens) >= 8 and len(capital_words) / len(tokens) > 0.15:
        hits.append((
            "Excessive capital letters",
            "A large part of the text is in capital letters.",
        ))

    if text.count("!") >= 3:
        hits.append((
            "Excessive exclamation marks",
            "Repeated exclamation marks can indicate sensational writing.",
        ))

    clickbait = [
        "you won't believe", "share this", "before it gets deleted",
        "they don't want you to know", "forward this message",
        "must share", "100% true", "miracle cure", "insiders reveal",
        "urgent message",
    ]

    lower = text.lower()

    for phrase in clickbait:
        if phrase in lower:
            hits.append((
                "Sensational or pressure-based wording",
                f'The text contains "{phrase}".',
            ))
            break

    return hits


def hoax_red_flags(text):
    t = str(text).lower()

    flags = [msg for pattern, msg in HOAX_RULES if re.search(pattern, t)]

    if re.search(AUTHORITY, t) and not re.search(SOURCE_CUES, t):
        flags.append("Names an authority but cites no notification or link")

    return flags


def has_attribution(text):
    lower = text.lower()
    return any(re.search(p, lower) for p in ATTRIBUTION_PATTERNS)


def is_false_factcheck_headline(title):
    lower = title.lower()
    return any(phrase in lower for phrase in FALSE_HEADLINE_TERMS)


def is_weather_claim(text):
    lower = text.lower()
    return any(term in lower for term in WEATHER_TERMS)


def get_model_prediction(predict_fn, content):
    try:
        result = predict_fn(content)

        if isinstance(result, dict):
            return {
                "misleading": bool(result.get("misleading", False)),
                "confidence": result.get("confidence", 0),
            }

        if isinstance(result, str):
            misleading = result.lower() in {"fake", "misleading", "false"}
        else:
            misleading = bool(result)

        return {"misleading": misleading, "confidence": 0}

    except Exception as exc:
        return {"misleading": False, "confidence": 0, "error": str(exc)}


def clean_article_list(article_list):
    return [
        {
            "source": item["source"],
            "title": item["title"],
            "link": item["link"],
            "when": fmt(item["published"]),
            "flag_false": item.get("flag_false", False),
        }
        for item in article_list[:8]
    ]


# ---------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------

def analyse_input(raw, predict_fn):
    raw = raw.strip()

    is_link = bool(re.match(r"^https?://\S+$", raw))

    title = ""
    text = ""
    date = ""
    domain = ""
    notes = []
    article_fetched = False

    # ---------- 1. INPUT EXTRACTION ----------

    if is_link:
        domain = domain_of(raw)

        article, error = fetch_article(raw)

        if article:
            article_fetched = True
            title = article["title"]
            text = article["text"]
            date = article["date"] or extract_date_from_text(text)

        else:
            title = unquote(urlparse(raw).path.split("/")[-1])
            title = re.sub(r"[-_]+", " ", title)
            title = re.sub(r"\.(html|htm)$", "", title)

            if len(title.split()) < 3:
                return {
                    "error": f"{error}. Please paste the article text instead."
                }

            text = title
            notes.append(error)

    else:
        text = raw
        title = extract_headline(text)
        date = extract_date_from_text(text)

    body = remove_date_metadata(text)

    content = " ".join(part for part in [title, body] if part).strip()

    if len(content) < 15:
        return {
            "error": "Please provide a news article link or a longer article text."
        }

    # ---------- 2. LANGUAGE + TRANSLATION ----------

    lang = detect_lang(content)

    english_text = content
    english_title = title
    translation_ok = True

    if lang != "en":
        english_text, translation_ok = translate_to_english(content, lang)

        if title:
            english_title, _ = translate_to_english(title, lang)

        if not translation_ok or not english_text:
            notes.append(
                "Translation to English failed, so checks are limited."
            )
            english_text = ""
            english_title = ""
        else:
            print("Translation successful (" + lang + " -> en)")

    # ---------- 3. DATE ----------

    date_info = check_article_age(date)
    outdated_info = detect_outdated_claim(english_text or content, date_info)

    # ---------- 4. MACHINE LEARNING ----------

    if lang == "hi":
        ml_input = content
    elif english_text:
        ml_input = english_text
    else:
        ml_input = content

    pred = get_model_prediction(predict_fn, ml_input)

    # ---------- 5. SEARCH QUERIES ----------

    base_en = english_title or first_sentences(english_text, 2)

    main_words = keywords(base_en, 12)

    if len(main_words) < 3:
        main_words = keywords(first_sentences(english_text, 3), 12)

    q_main = " ".join(main_words)
    q_entities = " ".join(entity_keywords(english_text))
    q_native = native_query(title, body) if lang in ("kn", "hi") else ""

    print("FINAL SEARCH QUERY:", q_main)

    weather_search = is_weather_claim(english_text or content)

    searches = []

    if q_main:
        searches.append(search_news(q_main, "en", qref=q_main))
        searches.append(search_news(q_main + " India", "en", qref=q_main))
        searches.append(search_news(q_main + " fact check", "en", qref=q_main))
        searches.append(search_news(
            q_main + " (site:boomlive.in OR site:altnews.in OR "
            "site:factly.in OR site:newschecker.in OR "
            "site:vishvasnews.com OR site:factcrescendo.com)",
            "en", qref=q_main,
        ))

        if q_entities and q_entities != q_main:
            searches.append(search_news(q_entities, "en", qref=q_main))

        if weather_search:
            searches.append(search_news(
                q_main + " (site:imd.gov.in OR site:mausam.imd.gov.in)",
                "en", qref=q_main,
            ))

    if q_native:
        searches.append(search_news(q_native, lang, qref=q_native))

    all_results = []

    for result_list in searches:
        if result_list:
            all_results.extend(result_list)

    search_ok = any(result is not None for result in searches)

    # ---------- 6. MATCHING ----------

    trusted = []
    fact_checks = []
    related = []
    official_weather = []

    seen = set()

    for item in all_results:
        key = (item.get("link", ""), item.get("title", ""))

        if key in seen:
            continue

        seen.add(key)

        match_type, score = classify_relevance(item["qref"], item["title"])

        if match_type == "none":
            continue

        item["match_type"] = match_type
        item["match_score"] = round(score, 3)
        item["flag_false"] = is_false_factcheck_headline(item["title"])

        factchecker = lookup(item["domain"], FACT_CHECKERS)
        trusted_name = lookup(item["domain"], TRUSTED)
        official_name = lookup(
            item["domain"], {d: "IMD" for d in IMD_DOMAINS}
        )

        if factchecker and match_type == "direct":
            fact_checks.append(item)

        elif official_name and weather_search:
            if match_type == "direct":
                official_weather.append(item)
            else:
                related.append(item)

        elif trusted_name and match_type == "direct":
            trusted.append(item)

        elif match_type == "related":
            related.append(item)

    trusted.sort(key=lambda item: not item["is_indian"])

    indian_sources = sorted({i["source"] for i in trusted if i["is_indian"]})
    trusted_sources = sorted({i["source"] for i in trusted})

    fact_flagged = any(i["flag_false"] for i in fact_checks)
    flagged_sources = sorted({
        i["source"] for i in fact_checks if i["flag_false"]
    })

    scan_text = english_text or content

    style_hits = style_signals(scan_text)
    attributed = has_attribution(scan_text)
    red_flags = hoax_red_flags(scan_text)
    has_authority = bool(re.search(AUTHORITY, scan_text.lower()))

    site_trusted = lookup(domain, TRUSTED) if is_link else None

    recent_cut = datetime.now() - timedelta(days=7)
    recent_trusted = [
        i for i in trusted
        if i["published"] and i["published"] >= recent_cut
    ]

    # ---------- 7. SCORING ----------
    # Positive points = more likely FAKE. Negative = more likely TRUE.

    signals = []

    def sig(label, points, detail):
        signals.append({"label": label, "points": points, "detail": detail})

    if fact_flagged:
        sig(
            "Fact-checker headline disputes a matching claim", 40,
            "Matching fact-check headline from "
            + ", ".join(flagged_sources)
            + " calls a related claim false or misleading.",
        )
    elif fact_checks:
        sig(
            "Fact-checkers have covered a matching claim", 5,
            "A fact-checking article matches strongly. Read its conclusion.",
        )

    n_trusted = len(trusted_sources)

    if n_trusted >= 3:
        sig(
            f"{n_trusted} established outlets report this", -35,
            "Publishers: " + ", ".join(trusted_sources),
        )
    elif n_trusted == 2:
        sig(
            "2 established outlets report this", -28,
            "Publishers: " + ", ".join(trusted_sources),
        )
    elif n_trusted == 1:
        sig(
            "1 established outlet reports this", -12,
            "Publisher: " + trusted_sources[0],
        )
    elif search_ok:
        penalty = 12 if (has_authority or red_flags) else 5
        sig(
            "No established outlet reports this", penalty,
            "No strongly matching headline from established news sources. "
            "Important national claims are normally widely reported.",
        )

    if indian_sources:
        sig(
            "Indian news publishers among the matches", -5,
            "Indian publishers: " + ", ".join(indian_sources),
        )

    if recent_trusted:
        sig(
            "Coverage is recent (last 7 days)", -4,
            f"{len(recent_trusted)} matching articles from the last 7 days.",
        )

    if official_weather:
        sig(
            "Official IMD result matches", -15,
            "A matching IMD result was found. Check location and validity.",
        )

    if is_link:
        if site_trusted and article_fetched:
            sig(
                f"Published by an established source: {site_trusted}", -25,
                "The domain is on the established-source list. "
                "This does not guarantee every article is accurate.",
            )
        elif not site_trusted:
            sig(
                f"Unfamiliar publisher: {domain}", 5,
                "The domain is not on the established-source list.",
            )

    if red_flags:
        sig(
            f"Hoax-style wording ({len(red_flags)} signals)",
            min(35, 7 * len(red_flags)),
            "; ".join(red_flags) + ".",
        )

    if style_hits:
        sig(
            "Sensational writing style", min(16, 8 * len(style_hits)),
            "; ".join(title for title, _ in style_hits) + ".",
        )

    if attributed:
        sig(
            "Attribution language found", -8,
            "The text says who made the statements (for example 'said', "
            "'according to'). This does not verify the source.",
        )
    else:
        sig(
            "No clear attribution", 3,
            "The text does not clearly say who made its claims.",
        )

    if outdated_info["is_outdated"]:
        sig(
            "Potentially outdated information", 15,
            outdated_info["reason"],
        )

    if not pred.get("error"):
        conf = float(pred.get("confidence") or 0)

        if pred.get("misleading"):
            sig(
                "Text classifier leans misleading (weak signal)",
                round(conf / 100 * 10),
                "The writing pattern resembles misleading text. "
                "This is not proof.",
            )
        else:
            sig(
                "Text classifier leans genuine (weak signal)",
                -round(conf / 100 * 5),
                "The writing pattern resembles ordinary news text. "
                "This is not proof.",
            )

    fake = 45 + sum(s["points"] for s in signals)
    fake = max(2, min(98, fake))

    if not search_ok:
        # Without any search results, stay close to the middle.
        fake = max(35, min(65, fake))

    fake = int(round(fake))
    true = 100 - fake

    if fake >= 70:
        verdict, level, label = "Fake", "bad", "FAKE"
    elif fake >= 55:
        verdict, level, label = "Likely Fake", "bad", "FAKE"
    elif fake > 45:
        verdict, level, label = "Uncertain - Verify Further", "warn", "UNCERTAIN"
    elif fake > 30:
        verdict, level, label = "Likely Genuine", "good", "TRUE"
    else:
        verdict, level, label = "Genuine", "good", "TRUE"

    if fake >= 55:
        confidence = fake
    elif fake <= 45:
        confidence = true
    else:
        confidence = 50

    confidence_label = f"{fake}% fake  |  {true}% true"

    # ---------- 8. REASONS (what the page lists) ----------

    reasons = []

    for s in sorted(signals, key=lambda s: -abs(s["points"])):
        if s["points"] > 0:
            level_name = "bad" if s["points"] >= 10 else "warn"
        elif s["points"] < 0:
            level_name = "good"
        else:
            level_name = "warn"

        sign = "+" if s["points"] > 0 else ""

        reasons.append({
            "level": level_name,
            "title": f'{s["label"]} ({sign}{s["points"]} fake points)',
            "detail": s["detail"],
        })

    if date_info["age_days"] is None:
        reasons.append({
            "level": "warn",
            "title": "Publication date unavailable",
            "detail": (
                "The article date could not be extracted. The system will "
                "not assume the claim is current or historical."
            ),
        })
    else:
        reasons.append({
            "level": "warn" if date_info["age_days"] > 7 else "good",
            "title": "Article date: " + date_info["published_date"],
            "detail": f'Published {date_info["age_days"]} days ago.',
        })

    if lang != "en":
        names = {"kn": "Kannada", "hi": "Hindi", "auto": "another language"}
        reasons.append({
            "level": "good" if translation_ok else "warn",
            "title": f"Input language: {names.get(lang, lang)}",
            "detail": (
                "Translated to English for checking and search."
                if translation_ok else
                "Translation failed, so checks were limited."
            ),
        })

    if not search_ok:
        reasons.append({
            "level": "warn",
            "title": "News search unavailable",
            "detail": "The system could not retrieve news search results.",
        })

    if related and not trusted:
        reasons.append({
            "level": "warn",
            "title": "Related coverage found, but not direct confirmation",
            "detail": (
                f"Found {len(related)} articles sharing some topic keywords. "
                "They are not counted as confirming this claim."
            ),
        })

    if pred.get("error"):
        reasons.append({
            "level": "warn",
            "title": "ML analysis unavailable",
            "detail": "The text classifier could not analyse this input.",
        })

    # ---------- 9. TIMELINE + GRAPH ----------

    items = []

    for kind, article_list in [
        ("trusted", trusted),
        ("factcheck", fact_checks),
        ("official", official_weather),
        ("related", related[:5]),
    ]:
        for item in article_list:
            items.append({**item, "kind": kind})

    items.sort(
        key=lambda item: (
            item["published"] is None,
            item["published"] or datetime.max,
        )
    )

    timeline = [
        {
            "when": fmt(item["published"]),
            "source": item["source"],
            "title": item["title"],
            "link": item["link"],
            "kind": item["kind"],
        }
        for item in items[:15]
    ]

    nodes = [{
        "id": 0,
        "label": f"Claim ({fake}% fake)",
        "color": "#d92d3a" if fake >= 55 else
                 ("#e67e22" if fake > 45 else "#2ecc71"),
        "size": 26,
    }]

    edges = []
    source_items = {}

    for item in items:
        if item["source"] not in source_items:
            source_items[item["source"]] = item

    colors = {
        "trusted": "#2ecc71",
        "factcheck": "#1d6fdc",
        "official": "#16a085",
        "related": "#e67e22",
        "other": "#95a5a6",
    }

    for index, (source, item) in enumerate(source_items.items(), start=1):
        nodes.append({
            "id": index,
            "label": f"{index}. {source}",
            "color": colors[item["kind"]],
            "size": 18,
            "title": item["title"],
        })
        edges.append({"from": 0, "to": index})

    dated = [item["published"] for item in items if item["published"]]

    if items:
        spread_summary = (
            f"Found {len(items)} related news articles "
            f"from {len(source_items)} outlets."
        )

        if dated:
            spread_summary += (
                f" Coverage dates range from {fmt(min(dated))} "
                f"to {fmt(max(dated))}."
            )

        spread_summary += (
            " Related coverage does not establish confirmed social sharing."
        )

    elif search_ok:
        spread_summary = "No sufficiently matching news coverage was found."

    else:
        spread_summary = "News search was unavailable."

    # ---------- 10. REPORT ----------

    return {
        "input_type": "link" if is_link else "text",
        "language": lang,
        "domain": domain,
        "title": title,
        "excerpt": content[:300] + "..." if len(content) > 300 else content,
        "english_text": english_text[:600],
        "date": date,
        "date_verification": date_info,
        "outdated_verification": outdated_info,
        "verdict": verdict,
        "label": label,
        "level": level,
        "fake_score": fake,
        "true_score": true,
        "confidence": confidence,
        "confidence_label": confidence_label,
        "score_breakdown": [
            {"label": s["label"], "points": s["points"]} for s in signals
        ],
        "model_confidence": pred["confidence"],
        "reasons": reasons,
        "trusted": clean_article_list(trusted),
        "fact_checks": clean_article_list(fact_checks),
        "related": clean_article_list(related),
        "official_sources": clean_article_list(official_weather),
        "timeline": timeline,
        "graph": {"nodes": nodes, "edges": edges},
        "spread_summary": spread_summary,
        "query": q_main,
        "notes": notes,
    }