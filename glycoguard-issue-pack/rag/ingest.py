"""Turn the four guidelines into passages that remember which part they came from."""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
SKIP_SECTIONS = ("references", "author disclosures", "literature review", "related websites", "abbreviations")
WORDS_PER_CHUNK, OVERLAP = 130, 30


def load_sources(path=None):
    return json.load(open(path or os.path.join(HERE, "sources.json")))


def _clean(s):
    return re.sub(r"\s+", " ", s or "").strip()


def sections_from_html(html):
    """Returns [(section label, text, anchor)], following the page's headings. `anchor` is the id of the
    nearest heading that has one, so a link can open the page at that section."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "header", "footer", "aside", "form", "noscript"]):
        tag.decompose()
    root = soup.find("main") or soup.find("article") or soup.body or soup
    stack, anchors, out, cur = {}, {}, [], []

    def label():
        return " > ".join(stack[k] for k in sorted(stack)) or "Introduction"

    def flush():
        if cur:
            out.append((label(), " ".join(cur), next((anchors[k] for k in sorted(anchors, reverse=True) if anchors[k]), None)))
            cur.clear()

    for el in root.find_all(["h1", "h2", "h3", "h4", "p", "li", "tr"]):
        if el.name in ("p", "li", "tr") and el.find_parent(["li", "tr"]):
            continue  # already included in its parent's text
        text = _clean(el.get_text(" "))
        if not text:
            continue
        if el.name[0] == "h":
            flush()
            level = int(el.name[1])
            for k in [k for k in stack if k >= level]:
                del stack[k]
                anchors.pop(k, None)
            if level > 1:
                stack[level] = text
                anchors[level] = el.get("id")
            continue
        if el.name == "li" and el.parent is not None and el.parent.name == "ol":
            n = [x for x in el.parent.find_all("li", recursive=False)].index(el) + 1
            text = f"{n}. {text}"
        cur.append(text)
    flush()
    return out


def sections_from_pdf(path):
    from pypdf import PdfReader
    out, heading = [], ""
    for n, page in enumerate(PdfReader(path).pages, 1):
        body = []
        for line in (page.extract_text() or "").splitlines():
            line = _clean(line)
            if 3 < len(line) < 70 and line[0].isupper() and line[-1] not in ".,;:" and len(line.split()) <= 9 \
                    and sum(w[0].isupper() for w in line.split()) >= len(line.split()) / 2:
                if body:
                    out.append((f"{heading + ', ' if heading else ''}page {n}", " ".join(body)))
                    body = []
                heading = line
            elif line:
                body.append(line)
        if body:
            out.append((f"{heading + ', ' if heading else ''}page {n}", " ".join(body)))
    return out


def sections_from_text(text):
    out, heading, body = [], "Introduction", []
    for line in text.splitlines():
        m = re.match(r"^#{1,4}\s+(.*)", line)
        if m:
            if body:
                out.append((heading, " ".join(body)))
                body = []
            heading = _clean(m.group(1))
        elif _clean(line):
            body.append(_clean(line))
    if body:
        out.append((heading, " ".join(body)))
    return out


def read_source(src, root="."):
    """Uses a local copy if there is one (pdf, html, txt, md), otherwise downloads the page."""
    base = os.path.join(root, src.get("file", ""))
    for ext, fn in ((".pdf", sections_from_pdf), (".html", None), (".htm", None), (".txt", None), (".md", None)):
        p = base + ext
        if src.get("file") and os.path.exists(p):
            if fn:
                return fn(p)
            raw = open(p, encoding="utf-8", errors="ignore").read()
            return sections_from_html(raw) if ext.startswith(".htm") else sections_from_text(raw)
    import requests
    r = requests.get(src["url"], timeout=40, headers={"User-Agent": "Mozilla/5.0 (guideline indexer)"})
    r.raise_for_status()
    if src.get("file"):
        os.makedirs(os.path.dirname(base), exist_ok=True)
        open(base + ".html", "w", encoding="utf-8").write(r.text)  # keep a copy so the demo works offline
    return sections_from_html(r.text)


def chunk(src, sections):
    chunks = []
    for label, text, *more in sections:
        anchor = more[0] if more else None
        if label.split(" > ")[-1].strip().lower().startswith(SKIP_SECTIONS):
            continue
        words = text.split()
        if len(words) < 12:
            continue
        step = WORDS_PER_CHUNK - OVERLAP
        for start in range(0, max(1, len(words) - OVERLAP), step):
            piece = " ".join(words[start:start + WORDS_PER_CHUNK])
            chunks.append({"id": f"{src['id']}-{len(chunks)}", "doc": src["id"], "title": src["title"],
                           "url": src["url"], "section": label, "text": piece, **({"anchor": anchor} if anchor else {})})
    return chunks


def load_all(root=".", sources=None):
    chunks = []
    for src in sources or load_sources():
        got = chunk(src, read_source(src, root))
        print(f"{src['id']}: {len(got)} passages")
        chunks.extend(got)
    if sources is None:                      # Chapter 13's tables and figure are pictures on the page: add them as typed in
        from .tables import table_chunks
        got = table_chunks()
        print(f"type-2 tables and figure: {len(got)} passages")
        chunks.extend(got)
    return chunks
