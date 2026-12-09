"""Add converted UVA drafts to the public songbook."""

import argparse
import json
from pathlib import Path, PureWindowsPath
import re
import unicodedata
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parent.parent  # the songbook folder (this script is in tools/)
DATA = ROOT / "data"
UVA_DOI = "https://doi.org/10.18130/V3/C4RD06"
EDITORS = "David Berger and Chuck Israels"
ALLOWED_HOSTS = {"doi.org", "dataverse.lib.virginia.edu"}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_text(path):
    return path.read_text(encoding="utf-8-sig")


def write_text(path, text):
    path.write_text(text, encoding="utf-8", newline="\n")


def source_name(value):
    return PureWindowsPath(value).name


def clean_title(value):
    # UVA file names stand "_" for an apostrophe and are title-cased: "AIN_T" -> "Ain’T". Lower the
    # letter after an apostrophe inside a word (Ain’t, I’ll, Cowboy’s) but not at a word's start (’Round)
    return re.sub(r"(?<=\w)’(\w)", lambda m: "’" + m.group(1).lower(), value.replace("_", "’"))


def folded(value):
    normalized = unicodedata.normalize("NFKD", clean_title(value)).casefold()
    return "".join(char for char in normalized if char.isalnum())


def song_id(title):
    normalized = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", normalized.lower().replace("'", "")).strip("-")


def score_link(label, url):
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS or parsed.username or parsed.password:
        raise ValueError(f"Invalid UVA source link: {url}")
    return {"label": label, "url": url}


def prepare_entries(import_dir, songs):
    log = read_json(import_dir / "translation-issues.json")
    drafted = {row["id"]: row for row in log["warnings"] if row["source"] == "uva" and row["status"] == "draft"}
    known_files = set()
    titles = {}
    used_ids = set()
    for song_folder in sorted(songs.iterdir()):
        if not song_folder.is_dir():
            continue
        meta = read_json(song_folder / "song.json")
        used_ids.add(song_folder.name)
        public_id = meta.get("songId", song_folder.name)
        for title in [meta["title"], *meta.get("alternateTitles", [])]:
            key = folded(title)
            if key in titles and titles[key] != public_id:
                raise ValueError(f"Ambiguous existing song title: {title}")
            titles[key] = public_id
        if meta.get("sourceFile") and any(link["url"] == UVA_DOI or
                urlparse(link["url"]).hostname == "dataverse.lib.virginia.edu" for link in meta["links"]):
            known_files.add(meta["sourceFile"].casefold())

    # Songs held back for copyright (held-back.json) are never added again
    held = songs.parent / "data" / "held-back.json"
    if held.exists():
        for entry in read_json(held)["songs"]:
            if entry.get("sourceFile"):
                known_files.add(entry["sourceFile"].casefold())

    rows = []
    matched = set()
    for path in sorted((import_dir / "candidates" / "uva").glob("*/source.json")):
        source = read_json(path)
        ref = "uva:file:" + source["id"]
        if ref not in drafted:
            continue
        if ref in matched:
            raise ValueError(f"Duplicate candidate: {ref}")
        matched.add(ref)
        if source["source"] != "uva" or source["licence"] != "cc0" or source["rights_url"] != UVA_DOI:
            raise ValueError(f"Missing UVA CC0 provenance: {path}")
        original = source_name(source["file"])
        if original.casefold() in known_files:
            continue
        folder = path.parent
        chart = read_text(folder / "chart.txt")
        if "--START MUSIC--\n" not in chart or "\n--END MUSIC--" not in chart:
            raise ValueError(f"Invalid native chart: {folder}")
        meta = read_json(folder / "song.json")
        if meta["sourceFile"] != original:
            raise ValueError(f"Source file mismatch: {folder}")
        title = clean_title(source["title"])
        key = folded(title)
        main = titles.get(key)
        identifier = main + "-uva" if main else song_id(title)
        if identifier in used_ids:
            identifier = song_id(title) + "-uva"
        if not identifier or identifier in used_ids:
            raise ValueError(f"Arrangement ID collision for {title}")
        notes = drafted[ref]["messages"]
        links = [score_link("Find the original MusicXML on UVA Dataverse", source["url"]),
                 score_link("UVA dataset and CC0 source terms", source["rights_url"])]
        if source.get("download_url"):
            links.insert(0, score_link("Download the original MusicXML", source["download_url"]))
        meta.update(
            title=title,
            by=meta.get("by") or "Credits in the source score",
            arranger=EDITORS,
            arrangementLabel="UVA Anthology",
            arrangement="Automatically converted from UVA MusicXML.",
            credit=f"{source['credit']}. Source file: {original}.",
            links=links,
            sourceLicence="CC0-1.0",
            conversionNotes=notes,
        )
        if main:
            meta["songId"] = main
        meta.setdefault("settings", {}).setdefault("song", {})["licence"] = "public-domain"
        known_files.add(original.casefold())
        used_ids.add(identifier)
        titles[key] = main or identifier
        rows.append((identifier, meta, chart, notes))
    if missing := drafted.keys() - matched:
        raise ValueError(f"{len(missing)} logged drafts are missing on disk.")
    return rows


def consume(import_dir, songs, apply):
    rows = prepare_entries(import_dir, songs)
    if apply:
        for identifier, meta, chart, notes in rows:
            target = songs / identifier
            target.mkdir()
            write_text(target / "song.json", json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
            write_text(target / "chart.txt", chart)
            write_text(target / "notes.txt", "".join(f"{note}\n" for note in notes))
    grouped = sum("songId" in meta for _, meta, _, _ in rows)
    print(f"{'Added' if apply else 'Would add'} {len(rows)} UVA arrangements ({grouped} under existing song titles).")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--imports", type=Path, default=ROOT / ".song-import")
    parser.add_argument("--songs", type=Path, default=ROOT / "songs")
    parser.add_argument("--apply", action="store_true", help="Write the arrangements. Default is a count-only preview.")
    args = parser.parse_args()
    try:
        consume(args.imports, args.songs, args.apply)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
