import re
from datetime import datetime, timezone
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
    "pib.gov.in": "PIB",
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
}

INDIAN_DOMAINS = {
    "thehindu.com", "indianexpress.com",
    "timesofindia.indiatimes.com", "hindustantimes.com",
    "ndtv.com", "indiatoday.in", "news18.com",
    "deccanherald.com", "telegraphindia.com",
    "livemint.com", "business-standard.com",
    "economictimes.indiatimes.com",
    "thehindubusinessline.com", "theprint.in",
    "scroll.in", "thewire.in", "firstpost.in",
    "pib.gov.in", "ptinews.com", "aninews.in",
}

IMD_DOMAINS = {
    "imd.gov.in",
    "mausam.imd.gov.in",
}

STOP_WORDS = set("""
the and for that this with from have has had was were are will would
could should into over after before about their they them his her its
our your you not but all any can out new says said say amid more than
been also who what when where which while per via published article
today india latest news report according across into from
""".split())

CURRENT_PHRASES = [
    "today", "right now", "currently", "at present",
    "tomorrow", "tonight", "breaking news", "just announced",
    "this morning", "this evening", "latest update",
    "live update", "happening now",
]

WEATHER_TERMS = [
    "cyclone", "storm", "heavy rain", "rainfall", "flood",
    "heatwave", "heat wave", "weather warning", "imd alert",
    "red alert", "orange alert", "yellow alert",
    "thunderstorm", "landfall",
]

FALSE_HEADLINE_TERMS = [
    "false claim", "claim is false", "fake claim",
    "fake news", "false information", "false rumour",
    "false rumor", "misleading claim", "fabricated claim",
    "hoax", "debunked", "proven false",
]

ATTRIBUTION_PATTERNS = [
    r"\baccording to\b",

    r"\b(?:officials|police|researchers|experts|scientists|"
    r"ministry|government|authorities|faculty members|"
    r"industry experts|the report|the study)\s+"
    r"(?:have\s+|has\s+|had\s+)?"
    r"(?:said|say|stated|state|announced|confirm|confirmed|"
    r"reported|report|revealed|found|emphasised|emphasized)\b",

    r"\b(?:said|stated|announced|confirmed|reported)\s+"
    r"(?:the|a|an)\s+(?:official|spokesperson|minister|researcher)\b",

    r"\b(?:the|a)\s+(?:official|government|ministry|company|"
    r"university|institution)\s+(?:announced|confirmed|stated)\b",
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
        word for word in re.findall(r"[a-z0-9]+", str(value).lower())
        if len(word) > 2 and word not in STOP_WORDS
    }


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
        "%Y-%m-%d",
        "%Y-%m-%d %H:%M:%S",
        "%d %b %Y",
        "%d %B %Y",
        "%B %d, %Y",
        "%B %d %Y",
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%m/%d/%Y",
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
    phrases = [
        phrase for phrase in CURRENT_PHRASES
        if phrase in text.lower()
    ]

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


def extract_headline(text):
    """
    Treat the first non-empty line as a headline when it looks like one.
    """
    lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip()
    ]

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
        cleaned = re.sub(
            pattern,
            " ",
            cleaned,
            flags=re.IGNORECASE,
        )

    cleaned = re.sub(
        r"\b(published|publication date|updated|posted)\b\s*[:\-]?",
        " ",
        cleaned,
        flags=re.IGNORECASE,
    )

    return re.sub(r"\s+", " ", cleaned).strip()


def make_query(title, text):
    """
    Search with the headline only.
    Do not use the full article body as the query.
    """
    base = title or extract_headline(text)

    if not base:
        cleaned = remove_date_metadata(text)
        sentences = re.split(r"(?<=[.!?])\s+", cleaned)
        base = " ".join(sentences[:1])

    base = re.sub(r"[^\w\s'-]", " ", base)
    return " ".join(base.split()[:14])


def fetch_article(url):
    try:
        response = requests.get(
            url,
            headers=HEADERS,
            timeout=20,
        )
        response.raise_for_status()

    except requests.RequestException as exc:
        return None, (
            f"Could not open article: {exc.__class__.__name__}"
        )

    content = trafilatura.extract(
        response.text,
        include_comments=False,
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


def search_news(query, limit=30):
    if not query or len(query.strip()) < 3:
        return None

    url = (
        "https://news.google.com/rss/search?q="
        + quote_plus(query)
        + "&hl=en-IN&gl=IN&ceid=IN:en"
    )

    try:
        response = requests.get(
            url,
            headers=HEADERS,
            timeout=20,
        )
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
                    *entry.published_parsed[:6],
                    tzinfo=timezone.utc,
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
        })

    return results


def relevance_score(query, article_title):
    query_words = words(query)
    title_words = words(article_title)

    if not query_words or not title_words:
        return 0.0

    common = query_words & title_words

    coverage = len(common) / len(query_words)
    union = query_words | title_words
    jaccard = len(common) / len(union)

    return (coverage * 0.75) + (jaccard * 0.25)


def classify_relevance(query, article_title):
    """
    Three levels:
    direct: strong headline overlap
    related: some topical overlap
    none: insufficient overlap
    """
    query_words = words(query)
    title_words = words(article_title)

    if not query_words or not title_words:
        return "none", 0.0

    common = query_words & title_words
    score = relevance_score(query, article_title)
    coverage = len(common) / len(query_words)

    if (
        len(common) >= 3
        and score >= 0.48
        and coverage >= 0.55
    ):
        return "direct", score

    if (
        len(common) >= 2
        and score >= 0.20
    ):
        return "related", score

    return "none", score


def relevant_match(query, article_title):
    match_type, _ = classify_relevance(query, article_title)
    return match_type == "direct"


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
            "A large part of the text uses capital letters. "
            "This is a warning signal, not proof of false information.",
        ))

    if text.count("!") >= 3:
        hits.append((
            "Excessive exclamation marks",
            "Repeated exclamation marks can indicate sensational writing.",
        ))

    clickbait = [
        "you won't believe",
        "share this",
        "before it gets deleted",
        "they don't want you to know",
        "forward this message",
        "must share",
        "100% true",
        "miracle cure",
        "insiders reveal",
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


def has_attribution(text):
    lower = text.lower()

    return any(
        re.search(pattern, lower)
        for pattern in ATTRIBUTION_PATTERNS
    )


def is_false_factcheck_headline(title):
    lower = title.lower()

    return any(
        phrase in lower
        for phrase in FALSE_HEADLINE_TERMS
    )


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
            misleading = result.lower() in {
                "fake", "misleading", "false"
            }
        else:
            misleading = bool(result)

        return {
            "misleading": misleading,
            "confidence": 0,
        }

    except Exception as exc:
        return {
            "misleading": False,
            "confidence": 0,
            "error": str(exc),
        }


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


def fmt(value):
    if not value:
        return "Date unknown"

    return value.strftime("%d %b %Y, %H:%M IST")


def analyse_input(raw, predict_fn):
    raw = raw.strip()

    is_link = bool(
        re.match(r"^https?://\S+$", raw)
    )

    title = ""
    text = ""
    date = ""
    domain = ""
    notes = []
    article_fetched = False

    # ---------------- INPUT EXTRACTION ----------------

    if is_link:
        domain = domain_of(raw)

        article, error = fetch_article(raw)

        if article:
            article_fetched = True

            title = article["title"]
            text = article["text"]
            date = article["date"]

            if not date:
                date = extract_date_from_text(text)

        else:
            title = unquote(
                urlparse(raw).path.split("/")[-1]
            )
            title = re.sub(r"[-_]+", " ", title)
            title = re.sub(r"\.(html|htm)$", "", title)

            if len(title.split()) < 3:
                return {
                    "error": (
                        f"{error}. Please paste the article text instead."
                    )
                }

            text = title
            notes.append(error)

    else:
        text = raw

        # Extract headline before removing publication metadata.
        title = extract_headline(text)

        date = extract_date_from_text(text)

    # Remove publication-date labels from article body.
    clean_text = remove_date_metadata(text)

    content = " ".join(
        part for part in [title, clean_text] if part
    ).strip()

    if len(content) < 15:
        return {
            "error": (
                "Please provide a news article link or a longer article text."
            )
        }

    # ---------------- DATE VERIFICATION ----------------

    date_info = check_article_age(date)

    outdated_info = detect_outdated_claim(
        content,
        date_info,
    )

    # ---------------- MACHINE LEARNING ----------------

    pred = get_model_prediction(
        predict_fn,
        content,
    )

    # ---------------- SEARCH QUERY ----------------

    query = make_query(title, clean_text)

    # ---------------- NEWS SEARCH ----------------

    r1 = search_news(query)
    r2 = search_news(query + " India")
    r3 = search_news(query + " fact check")

    r4 = search_news(
        query
        + " (site:boomlive.in OR site:altnews.in "
        "OR site:factly.in OR site:newschecker.in "
        "OR site:vishvasnews.com)"
    )

    weather_search = is_weather_claim(content)
    r5 = None

    if weather_search:
        r5 = search_news(
            query
            + " (site:imd.gov.in OR site:mausam.imd.gov.in)"
        )

    result_lists = [r1, r2, r3, r4, r5]

    all_results = []

    for result_list in result_lists:
        if result_list:
            all_results.extend(result_list)

    search_ok = any(
        result is not None
        for result in result_lists
    )

    # ---------------- MATCHING ----------------

    trusted = []
    fact_checks = []
    related = []
    others = []
    official_weather = []

    seen = set()

    for item in all_results:
        key = (
            item.get("link", ""),
            item.get("title", ""),
        )

        if key in seen:
            continue

        seen.add(key)

        match_type, score = classify_relevance(
            query,
            item["title"],
        )

        item["match_type"] = match_type
        item["match_score"] = round(score, 3)
        item["flag_false"] = is_false_factcheck_headline(
            item["title"]
        )

        if match_type == "none":
            continue

        domain_name = item["domain"]

        factchecker = lookup(
            domain_name,
            FACT_CHECKERS,
        )

        trusted_name = lookup(
            domain_name,
            TRUSTED,
        )

        official_name = lookup(
            domain_name,
            {
                domain: "India Meteorological Department"
                for domain in IMD_DOMAINS
            },
        )

        # A fact-check must be a direct headline match.
        if factchecker and match_type == "direct":
            fact_checks.append(item)

        # IMD results are kept separate from general news coverage.
        elif official_name and weather_search:
            if match_type == "direct":
                official_weather.append(item)
            else:
                related.append(item)

        # Only direct matches count as supporting coverage.
        elif trusted_name and match_type == "direct":
            trusted.append(item)

        # Related coverage is displayed separately.
        elif match_type == "related":
            related.append(item)

        else:
            others.append(item)

    trusted.sort(
        key=lambda item: not item["is_indian"]
    )

    # ---------------- EVIDENCE COUNTS ----------------

    indian_sources = sorted({
        item["source"]
        for item in trusted
        if item["is_indian"]
    })

    trusted_sources = sorted({
        item["source"]
        for item in trusted
    })

    fact_flagged = any(
        item["flag_false"]
        for item in fact_checks
    )

    style_hits = style_signals(content)
    attributed = has_attribution(content)

    site_trusted = (
        lookup(domain, TRUSTED)
        if is_link else None
    )

    # ---------------- REASONS ----------------

    reasons = []

    if date_info["age_days"] is None:
        reasons.append({
            "level": "warn",
            "title": "Publication date unavailable",
            "detail": (
                "The article date could not be extracted. "
                "The system will not assume that the claim is current "
                "or historical."
            ),
        })

    else:
        reasons.append({
            "level": (
                "warn"
                if date_info["age_days"] > 7
                else "good"
            ),
            "title": (
                "Article date: "
                + date_info["published_date"]
            ),
            "detail": (
                f'Published {date_info["age_days"]} days ago. '
                "Publication date does not establish the event date."
            ),
        })

    if outdated_info["is_outdated"]:
        reasons.append({
            "level": "warn",
            "title": "Potentially outdated information",
            "detail": (
                outdated_info["reason"]
                + ". Check the original event date and current updates."
            ),
        })

    if fact_flagged:
        sources = sorted({
            item["source"]
            for item in fact_checks
            if item["flag_false"]
        })

        reasons.append({
            "level": "bad",
            "title": "Matching fact-check headline disputes the claim",
            "detail": (
                "A directly matching fact-check headline from "
                + ", ".join(sources)
                + " describes a related claim as false or misleading. "
                "Read the full fact-check before confirming its conclusion."
            ),
        })

    elif fact_checks:
        reasons.append({
            "level": "warn",
            "title": "Directly related fact-check found",
            "detail": (
                "A fact-checking article has a strong headline match. "
                "Its full conclusion still needs to be reviewed."
            ),
        })

    if indian_sources:
        reasons.append({
            "level": "good",
            "title": (
                f"Direct Indian news matches found "
                f"({len(indian_sources)} sources)"
            ),
            "detail": (
                "Matching Indian publishers: "
                + ", ".join(indian_sources)
            ),
        })

    elif trusted_sources:
        reasons.append({
            "level": "good",
            "title": "Direct established-news matches found",
            "detail": (
                "Matching publishers: "
                + ", ".join(trusted_sources)
            ),
        })

    elif related:
        reasons.append({
            "level": "warn",
            "title": "Related coverage found, but not direct confirmation",
            "detail": (
                f"Found {len(related)} articles sharing some topic keywords. "
                "They are not counted as evidence confirming this claim."
            ),
        })

    elif search_ok:
        reasons.append({
            "level": "warn",
            "title": "No sufficiently matching established news coverage",
            "detail": (
                "Search did not find a strong headline match. "
                "This does not prove that the claim is false."
            ),
        })

    else:
        reasons.append({
            "level": "warn",
            "title": "News search unavailable",
            "detail": (
                "The system could not retrieve news search results."
            ),
        })

    if attributed:
        reasons.append({
            "level": "good",
            "title": "Attribution language detected",
            "detail": (
                "The text contains phrases identifying a reported source, "
                "such as officials said, experts stated, or according to. "
                "This does not independently verify the source."
            ),
        })

    else:
        reasons.append({
            "level": "warn",
            "title": "No clear attribution",
            "detail": (
                "The article does not clearly identify who made its claims. "
                "Check whether the statements can be traced to an actual source."
            ),
        })

    if weather_search:
        if official_weather:
            reasons.append({
                "level": "good",
                "title": "Directly matching IMD result found",
                "detail": (
                    "A strongly matching IMD result was found. "
                    "Check its location, issue date, validity period and "
                    "warning level before confirming the weather claim."
                ),
            })

        else:
            reasons.append({
                "level": "warn",
                "title": "No direct IMD match found",
                "detail": (
                    "No strongly matching IMD result was found. "
                    "This does not establish that no active weather warning exists."
                ),
            })

    for signal_title, signal_detail in style_hits:
        reasons.append({
            "level": "warn",
            "title": signal_title,
            "detail": signal_detail,
        })

    if is_link:
        if site_trusted:
            reasons.append({
                "level": "good",
                "title": f"Recognised publisher: {site_trusted}",
                "detail": (
                    "The domain is on the established-source list. "
                    "This does not guarantee every article is accurate."
                ),
            })

        else:
            reasons.append({
                "level": "warn",
                "title": f"Unfamiliar publisher: {domain}",
                "detail": (
                    "The domain is not on the established-source list. "
                    "This alone does not prove the article is false."
                ),
            })

    if pred.get("error"):
        reasons.append({
            "level": "warn",
            "title": "ML prediction unavailable",
            "detail": pred["error"],
        })

    elif pred["misleading"]:
        reasons.append({
            "level": "warn",
            "title": "Model detected misleading-style patterns",
            "detail": (
                "The classifier found the wording closer to examples "
                "labelled misleading in its training data. "
                "This is supporting evidence, not proof."
            ),
        })

    else:
        reasons.append({
            "level": "good",
            "title": "Writing resembles genuine training examples",
            "detail": (
                "The classifier found the wording closer to examples "
                "labelled genuine. This is not proof that the claim is true."
            ),
        })

    # ---------------- FINAL VERDICT ----------------

    # ---------------- FINAL VERDICT ----------------

    if fact_flagged:
      verdict = "Likely Misleading"
      level = "bad"

    elif outdated_info["is_outdated"]:
      verdict = "Potentially Outdated"
      level = "warn"

    elif (
      is_link
      and article_fetched
      and site_trusted
   ):
      verdict = "Authentic Article - Claim Needs Corroboration"
      level = "warn"

    elif (
      search_ok
      and len(trusted_sources) >= 2
      and not pred["misleading"]
      and not fact_checks
      and not style_hits
   ):
      verdict = "Likely Genuine"
      level = "good"

    else:
       verdict = "Unverified - Be Cautious"
       level = "warn"

    # ---------------- TIMELINE ----------------

    items = []

    for kind, article_list in [
        ("trusted", trusted),
        ("factcheck", fact_checks),
        ("official", official_weather),
        ("related", related),
        ("other", others),
    ]:
        for item in article_list:
            items.append({
                **item,
                "kind": kind,
            })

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

    # ---------------- GRAPH ----------------

    nodes = [{
        "id": 0,
        "label": "Claim",
        "color": "#d92d3a",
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

    for index, (source, item) in enumerate(
        source_items.items(),
        start=1,
    ):
        nodes.append({
            "id": index,
            "label": f"{index}. {source}",
            "color": colors[item["kind"]],
            "size": 18,
            "title": item["title"],
        })

        edges.append({
            "from": 0,
            "to": index,
        })

    # ---------------- COVERAGE SUMMARY ----------------

    dated = [
        item["published"]
        for item in items
        if item["published"]
    ]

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
        spread_summary = (
            "No sufficiently matching news coverage was found."
        )

    else:
        spread_summary = "News search was unavailable."

    # ---------------- FINAL REPORT ----------------

    return {
        "input_type": "link" if is_link else "text",
        "domain": domain,
        "title": title,
        "excerpt": (
            content[:300] + "..."
            if len(content) > 300
            else content
        ),
        "date": date,
        "date_verification": date_info,
        "outdated_verification": outdated_info,
        "verdict": verdict,
        "level": level,
        "model_confidence": pred["confidence"],
        "reasons": reasons,
        "trusted": clean_article_list(trusted),
        "fact_checks": clean_article_list(fact_checks),
        "related": clean_article_list(related),
        "official_sources": clean_article_list(official_weather),
        "timeline": timeline,
        "graph": {
            "nodes": nodes,
            "edges": edges,
        },
        "spread_summary": spread_summary,
        "query": query,
        "notes": notes,

    }
