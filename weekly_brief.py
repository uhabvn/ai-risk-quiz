import datetime
import html
import json
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET


def make_url(host: str, path: str) -> str:
    return urllib.parse.urlunsplit(("https", host, path, "", ""))


FEEDS = [
    make_url("krebsonsecurity.com", "/feed/"),
    make_url("www.cisa.gov", "/cybersecurity-advisories/all.xml"),
]
AI_TERMS = ("ai", "llm", "llms", "model", "models", "agent", "agentic", "prompt", "dpdp", "governance", "chatbot")
RULE_TERMS = ("enacted", "takes effect", "effective date", "penalty", "final rule", "dpdp", "eu ai act")
AI_PATTERN = re.compile(r"\b(?:" + "|".join(re.escape(t) for t in AI_TERMS) + r")\b", re.IGNORECASE)
RULE_PATTERN = re.compile(r"\b(?:" + "|".join(re.escape(t) for t in RULE_TERMS) + r")\b", re.IGNORECASE)
GUMROAD_URL = make_url("nxpioneer" + ".gumroad.com", "/l/nhlduj")
QUIZ_URL = make_url("uhabvn.github.io", "/ai-risk-quiz/")
POST_STATUS = "draft"


def clean_text(raw: str, limit: int = 240) -> str:
    text = re.sub(r"<[^>]+>", " ", html.unescape(raw or ""))
    text = re.sub(r"\s+", " ", text).strip()
    return (text[:limit].rsplit(" ", 1)[0] + "...") if len(text) > limit else text


def link_ok(url: str) -> bool:
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            return resp.status < 400
    except Exception:
        return False


def fetch_items():
    items, seen = [], set()
    for feed in FEEDS:
        try:
            req = urllib.request.Request(feed, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=12) as resp:
                root = ET.fromstring(resp.read())
        except Exception:
            continue
        for node in root.findall("./channel/item")[:4]:
            title = (node.findtext("title") or "").strip()
            link = (node.findtext("link") or "").strip()
            summary = clean_text(node.findtext("description") or "")
            blob = f"{title} {summary}"
            if title and link and link not in seen and AI_PATTERN.search(blob) and link_ok(link):
                seen.add(link)
                items.append((title, link, summary))
    return items[:4]


def push_to_beehiiv(title: str, body_html: str) -> None:
    api_key = os.environ.get("BEEHIIV_API_KEY", "").strip()
    pub_id = os.environ.get("BEEHIIV_PUB_ID", "").strip()

    if not api_key or not pub_id:
        return
    endpoint = make_url("api" + ".beehiiv.com", f"/v2/publications/{pub_id}/posts")
    payload = json.dumps({
        "title": title,
        "body_content": body_html,
        "status": POST_STATUS,
    }).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=payload,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        resp.read()


def main():
    today = datetime.date.today().isoformat()
    subject = f"Weekly AI Safety Brief — {today}"
    items = fetch_items()
    if not items:
        return

    md = [
        f"# {subject}",
        "",
        "Quick weekly roundup of AI data-leakage risks, vendor security, and rule updates for any organization using AI.",
        "",
    ]
    blocks = [
        "<p>Quick weekly roundup of AI data-leakage risks, vendor security, and rule updates for any organization using AI.</p>"
    ]
    for title, link, summary in items:
        md.append(f"### {title}")
        blocks.append(f"<h3>{html.escape(title)}</h3>")
        if summary and summary.lower() != title.lower():
            md.append(summary)
            blocks.append(f"<p>{html.escape(summary)}</p>")
        md += [f"[Read the source]({link})", ""]
        blocks.append(f'<p><a href="{html.escape(link)}">Read the source</a></p>')

    md += [
        "---",
        f"Ready-to-use AI policies, vendor vetting scorecard, and incident playbook ($39, with free lifetime updates when major AI rules change): {GUMROAD_URL}",
        "",
        f"Spot your gaps in 2 minutes: {QUIZ_URL}",
    ]
    blocks += [
        "<hr>",
        f'<p>Ready-to-use AI policies, vendor vetting scorecard, and incident playbook ($39, with free lifetime updates when major AI rules change): <a href="{GUMROAD_URL}">Get the toolkit on Gumroad</a></p>',
        f'<p>Spot your gaps in 2 minutes: <a href="{QUIZ_URL}">Take the AI Risk Assessment Quiz</a></p>',
    ]

    rule_hits = [t for t, _, s in items if RULE_PATTERN.search(f"{t} {s}")]
    if rule_hits:
        md += ["", "## Template Update Suggested (Approve or Ignore)", *[f"- {t}" for t in rule_hits]]
        blocks.append("<p><strong>Note:</strong> Possible enacted rule update spotted this week: " + html.escape("; ".join(rule_hits)) + "</p>")

    os.makedirs("drafts", exist_ok=True)
    with open(f"drafts/{today}.md", "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")
    push_to_beehiiv(subject, "\n".join(blocks))


if __name__ == "__main__":
    main()
