
import re
from datetime import datetime, timedelta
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
    "livemint.com": "Mint",
    "business-standard.com": "Business Standard",
    "economictimes.indiatimes.com": "Economic Times",
    "deccanherald.com": "Deccan Herald",
    "telegraphindia.com": "The Telegraph India",
    "thehindubusinessline.com": "BusinessLine",
    "theprint.in": "ThePrint",
    "scroll.in": "Scroll",
    "thewire.in": "The Wire",
    "firstpost.com": "Firstpost",
    "pib.gov.in": "PIB (Govt. of India)",
    "ptinews.com": "PTI",
    "aninews.in": "ANI",
    "reuters.com": "Reuters",
    "apnews.com": "Associated Press",
    "bbc.com": "BBC",
    "bbc.co.uk": "BBC",
    "aljazeera.com": "Al Jazeera",
    "theguardian.com": "The Guardian",
    "nytimes.com": "The New York Times",
    "washingtonpost.com": "The Washington Post",
}

FACT_CHECKERS = {
    "boomlive.in": "BOOM",
    "altnews.in": "Alt News",
    "factly.in": "Factly",
    "newschecker.in": "Newschecker",
    "vishvasnews.com": "Vishvas News",
    "factchecker.in": "FactChecker.in",
}

# Only explicit debunking language is considered negative evidence.
# Words such as "clarifies", "clarification" and "reports" are NOT
# treated as proof that a claim is false.
FALSE_RE = re.compile(
    r"\b("
    r"fake news|false claim|false information|"
    r"misleading claim|misleading information|"
    r"fabricated claim|fabricated news|"
    r"hoax|debunked|proven false|factually false|"
    r"not true|claim is false|rumour is false|"
    r"fake claim|false rumour|false rumor"
    r")\b",
    re.I
)

FC_RE = re.compile(r"\bfact[- ]?check(?:ed|ing)?\b", re.I)

CLICKBAIT = [
    "you won't believe",
    "shocking",
    "share this",
    "before it gets deleted",
    "before they delete",
    "they don't want you to know",
    "do not want you to know",
    "mainstream media is hiding",
    "forward this message",
    "forward to all",
    "forward this to",
    "must share",
    "100% true",
    "100% real",
    "wake up",
    "miracle cure",
    "insiders reveal",
    "free recharge",
    "lucky draw",
    "urgent message",
    "silence the truth",
]

ATTRIB_RE = re.compile(
    r"\b("
    r"said|says|according to|told|stated|announced|"
    r"confirmed|police|ministry|official|spokesperson|"
    r"statement|court|government|report"
    r")\b",
    re.I,
)

STOP = set("""
the and for that this with from have has had was were are will would
could should into over after before about their they them his her its
our your you not but all any can out new says said say amid more than
been also who what when where which while per via
""".split())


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


def words(s):
    return {
        w for w in re.findall(r"[a-z0-9]+", str(s).lower())
        if len(w) > 2 and w not in STOP
    }


def overlap(a_words, title):
    """
    Jaccard similarity between claim words and article headline words.
    This is stricter than the previous overlap/minimum calculation.
    """
    b = words(title)

    if not a_words or not b:
        return 0.0

    intersection = len(a_words & b)
    union = len(a_words | b)

    return intersection / union if union else 0.0


def relevant_match(query_words, title):
    """
    Require multiple shared terms and reasonable similarity.
    A single shared topic word such as 'RBI' is not enough.
    """
    title_words = words(title)

    if not query_words or not title_words:
        return False

    common = query_words & title_words

    if len(common) < 2:
        return False

    return overlap(query_words, title) >= 0.18


def title_from_slug(url):
    path = unquote(urlparse(url).path).strip("/")

    if not path:
        return ""

    best = max(path.split("/"), key=lambda s: s.count("-"))
    best = re.sub(r"\.(html|htm|cms|ece)$", "", best)
    best = re.sub(r"\d{5,}", " ", best)

    return re.sub(r"[-_]+", " ", best).strip()


def fetch_article(url):
    try:
        response = requests.get(
            url,
            headers=HEADERS,
            timeout=15
        )
        response.raise_for_status()
        html = response.text

    except Exception as e:
        return None, f"Could not open the link ({e.__class__.__name__})"

    article_text = trafilatura.extract(
        html,
        include_comments=False
    ) or ""

    metadata = trafilatura.extract_metadata(html)

    title = (
        metadata.title
        if metadata and metadata.title
        else ""
    )

    date = (
        metadata.date
        if metadata and metadata.date
        else ""
    )

    if len(article_text) < 100 and not title:
        return None, "The page did not contain readable article text"

    return {
        "title": title.strip(),
        "text": article_text.strip(),
        "date": date,
    }, None


def make_query(title, text):
    if title:
        base = re.split(r"\s[|\-–—]\s", title)[0]
    else:
        sentences = re.split(r"(?<=[.!?])\s", text.strip())
        base = " ".join(sentences[:2])

    base = re.sub(r"[^\w\s']", " ", base)

    return " ".join(base.split()[:14])


def search_news(query, limit=30):
    if not query.strip():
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
            timeout=15
        )
        response.raise_for_status()

    except Exception:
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
            published = (
                datetime(*entry.published_parsed[:6])
                + timedelta(hours=5, minutes=30)
            )

        results.append({
            "title": title,
            "link": entry.get("link", ""),
            "source": source_name or domain_of(source_url) or "Unknown",
            "domain": domain_of(source_url),
            "published": published,
        })

    return results


def style_signals(text):
    hits = []
    tokens = text.split()

    caps = []

    for word in tokens:
        letters = re.sub(r"[^A-Za-z]", "", word)

        if len(letters) >= 4 and letters.isupper():
            caps.append(word)

    if len(tokens) >= 8 and len(caps) / len(tokens) > 0.15:
        hits.append((
            "Shouting in capital letters",
            "A large part of the text is in ALL CAPS, which can be "
            "used to attract attention. This is a warning signal only."
        ))

    if text.count("!") >= 3:
        hits.append((
            "Excessive exclamation marks",
            "Repeated exclamation marks can indicate sensational "
            "writing. This alone does not prove a claim is false."
        ))

    lower = text.lower()
    found = [phrase for phrase in CLICKBAIT if phrase in lower]

    if found:
        hits.append((
            "Pressure to share or sensational wording",
            f'The text uses the phrase "{found[0]}". '
            "Such language can encourage readers to share content "
            "without checking it."
        ))

    if len(tokens) >= 60 and not ATTRIB_RE.search(text):
        hits.append((
            "No named source or official statement",
            "The text does not clearly identify an information source. "
            "Check whether the claim has supporting evidence."
        ))

    return hits


def fmt(dt):
    return (
        dt.strftime("%d %b %Y, %H:%M IST")
        if dt else "date unknown"
    )


def analyse_input(raw, predict_fn):
    raw = raw.strip()

    is_link = bool(re.match(r"^https?://\S+$", raw))

    title = ""
    text = ""
    date = ""
    domain = ""
    notes = []

    # ---------------- ARTICLE EXTRACTION ----------------

    if is_link:
        domain = domain_of(raw)

        article, error = fetch_article(raw)

        if article:
            title = article["title"]
            text = article["text"]
            date = article["date"]

        else:
            title = title_from_slug(raw)

            if len(title.split()) < 3:
                return {
                    "error": (
                        f"{error}. Try pasting the article text instead."
                    )
                }

            notes.append(
                f"{error}, so the check used the words in the link instead."
            )

    else:
        text = raw

    content = " ".join(x for x in [title, text] if x)

    if len(content) < 15:
        return {
            "error": "Please paste a news link or at least a sentence or two of text."
        }

    # ---------------- MACHINE LEARNING ----------------

    pred = predict_fn(content)

    # ---------------- NEWS SEARCH ----------------

    query = make_query(title, text)
    query_words = words(query)

    r1 = search_news(query)
    r2 = search_news(query + " fact check")

    r3 = search_news(
        query
        + " (site:boomlive.in OR site:altnews.in "
        "OR site:factly.in OR site:newschecker.in "
        "OR site:vishvasnews.com)"
    )

    search_ok = any(
        result is not None
        for result in (r1, r2, r3)
    )

    seen = set()

    trusted = []
    fact_checks = []
    others = []

    for article in (r1 or []) + (r2 or []) + (r3 or []):

        key = (article["source"], article["title"])

        if key in seen:
            continue

        seen.add(key)

        # Do not accept unrelated headlines as evidence.
        if not relevant_match(query_words, article["title"]):
            continue

        trusted_name = lookup(article["domain"], TRUSTED)
        factchecker_name = lookup(article["domain"], FACT_CHECKERS)

        explicitly_debunked = bool(
            FALSE_RE.search(article["title"])
        )

        article["flag_false"] = explicitly_debunked

        if factchecker_name or FC_RE.search(article["title"]):
            fact_checks.append(article)

        elif trusted_name:
            trusted.append(article)

        else:
            others.append(article)

    trusted_sources = sorted({
        article["source"] for article in trusted
    })

    # Only an explicitly negative and sufficiently relevant
    # fact-check headline counts as negative evidence.
    fact_flagged = any(
        article["flag_false"]
        for article in fact_checks
    )

    site_trusted = lookup(domain, TRUSTED) if is_link else None

    style_hits = style_signals(content)

    # ---------------- REASONS ----------------

    reasons = []

    if fact_flagged:
        names = ", ".join(sorted({
            article["source"]
            for article in fact_checks
            if article["flag_false"]
        }))

        reasons.append({
            "level": "bad",
            "title": "A matching fact-check appears to dispute this claim",
            "detail": (
                f"{names} returned a headline explicitly describing "
                "a closely matching claim as false or misleading. "
                "Read the fact-check to confirm its actual conclusion."
            )
        })

    elif fact_checks:
        reasons.append({
            "level": "warn",
            "title": "Related fact-checking articles were found",
            "detail": (
                "A fact-checking source returned a related article, "
                "but its headline does not establish that your exact "
                "claim is false. Read the original article."
            )
        })

    if search_ok:
        count_sources = len(trusted_sources)

        if count_sources >= 2:
            reasons.append({
                "level": "good",
                "title": (
                    f"Reported by {count_sources} established news outlets"
                ),
                "detail": (
                    "Relevant search results were found from: "
                    + ", ".join(trusted_sources)
                    + ". These results provide supporting coverage, "
                    "not automatic proof of the exact claim."
                )
            })

        elif count_sources == 1:
            reasons.append({
                "level": "warn",
                "title": "One established news outlet was found",
                "detail": (
                    f"A relevant result was found from {trusted_sources[0]}. "
                    "More independent evidence is needed."
                )
            })

        else:
            reasons.append({
                "level": "warn",
                "title": "No sufficiently matching established news coverage",
                "detail": (
                    "The search did not find sufficiently similar "
                    "headlines from established outlets. This does "
                    "not prove the claim is false. It may be new, "
                    "local or difficult to search."
                )
            })

    else:
        reasons.append({
            "level": "warn",
            "title": "News search was unavailable",
            "detail": (
                "The news search did not respond. This result "
                "cannot be independently cross-checked."
            )
        })

    for signal_title, signal_detail in style_hits:
        reasons.append({
            "level": "warn",
            "title": signal_title,
            "detail": signal_detail
        })

    if is_link:
        if site_trusted:
            reasons.append({
                "level": "good",
                "title": f"Link is from {site_trusted}",
                "detail": (
                    "This website is in the application's list of "
                    "established news organisations. This does not "
                    "guarantee that every article is accurate."
                )
            })

        else:
            reasons.append({
                "level": "warn",
                "title": f"Unfamiliar website: {domain}",
                "detail": (
                    "This website is not in the application's trusted "
                    "outlet list. That alone does not make its content false."
                )
            })

    if pred["misleading"]:
        reasons.append({
            "level": "warn",
            "title": "Writing resembles misleading training examples",
            "detail": (
                "The TF-IDF + Linear SVM model found the wording "
                "closer to examples labelled misleading in its "
                "training data. This is supporting evidence only."
            )
        })

    else:
        reasons.append({
            "level": "good",
            "title": "Writing resembles genuine training examples",
            "detail": (
                "The machine-learning model found the wording closer "
                "to examples labelled genuine. This is not proof "
                "that the claim is true."
            )
        })

    
    # ---------------- VERDICT ----------------

    if fact_flagged:
        verdict = "Likely Misleading"
        level = "bad"

    elif (
        is_link
        and site_trusted
        and not pred["misleading"]
        and not style_hits
    ):
        verdict = "Likely Genuine"
        level = "good"

    elif (
        search_ok
        and len(trusted_sources) >= 2
        and not pred["misleading"]
        and not style_hits
    ):
        verdict = "Likely Genuine"
        level = "good"

    else:
        verdict = "Unverified - Be Cautious"
        level = "warn"


    # ---------------- RELATED NEWS COVERAGE ----------------

    items = []

    for kind, article_list in (
        ("trusted", trusted),
        ("factcheck", fact_checks),
        ("other", others)
    ):
        for article in article_list:
            items.append({
                **article,
                "kind": kind
            })

    items.sort(
        key=lambda a: (
            a["published"] is None,
            a["published"] or datetime.max
        )
    )

    timeline = [
        {
            "when": fmt(article["published"]),
            "source": article["source"],
            "title": article["title"],
            "link": article["link"],
            "kind": article["kind"]
        }
        for article in items[:15]
    ]

    # This is a coverage network, not a confirmed social-sharing graph.
    nodes = [
        {
            "id": 0,
            "label": "Claim",
            "color": "#d92d3a",
            "size": 26
        }
    ]

    edges = []
    first_seen = {}

    for article in items:
        if article["source"] not in first_seen:
            first_seen[article["source"]] = article

    colors = {
        "trusted": "#2ecc71",
        "factcheck": "#1d6fdc",
        "other": "#e67e22"
    }

    for i, (source, article) in enumerate(
        first_seen.items(),
        start=1
    ):
        nodes.append({
            "id": i,
            "label": f"{i}. {source}",
            "color": colors[article["kind"]],
            "size": 18,
            "title": article["title"]
        })

        edges.append({
            "from": 0,
            "to": i
        })

    dated = [
        article["published"]
        for article in items
        if article["published"]
    ]

    if items:
        spread_summary = (
            f"Found {len(items)} related news articles "
            f"from {len(first_seen)} outlets."
        )

        if dated:
            spread_summary += (
                f" Coverage dates range from {fmt(min(dated))} "
                f"to {fmt(max(dated))}."
            )

        spread_summary += (
            " This represents related news coverage, "
            "not confirmed information-sharing or social propagation."
        )

    elif search_ok:
        spread_summary = (
            "No sufficiently matching news coverage was found. "
            "No coverage network can be displayed."
        )

    else:
        spread_summary = (
            "News search was unavailable, so related coverage "
            "could not be examined."
        )

   

    # ---------------- OUTPUT FORMATTING ----------------

    def clean_list(article_list):
        return [
            {
                "source": article["source"],
                "title": article["title"],
                "link": article["link"],
                "when": fmt(article["published"]),
                "flag_false": article.get("flag_false", False)
            }
            for article in article_list[:6]
        ]

    return {
        "input_type": "link" if is_link else "text",
        "domain": domain,
        "title": title,
        "excerpt": (
            text[:300] + "..."
            if len(text) > 300
            else text
        ),
        "date": date,
        "verdict": verdict,
        "level": level,
        "model_confidence": pred["confidence"],
        "reasons": reasons,
        "trusted": clean_list(trusted),
        "fact_checks": clean_list(fact_checks),
        "timeline": timeline,
        "graph": {
            "nodes": nodes,
            "edges": edges
        },
        "spread_summary": spread_summary,
        "query": query,
        "notes": notes,
    }
