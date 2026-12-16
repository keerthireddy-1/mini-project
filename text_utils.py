import re

def clean_text(text):
    text = str(text).lower()
    text = re.sub(r"^.*?\(reuters\)\s*-?\s*", "", text)
    text = re.sub(r"http\S+|www\.\S+", " ", text)

    # Preserve Kannada, Hindi and other Unicode combining marks
    text = re.sub(r"[^\w\s\u0300-\u036f\u0900-\u0dff]", " ", text, flags=re.UNICODE)

    return re.sub(r"\s+", " ", text).strip()