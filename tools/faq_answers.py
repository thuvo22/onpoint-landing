#!/usr/bin/env python3
"""Answer-first FAQ edits on one page (Thu 2026-11-27: "do aggressively what we can to be the most answered company").

Google's AI answers and "People also ask" quote short, direct, factual answers. This tool:
  - replaces the answer of an existing FAQ question (matched by its exact visible text), optionally renaming it,
  - adds new questions at the top of the FAQ list,
  - rebuilds the page's FAQPage JSON-LD from the visible FAQ so the two always match,
  - bumps dateModified and the visible "Updated" date.

  faq_answers.py PAGE EDITS.json [--dry] [--no-date]   (--no-date: schema resync only, no content change)
EDITS.json: {"replace": [{"q": "old visible question", "new_q": "optional new question", "a": "answer"}],
             "add":     [{"q": "question", "a": "answer"}]}
Answers are plain text; <a href> links are allowed and stripped from the schema copy.
"""
import datetime as dt
import html
import json
import re
import sys

CARD_RE = re.compile(r'(<div class="bg-white rounded-xl border border-slate-200 p-6">\s*<h3 class="(font-bold[^"]*)">)(.*?)(</h3>\s*<p class="([^"]*)">)(.*?)(</p>\s*</div>)', re.S)
BANNED = [r"\bhandyman\b", r"licensed and insured", r"licensed contractor", r"\bbonded\b", r"no obligation", r"no rush",
          r"one crew", r"same crew", r"\bkitchen", r"\bexterior\b", r"blueprint", r"\$20,000", r"[–—]",
          r"\bbest\b", r"#1", r"\bcheapest\b"]


def faq_region(s):
    i = s.find(">Frequently Asked Questions<")
    if i < 0:
        raise SystemExit("no Frequently Asked Questions heading")
    j = s.find('<div class="mt-16', i)
    j = j if j > 0 else s.find("</article>", i)
    return i, j


def check(text):
    plain = re.sub(r"<[^>]+>", "", text)
    bad = [b for b in BANNED if re.search(b, plain, re.I)]
    if bad:
        raise SystemExit(f"banned wording {bad} in: {plain[:90]}")


def main():
    page, edits_path = sys.argv[1], sys.argv[2]
    dry = "--dry" in sys.argv
    edits = json.load(open(edits_path))
    s = open(page, encoding="utf-8").read()
    i, j = faq_region(s)
    region = s[i:j]
    cards = list(CARD_RE.finditer(region))
    if not cards:
        raise SystemExit("no FAQ cards found")
    h3cls, pcls = cards[0].group(2), cards[0].group(5)
    for e in edits.get("replace", []):
        check(e["a"]); check(e.get("new_q", ""))
        hit = [m for m in CARD_RE.finditer(region) if html.unescape(m.group(3)).strip() == e["q"]]
        if len(hit) != 1:
            raise SystemExit(f"question not found exactly once: {e['q']}")
        m = hit[0]
        new = m.group(1) + html.escape(e.get("new_q") or html.unescape(m.group(3)), quote=False) + m.group(4) + e["a"] + m.group(7)
        region = region[:m.start()] + new + region[m.end():]
    adds = ""
    existing = {html.unescape(m.group(3)).strip().lower() for m in CARD_RE.finditer(region)}
    for e in edits.get("add", []):
        check(e["a"]); check(e["q"])
        if e["q"].strip().lower() in existing:
            raise SystemExit(f"already on the page: {e['q']}")
        adds += (f'\n                <div class="bg-white rounded-xl border border-slate-200 p-6">\n'
                 f'                    <h3 class="{h3cls}">{html.escape(e["q"], quote=False)}</h3>\n'
                 f'                    <p class="{pcls}">{e["a"]}</p>\n                </div>')
    first = CARD_RE.search(region)
    region = region[:first.start()] + adds.lstrip("\n") + ("\n                " if adds else "") + region[first.start():]
    s = s[:i] + region + s[j:]

    qa = [(html.unescape(m.group(3)).strip(), html.unescape(re.sub(r"<[^>]+>", "", m.group(6))).strip())
          for m in CARD_RE.finditer(region)]
    blocks = list(re.finditer(r'<script type="application/ld\+json">(.*?)</script>', s, re.S))
    done = False
    for b in blocks:
        d = json.loads(b.group(1))
        if isinstance(d, dict) and d.get("@type") == "FAQPage":
            d["mainEntity"] = [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in qa]
            s = s[:b.start(1)] + json.dumps(d, ensure_ascii=False) + s[b.end(1):]
            done = True
            break
    if not done:
        raise SystemExit("no FAQPage schema block on the page")
    today = dt.date.today()
    if "--no-date" not in sys.argv:
      s = re.sub(r'("dateModified":\s*")[0-9-]{10}(")', rf"\g<1>{today.isoformat()}\g<2>", s)
      shown = f"{today:%B} {today.day}, {today.year}"
      s, n = re.subn(r'(Updated <time datetime=")[0-9-]{10}(">)[A-Z][a-z]+ \d{1,2}, \d{4}(</time>)',
                     lambda m: m.group(1) + today.isoformat() + m.group(2) + shown + m.group(3), s, count=1)
      if not n:
          s = re.sub(r"(Updated )[A-Z][a-z]+ \d{1,2}, \d{4}", lambda m: m.group(1) + shown, s, count=1)
    for b in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', s, re.S):
        json.loads(b.group(1))
    print(f"{page}: {len(edits.get('replace', []))} answers rewritten, {len(edits.get('add', []))} added, {len(qa)} FAQ questions now")
    if not dry:
        open(page, "w", encoding="utf-8").write(s)


if __name__ == "__main__":
    main()
