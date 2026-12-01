import re


def clean_text(text):
    text = str(text).lower()
    # remove the "CITY (Reuters) -" prefix so the model learns content, not the source tag
    text = re.sub(r"^.*?\(reuters\)\s*-?\s*", "", text)
    text = re.sub(r"http\S+|www\.\S+", " ", text)
    text = re.sub(r"[^a-z\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()