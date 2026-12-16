
import os
import json
import math
import joblib
import traceback

from flask import Flask, render_template, request, jsonify

from database import init_db, save_prediction, count
from neo4j_graph import get_dataset
import analytics

from propagation_analysis import analyze
from article_propagation import create_article_cascade, analyze_post
from text_utils import clean_text
from verifier import analyse_input


app = Flask(__name__)

# Initialize database
init_db()


# ---------------- MODEL PATHS ----------------

BASE = os.path.dirname(os.path.abspath(__file__))

MODEL_PATH = os.path.join(BASE, "models", "model.pkl")
VEC_PATH = os.path.join(BASE, "models", "vectorizer.pkl")
METRICS_PATH = os.path.join(BASE, "models", "metrics.json")


# ---------------- LOAD MODEL ----------------

model = joblib.load(MODEL_PATH) if os.path.exists(MODEL_PATH) else None
vectorizer = joblib.load(VEC_PATH) if os.path.exists(VEC_PATH) else None

HINDI_MODEL_PATH = os.path.join(BASE, "models", "hindi_model.pkl")
HINDI_VEC_PATH = os.path.join(BASE, "models", "hindi_vectorizer.pkl")

hindi_model = joblib.load(HINDI_MODEL_PATH) if os.path.exists(HINDI_MODEL_PATH) else None
hindi_vectorizer = joblib.load(HINDI_VEC_PATH) if os.path.exists(HINDI_VEC_PATH) else None
# ---------------- LOAD METRICS ----------------

def load_metrics():

    if os.path.exists(METRICS_PATH):

        with open(METRICS_PATH) as f:
            return json.load(f)

    return None


# ---------------- MACHINE LEARNING PREDICTION ----------------

def predict(text):

    cleaned = clean_text(text)

    # Detect Hindi and Kannada
    has_hindi = any("\u0900" <= char <= "\u097F" for char in text)
    has_kannada = any("\u0C80" <= char <= "\u0CFF" for char in text)

    # Select the appropriate model
    if has_hindi and hindi_model is not None:
        selected_model = hindi_model
        selected_vectorizer = hindi_vectorizer
        print("Using Hindi model")
    else:
        selected_model = model
        selected_vectorizer = vectorizer
        print("Using combined model")
    vec = selected_vectorizer.transform([cleaned])

    prediction = selected_model.predict(vec)[0]
    print("ML PREDICTION:", prediction)

    score = float(selected_model.decision_function(vec)[0])

    confidence = round(
        100 / (1 + math.exp(-2 * abs(score))),
        1
    )

    return {
        "misleading": score > 0,
        "score": score,
        "confidence": confidence
    }


# ---------------- PROPAGATION SUMMARY ----------------

def propagation_summary():

    data = get_dataset()

    if not data["users"]:
        return data, None

    return data, analytics.summary(data)


# ---------------- HOME PAGE ----------------

@app.route("/")
def index():

    metrics = load_metrics()

    stats = {
        "records": metrics["records"] if metrics else 0,
        "accuracy": metrics["accuracy"] if metrics else None,
        "predictions": count("predictions"),
        "users": count("users"),
        "posts": count("posts"),
    }

    return render_template(
        "index.html",
        active="dashboard",
        stats=stats
    )


# ---------------- MISINFORMATION DETECTION ----------------

@app.route("/detect", methods=["GET", "POST"])
def detect():

    text = ""
    report = None
    error = None

    if request.method == "POST":

        text = request.form.get("text", "").strip()

        if len(text) < 10:

            error = "Please paste a news link or a few sentences of text."

        elif model is None or vectorizer is None:

            error = "Model not trained yet. Run: python train_model.py"

        else:

            report = analyse_input(text, predict)

            if "error" in report:

                error = report["error"]
                report = None

            else:

                save_prediction(
                    text[:500],
                    report["verdict"],
                    report["model_confidence"]
                )

    return render_template(
        "detect.html",
        active="detect",
        text=text,
        report=report,
        error=error
    )


# ---------------- ARTICLE PROPAGATION PAGE ----------------

@app.route("/propagation")
def propagation():

    return render_template(
        "article_propagation.html",
        active="propagation"
    )


@app.route("/article-propagation")
def article_propagation_page():

    return render_template(
        "article_propagation.html",
        active="article-propagation"
    )


# ---------------- ARTICLE PROPAGATION API ----------------

@app.route("/api/article-propagation", methods=["POST"])
def api_article_propagation():

    text = (
        (request.get_json() or {}).get("input", "")
    ).strip()

    if len(text) < 10:

        return jsonify({
            "error": "Please paste a news link or a few sentences of text."
        }), 400

    if model is None or vectorizer is None:

        return jsonify({
            "error": "Model not trained yet. Run: python train_model.py"
        }), 400

    report = analyse_input(text, predict)

    if "error" in report:

        return jsonify({
            "error": report["error"]
        }), 400

    verdict = str(report.get("verdict", "")).lower()

    label = (
        "fake"
        if ("mislead" in verdict or "fake" in verdict)
        else "real"
    )

    title = report.get("title") or text[:80]

    try:

        cid = create_article_cascade(title, label)

        result = analyze_post(cid)

    except Exception:

        traceback.print_exc()

        return jsonify({
            "error": "Propagation analysis failed. Check VS Code terminal."
        }), 500

    return jsonify({
        "title": title,
        "label": label,
        "verdict": report.get("verdict"),
        "confidence": report.get("model_confidence"),
        "propagation": result,
    })


# ---------------- ORIGINAL DATASET PROPAGATION PAGE ----------------

@app.route("/propagation-sample")
def propagation_sample():

    data = get_dataset()

    analysis = analyze()

    return render_template(
        "propagation.html",
        active="propagation",
        source=data.get("source"),
        top=analysis.get("top_spreaders", {}),
        total_users=len(data["users"]),
        total_edges=len(data["shares"]),
        analysis=analysis
    )


# ---------------- DATASET PAGE ----------------

@app.route("/dataset")
def dataset():

    return render_template(
        "dataset.html",
        active="dataset",
        metrics=load_metrics()
    )


# ---------------- ABOUT PAGE ----------------

@app.route("/about")
def about():

    return render_template(
        "about.html",
        active="about"
    )


# ---------------- GRAPH API ----------------

@app.route("/api/graph")
def api_graph():

    data = get_dataset()

    if not data["users"]:

        return jsonify({
            "mode": "overview",
            "nodes": [],
            "edges": [],
            "total_edges": 0,
            "shown_edges": 0
        })

    post = request.args.get("post", type=int)

    result = analytics.network(
        data,
        post_id=post,
        label=request.args.get("label", "all"),
        min_weight=request.args.get("min_weight", 1, type=int),
        max_edges=request.args.get("max_edges", 260, type=int),
    )

    result["source"] = data["source"]

    return jsonify(result)


# ---------------- ANALYTICS API ----------------

@app.route("/api/analytics")
def api_analytics():

    data, summary = propagation_summary()

    return jsonify(summary or {})


# ---------------- PROPAGATION ANALYTICS API ----------------

@app.route("/api/propagation")
def api_propagation():

    return jsonify(analyze())


# ---------------- RUN APPLICATION ----------------

if __name__ == "__main__":

    app.run(debug=True)
