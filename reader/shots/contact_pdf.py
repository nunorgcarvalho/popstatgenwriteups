"""F8, first half: the PDF side of the contact sheets (design 4.9).

    python shots/contact_pdf.py SITE OUT

Rasterizes the PDF of SITE's cached LaTeX run (``SITE/.cache/latex/*/``) at 108 dpi, so that
the PDF's 12 pt text is as large as the reader's 18 px text, and finds each display's number in
the PDF with ``pdftotext -bbox-layout``: of the words that read ``(1.7a)``, the rightmost one in
the right margin. Writes ``OUT/pages/p-NN.png`` and ``OUT/pdf_tags.json`` (number -> page and
box in pt); ``shots/contact.mjs`` then crops and composes the sheets.
"""

import glob
import html
import json
import re
import subprocess
import sys
from pathlib import Path

DPI = 108


def main(site: Path, out: Path) -> int:
    pdfs = sorted(glob.glob(str(site / ".cache" / "latex" / "*" / "*.pdf")), key=lambda p: Path(p).stat().st_mtime)
    if not pdfs:
        print(f"no cached PDF under {site}/.cache/latex")
        return 2
    pdf = pdfs[-1]
    (out / "pages").mkdir(parents=True, exist_ok=True)
    if not list((out / "pages").glob("p-*.png")):
        subprocess.run(["pdftocairo", "-png", "-r", str(DPI), pdf, str(out / "pages" / "p")], check=True)
    bbox = out / "bbox.html"
    subprocess.run(["pdftotext", "-bbox-layout", pdf, str(bbox)], check=True)
    words = re.compile(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([^<]*)</word>')
    tags: dict[str, list[float]] = {}
    alone: set[str] = set()          # numbers found as a line of their own: the display's tag
    for page, text in enumerate(bbox.read_text().split("<page ")[1:], 1):
        for line in re.findall(r"<line[^>]*>(.*?)</line>", text, re.S):
            ws = list(words.finditer(line))
            for m in ws:
                n = re.fullmatch(r"\(([A-Z]?\d+(?:\.\d+)?[a-z]?)\)", html.unescape(m.group(5)))
                box = [float(x) for x in m.groups()[:4]]
                if not n or box[2] < 470:
                    continue
                key, solo = n.group(1), len(ws) == 1
                # a tag alone on its line beats a reference at the end of a justified line
                if key not in tags or (solo and key not in alone) or (solo == (key in alone) and box[2] > tags[key][3]):
                    tags[key] = [page, *box]
                    if solo:
                        alone.add(key)
    n_pages = len(list((out / "pages").glob("p-*.png")))
    (out / "pdf_tags.json").write_text(json.dumps({"dpi": DPI, "pages": n_pages, "pdf": pdf, "tags": tags}))
    print(f"{len(tags)} display numbers found in {pdf}; pages in {out / 'pages'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2])))
