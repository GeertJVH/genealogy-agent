import os
import requests
from bs4 import BeautifulSoup
import json
import datetime
import yagmail
from transformers import pipeline
import time
import random

# =============== CONFIG ===================
SEARCH_QUERIES = [
    "new genealogy research 2025",
    "genealogy software updates 2025",
    "AI in genealogy",
    "genealogy trends",
    "new genealogy tools",
    "genealogy DNA analysis features",
    "family history technology news"
]
MAX_SEARCH_RESULTS = 8
SUMMARY_MODEL = "facebook/bart-large-cnn"
STATE_FILE = "state.json"
EMAIL = os.environ.get("EMAIL")
APP_PASS = os.environ.get("APP_PASS")
# ==========================================

summarizer = pipeline("summarization", model=SUMMARY_MODEL)


# --------- SEARCH HELPERS ----------
def duckduckgo_search(query, max_results=10):
    headers = {"User-Agent": "Mozilla/5.0"}
    results = []
    try:
        resp = requests.get(
            "https://duckduckgo.com/html/",
            params={"q": query},
            headers=headers,
            timeout=15,
        )
        soup = BeautifulSoup(resp.text, "html.parser")
        for a in soup.select(".result__a"):
            link = a["href"]
            title = a.get_text(strip=True)
            results.append({"title": title, "link": link})
            if len(results) >= max_results:
                break
    except Exception as e:
        print(f"Search error for '{query}': {e}")
    return results


def google_news_search(query, max_results=10):
    """Use free Google News RSS feed."""
    feed_url = f"https://news.google.com/rss/search?q={query.replace(' ', '+')}"
    results = []
    try:
        r = requests.get(feed_url, timeout=15)
        soup = BeautifulSoup(r.text, "xml")
        for item in soup.find_all("item")[:max_results]:
            title = item.title.text
            link = item.link.text
            results.append({"title": title, "link": link})
    except Exception as e:
        print(f"Google News error: {e}")
    return results


def reddit_trending(subreddit="genealogy", max_results=10):
    """Pull top Reddit posts from r/genealogy."""
    url = f"https://www.reddit.com/r/{subreddit}/hot.json?limit={max_results}"
    headers = {"User-Agent": "Mozilla/5.0"}
    results = []
    try:
        r = requests.get(url, headers=headers, timeout=15)
        data = r.json()
        for p in data["data"]["children"]:
            title = p["data"]["title"]
            link = "https://reddit.com" + p["data"]["permalink"]
            results.append({"title": title, "link": link})
    except Exception as e:
        print(f"Reddit error: {e}")
    return results
# -------------------------------------------


# ---------- STATE ----------
if os.path.exists(STATE_FILE):
    with open(STATE_FILE, "r") as f:
        state = json.load(f)
else:
    state = {"notified_links": []}
notified_links = set(state["notified_links"])
# ---------------------------


# ---------- DISCOVER SOURCES ----------
print("🔍 Gathering genealogy sources...")
search_results = []
for q in SEARCH_QUERIES:
    time.sleep(random.uniform(1, 2))
    search_results.extend(duckduckgo_search(q, MAX_SEARCH_RESULTS))
    search_results.extend(google_news_search(q, MAX_SEARCH_RESULTS))

# Add Reddit trending
search_results.extend(reddit_trending("genealogy", 8))

unique_sources = {r["link"]: r["title"] for r in search_results if "http" in r["link"]}
print(f"Found {len(unique_sources)} potential sources.")
# --------------------------------------


def summarize_text(text):
    try:
        summary = summarizer(text, max_length=70, min_length=25, do_sample=False)
        return summary[0]["summary_text"]
    except Exception:
        return text[:150] + "..."


def extract_article_text(url):
    try:
        r = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
        soup = BeautifulSoup(r.text, "html.parser")
        text = " ".join(p.get_text() for p in soup.find_all("p"))
        return text[:1500]
    except Exception:
        return ""


# ---------- PROCESS NEW ARTICLES ----------
new_items = []
for url, title in list(unique_sources.items())[:12]:
    if url in notified_links:
        continue
    article_text = extract_article_text(url)
    if len(article_text) < 100:
        continue
    summary = summarize_text(article_text)
    new_items.append({"title": title, "summary": summary, "link": url})
    notified_links.add(url)
# ------------------------------------------


# ---------- EMAIL BODY ----------
if new_items:
    body = f"🧬 **Daily Genealogy Discoveries – {datetime.date.today()}**\n\n"
    for item in new_items:
        body += f"- {item['title']}\n  Summary: {item['summary']}\n  Link: {item['link']}\n\n"
else:
    body = f"No new genealogy developments found on {datetime.date.today()}."
# --------------------------------


# ---------- SEND EMAIL ----------
if EMAIL and APP_PASS:
    try:
        yag = yagmail.SMTP(EMAIL, APP_PASS)
        yag.send(to=EMAIL, subject="Daily Genealogy Discoveries", contents=body)
        print("✅ Email sent successfully.")
    except Exception as e:
        print("❌ Email failed:", e)
else:
    print("⚠️ Missing EMAIL or APP_PASS environment variables. Skipping email send.")
# --------------------------------


# ---------- SAVE STATE ----------
with open(STATE_FILE, "w") as f:
    json.dump({"notified_links": list(notified_links)}, f, indent=2)
# --------------------------------
