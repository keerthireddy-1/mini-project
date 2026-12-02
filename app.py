import os
import json
import math
import joblib
from flask import Flask, render_template, request, jsonify

from database import init_db, save_prediction, count
from neo4j_graph import get_dataset
import analytics
from text_utils import clean_text
from verifier import analyse_input

app = Flask(__name__)
init_db()

BASE = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE, "models", "model.pkl")
VEC_PATH = os.path.join(BASE, "models", "vectorizer.pkl")
METRICS_PATH = os.path.join(BASE, "models", "metrics.json")

model = joblib.load(MODEL_PATH) if os.path.exists(MODEL_PATH) else None
vectorizer = joblib.load(VEC_PATH) if os.path.exists(VEC_PATH) else None


def load_metrics():
    if os.path.exists(METRICS_PATH):
        with open(METRICS_PATH) as f:
            return json.load(f)
    return None


def predict(text):
    cleaned = clean_text(text)
    vec = vectorizer.transform([cleaned])
    score = float(model.decision_function(vec)[0])
    confidence = round(100 / (1 + math.exp(-2 * abs(score))), 1)  # rough indicator, not calibrated
    return {"misleading": score > 0, "score": score, "confidence": confidence}


def propagation_summary():
    data = get_dataset()
    if not data["users"]:
        return data, None
    return data, analytics.summary(data)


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
    return render_template("index.html", active="dashboard", stats=stats)


@app.route("/detect", methods=["GET", "POST"])
def detect():
    text, report, error = "", None, None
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
                save_prediction(text[:500], report["verdict"], report["model_confidence"])
    return render_template("detect.html", active="detect", text=text, report=report, error=error)


@app.route("/propagation")
def propagation():
    data, summary = propagation_summary()
    return render_template("propagation.html", active="propagation", s=summary, source=data["source"])


@app.route("/dataset")
def dataset():
    return render_template("dataset.html", active="dataset", metrics=load_metrics())


@app.route("/about")
def about():
    return render_template("about.html", active="about")


@app.route("/api/graph")
def api_graph():
    data = get_dataset()
    if not data["users"]:
        return jsonify({"mode": "overview", "nodes": [], "edges": [], "total_edges": 0, "shown_edges": 0})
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


@app.route("/api/analytics")
def api_analytics():
    data, summary = propagation_summary()
    return jsonify(summary or {})


if __name__ == "__main__":
    app.run(debug=True)