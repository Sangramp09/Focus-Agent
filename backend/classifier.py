# -*- coding: utf-8 -*-
"""
classifier.py - decides whether the foreground window is On-Track or Off-Track.

Decision order (first one that applies wins):
  1. Your own overrides   - learned from the "Not a distraction" button on a nudge
  2. URL domain rules     - when a URL is available
  3. Local ML model       - TF-IDF + Naive Bayes (ml_classifier.py), used when it
                            is confident that the window is productive / distraction
  4. Keyword rules        - safety net for anything the model is unsure about
  5. Neutral              - default
"""

import re
from enum import Enum

import database
import ml_classifier


class ActivityType(str, Enum):
    PRODUCTIVE = "productive"
    NEUTRAL = "neutral"
    DISTRACTION = "distraction"


class Classifier:
    """Hybrid classifier: local ML model first, keyword rules as a safety net."""

    PRODUCTIVE_APPS = {
        "code", "vscode", "visual studio", "pycharm", "intellij", "webstorm",
        "eclipse", "sublime text", "vim", "emacs", "android studio", "git",
        "github desktop", "docker", "postman", "terminal", "cmd", "powershell",
        "notion", "obsidian", "anki", "quizlet", "coursera", "udemy",
        "khan academy", "trello", "asana", "jira", "excel", "word", "powerpoint",
        "jupyter", "colab", "figma", "blender", "unity", "unreal",
    }

    PRODUCTIVE_DOMAINS = {
        "stackoverflow.com", "github.com", "gitlab.com", "docs.python.org",
        "developer.mozilla.org", "leetcode.com", "hackerrank.com", "udemy.com",
        "coursera.org", "freecodecamp.org", "notion.so", "overleaf.com",
        "chat.openai.com", "claude.ai", "docs.google.com",
    }

    DISTRACTION_APPS = {
        "facebook", "instagram", "tiktok", "snapchat", "twitter", " x ",
        "netflix", "youtube", "spotify", "twitch", "steam", "epic games",
        "valorant", "fortnite", "minecraft", "roblox", "amazon", "ebay",
        "whatsapp", "telegram", "discord",
    }

    DISTRACTION_DOMAINS = {
        "facebook.com", "instagram.com", "tiktok.com", "twitter.com", "x.com",
        "youtube.com", "netflix.com", "twitch.tv", "reddit.com", "pinterest.com",
        "steam.com", "epicgames.com", "amazon.com", "ebay.com",
    }

    BROWSER_PROCESSES = {"chrome", "msedge", "firefox", "brave", "opera", "chromium", "iexplore"}
    _BROWSER_SUFFIX = re.compile(
        r"\s[-\u2014\u2013]\s(google chrome|microsoft edge|mozilla firefox|brave|opera|chromium)$", re.I)
    _SEPARATORS = re.compile(r"\s[-\u2013\u2014|\u00b7\u2022/]\s")

    # user-taught overrides, cached in memory (see reload_overrides)
    _overrides = []
    _overrides_loaded = False

    # -- overrides (feedback loop) ---------------------------------------------
    @classmethod
    def reload_overrides(cls):
        try:
            cls._overrides = [(o["pattern"], o["label"]) for o in database.get_overrides()]
        except Exception:
            cls._overrides = []
        cls._overrides_loaded = True

    @classmethod
    def add_override(cls, pattern, label):
        database.add_override(pattern, label)
        cls.reload_overrides()

    @classmethod
    def _match_override(cls, combined):
        if not cls._overrides_loaded:
            cls.reload_overrides()
        hits = [(p, lbl) for p, lbl in cls._overrides if p and p in combined]
        if not hits:
            return None
        return max(hits, key=lambda h: len(h[0]))  # most specific pattern wins

    # -- helpers --------------------------------------------------------------------
    @staticmethod
    def _longest_match(text, keywords):
        found = [k for k in keywords if k in text]
        return max(found, key=len) if found else None

    @classmethod
    def _combined(cls, window_title, process_name):
        process = (process_name or "").lower()
        if process.endswith(".exe"):
            process = process[:-4]
        return f"{(window_title or '').lower()} {process}", process

    @classmethod
    def derive_pattern(cls, window_title, process_name=""):
        """A short, reusable key for a window, e.g. 'youtube' - used when the user
        tells us a window is not a distraction, so similar windows are covered too."""
        combined, process = cls._combined(window_title, process_name)
        keyword = cls._longest_match(combined, cls.DISTRACTION_APPS | cls.PRODUCTIVE_APPS)
        if keyword and len(keyword.strip()) >= 3:
            return keyword.strip()
        if process and process not in cls.BROWSER_PROCESSES and process != "unknown" and len(process) >= 3:
            return process
        title = cls._BROWSER_SUFFIX.sub("", (window_title or "").strip())
        last = cls._SEPARATORS.split(title)[-1].strip().lower()
        if 3 <= len(last) <= 40:
            return last
        return title.lower()[:80] or None

    # -- main entry points --------------------------------------------------------
    @classmethod
    def classify_detailed(cls, window_title: str, process_name: str = "", url: str = "") -> dict:
        """Return {label, method, confidence, matched} - 'method' says which layer decided."""
        combined, _ = cls._combined(window_title, process_name)
        url_lower = (url or "").lower()

        hit = cls._match_override(combined)
        if hit:
            return {"label": ActivityType(hit[1]), "method": "override", "confidence": 1.0, "matched": hit[0]}

        if url_lower:
            domain = cls._longest_match(url_lower, cls.PRODUCTIVE_DOMAINS)
            if domain:
                return {"label": ActivityType.PRODUCTIVE, "method": "url_rule", "confidence": 1.0, "matched": domain}
            domain = cls._longest_match(url_lower, cls.DISTRACTION_DOMAINS)
            if domain:
                return {"label": ActivityType.DISTRACTION, "method": "url_rule", "confidence": 1.0, "matched": domain}

        # Local ML model - trusted when it confidently says productive / distraction.
        try:
            ml_label, ml_conf = ml_classifier.model.predict(window_title, process_name)
        except Exception:
            ml_label, ml_conf = "neutral", 0.0
        if ml_label != "neutral" and ml_conf >= ml_classifier.MIN_CONFIDENCE:
            return {"label": ActivityType(ml_label), "method": "ml", "confidence": round(ml_conf, 3), "matched": None}

        # Keyword rules - safety net when the model says neutral or is unsure.
        keyword = cls._longest_match(combined, cls.PRODUCTIVE_APPS)
        if keyword:
            return {"label": ActivityType.PRODUCTIVE, "method": "rules", "confidence": 1.0, "matched": keyword.strip()}
        keyword = cls._longest_match(combined, cls.DISTRACTION_APPS)
        if keyword:
            return {"label": ActivityType.DISTRACTION, "method": "rules", "confidence": 1.0, "matched": keyword.strip()}

        return {"label": ActivityType.NEUTRAL, "method": "default", "confidence": round(ml_conf, 3), "matched": None}

    @classmethod
    def classify(cls, window_title: str, process_name: str = "", url: str = "") -> ActivityType:
        """Classify an activity as productive, neutral, or distraction."""
        return cls.classify_detailed(window_title, process_name, url)["label"]
