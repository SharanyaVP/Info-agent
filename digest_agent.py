"""
AI & Security Digest Agent
Scrapes trusted sources directly, synthesizes with Claude, emails a digest 3x/day.
"""

import os
import smtplib
import feedparser
import httpx
from datetime import datetime, timezone, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import anthropic

# ─── TRUSTED SOURCES ──────────────────────────────────────────────────────────

RSS_FEEDS = {
    # Research labs
    "Anthropic Blog":       "https://www.anthropic.com/rss.xml",
    "OpenAI Blog":          "https://openai.com/news/rss.xml",
    "DeepMind Blog":        "https://deepmind.google/blog/rss.xml",
    "Google Security Blog": "https://security.googleblog.com/feeds/posts/default",

    # Security firms
    "Google Project Zero":  "https://googleprojectzero.blogspot.com/feeds/posts/default",
    "Trail of Bits":        "https://blog.trailofbits.com/feed/",
    "Krebs on Security":    "https://krebsonsecurity.com/feed/",
    "Schneier on Security": "https://www.schneier.com/feed/atom/",

    # Government / advisories
    "CISA Advisories":      "https://www.cisa.gov/cybersecurity-advisories/advisories.xml",
    "NIST NVD":             "https://nvd.nist.gov/feeds/xml/cve/misc/nvd-rss-analyzed.xml",
    "NCSC (UK)":            "https://www.ncsc.gov.uk/api/1/services/v1/report-rss-feed.xml",

    # Broader reliable tech journalism
    "The Register - Security": "https://www.theregister.com/security/headlines.atom",
    "Ars Technica - Security": "https://feeds.arstechnica.com/arstechnica/security",
    "Wired - Security":        "https://www.wired.com/feed/category/security/latest/rss",
}

# Trusted X/Twitter accounts (fetched via Nitter RSS — no API key needed)
TWITTER_ACCOUNTS = [
    "karpathy",         # Andrej Karpathy — AI research
    "ylecun",           # Yann LeCun — AI
    "sama",             # Sam Altman — OpenAI
    "alexstamos",       # Alex Stamos — security
    "MsftSecIntel",     # Microsoft Security Intelligence
    "CISAgov",          # CISA official
    "taviso",           # Tavis Ormandy — Project Zero
    "danielmiessler",   # Daniel Miessler — security/AI
]

NITTER_INSTANCE = "https://nitter.net"   # change if this instance is down

# ─── CONFIG ───────────────────────────────────────────────────────────────────

HOURS_LOOKBACK = 9      # only include items from the last N hours
MAX_ITEMS_PER_SOURCE = 3
EMAIL_TO   = os.environ.get("DIGEST_EMAIL_TO", "you@example.com")
SMTP_HOST  = os.environ.get("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT  = int(os.environ.get("SMTP_PORT", "465"))
SMTP_USER  = os.environ.get("SMTP_USER", "")
SMTP_PASS  = os.environ.get("SMTP_PASS", "")

# ─── FETCH ────────────────────────────────────────────────────────────────────

def fetch_rss(name: str, url: str, cutoff: datetime) -> list[dict]:
    """Fetch an RSS/Atom feed and return recent entries."""
    try:
        feed = feedparser.parse(url)
        items = []
        for entry in feed.entries[:20]:
            # Parse published date
            pub = entry.get("published_parsed") or entry.get("updated_parsed")
            if pub:
                pub_dt = datetime(*pub[:6], tzinfo=timezone.utc)
                if pub_dt < cutoff:
                    continue
            title   = entry.get("title", "").strip()
            link    = entry.get("link", "")
            summary = entry.get("summary", "")[:400]
            if title:
                items.append({
                    "source": name,
                    "title":  title,
                    "url":    link,
                    "blurb":  summary,
                })
            if len(items) >= MAX_ITEMS_PER_SOURCE:
                break
        return items
    except Exception as e:
        print(f"[warn] {name}: {e}")
        return []


def fetch_twitter(handle: str, cutoff: datetime) -> list[dict]:
    """Fetch recent tweets via Nitter RSS (no API key needed)."""
    url = f"{NITTER_INSTANCE}/{handle}/rss"
    return fetch_rss(f"@{handle}", url, cutoff)


def collect_all_items() -> list[dict]:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=HOURS_LOOKBACK)
    items = []
    for name, url in RSS_FEEDS.items():
        items.extend(fetch_rss(name, url, cutoff))
    for handle in TWITTER_ACCOUNTS:
        items.extend(fetch_twitter(handle, cutoff))
    return items


# ─── SYNTHESIZE WITH CLAUDE ───────────────────────────────────────────────────

def synthesize(items: list[dict]) -> str:
    if not items:
        return "No new items found in the last window from trusted sources."

    client = anthropic.Anthropic()

    # Format items for Claude
    raw = "\n\n".join(
        f"[{i['source']}] {i['title']}\n{i['url']}\n{i['blurb']}"
        for i in items
    )

    prompt = f"""You are an expert analyst covering Agentic AI / LLMs and Cybersecurity.

Below are raw items collected from trusted sources in the last {HOURS_LOOKBACK} hours.
Your job: produce a concise, high-signal digest.

Rules:
- Select the 6-8 most important/novel items. Ignore duplicates and minor updates.
- Group into two sections: "Agentic AI & LLMs" and "Security & Advisories"
- For each item: one bold headline, source + URL in parens, then 2-3 sentences: what happened + why it matters.
- End with a one-line "Signal of the hour" — the single most important takeaway.
- Be direct. No filler. Treat the reader as an expert.

RAW ITEMS:
{raw}
"""

    response = client.messages.create(
        model="claude-opus-4-5",
        max_tokens=1500,
        messages=[{"role": "user", "content": prompt}],
    )
    return response.content[0].text


# ─── EMAIL ────────────────────────────────────────────────────────────────────

def build_html(digest_text: str) -> str:
    now = datetime.now().strftime("%A %d %b %Y, %H:%M")
    lines = digest_text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    body_html = ""
    for line in lines.split("\n"):
        if line.startswith("**") and line.endswith("**"):
            body_html += f"<h3>{line.strip('*')}</h3>"
        elif line.startswith("## ") or line.startswith("# "):
            body_html += f"<h2>{line.lstrip('#').strip()}</h2><hr>"
        elif line.strip() == "":
            body_html += "<br>"
        else:
            body_html += f"<p>{line}</p>"

    return f"""
<html><body style="font-family:Georgia,serif;max-width:640px;margin:auto;color:#1a1a1a;padding:24px">
  <p style="color:#888;font-size:13px;margin-bottom:24px">{now} · AI &amp; Security Digest</p>
  {body_html}
  <hr style="margin-top:32px">
  <p style="color:#aaa;font-size:11px">Sources: Anthropic, OpenAI, DeepMind, Project Zero,
  Trail of Bits, CISA, NIST, NCSC, Krebs, Schneier, The Register, Ars Technica, Wired + trusted X feeds.</p>
</body></html>"""


def send_email(subject: str, digest_text: str):
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"]    = SMTP_USER
    msg["To"]      = EMAIL_TO
    msg.attach(MIMEText(digest_text, "plain"))
    msg.attach(MIMEText(build_html(digest_text), "html"))

    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT) as server:
        server.login(SMTP_USER, SMTP_PASS)
        server.sendmail(SMTP_USER, EMAIL_TO, msg.as_string())
    print(f"[ok] Digest sent to {EMAIL_TO}")


# ─── MAIN ─────────────────────────────────────────────────────────────────────

def main():
    print(f"[{datetime.now().strftime('%H:%M')}] Collecting from trusted sources...")
    items = collect_all_items()
    print(f"  Found {len(items)} items across sources.")

    print("  Synthesizing with Claude...")
    digest = synthesize(items)

    now_str = datetime.now().strftime("%H:%M")
    subject = f"AI & Security Digest — {now_str}"
    send_email(subject, digest)


if __name__ == "__main__":
    main()
