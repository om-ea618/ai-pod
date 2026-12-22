# The latest earnings press release, from SEC EDGAR. Companies file it as
# exhibit 99 to an 8-K under Item 2.02 on results day. It carries what the
# XBRL numbers don't: guidance, comparable sales, one-off items, management's
# own explanation. Call transcripts aren't on EDGAR and aren't free; this is
# the closest free source.

import html
import re

import requests

from src.tools.cache import cached
from src.tools.http import get_json
from src.tools.sec import _headers

SUBMISSIONS = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
ARCHIVE = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/"
MAX_CHARS = 16_000          # about 4,000 tokens: the narrative part of a release
NUMBER = re.compile(r"\$?(\d[\d,]*\.?\d*)\s*(billion|million|percent|%)?", re.I)
SCALE = {"billion": 1e9, "million": 1e6}


def to_text(raw_html: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw_html)
    text = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</li>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text).replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    lines = (line.strip() for line in text.split("\n"))
    return "\n".join(line for line in lines if line)


def excerpt(text: str, limit: int = MAX_CHARS) -> str:
    """The opening of the release, plus any outlook or guidance paragraph
    that falls after the cut, which is where it usually sits."""
    if len(text) <= limit:
        return text
    head = text[: int(limit * 0.8)]
    rest = text[int(limit * 0.8):]
    outlook = [p for p in rest.split("\n") if re.search(r"\b(outlook|guidance|expects?|anticipates?)\b", p, re.I)]
    tail = "\n".join(outlook)[: limit - len(head)]
    return head + ("\n[...]\n" + tail if tail else "")


def figures(text: str) -> list[float]:
    """Every number in the excerpt, scaled when written as billion or million,
    so the fact-checker accepts a figure the memo quotes from the release."""
    out = []
    for m in NUMBER.finditer(text):
        try:
            x = float(m.group(1).replace(",", "").rstrip("."))
        except ValueError:
            continue
        unit = (m.group(2) or "").lower()
        out.append(x * SCALE[unit] if unit in SCALE else x)
    return sorted(set(out))


def pick_exhibit(files: list[dict], primary: str, accession: str) -> str | None:
    """The press release among a filing's documents. Companies name it every
    which way (ex99-1.htm, a2026q3ex-99.htm, ...earningsreleaseex-9.htm), so
    rank by name and fall back to the largest document that isn't the 8-K itself."""
    def size(f):
        try:
            return int(f.get("size") or 0)
        except ValueError:
            return 0

    docs = [f for f in files if f["name"].lower().endswith((".htm", ".html")) and f["name"] != primary
            and not f["name"].startswith(accession) and not re.match(r"R\d+\.htm", f["name"])]

    def rank(f):
        n = f["name"].lower()
        return (0 if re.search(r"ex-?99|99[._-]?1|exhibit99", n) else
                1 if re.search(r"ex|release|press|earnings", n) else 2, -size(f))
    return min(docs, key=rank)["name"] if docs else None


@cached("sec")
def latest_release(cik: int, as_of: str | None = None) -> dict | None:
    """The newest Item 2.02 8-K filed on or before as_of, with its press release text."""
    sub = get_json(SUBMISSIONS.format(cik=int(cik)), headers=_headers())
    r = sub["filings"]["recent"]
    rows = zip(r["form"], r["filingDate"], r["accessionNumber"], r.get("items", [""] * len(r["form"])),
               r.get("primaryDocument", [""] * len(r["form"])))
    for form, filed, acc, items, primary in rows:               # newest first
        if form != "8-K" or "2.02" not in (items or "") or (as_of and filed > as_of):
            continue
        base = ARCHIVE.format(cik=int(cik), acc=acc.replace("-", ""))
        files = get_json(base + "index.json", headers=_headers())["directory"]["item"]
        exhibit = pick_exhibit(files, primary, acc)
        if not exhibit:
            continue
        resp = requests.get(base + exhibit, headers=_headers(), timeout=30)
        resp.raise_for_status()
        text = excerpt(to_text(resp.text))
        return {"filed": filed, "accession": acc, "url": base + exhibit, "text": text}
    return None
