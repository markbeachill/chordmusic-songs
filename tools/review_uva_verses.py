"""Compare local UVA MusicXML and the full anthology PDF, then write a JSON review."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import sys
from xml.etree import ElementTree as ET

from consume_uva import ROOT, UVA_DOI, folded, read_json


BOOK = "https://doi.org/10.32881/book2"
VERSE = re.compile(r"^(?:verse\s+)?(\d{1,2})[.)]\s+(.+)$", re.IGNORECASE)
ABBREVIATED = re.compile(r"\.{3,}|…|\betc\.|\bditto\b", re.IGNORECASE)
VERSE_ID = re.compile(r"(?:.*verse)?(\d+)$", re.IGNORECASE)


def read_score(path):
    root = ET.parse(path).getroot()
    title = root.findtext("./work/work-title") or root.findtext("movement-title") or path.stem
    parts = []
    for part in root.findall("part"):
        streams = Counter(lyric.get("number") or lyric.get("name") or "unspecified"
                          for lyric in part.findall(".//lyric") if any(text.text for text in lyric.findall("text")))
        if streams:
            parts.append({"part": part.get("id"), "lyric_streams": dict(streams)})
    return {"title": title, "filename": path.name, "xml_lyrics": parts}


def text_lines(words):
    rows = []
    for word in sorted(words, key=lambda word: word["top"]):
        if not rows or word["top"] - rows[-1][0]["top"] > 3:
            rows.append([])
        rows[-1].append(word)
    return [(" ".join(word["text"] for word in sorted(row, key=lambda word: word["x0"])),
             min(word["top"] for word in row)) for row in rows]


def heading_keys(page):
    header = page.crop((0, 0, page.width, page.height * 0.2))
    lines = [line for line, _ in text_lines(header.extract_words())][:6]
    return {folded(line) for line in lines} | {folded(a + " " + b) for a, b in zip(lines, lines[1:])}


def numbered_marker(line):
    match = VERSE.match(line)
    if match and 2 <= int(match[1]) <= 30 and any(ch.isalpha() for ch in match[2]):
        return int(match[1]), match[2]
    return None


def verse_blocks(lines):
    verses = []
    for line, _ in lines:
        if "public domain song anthology" in line.lower() or "doi.org/" in line.lower():
            break
        marker = numbered_marker(line)
        if marker:
            number, first_line = marker
            verses.append({"number": number, "lines": [first_line]})
        elif verses and any(ch.isalpha() for ch in line):
            verses[-1]["lines"].append(line)
    return verses


def read_pdf_verses(page):
    # Numbered blocks sit below the score, sometimes in two or three columns.
    body = page.crop((0, page.height * 0.2, page.width, page.height * 0.96))
    words = body.extract_words(x_tolerance=2, y_tolerance=3)
    lines = text_lines(words)
    footnote = next((top for line, top in lines if line.startswith("The spirituals in this anthology")), page.height)
    words = [word for word in words if word["top"] < footnote - 2]
    whole = verse_blocks(text_lines(words))
    starts = []
    for x in sorted(word["x0"] for word in words if re.fullmatch(r"\d{1,2}[.)]", word["text"])):
        if not starts or x - starts[-1] > 45:
            starts.append(x)
    if 2 <= len(starts) <= 3:
        limits = [0, *starts[1:], page.width]
        columns = [verse_blocks(text_lines([word for word in words if left <= word["x0"] < right]))
                   for left, right in zip(limits, limits[1:])]
        in_order = [verse for column in columns for verse in column]
        numbers = [verse["number"] for verse in in_order]
        if all(columns) and numbers == list(range(2, 2 + len(numbers))) and len(numbers) >= len(whole):
            whole = in_order
    for verse in whole:
        verse["abbreviated"] = any(ABBREVIATED.search(line) for line in verse["lines"])
    return whole


def published_charts(songs):
    charts = defaultdict(list)
    for file in sorted(songs.glob("*/song.json")):
        data = read_json(file)
        if data.get("sourceFile") and any(link["url"] == UVA_DOI for link in data.get("links", [])):
            charts[data["sourceFile"].casefold()].append(file.parent.name)
    return charts


def build_review(pdf, scores, charts, forced_page=None):
    indexed = defaultdict(list)
    wanted = {folded(title) for path, score in scores for title in (path.stem, score["title"])}
    if forced_page and forced_page > len(pdf.pages):
        raise ValueError(f"PDF has {len(pdf.pages)} pages. Page {forced_page} is out of range.")
    pages = [pdf.pages[forced_page - 1]] if forced_page else pdf.pages
    for page in pages:
        keys = wanted & heading_keys(page)
        for key in keys:
            indexed[key].append(page.page_number)
        page.close()

    review = []
    for path, score in scores:
        page_numbers = sorted(set(indexed[folded(path.stem)] + indexed[folded(score["title"])]))
        heading_confirmed = bool(page_numbers)
        if forced_page and not page_numbers:
            page_numbers = [forced_page]
        row = {**score, "songbook_arrangements": charts.get(path.name.casefold(), []), "pdf_pages": page_numbers,
               "pdf_verses": [], "warnings": []}
        if forced_page and not heading_confirmed:
            row["warnings"].append("The requested page did not match the song heading. Verify the page before using its text.")
        if len(page_numbers) != 1:
            row["status"] = "ambiguous_page" if page_numbers else "page_not_matched"
            row["warnings"].append("Check the page heading. Use --song and --page to check an exact PDF page.")
        else:
            page = pdf.pages[page_numbers[0] - 1]
            verses = read_pdf_verses(page)
            page.close()
            row["pdf_verses"] = verses
            if not verses:
                row["status"] = "no_numbered_verses_found"
                row["warnings"].append("Only numbered blocks are detected. Check for unnumbered lyrics and continuation pages.")
            else:
                row["status"] = "verse_candidates"
                xml_numbers = {int(match[1]) for part in score["xml_lyrics"] for label in part["lyric_streams"]
                               if (match := VERSE_ID.fullmatch(label))}
                for verse in verses:
                    verse["number_present_in_xml"] = verse["number"] in xml_numbers
                    verse["approved"] = False
                numbers = [verse["number"] for verse in verses]
                if numbers != list(range(2, 2 + len(verses))):
                    row["warnings"].append("Verse numbers are out of order, duplicated or have gaps. Check the page layout.")
                if any(verse["abbreviated"] for verse in verses):
                    row["warnings"].append("Some verses contain ellipses or repeat shorthand. Check which lines are repeated.")
                row["warnings"].append("Check the extracted lines against the PDF before fitting them to the MusicXML timing.")
        review.append(row)
    return review


def apply_review(path, songs):
    review = read_json(path)
    if review.get("version") != 1 or review.get("book", {}).get("url") != BOOK:
        raise ValueError("Choose a version 1 UVA verse review JSON.")
    charts = published_charts(songs)
    pending = {}
    for row in review["songs"]:
        selected = [verse for verse in row["pdf_verses"] if verse.get("approved") is True]
        if not selected:
            continue
        source = row["filename"]
        targets = charts.get(source.casefold(), [])
        if len(targets) != 1:
            raise ValueError(f"{source} needs exactly one matching UVA arrangement in songs/.")
        if row["status"] != "verse_candidates" or len(row["pdf_pages"]) != 1:
            raise ValueError(f"{source} has no matched verse candidates and source page.")
        target = songs / targets[0] / "extra-verses.json"
        if target in pending:
            raise ValueError(f"The review lists {source} more than once.")
        original = read_json(target) if target.exists() else {"verses": []}
        updated = {verse["number"]: verse for verse in original["verses"]}
        seen = set()
        for verse in selected:
            number = verse["number"]
            lines = verse["lines"]
            if type(number) is not int or number < 2 or number in seen or not isinstance(lines, list) or not lines or any(
                    not isinstance(line, str) or not line.strip() or "\n" in line or "\r" in line for line in lines):
                raise ValueError(f"{source} has invalid or duplicate approved verse {number}.")
            if any(ABBREVIATED.search(line) for line in lines):
                raise ValueError(f"{source} verse {number} still has repeat shorthand. Write out the lines before approving it.")
            seen.add(number)
            updated[number] = {"number": number, "lines": lines, "pdfPage": row["pdf_pages"][0]}
        output = {"version": 1, "book": BOOK, "verses": [updated[number] for number in sorted(updated)]}
        if output != original:
            pending[target] = output
    for target, output in pending.items():
        target.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Updated {len(pending)} songbook files.", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", type=Path, help="Local copy of the full anthology book PDF.")
    parser.add_argument("--uva-dir", type=Path, help="Extracted UVA dataset or its PDSA XML Files folder.")
    parser.add_argument("--apply-review", type=Path, help="Apply approved verses from this JSON to the songbook.")
    parser.add_argument("--song", help="Scan just this MusicXML filename or title, such as blow-the-man-down.")
    parser.add_argument("--page", type=int, help="One-based PDF page number. Requires --song.")
    parser.add_argument("--output", type=Path, default=ROOT / ".song-import" / "uva-verse-review.json")
    args = parser.parse_args()
    if args.apply_review:
        if args.pdf or args.uva_dir or args.song or args.page is not None:
            parser.error("--apply-review reads an existing JSON. Run the PDF review separately.")
        try:
            apply_review(args.apply_review, ROOT / "songs")
        except (OSError, ValueError, KeyError, TypeError) as error:
            parser.exit(1, f"{error}\n")
        return
    if not args.pdf or not args.uva_dir:
        parser.error("Give --pdf and --uva-dir, or use --apply-review to apply an existing JSON.")
    if args.page is not None and (args.page < 1 or not args.song):
        parser.error("--page must be positive and used with --song.")
    if args.output.suffix.lower() != ".json":
        parser.error("--output must end in .json.")
    try:
        import pdfplumber
        from pdfminer.pdfparser import PDFSyntaxError
    except ImportError:
        parser.exit(1, "Install the PDF reader with: python -m pip install pdfplumber\n")

    try:
        folder = args.uva_dir / "PDSA XML Files"
        folder = folder if folder.is_dir() else args.uva_dir
        files = sorted(folder.glob("*.xml"), key=lambda file: file.name.casefold())
        if args.song:
            key = folded(Path(args.song).name.removesuffix(".xml").removesuffix(".XML"))
            files = [file for file in files if folded(file.stem) == key]
            if len(files) != 1:
                raise ValueError("--song must match exactly one MusicXML filename.")
        if not files:
            raise ValueError(f"No MusicXML files found in {folder}.")
        scores = [(file, read_score(file)) for file in files]
        with pdfplumber.open(args.pdf) as pdf:
            rows = build_review(pdf, scores, published_charts(ROOT / "songs"), args.page)
        output = {"version": 1, "book": {"title": "The Public Domain Song Anthology", "url": BOOK, "pdf": args.pdf.name},
                  "summary": dict(Counter(row["status"] for row in rows)), "songs": rows}
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (ValueError, OSError, ET.ParseError, PDFSyntaxError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Reviewed {len(rows)} MusicXML files. JSON written to {args.output}", file=sys.stderr)


if __name__ == "__main__":
    main()
