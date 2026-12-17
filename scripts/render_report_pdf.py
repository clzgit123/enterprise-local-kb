#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render the phase-2 acceptance report as a styled PDF via headless Edge.

Only a small, predictable Markdown subset is supported: headings, paragraphs,
ordered/unordered lists, pipe tables, block quotes, fenced code, images, and
explicit page breaks.  No third-party Python package is required.
"""
from __future__ import annotations

import argparse
import html
import re
import shutil
import subprocess
from pathlib import Path


def inline(text: str) -> str:
    text = html.escape(text, quote=False)
    codes: list[str] = []

    def hold_code(match: re.Match[str]) -> str:
        codes.append(f"<code>{match.group(1)}</code>")
        return f"\x00CODE{len(codes) - 1}\x00"

    text = re.sub(r"`([^`]+)`", hold_code, text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)

    def link(match: re.Match[str]) -> str:
        label, url = match.group(1), match.group(2)
        if url.startswith(("https://", "http://", "mailto:", "file://")):
            return f'<a href="{html.escape(url, quote=True)}">{label}</a>'
        return label

    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", link, text)
    for i, code in enumerate(codes):
        text = text.replace(f"\x00CODE{i}\x00", code)
    return text


def table_cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def convert(markdown: str) -> str:
    lines = markdown.splitlines()
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        if line.strip() == "<div class=\"pagebreak\"></div>":
            out.append("<div class=\"pagebreak\"></div>")
            i += 1
            continue
        if line.startswith("```"):
            lang = line[3:].strip() or "text"
            i += 1
            code: list[str] = []
            while i < len(lines) and not lines[i].startswith("```"):
                code.append(lines[i])
                i += 1
            i += 1
            out.append(f'<pre><code class="lang-{html.escape(lang)}">{html.escape(chr(10).join(code))}</code></pre>')
            continue
        m = re.match(r"^(#{1,4})\s+(.+)$", line)
        if m:
            level = len(m.group(1))
            out.append(f"<h{level}>{inline(m.group(2))}</h{level}>")
            i += 1
            continue
        m = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", line.strip())
        if m:
            out.append(f'<figure><img src="{html.escape(m.group(2), quote=True)}" alt="{html.escape(m.group(1), quote=True)}"><figcaption>{inline(m.group(1))}</figcaption></figure>')
            i += 1
            continue
        if line.strip() == "---":
            out.append("<hr>")
            i += 1
            continue
        if line.startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{3,}", lines[i + 1]):
            header = table_cells(line)
            i += 2
            rows: list[list[str]] = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(table_cells(lines[i]))
                i += 1
            out.append("<table><thead><tr>" + "".join(f"<th>{inline(x)}</th>" for x in header) + "</tr></thead><tbody>")
            for row in rows:
                out.append("<tr>" + "".join(f"<td>{inline(x)}</td>" for x in row) + "</tr>")
            out.append("</tbody></table>")
            continue
        if line.startswith(">"):
            quote: list[str] = []
            while i < len(lines) and lines[i].startswith(">"):
                quote.append(lines[i].lstrip("> ").strip())
                i += 1
            out.append("<blockquote>" + "<br>".join(inline(x) for x in quote) + "</blockquote>")
            continue
        m = re.match(r"^([-*]|\d+\.)\s+", line)
        if m:
            ordered = m.group(1)[0].isdigit()
            tag = "ol" if ordered else "ul"
            out.append(f"<{tag}>")
            pattern = r"^\d+\.\s+" if ordered else r"^[-*]\s+"
            while i < len(lines) and re.match(pattern, lines[i]):
                item = re.sub(pattern, "", lines[i])
                i += 1
                out.append(f"<li>{inline(item)}</li>")
            out.append(f"</{tag}>")
            continue
        para = [line.strip()]
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(r"^(#{1,4}\s|```|\||>|[-*]\s|\d+\.\s|---$|!\[)", lines[i]):
            para.append(lines[i].strip())
            i += 1
        out.append("<p>" + "<br>".join(inline(x) for x in para) + "</p>")
    return "\n".join(out)


CSS = r"""
@page { size: A4; margin: 17mm 15mm 17mm 15mm; }
* { box-sizing: border-box; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { font-family: "Microsoft YaHei", "Segoe UI", sans-serif; color: #23352f; font-size: 10.3pt; line-height: 1.72; margin: 0; }
h1 { color: #0f3b32; font-size: 25pt; line-height: 1.28; margin: 0 0 10mm; padding: 8mm 0 6mm; border-bottom: 2.4pt solid #c49a52; letter-spacing: .02em; }
h2 { color: #0d4a3d; font-size: 16.5pt; margin: 10mm 0 3mm; padding-bottom: 2mm; border-bottom: .7pt solid #c9d8d2; break-after: avoid; }
h3 { color: #16614f; font-size: 12.5pt; margin: 7mm 0 2mm; break-after: avoid; }
h4 { color: #254f43; font-size: 11pt; margin: 5mm 0 1.5mm; break-after: avoid; }
p { margin: 2mm 0 3mm; text-align: justify; }
strong { color: #103c32; }
code { font-family: "Cascadia Mono", Consolas, monospace; background: #edf4f1; color: #134c40; font-size: 9pt; padding: 1px 4px; border-radius: 3px; overflow-wrap: anywhere; }
pre { background: #102d28; color: #ecf5f1; border-radius: 6px; padding: 4mm; white-space: pre-wrap; overflow-wrap: anywhere; font-size: 8.8pt; line-height: 1.55; page-break-inside: avoid; }
pre code { background: transparent; color: inherit; padding: 0; font-size: inherit; }
blockquote { margin: 3mm 0; padding: 3mm 4mm; background: #f4f8f6; border-left: 3px solid #b7863d; color: #31544a; page-break-inside: avoid; }
table { border-collapse: collapse; width: 100%; margin: 3mm 0 5mm; font-size: 9.25pt; line-height: 1.52; page-break-inside: auto; }
tr { page-break-inside: avoid; }
thead { display: table-header-group; }
th { background: #155a4a; color: white; font-weight: 600; text-align: left; padding: 2.2mm 2.4mm; border: .5pt solid #155a4a; }
td { padding: 2mm 2.4mm; vertical-align: top; border: .5pt solid #bfd1ca; word-break: normal; overflow-wrap: break-word; }
tbody tr:nth-child(even) td { background: #f4f9f7; }
ul, ol { margin: 2mm 0 3mm; padding-left: 7mm; }
li { margin: 1mm 0; }
hr { border: none; border-top: .7pt solid #cbdad4; margin: 7mm 0; }
a { color: #146553; text-decoration: none; }
figure { margin: 4mm 0 6mm; text-align: center; page-break-inside: avoid; }
figure img { max-width: 100%; max-height: 215mm; border: .6pt solid #bfd1ca; border-radius: 5px; }
figcaption { margin-top: 2mm; color: #607b72; font-size: 8.6pt; text-align: center; }
.pagebreak { break-before: page; page-break-before: always; height: 0; }
"""


def find_edge() -> Path:
    for candidate in (
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    ):
        if candidate.exists():
            return candidate
    raise FileNotFoundError("Microsoft Edge was not found")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("markdown")
    ap.add_argument("pdf")
    args = ap.parse_args()
    md_path = Path(args.markdown).resolve()
    pdf_path = Path(args.pdf).resolve()
    md = md_path.read_text(encoding="utf-8")
    # The report uses explicit H1 document bands; no automatic page breaks.
    body = convert(md)
    doc = "\n".join([
        "<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width, initial-scale=1'>",
        f"<title>{html.escape(md_path.stem)}</title><style>{CSS}</style></head><body>",
        body, "</body></html>",
    ])
    html_path = pdf_path.with_suffix(".html")
    html_path.write_text(doc, encoding="utf-8")
    profile = md_path.parent / ".edge-report-profile"
    cmd = [
        str(find_edge()), "--headless=new", "--disable-gpu", "--no-first-run",
        "--no-default-browser-check", "--disable-extensions", "--disable-background-networking",
        f"--user-data-dir={profile}", "--no-pdf-header-footer",
        f"--print-to-pdf={pdf_path}", html_path.as_uri(),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
    if not pdf_path.exists() or pdf_path.stat().st_size < 10000:
        raise RuntimeError(f"PDF generation failed: exit={proc.returncode}, {proc.stderr.decode('utf-8', 'replace')[-1000:]}")
    # The HTML is only a build intermediate. Avoid committing a redundant copy.
    html_path.unlink(missing_ok=True)
    shutil.rmtree(profile, ignore_errors=True)
    print(f"PDF: {pdf_path} ({pdf_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
