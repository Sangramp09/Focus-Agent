# -*- coding: utf-8 -*-
"""
ml_engine.py
Three lightweight local ML models over session history stored in SQLite:

1. Isolation Forest   -> anomaly detection (unusual session vs your own history)
2. Linear Regression  -> productivity trend prediction
3. K-Means            -> pattern clustering (grouping similar sessions)

All models train on-the-fly from the local database each time they're
queried (dataset is tiny), so there's no separate "training pipeline" or
model files to manage - fully local and privacy-first.
"""

import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LinearRegression
from sklearn.cluster import KMeans

import database


class ProductivityML:

    def detect_anomaly(self, current_session):
        history = database.get_all_completed_sessions_for_ml()
        if len(history) < 5:
            return {"ready": False, "msg": f"Need at least 5 completed sessions (have {len(history)})"}

        try:
            recent = history[-20:]
            X = np.array([[h["productivity_rate"], h["productive_seconds"] / 60] for h in recent])
            model = IsolationForest(contamination=0.15, random_state=42)
            model.fit(X)

            total = current_session.get("productive_seconds", 0) + current_session.get("distraction_seconds", 0) + current_session.get("neutral_seconds", 0)
            if total < 60:
                return {"ready": False, "msg": "Current session too short to evaluate"}

            prod_pct = (current_session.get("productive_seconds", 0) / total) * 100
            current = np.array([[prod_pct, current_session.get("productive_seconds", 0) / 60]])
            pred = model.predict(current)[0]
            return {"ready": True, "anomaly": bool(pred == -1),
                    "msg": "Unusual session detected" if pred == -1 else "Behavior looks normal"}
        except Exception as e:
            return {"ready": False, "msg": f"error: {e}"}

    def predict_trend(self):
        history = database.get_all_completed_sessions_for_ml()
        if len(history) < 3:
            return {"ready": False, "msg": f"Need at least 3 completed sessions (have {len(history)})"}

        try:
            recent = history[-20:]
            X = np.array(range(len(recent))).reshape(-1, 1)
            y = np.array([h["productivity_rate"] for h in recent])

            model = LinearRegression()
            model.fit(X, y)
            slope = model.coef_[0]
            predicted = model.predict([[len(recent)]])[0]

            if slope > 0.5:
                direction = "UP"
            elif slope < -0.5:
                direction = "DOWN"
            else:
                direction = "STABLE"

            return {
                "ready": True,
                "direction": direction,
                "slope": round(float(slope), 2),
                "current": round(float(y[-1]), 1),
                "predicted": round(float(max(0, min(100, predicted))), 1),
            }
        except Exception as e:
            return {"ready": False, "msg": f"error: {e}"}

    def find_patterns(self):
        history = database.get_all_completed_sessions_for_ml()
        if len(history) < 5:
            return {"ready": False, "msg": f"Need at least 5 completed sessions (have {len(history)})"}

        try:
            recent = history[-30:]
            k = min(3, len(recent))
            X = np.array([[h["productivity_rate"], h["productive_seconds"] / 60] for h in recent])
            model = KMeans(n_clusters=k, random_state=42, n_init=10)
            model.fit(X)

            clusters = model.labels_
            centers = model.cluster_centers_
            patterns = []
            for i in range(k):
                count = int(np.sum(clusters == i))
                if count == 0:
                    continue
                patterns.append({
                    "cluster": i + 1,
                    "sessions": count,
                    "avg_productivity": round(float(centers[i][0]), 1),
                    "avg_productive_minutes": round(float(centers[i][1]), 1),
                })
            patterns.sort(key=lambda p: p["avg_productivity"], reverse=True)
            labels = ["High Focus", "Moderate Focus", "Low Focus"]
            for i, p in enumerate(patterns):
                p["label"] = labels[i] if i < len(labels) else f"Cluster {p['cluster']}"

            return {"ready": True, "patterns": patterns}
        except Exception as e:
            return {"ready": False, "msg": f"error: {e}"}

    def get_results(self, current_session):
        history = database.get_all_completed_sessions_for_ml()
        return {
            "sessions_analyzed": len(history),
            "model_1_anomaly": self.detect_anomaly(current_session),
            "model_2_trend": self.predict_trend(),
            "model_3_patterns": self.find_patterns(),
        }
