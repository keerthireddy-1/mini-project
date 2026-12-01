import os
import json
import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.model_selection import train_test_split
from sklearn.svm import LinearSVC
from sklearn.metrics import accuracy_score, classification_report

from text_utils import clean_text

os.makedirs("models", exist_ok=True)
processed = os.path.join("data", "processed.csv")  # optional: exported from Databricks

if os.path.exists(processed):
    df = pd.read_csv(processed)
else:
    fake = pd.read_csv(os.path.join("data", "Fake.csv"))
    true = pd.read_csv(os.path.join("data", "True.csv"))
    fake["label"] = 1  # 1 = potentially misleading
    true["label"] = 0  # 0 = likely genuine
    df = pd.concat([fake, true], ignore_index=True)
    df["text"] = df["title"].fillna("") + " " + df["text"].fillna("")

df = df[["text", "label"]].dropna().drop_duplicates()
df["clean"] = df["text"].apply(clean_text)
df = df[df["clean"].str.len() > 20]

X_train, X_test, y_train, y_test = train_test_split(
    df["clean"], df["label"], test_size=0.2, random_state=42, stratify=df["label"]
)

vectorizer = TfidfVectorizer(
    stop_words="english", max_df=0.7, min_df=5, ngram_range=(1, 2), max_features=100000
)
X_train_vec = vectorizer.fit_transform(X_train)
X_test_vec = vectorizer.transform(X_test)

model = LinearSVC(C=1.0)
model.fit(X_train_vec, y_train)

pred = model.predict(X_test_vec)
acc = accuracy_score(y_test, pred)
print(f"Accuracy: {acc:.4f}")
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
print("Saved model, vectorizer and metrics in /models")