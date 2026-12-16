from pathlib import Path

path = Path("verifier.py")
code = path.read_text(encoding="utf-8")

start = code.find("def make_query(title, text):")
end = code.find("\ndef fetch_article(", start)

if start == -1 or end == -1:
    print("ERROR: Function not found. No changes made.")
else:
    new_function = r'''def make_query(title, text):
    """
    Preserve English, Hindi and Kannada characters.
    """

    base = title or extract_headline(text)

    if not base:
        cleaned = remove_date_metadata(text)
        sentences = re.split(r"(?<=[.!?।])\s+", cleaned)
        base = " ".join(sentences[:1])

    base = re.sub(
        r"[^\w\s\u0900-\u097F\u0C80-\u0CFF'-]",
        " ",
        base,
        flags=re.UNICODE
    )

    return " ".join(base.split()[:14])

'''
    updated = code[:start] + new_function + code[end + 1:]
    path.write_text(updated, encoding="utf-8")
    print("SUCCESS: Corrected Kannada function installed.")