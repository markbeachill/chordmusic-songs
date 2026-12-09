"""Discover and stage public-domain song candidates in repeatable batches."""
from __future__ import annotations

import argparse
from copy import deepcopy
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unicodedata
from urllib.parse import urlencode, urljoin, urlsplit, urlunsplit
from urllib.error import HTTPError, URLError
from urllib.request import urlopen
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parent.parent  # the songbook folder (this script is in tools/)
DATA = ROOT / "data"
DATASET = "https://doi.org/10.18130/V3/C4RD06"
DATAVERSE = "https://dataverse.lib.virginia.edu"
ANTHOLOGY = "David Berger and Chuck Israels, The Public Domain Song Anthology (University of Virginia, 2020)"
LABELS = {"uva": "UVA anthology", "chordhop": "ChordHop", "plink": "Plink"}
INDEXES = {"chordhop": "https://www.chordhop.com/category/folk-song", "plink": "https://plink.music/songs"}
SUPPORTED_RIGHTS = {"cc0", "public-domain", "permission"}
MAX_PAGE = 3_000_000
DEFAULT_LIMIT = 50


@dataclass(frozen=True)
class Candidate:
    source: str
    id: str
    title: str
    url: str
    file: str = ""
    licence: str = ""
    credit: str = ""
    rights_url: str = ""
    download_url: str = ""

    @property
    def key(self) -> str:
        mode = "file" if self.file or self.download_url else "link"
        return f"{self.source}:{mode}:{self.id}"


def sort_key(text: str) -> tuple[str, str]:
    return text.casefold(), text


def slug(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text.lower().replace("'", "")).strip("-") or "song"


def secure_url(value: str) -> str:
    parts = urlsplit(value)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        raise ValueError(f"Expected a public HTTPS link: {value}")
    return value


def fetch(url: str, timeout: int, *, encoding: str = "utf-8") -> str:
    with urlopen(secure_url(url), timeout=timeout) as response:
        content = response.read(MAX_PAGE + 1)
        if len(content) > MAX_PAGE:
            raise ValueError(f"Response exceeds {MAX_PAGE:,} bytes: {url}")
        return content.decode(response.headers.get_content_charset() or encoding)


class Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self.href = ""
        self.label: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.href = dict(attrs).get("href") or ""
            self.label = []

    def handle_data(self, data):
        if self.href:
            self.label.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.href:
            self.links.append((self.href, " ".join("".join(self.label).split())))
            self.href = ""


def page_links(html: str) -> list[tuple[str, str]]:
    parser = Links()
    parser.feed(html)
    return parser.links


def discover(source: str, pending: set[str], limit: int, timeout: int, offline_index: Path | None) -> list[Candidate]:
    """Read public catalogue links only. Never read a song page in discovery mode."""
    start = INDEXES[source]
    page = offline_index.read_text(encoding="utf-8-sig") if offline_index else fetch(start, timeout)
    found: dict[str, Candidate] = {}

    def add_links(html: str) -> list[str]:
        categories = set()
        for href, _label in page_links(html):
            url = urlsplit(urljoin(start, href))
            if url.scheme != "https" or url.hostname != urlsplit(start).hostname:
                continue
            if re.fullmatch(r"/category/[a-z0-9-]+/?", url.path):
                categories.add(urlunsplit((url.scheme, url.netloc, url.path.rstrip("/"), "", "")))
            match = re.fullmatch(r"/songs/([a-z0-9-]+)/?", url.path)
            if match:
                identifier = match[1]
                link = urlunsplit((url.scheme, url.netloc, url.path.rstrip("/"), "", ""))
                found[identifier] = Candidate(source, identifier, identifier.replace("-", " ").title(), link)
        return sorted(categories)

    categories = add_links(page)
    for url in categories if source == "chordhop" and not offline_index else []:
        if sum(item.key not in pending for item in found.values()) >= limit:
            break
        if url != start:
            add_links(fetch(url, timeout))
    if not found:
        raise ValueError(f"No song links found in {start}. The page may have changed.")
    return sorted(found.values(), key=lambda item: item.id)


def discover_with_fallback(source: str, seen: set[str], limit: int, timeout: int,
                           offline_index: Path | None) -> list[Candidate]:
    try:
        return discover(source, seen, limit, timeout, offline_index)
    except URLError as error:
        if offline_index or source != "chordhop" or isinstance(error, HTTPError) and error.code != 403:
            raise
        saved = discover(source, seen, limit, timeout, ROOT / "sources/chordhop-links.html")
        count = sum(candidate.key not in seen for candidate in saved)
        print(f"ChordHop: live catalogue unavailable ({error}). Using saved public links.")
        if not count:
            print("ChordHop: the saved list is complete. Use --index-html with a browser-saved ChordHop category page for more links.")
        return saved


def published_uva_ids() -> set[str]:
    published = set()
    for path in (ROOT / "songs").glob("*/song.json"):
        meta = json.loads(path.read_text(encoding="utf-8-sig"))
        filename = meta.get("sourceFile", "")
        if filename.lower().endswith((".xml", ".musicxml")):
            published.add(Path(filename).stem.casefold())
    # Songs held back for copyright count as used, so a batch never drafts them again
    held = DATA / "held-back.json"
    if held.exists():
        for entry in json.loads(held.read_text(encoding="utf-8-sig"))["songs"]:
            if entry.get("sourceFile"):
                published.add(Path(entry["sourceFile"]).stem.casefold())
    return published


def find_uva(folder: Path) -> list[Candidate]:
    xml_root = folder / "PDSA XML Files"
    if not xml_root.is_dir():
        xml_root = folder
    files = sorted((p for p in xml_root.iterdir() if p.is_file()
                    and p.suffix.lower() in {".xml", ".musicxml"}), key=lambda p: sort_key(p.name))
    if not files:
        raise ValueError(f"No score XML files in {xml_root}. Pass the extracted anthology folder.")
    published = published_uva_ids()
    candidates = []
    for file in files:
        if file.stem.casefold() in published:
            continue
        record = DATAVERSE + "/dataset.xhtml?" + urlencode(
            {"persistentId": "doi:10.18130/V3/C4RD06", "fileTag": "XML", "q": file.stem})
        candidates.append(Candidate("uva", file.stem.casefold(), file.stem.title(), record,
                                    file=str(file.resolve()), licence="cc0", credit=ANTHOLOGY, rights_url=DATASET))
    return candidates


def approved_inputs(source: str, manifest: Path) -> list[Candidate]:
    """A manifest records permission for each specific version, including its collection route."""
    entries = json.loads(manifest.read_text(encoding="utf-8-sig"))
    if not isinstance(entries, list):
        raise ValueError("The approved manifest must be a JSON array.")
    candidates = []
    keys = set()
    for entry in entries:
        if entry.get("source") != source:
            continue
        if entry.get("licence") not in SUPPORTED_RIGHTS or not entry.get("credit", "").strip():
            raise ValueError("Each approved chart requires a credit and a redistribution basis.")
        secure_url(entry["rights_url"])
        secure_url(entry["url"])
        local = entry.get("file", "")
        remote = entry.get("download_url", "")
        if not local and not remote:
            raise ValueError("Give each approved chart a file or download_url.")
        if remote:
            secure_url(remote)
        if not entry.get("id", "").strip() or not entry.get("title", "").strip():
            raise ValueError("Each approved chart requires a stable ID and title.")
        candidate = Candidate(source, entry["id"], entry["title"], entry["url"],
                              file=str((manifest.parent / local).resolve()) if local else "",
                              licence=entry["licence"], credit=entry["credit"],
                              rights_url=entry["rights_url"], download_url=remote)
        if candidate.key in keys:
            raise ValueError(f"Duplicate ID in the approved manifest: {candidate.id}")
        keys.add(candidate.key)
        candidates.append(candidate)
    return sorted(candidates, key=lambda item: sort_key(item.id))


CHORD = re.compile(r"[A-G][#b]?(?:[A-Za-z0-9+°øΔ#b-]*)?(?:/[A-G][#b]?)?")


def plink_to_chordpro(text: str, title: str) -> str:
    """Translate plain bars with one chord each and explicit lyric anchors."""
    lines = [line.strip() for line in text.splitlines()
             if line.strip() and not line.lstrip().startswith("#")]
    output = ["{title: " + title.replace("}", "") + "}"]
    index = 0
    while index < len(lines):
        line = lines[index]
        if not (line.startswith("|") and line.endswith("|")):
            raise ValueError("Plink: unsupported line or directive. Export this chart as ChordPro or convert it by hand.")
        chords = [part.strip() for part in line[1:-1].split("|")]
        if not all(CHORD.fullmatch(chord) for chord in chords):
            raise ValueError("Plink: multiple chords in a bar or a duration symbol needs manual conversion.")
        if index + 1 < len(lines) and not lines[index + 1].startswith("|"):
            lyrics = lines[index + 1]
            parts = lyrics.split("*")
            if len(parts) != len(chords) + 1:
                raise ValueError("Plink: expected one lyric anchor per chord.")
            output.append(parts[0] + "".join(f"[{chord}]{lyric}" for chord, lyric in zip(chords, parts[1:])))
            index += 2
        else:
            output.extend(("{start_of_grid}", "| " + " | ".join(chords) + " |", "{end_of_grid}"))
            index += 1
    return "\n".join(output) + "\n"


class NoSungWords(ValueError):
    pass


def normalize_endings(part: ElementTree.Element, warnings: list[str]) -> bool:
    measures = part.findall("{*}measure")
    changed = False
    active = ""
    for measure in measures:
        for barline in measure.findall("{*}barline"):
            for ending in barline.findall("{*}ending"):
                number, kind = ending.get("number", ""), ending.get("type")
                if kind == "start" and number and number == active:
                    barline.remove(ending)
                    changed = True
                elif kind == "start":
                    active = number
                elif kind in {"stop", "discontinue"} and number == active:
                    active = ""
    if measures and active in {"2", "3"}:
        final = measures[-1]
        right = next((bar for bar in final.findall("{*}barline") if bar.get("location", "right") == "right"), None)
        prefix = final.tag.rpartition("}")[0] + "}" if "}" in final.tag else ""
        if right is None:
            right = ElementTree.SubElement(final, prefix + "barline", {"location": "right"})
        ElementTree.SubElement(right, prefix + "ending", {"number": active, "type": "discontinue"})
        warnings.append(f"The last ending bracket is open. Played ending {active} through the final bar.")
        changed = True

    repeats = [(i, mark) for i, measure in enumerate(measures) for mark in measure.findall("{*}barline/{*}repeat")]
    if len(repeats) != 2:
        return changed
    (start, forward), (end, backward) = repeats
    if (forward.get("direction") != "forward" or backward.get("direction") != "backward"
        or backward.get("times", "3") != "3" or not start <= end < len(measures) - 1):
        return changed
    brackets = [(i, mark.get("number"), mark.get("type")) for i, measure in enumerate(measures)
                for mark in measure.findall("{*}barline/{*}ending")]
    if (len(brackets) != 4 or brackets[:2] != [(end, "1,2", "start"), (end, "1,2", "stop")]
        or brackets[2] != (end + 1, "3", "start") or brackets[3][1] != "3"
        or brackets[3][2] not in {"stop", "discontinue"}):
        return changed
    for measure in measures[start:]:
        for barline in measure.findall("{*}barline"):
            for mark in list(barline):
                if mark.tag.rsplit("}", 1)[-1] in {"ending", "repeat"}:
                    barline.remove(mark)
    insert_at = list(part).index(measures[end + 1])
    extra = measures[start:end + 1] + measures[start:end]
    for index, measure in enumerate(extra):
        part.insert(insert_at + index, deepcopy(measure))
    warnings.append("Played the shared first and second endings twice, then the final ending on pass three.")
    return True


def normalize_suspended_ninths(root: ElementTree.Element, warnings: list[str]) -> bool:
    names = "C Db D Eb E F Gb G Ab A Bb B".split()
    natural = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
    changed = False
    for measure in root.findall("./{*}part/{*}measure"):
        for harmony in measure.findall("{*}harmony"):
            base = harmony.find("{*}kind")
            pitch = harmony.find("{*}root")
            degrees = harmony.findall("{*}degree")
            changes = sorted(tuple(d.findtext("{*}degree-" + k, "") for k in ("value", "alter", "type")) for d in degrees)
            if (base is None or base.text != "dominant-ninth" or pitch is None
                or changes != [("3", "0", "subtract"), ("4", "0", "add")]
                or harmony.find("{*}inversion") is not None):
                continue
            step = pitch.find("{*}root-step")
            alter = pitch.find("{*}root-alter")
            accidental = alter.text if alter is not None else "0"
            if step is None or step.text not in natural or accidental not in {"-1", "0", "1"}:
                continue
            original = step.text + {"-1": "b", "0": "", "1": "#"}[accidental]
            equivalent = names[(natural[step.text] + int(accidental) + 7) % 12]
            prefix = step.tag.rpartition("}")[0] + "}" if "}" in step.tag else ""
            bass = harmony.find("{*}bass")
            if bass is None:
                bass = ElementTree.Element(prefix + "bass")
                ElementTree.SubElement(bass, prefix + "bass-step").text = original[0]
                if accidental != "0":
                    ElementTree.SubElement(bass, prefix + "bass-alter").text = accidental
                harmony.insert(list(harmony).index(base) + 1, bass)
            bass_name = bass.findtext("{*}bass-step", "") + {"-1": "b", "1": "#"}.get(bass.findtext("{*}bass-alter"), "")
            step.text = equivalent[0]
            if alter is not None:
                pitch.remove(alter)
            if equivalent.endswith("b"):
                ElementTree.SubElement(pitch, prefix + "root-alter").text = "-1"
            base.text = "minor-seventh"
            base.attrib.pop("text", None)
            for degree in degrees:
                harmony.remove(degree)
            warnings.append(f"Bar {measure.get('number')}: {original}9sus4 uses {equivalent}m7/{bass_name} (same notes and bass).")
            changed = True
    return changed


def musicxml_details(text: str) -> dict:
    if re.search(r"<!ENTITY\b", text, re.IGNORECASE):
        raise ValueError("MusicXML with custom XML entities is unsupported.")
    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError as error:
        raise ValueError(f"Invalid MusicXML: {error}") from error
    if root.tag.rsplit("}", 1)[-1] != "score-partwise":
        raise ValueError("Choose a valid partwise MusicXML score.")
    if not any((lyric.text or "").strip() for lyric in root.findall(".//{*}lyric/{*}text")):
        raise NoSungWords("The MusicXML file has no sung words.")
    jumps = []
    for measure in root.findall("./{*}part/{*}measure"):
        for sound in measure.findall(".//{*}sound"):
            for key in ("dacapo", "dalsegno", "tocoda", "fine"):
                if key in sound.attrib:
                    jumps.append(f"{key}={sound.attrib[key]} in bar {measure.get('number', '?')}")
    if jumps:
        raise ValueError("Written playback directions need review: " + "; ".join(jumps) + ".")
    # MusicXML's major-minor is a minor triad with a major seventh.
    warnings = []
    changes = [normalize_endings(part, warnings) for part in root.findall("{*}part")]
    changed = normalize_suspended_ninths(root, warnings) or any(changes)
    return {"kind_aliases": {"major-minor": "mmaj7"},
            "text": ElementTree.tostring(root, encoding="unicode") if changed else text,
            "warnings": warnings}


def convert(candidate: Candidate, timeout: int) -> dict:
    origin = candidate.file or candidate.download_url
    name = Path(origin if candidate.file else urlsplit(origin).path).name
    suffix = Path(name).suffix.lower()
    if suffix not in {".xml", ".musicxml", ".cho", ".chordpro", ".pro", ".plink"}:
        raise ValueError("Use MusicXML, ChordPro, or a supported plain .plink file.")
    raw = (Path(candidate.file).read_text(encoding="utf-8-sig") if candidate.file
           else fetch(candidate.download_url, timeout, encoding="utf-8-sig"))
    kind = "musicxml" if suffix in {".xml", ".musicxml"} else "chordpro"
    if suffix == ".plink":
        raw = plink_to_chordpro(raw, candidate.title)
    request = {"kind": kind, "filename": name, "text": raw, "title": candidate.title if candidate.source != "uva" else ""}
    inferred_warnings = []
    if kind == "musicxml":
        details = musicxml_details(raw)
        inferred_warnings = details.pop("warnings")
        request.update(details)
    result = subprocess.run(["node", str(ROOT / "tools" / "import-songs.cjs")], input=json.dumps(request),
                            capture_output=True, text=True, encoding="utf-8", timeout=timeout,
                            check=False)
    if result.returncode:
        message = result.stderr.strip()
        if "Cannot find module" in message:
            raise RuntimeError("Install the ChordMusic npm dependencies and set CHORDMUSIC_SOURCE to the checkout with MusicXML import.")
        raise ValueError(message or "The ChordMusic converter did not return a chart.")
    song = json.loads(result.stdout)
    song["warnings"] = inferred_warnings + song.get("warnings", [])
    return song


def put_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def stage(candidate: Candidate, output: Path, timeout: int) -> dict:
    if not candidate.file and not candidate.download_url:
        return {"status": "reference", "message": "Catalogue reference. Obtain redistribution permission and an approved file to convert."}
    try:
        conversion = convert(candidate, timeout)
    except NoSungWords as error:
        return {"status": "excluded", "message": str(error)}
    except ValueError as error:
        return {"status": "review", "message": str(error)}
    title = conversion["title"].strip()
    identifier = slug(candidate.id)
    folder = output / "candidates" / candidate.source / identifier
    previous = folder / "source.json"
    if previous.exists() and json.loads(previous.read_text(encoding="utf-8")).get("id") != candidate.id:
        raise ValueError(f"Two source IDs would share an output folder: {folder}")
    folder.mkdir(parents=True, exist_ok=True)
    label = LABELS[candidate.source]
    links = [{"label": "Source score or chart", "url": candidate.url},
             {"label": "Licence or permission record", "url": candidate.rights_url}]
    if candidate.download_url:
        links.insert(0, {"label": "Original download", "url": candidate.download_url})
    warnings = conversion.get("warnings", [])
    comments = [f"Source: {candidate.credit}", f"Source page: {candidate.url}",
                f"Redistribution basis: {candidate.licence} ({candidate.rights_url})",
                *([f"Original download: {candidate.download_url}"] if candidate.download_url else []),
                f"Source file: {Path(candidate.file).name}" if candidate.file else f"Source ID: {candidate.id}",
                *["Review: " + warning for warning in warnings]]
    prefix = "".join(f"# {part}\n" for line in comments for part in line.splitlines())
    (folder / "chart.chordpro").write_text(prefix + conversion["chordpro"], encoding="utf-8")
    (folder / "chart.txt").write_text(conversion["text"], encoding="utf-8")
    put_json(folder / "source.json", asdict(candidate))
    put_json(folder / "song.json", {
        "title": f"{title} ({label})", "by": conversion.get("settings", {}).get("song", {}).get("writer") or candidate.credit,
        "credit": f"Source edition: {candidate.credit}. {Path(candidate.file).name if candidate.file else candidate.id}",
        "arrangement": f"{label} import. Redistribution basis: {candidate.licence}.",
        "links": links, "sourceFile": Path(candidate.file).name if candidate.file else "",
        "settings": conversion.get("settings", {}),
    })
    (folder / "notes.txt").write_text("\n".join(comments) + "\n", encoding="utf-8")
    return {"status": "draft", "folder": str(folder), "beats": conversion.get("beats"), "warnings": warnings}


def write_issue_report(output: Path, entries: dict, source_errors=(), latest_batch=None) -> Path:
    report = output / "translation-issues.json"
    failures = list(source_errors)
    warnings = []
    excluded = []

    for key, record in entries.items():
        status = record["status"]
        if status not in {"review", "error", "excluded"} and not record.get("warnings"):
            continue
        candidate = record["candidate"]
        issue = {
            "id": key, "source": candidate["source"], "title": candidate["title"],
            "url": candidate["url"], "status": status,
        }
        if candidate.get("file"):
            issue["file"] = candidate["file"]
        if record.get("folder"):
            folder = Path(record["folder"])
            issue["draft"] = str(folder.relative_to(output) if folder.is_relative_to(output) else folder)
        if status in {"review", "error"}:
            failures.append({**issue, "message": record["message"]})
        if status == "excluded":
            excluded.append({**issue, "message": record["message"]})
        if record.get("warnings"):
            warnings.append({**issue, "messages": record["warnings"]})

    put_json(report, {
        "version": 1,
        "summary": {"candidates": len(entries), "warnings": len(warnings), "failures": len(failures), "excluded": len(excluded)},
        "latest_batch": latest_batch or {},
        "warnings": warnings,
        "failures": failures,
        "excluded": excluded,
    })
    return report


def restart(output: Path) -> None:
    state_file = output / "progress.json"
    previous = [output / name for name in ("progress.json", "translation-issues.json", "translation-issues.txt", "candidates")]
    if any(item.exists() for item in previous):
        archive = output / "archive" / datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
        if not archive.resolve().is_relative_to(output) or any(
            not item.resolve().is_relative_to(output) for item in previous
        ):
            raise ValueError("The archive or prior results are outside the selected output folder.")
        if state_file.exists() and not previous[1].exists():
            entries = json.loads(state_file.read_text(encoding="utf-8"))["entries"]
            write_issue_report(output, entries)
        archive.mkdir(parents=True)
        for item in previous:
            if item.exists():
                item.replace(archive / item.name)
        print(f"Previous progress, report and drafts: {archive}")
    print("The next import will start at the beginning.")


def run_batch(args, output: Path) -> int:
    state_file = output / "progress.json"
    if state_file.exists():
        state = json.loads(state_file.read_text(encoding="utf-8"))
        if state.get("version") != 1:
            raise ValueError("Unknown progress file version.")
    else:
        state = {"version": 1, "entries": {}}
    entries = state["entries"]
    sources = args.source or (["uva"] if args.uva_dir else [])
    if not sources:
        raise ValueError("Choose at least one --source or give --uva-dir.")
    if args.retry_chords and any(source != "uva" for source in sources) and not args.approved:
        raise ValueError("--retry-chords needs UVA scores or an approved file manifest.")
    if args.index_html and (len(sources) != 1 or sources[0] == "uva" or args.approved):
        raise ValueError("--index-html is for a single ChordHop or Plink discovery run.")
    failures = 0
    source_errors = []
    latest_batch = {}
    for source in sources:
        chord_reviews = {key for key, value in entries.items()
                         if value["status"] == "review" and
                         value.get("message", "").startswith((
                             "Contains a chord symbol", "Unsupported MusicXML chord", "Contains a chord symbol ChordMusic"))}
        failed = {key for key, value in entries.items() if value["status"] in {"error", "review"}}
        retry_only = chord_reviews if args.retry_chords else failed if getattr(args, "retry_failures", False) else None
        seen = entries.keys() - (retry_only if retry_only is not None else failed if args.retry else set())
        if source == "uva":
            if not args.uva_dir:
                raise ValueError("Give --uva-dir for the anthology source.")
            candidates = find_uva(args.uva_dir)
        elif args.approved:
            candidates = approved_inputs(source, args.approved.resolve())
        else:
            try:
                candidates = discover_with_fallback(source, seen, args.limit, args.timeout, args.index_html)
            except (OSError, ValueError) as error:
                message = f"{LABELS[source]}: {error}"
                source_errors.append({"source": source, "url": INDEXES[source],
                                      "status": "source_error", "message": str(error)})
                latest_batch[source] = {"source_error": 1}
                print(message, file=sys.stderr)
                failures += 1
                continue
        batch = [candidate for candidate in candidates if candidate.key not in seen
                 and (retry_only is None or candidate.key in retry_only)][:args.limit]
        counts = {status: 0 for status in ("draft", "review", "error", "reference", "excluded")}
        latest_batch[source] = counts
        print(f"{LABELS[source]}: {len(batch)} new or retryable candidate(s)")
        for item in batch:
            try:
                result = stage(item, output, args.timeout)
            except (OSError, RuntimeError, subprocess.TimeoutExpired, ValueError) as error:
                result = {"status": "error", "message": str(error)}
                failures += 1
            counts[result["status"]] += 1
            entries[item.key] = {"candidate": asdict(item), **result}
            put_json(state_file, state)
            detail = result.get("message") or result.get("folder", "")
            print(f"  {result['status']:9} {item.title} | {detail}")
    report = write_issue_report(output, entries, source_errors, latest_batch)
    print(f"Translation issues: {report}")
    print(f"Progress and drafts: {output}")
    return int(bool(failures))


def run(args) -> int:
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    lock = output / "run.lock"
    try:
        handle = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as error:
        raise ValueError(f"An import is running or stopped unexpectedly. Check {lock} before retrying.") from error
    try:
        with os.fdopen(handle, "w") as stream:
            stream.write(str(os.getpid()) + "\n")
        if getattr(args, 'restart', False):
            restart(output)
            if not (args.source or args.uva_dir):
                return 0
        return run_batch(args, output)
    finally:
        lock.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=LABELS, action="append", help="Repeat to choose several sources.")
    parser.add_argument("--uva-dir", type=Path, help="Extracted anthology or its PDSA XML Files folder.")
    parser.add_argument("--approved", type=Path, help="JSON manifest of approved ChordHop or Plink files.")
    parser.add_argument("--index-html", type=Path, help="A saved public index page for offline discovery.")
    parser.add_argument("--output", type=Path, default=ROOT / ".song-import")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT,
                        help=f"Maximum candidates per source per run (default: {DEFAULT_LIMIT}).")
    parser.add_argument("--timeout", type=int, default=15)
    retry = parser.add_mutually_exclusive_group()
    retry.add_argument("--retry", action="store_true", help="Include previously failed or unsupported candidates.")
    retry.add_argument("--retry-failures", action="store_true", help="Only retry previous failures or review entries.")
    retry.add_argument("--retry-chords", action="store_true", help="Only reprocess scores previously held for chord translation.")
    retry.add_argument("--restart", action="store_true", help="Archive prior results and restart from the beginning.")
    args = parser.parse_args()
    if not 1 <= args.limit <= 100 or args.timeout < 1:
        parser.error("Use a batch limit of 1 to 100 and a positive timeout.")
    try:
        return run(args)
    except (OSError, ValueError, KeyError) as error:
        print(f"Import stopped: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
