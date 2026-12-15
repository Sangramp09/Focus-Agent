# -*- coding: utf-8 -*-
"""
training_data.py - labelled window titles used to train the local classifier.

Each entry is (window_title, process_name). The label comes from the list the
entry sits in. Titles look like what Windows really reports for the foreground
window, e.g. "main.py - Visual Studio Code" or "Funny cats - YouTube - Google Chrome".

This is *seed* data: it gives the model a sensible starting point on day one.
The model is retrained from it at start-up (takes well under a second), and the
"Not a distraction" button on the nudge popup adds personal overrides on top.

To teach the model something new, just add a line here and restart FocusAgent.
"""

PRODUCTIVE = [
    # Editors / IDEs
    ("main.py - Visual Studio Code", "Code.exe"),
    ("index.js - my-app - Visual Studio Code", "Code.exe"),
    ("Welcome - Visual Studio Code", "Code.exe"),
    ("App.java - IntelliJ IDEA", "idea64.exe"),
    ("focusagent [C:\\projects\\focusagent] - PyCharm", "pycharm64.exe"),
    ("Eclipse IDE", "eclipse.exe"),
    ("MyApplication - Android Studio", "studio64.exe"),
    ("Sublime Text", "sublime_text.exe"),
    ("*new 1 - Notepad++", "notepad++.exe"),
    ("Solution1 - Microsoft Visual Studio", "devenv.exe"),
    ("Spring Tool Suite 4", "sts.exe"),
    ("NetBeans IDE 17", "netbeans64.exe"),
    ("WebStorm - dashboard", "webstorm64.exe"),
    # Terminals / dev tools
    ("Windows PowerShell", "powershell.exe"),
    ("Command Prompt", "cmd.exe"),
    ("Git Bash", "mintty.exe"),
    ("Terminal - npm run build", "WindowsTerminal.exe"),
    ("MINGW64:/c/projects/focusagent", "mintty.exe"),
    ("Docker Desktop", "Docker Desktop.exe"),
    ("Postman", "Postman.exe"),
    ("MySQL Workbench", "MySQLWorkbench.exe"),
    ("DBeaver - local database", "dbeaver.exe"),
    ("pgAdmin 4", "pgAdmin4.exe"),
    ("GitHub Desktop", "GitHubDesktop.exe"),
    ("Jupyter Notebook", "chrome.exe"),
    ("Untitled.ipynb - JupyterLab", "chrome.exe"),
    ("Google Colab - Untitled0.ipynb", "chrome.exe"),
    # Coding sites
    ("Stack Overflow - Where Developers Learn, Share, & Build Careers", "chrome.exe"),
    ("python - How to reverse a list - Stack Overflow", "chrome.exe"),
    ("GitHub - user/repo: project description", "chrome.exe"),
    ("Pull request #12 · user/repo · GitHub", "chrome.exe"),
    ("GitLab - merge requests", "chrome.exe"),
    ("Two Sum - LeetCode", "chrome.exe"),
    ("Solve Challenge | HackerRank", "chrome.exe"),
    ("Codeforces Round 912 (Div. 2)", "chrome.exe"),
    ("Binary Search Tree - GeeksforGeeks", "chrome.exe"),
    ("W3Schools Online Web Tutorials", "chrome.exe"),
    ("JavaScript | MDN Web Docs", "chrome.exe"),
    ("Python 3.12 documentation", "chrome.exe"),
    ("Java SE 17 API documentation - Oracle", "chrome.exe"),
    ("React Docs - Quick Start", "chrome.exe"),
    ("Spring Boot Reference Documentation", "chrome.exe"),
    ("Flask documentation - Quickstart", "chrome.exe"),
    ("scikit-learn: machine learning in Python", "chrome.exe"),
    ("Kaggle: Your Machine Learning and Data Science Community", "chrome.exe"),
    ("freeCodeCamp - Learn to code", "chrome.exe"),
    ("Tutorialspoint - Data Structures", "chrome.exe"),
    ("npm - package search", "chrome.exe"),
    # Courses / study
    ("NPTEL Online Certification Courses", "chrome.exe"),
    ("Machine Learning | Coursera", "chrome.exe"),
    ("Complete Java Bootcamp | Udemy", "chrome.exe"),
    ("Khan Academy | Free Online Courses", "chrome.exe"),
    ("edX - Online courses from top universities", "chrome.exe"),
    ("Anki - Decks", "anki.exe"),
    ("Quizlet - flashcards", "chrome.exe"),
    ("Research paper - IEEE Xplore", "chrome.exe"),
    ("Google Scholar", "chrome.exe"),
    ("arXiv.org e-Print archive", "chrome.exe"),
    ("Overleaf, Online LaTeX Editor", "chrome.exe"),
    # Docs / planning / design
    ("Notion - Project Notes", "Notion.exe"),
    ("Obsidian - daily notes", "Obsidian.exe"),
    ("Trello - Sprint board", "chrome.exe"),
    ("Jira - backlog", "chrome.exe"),
    ("Figma - App wireframes", "Figma.exe"),
    ("Project Report - Google Docs", "chrome.exe"),
    ("Budget - Google Sheets", "chrome.exe"),
    ("Report.docx - Word", "WINWORD.EXE"),
    ("data.xlsx - Excel", "EXCEL.EXE"),
    ("Presentation1 - PowerPoint", "POWERPNT.EXE"),
    ("lecture-notes.pdf - Adobe Acrobat", "Acrobat.exe"),
    ("ChatGPT", "chrome.exe"),
    ("Claude", "chrome.exe"),
    ("GitHub Copilot Chat", "Code.exe"),
    # Diagrams / design tools / web references
    ("Flowchart Maker & Online Diagram Software - diagrams.net", "chrome.exe"),
    ("Lucidchart - UML class diagram", "chrome.exe"),
    ("Miro - Online Whiteboard for Visual Collaboration", "chrome.exe"),
    ("Canva - Poster design", "chrome.exe"),
    ("Mermaid Live Editor", "chrome.exe"),
    ("Regex101: build, test, and debug regex", "chrome.exe"),
    ("A Complete Guide to Grid | CSS-Tricks", "chrome.exe"),
    ("Can I use... Support tables for HTML5, CSS3", "chrome.exe"),
    ("Baeldung - Spring Tutorial", "chrome.exe"),
    ("JavaTpoint - Java Tutorial", "chrome.exe"),
    ("DEV Community - developer articles", "chrome.exe"),
]

DISTRACTION = [
    # Video / streaming
    ("YouTube", "chrome.exe"),
    ("Funny Cats Compilation - YouTube", "chrome.exe"),
    ("MrBeast - YouTube", "chrome.exe"),
    ("(2) YouTube", "chrome.exe"),
    ("Shorts - YouTube", "chrome.exe"),
    ("Netflix", "chrome.exe"),
    ("Watch Stranger Things | Netflix", "chrome.exe"),
    ("Prime Video", "chrome.exe"),
    ("Disney+ Hotstar - Watch TV Shows, Movies", "chrome.exe"),
    ("JioCinema - Watch Movies, Shows", "chrome.exe"),
    ("MX Player Online", "chrome.exe"),
    ("Crunchyroll - Watch Anime", "chrome.exe"),
    ("Twitch", "chrome.exe"),
    ("IMDb: Ratings, Reviews, and Where to Watch", "chrome.exe"),
    # Social
    ("Instagram", "chrome.exe"),
    ("Reels • Instagram", "chrome.exe"),
    ("Facebook", "chrome.exe"),
    ("(3) Facebook", "chrome.exe"),
    ("Home / X", "chrome.exe"),
    ("Twitter", "chrome.exe"),
    ("Snapchat", "chrome.exe"),
    ("WhatsApp", "WhatsApp.exe"),
    ("WhatsApp Web", "chrome.exe"),
    ("Telegram Web", "chrome.exe"),
    ("Discord | #general | Gaming Server", "Discord.exe"),
    ("Reddit - Dive into anything", "chrome.exe"),
    ("r/memes - Reddit", "chrome.exe"),
    ("9GAG: Go Fun The World", "chrome.exe"),
    ("Pinterest", "chrome.exe"),
    ("TikTok - Make Your Day", "chrome.exe"),
    ("ShareChat", "chrome.exe"),
    ("Tinder", "chrome.exe"),
    # Music (background-listening apps count as off-track)
    ("Spotify Free", "Spotify.exe"),
    ("Spotify - Liked Songs", "Spotify.exe"),
    # Games
    ("Steam", "steam.exe"),
    ("Epic Games Launcher", "EpicGamesLauncher.exe"),
    ("VALORANT", "VALORANT.exe"),
    ("Minecraft 1.20", "javaw.exe"),
    ("Fortnite", "FortniteClient.exe"),
    ("Roblox", "RobloxPlayerBeta.exe"),
    ("Genshin Impact", "GenshinImpact.exe"),
    ("Call of Duty: Warzone", "cod.exe"),
    ("Free Online Games - Poki", "chrome.exe"),
    ("Chess.com - Play Chess Online", "chrome.exe"),
    # Shopping / food / sports
    ("Amazon.in: Online Shopping", "chrome.exe"),
    ("Flipkart - Online Shopping Site", "chrome.exe"),
    ("Myntra - Fashion Brands", "chrome.exe"),
    ("eBay - Electronics, Cars, Fashion", "chrome.exe"),
    ("Swiggy - Order Food Online", "chrome.exe"),
    ("Zomato - Restaurants Near You", "chrome.exe"),
    ("Cricbuzz - Live Cricket Scores", "chrome.exe"),
    ("ESPNcricinfo - Live Scores", "chrome.exe"),
    ("Meme Generator - Imgflip", "chrome.exe"),
]

NEUTRAL = [
    ("File Explorer", "explorer.exe"),
    ("This PC", "explorer.exe"),
    ("Downloads", "explorer.exe"),
    ("Desktop", "explorer.exe"),
    ("Program Manager", "explorer.exe"),
    ("Settings", "SystemSettings.exe"),
    ("Task Manager", "Taskmgr.exe"),
    ("Calculator", "CalculatorApp.exe"),
    ("Untitled - Notepad", "notepad.exe"),
    ("Control Panel", "explorer.exe"),
    ("Windows Security", "SecHealthUI.exe"),
    ("Snipping Tool", "SnippingTool.exe"),
    ("Paint", "mspaint.exe"),
    ("Photos", "Photos.exe"),
    ("Microsoft Store", "WinStore.App.exe"),
    ("Search", "SearchHost.exe"),
    ("Lock Screen", "LockApp.exe"),
    ("New Tab", "chrome.exe"),
    ("Google", "chrome.exe"),
    ("Google Search", "chrome.exe"),
    ("Inbox - Gmail", "chrome.exe"),
    ("Outlook - Mail", "OUTLOOK.EXE"),
    ("Google Maps", "chrome.exe"),
    ("Google Translate", "chrome.exe"),
    ("Wikipedia, the free encyclopedia", "chrome.exe"),
    ("Weather - Today", "chrome.exe"),
    ("Zoom Meeting", "Zoom.exe"),
    ("Google Meet", "chrome.exe"),
    ("Microsoft Teams", "ms-teams.exe"),
    ("Calendar", "chrome.exe"),
    ("VLC media player", "vlc.exe"),
    ("localhost:5000", "chrome.exe"),
    ("FocusAgent — Privacy-First Productivity Agent", "chrome.exe"),
    ("Untitled Window", "unknown"),
    ("Desktop", "unknown"),
]

# Browsers append their own name to every tab title. Adding these suffixes to the
# web-page samples teaches the model to ignore them (they say nothing about focus).
BROWSER_SUFFIXES = [" - Google Chrome", " - Microsoft Edge", " — Mozilla Firefox", " - Brave"]
BROWSER_PROCESSES = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe"}


def build_samples():
    """Return (texts, labels) with browser-suffix augmentation applied."""
    texts, labels = [], []
    for label, items in (("productive", PRODUCTIVE), ("distraction", DISTRACTION), ("neutral", NEUTRAL)):
        for i, (title, process) in enumerate(items):
            texts.append(make_text(title, process))
            labels.append(label)
            if process.lower() in BROWSER_PROCESSES:
                suffix = BROWSER_SUFFIXES[i % len(BROWSER_SUFFIXES)]
                texts.append(make_text(title + suffix, process))
                labels.append(label)
    return texts, labels


def make_text(title, process=""):
    """Combine a window title and process name into the string the model sees."""
    stem = (process or "").lower()
    if stem.endswith(".exe"):
        stem = stem[:-4]
    return f"{(title or '').lower()} {stem}".strip()
