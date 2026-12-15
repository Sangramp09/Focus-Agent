# -*- coding: utf-8 -*-
"""
ml_classifier.py - the local machine-learning classifier ("On-Track" vs "Off-Track").

What it does
------------
Takes the foreground window title (+ process name) and predicts one of
    productive | neutral | distraction
together with a confidence score.

How it works (matches the project methodology, Phase 2)
-------------------------------------------------------
1. Feature extraction : TF-IDF over words (1-2 grams) *and* character n-grams
                        (3-5), so unseen titles such as "Learn React - freeCodeCamp"
                        still share features with titles the model has seen.
2. Local ML model     : Multinomial Naive Bayes (scikit-learn).
3. Fully local        : trained in memory from `training_data.py` when FocusAgent
                        starts (< 1 second). No model file, no cloud, no telemetry.

The model is only used when it is confident (see MIN_CONFIDENCE). Below that,
classifier.py falls back to its keyword rules, and finally to "neutral".
"""

import threading

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.naive_bayes import MultinomialNB
from sklearn.tree import DecisionTreeClassifier
from sklearn.model_selection import StratifiedKFold, cross_val_score

import training_data

MIN_CONFIDENCE = 0.60


def _features():
    return FeatureUnion([
        ("words", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), sublinear_tf=True,
                                  token_pattern=r"(?u)\b[\w\+\#\.]{2,}\b")),
        ("chars", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)),
    ])


def _naive_bayes():
    return Pipeline([("features", _features()), ("model", MultinomialNB(alpha=0.2))])


def _decision_tree():
    return Pipeline([("features", _features()), ("model", DecisionTreeClassifier(random_state=42))])


class WindowClassifierModel:
    """Thin wrapper around the trained scikit-learn pipeline."""

    def __init__(self):
        self._pipeline = None
        self._lock = threading.Lock()
        self._benchmark = None
        self.n_samples = 0

    # -- training ---------------------------------------------------------
    def train(self):
        texts, labels = training_data.build_samples()
        pipeline = _naive_bayes()
        pipeline.fit(texts, labels)
        with self._lock:
            self._pipeline = pipeline
            self.n_samples = len(texts)
            self._benchmark = None
        return self

    def ensure_trained(self):
        if self._pipeline is None:
            self.train()

    # -- prediction -------------------------------------------------------
    def predict(self, window_title, process_name=""):
        """Return (label, confidence) for one window."""
        self.ensure_trained()
        text = training_data.make_text(window_title, process_name)
        with self._lock:
            proba = self._pipeline.predict_proba([text])[0]
            classes = self._pipeline.classes_
        best = int(proba.argmax())
        return str(classes[best]), float(proba[best])

    # -- reporting (used by the dashboard / report) ----------------------
    def benchmark(self):
        """5-fold cross-validated accuracy of Naive Bayes vs Decision Tree on the seed data.

        Note: this measures how well each model separates the *seed* titles. It is a
        sanity check, not a promise about accuracy on every real-world window.
        """
        if self._benchmark is None:
            texts, labels = training_data.build_samples()
            cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
            result = {}
            for name, factory in (("naive_bayes", _naive_bayes), ("decision_tree", _decision_tree)):
                scores = cross_val_score(factory(), texts, labels, cv=cv)
                result[name] = round(float(scores.mean()) * 100, 1)
            self._benchmark = result
        return self._benchmark

    def info(self, with_benchmark=False):
        self.ensure_trained()
        data = {
            "model": "TF-IDF (word + character n-grams) + Multinomial Naive Bayes",
            "training_samples": self.n_samples,
            "classes": [str(c) for c in self._pipeline.classes_],
            "min_confidence": MIN_CONFIDENCE,
            "runs_locally": True,
        }
        if with_benchmark:
            data["cv_accuracy_on_seed_data"] = self.benchmark()
        return data


# One shared model for the whole app.
model = WindowClassifierModel()
