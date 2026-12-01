import os
import json
import time
import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.model_selection import train_test_split
from sklearn.svm import LinearSVC
from sklearn.metrics import accuracy_score, classification_report

from text_utils import clean_text

start = time.time()


def log(msg):
    print(f"[{time.time() - start:6.1f}s] {msg}", flush=True)


def load_extra(path):
    ex = pd.read_csv(path)
    text_col = next((c for c in ["text", "Statement", "statement", "content", "Content",
                                 "title", "Title", "headline"] if c in ex.columns), None)
    label_col = next((c for c in ["label", "Label", "class", "Class"] if c in ex.columns), None)
    if text_col is None or label_col is None:
        print("indian_news.csv: could not find text/label columns, skipping. Columns:", list(ex.columns))
        return None

    def to_label(v):
        s = str(v).strip().lower()
        if s in ("fake", "false", "1", "1.0", "misleading"):
            return 1
        if s in ("true", "real", "0", "0.0", "genuine"):
            return 0
        return None

    out = pd.DataFrame({"text": ex[text_col], "label": ex[label_col].apply(to_label)}).dropna()
    out["label"] = out["label"].astype(int)
    return out


os.makedirs("models", exist_ok=True)
processed = os.path.join("data", "processed.csv")  # optional: exported from Databricks
extra_path = os.path.join("data", "indian_news.csv")  # optional: Indian dataset

log("Loading data...")
if os.path.exists(processed):
    df = pd.read_csv(processed)
    log("Using data/processed.csv")
else:
    fake = pd.read_csv(os.path.join("data", "Fake.csv"))
    true = pd.read_csv(os.path.join("data", "True.csv"))
    fake["label"] = 1  # 1 = potentially misleading
    true["label"] = 0  # 0 = likely genuine
    df = pd.concat([fake, true], ignore_index=True)
    df["text"] = df["title"].fillna("") + " " + df["text"].fillna("")
    log("Using data/Fake.csv and data/True.csv")

df = df[["text", "label"]]

if os.path.exists(extra_path):
    extra = load_extra(extra_path)
    if extra is not None:
        log(f"Adding {len(extra)} Indian news records")
        df = pd.concat([df, extra], ignore_index=True)

df = df.dropna().drop_duplicates()
log(f"{len(df)} records loaded")

log("Cleaning text (this can take a minute)...")
df["clean"] = df["text"].apply(clean_text)
df = df[df["clean"].str.len() > 20]

log("Splitting train/test...")
X_train, X_test, y_train, y_test = train_test_split(
    df["clean"], df["label"], test_size=0.2, random_state=42, stratify=df["label"]
)

log("Building TF-IDF features...")
vectorizer = TfidfVectorizer(
    stop_words="english", max_df=0.7, min_df=5, ngram_range=(1, 2), max_features=100000
)
X_train_vec = vectorizer.fit_transform(X_train)
X_test_vec = vectorizer.transform(X_test)

log("Training Linear SVM...")
model = LinearSVC(C=1.0)
model.fit(X_train_vec, y_train)

pred = model.predict(X_test_vec)
acc = accuracy_score(y_test, pred)
log(f"Accuracy: {acc:.4f}")
print(classification_report(y_test, pred, target_names=["Genuine", "Misleading"]))

joblib.dump(model, "models/model.pkl")
joblib.dump(vectorizer, "models/vectorizer.pkl")

with open("models/metrics.json", "w") as f:
    json.dump(
        {
            "records": int(len(df)),
            "genuine": int((df["label"] == 0).sum()),
            "misleading": int((df["label"] == 1).sum()),
            "accuracy": round(float(acc) * 100, 2),
            "train_size": int(len(X_train)),
            "test_size": int(len(X_test)),
        },
        f,
        indent=2,
    )
log("Done. Saved model, vectorizer and metrics in /models")