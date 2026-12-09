"""Make "Strummer" arrangements from the UVA Anthology charts, a small batch at a time.

The UVA charts follow the melody: a chord on nearly every note, slash chords and jazz harmony,
verse 1 only, no strum and no tempo. This script drafts a second arrangement of each song beside
the UVA one (songs/<id>-strummer/, songId = <id>) for ukulele and guitar players:

  * one chord a bar (two in 4/4 and 6/8 when the harmony really moves half way);
  * slash bass notes and extensions dropped (F/C -> F, C9 -> C7, Cmaj7 -> C, Gm7 -> Gm),
    a cadential 6/4 read as the dominant it leads to (D/A A7 -> A7), m7b5 as the dominant it
    stands for (Em7b5 -> C7), diminished chords kept (one easy shape on both instruments);
  * a strum pattern for the time signature and a starting tempo guessed from the metre;
  * later verses laid under verse 1's chords by counting syllables, from the song's
    extra-verses.json (the printed anthology) or strummer-verses/<id>.json (another public-domain
    text, with its source link).

The draft is a starting point, not the finished chart. Each batch is reviewed before it is
committed: read .strummer/review.md, fix word placement and verse/chorus layout in each chart.txt,
play the song in ChordMusic, then run npm test and npm run build.

  python tools/strummer.py list --limit 20       # songs without a Strummer arrangement, easiest first
  python tools/strummer.py make --next 10        # draft the next 10
  python tools/strummer.py make clementine-id    # draft named songs (an existing draft is kept: --force)
"""

import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent.parent  # the songbook folder (this script is in tools/)
DATA = ROOT / "data"
SONGS = ROOT / "songs"
VERSES = ROOT / "strummer-verses"
REPORT = ROOT / ".strummer"
SUFFIX = "-strummer"
LABEL = "Strummer"

NOTES = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "F": 5, "F#": 6, "Gb": 6, "G": 7,
         "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11}
FLAT = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
SHARP = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
EASY = re.compile(r"^[A-G][#b]?(m|7|m7)?$")
CHORD = re.compile(r"^([A-G][#b]?)([^/]*)(?:/([A-G][#b]?))?$")
TOKEN = re.compile(r"(\[[^\]]+\])")
TIME_MARK = re.compile(r"\{\d+/\d+\}")

# One bar of an ordinary strum for each time signature (beats in a bar -> pattern)
STRUM = {2: "D-DU", 3: "D-DUDU", 4: "D-DU-UDU", 6: "D-UD-U", 9: "D-UD-UD-U", 12: "D-UD-UD-UD-U"}
# A starting tempo by time signature; the review sets the song's own
TEMPO = {"3/8": 180, "2/2": 80, "2/4": 104, "3/4": 100, "4/4": 100, "6/4": 100, "6/8": 66, "9/8": 66, "12/8": 60}
SLOW = re.compile(r"hymn|carol|lullaby|cradle|abide|ave maria|holy|silent|lord|god|jesus|gloaming|deep river",
                  re.IGNORECASE)


def note_name(pc, flats):
    return (FLAT if flats else SHARP)[pc % 12]


def simplify_chord(name, flats):
    """Strummer spelling of one chord and how much it counts when choosing a bar's chord."""
    if name.upper().startswith("N"):
        return "N.C.", 1.0
    m = CHORD.match(name)
    if not m or m[1] not in NOTES:
        return name, 1.0
    root, quality = NOTES[m[1]], m[2]
    if re.search(r"m7b5|ø", quality):  # half-diminished: the dominant a major third below, without its root
        return note_name(root - 4, flats) + "7", 0.6
    if re.search(r"dim|o", quality):
        return m[1] + "dim", 0.6
    weight = 1.0
    if quality.startswith(("aug", "+")):
        quality, weight = "", 0.6
    if quality.startswith("m") and not quality.startswith("maj"):
        quality = "m"
    elif re.match(r"^(7|9|11|13)", quality):
        quality = "7"
    else:
        quality = ""  # maj7, 6, add9, sus: the plain chord
    return m[1] + quality, weight


def root_of(name):
    m = re.match(r"[A-G][#b]?", name or "")
    return NOTES.get(m[0]) if m else None


def split_chart(text):
    body = text.split("--START MUSIC--", 1)[1].split("--END MUSIC--", 1)[0]
    head, lines = [], []
    for raw in body.strip("\n").split("\n"):
        if raw.startswith("{") and "[" not in raw:
            head.append(raw)
        elif raw.strip():
            lines.append(raw)
    return head, lines


def time_signature(text):
    m = re.search(r"\{time:\s*(\d+)/(\d+)", text)
    return (int(m[1]), int(m[2])) if m else (4, 4)


def segments(lines, beats):
    """Each chord token with its start, length in beats, the words after it and its line."""
    segs, t, bar0 = [], 0.0, 0.0
    for li, line in enumerate(lines):
        parts = TOKEN.split(line)
        if parts[0]:  # words before the line's first chord: still under the last line's chord
            segs.append(dict(li=li, chord=None, start=t, dur=0.0, text=parts[0], pre=True))
        for i in range(1, len(parts), 2):
            tok, words = parts[i][1:-1], parts[i + 1]
            m = re.match(r"^(.+?):([\d.]+)$", tok)
            if m:
                chord, dur = m[1], float(m[2])
            else:
                mx = re.match(r"^(.+?)\s*x(\d+)$", tok)
                chord, dur = (mx[1], int(mx[2]) * beats) if mx else (tok, beats - ((t - bar0) % beats))
            segs.append(dict(li=li, chord=chord, start=t, dur=dur, text=words))
            t += dur
            if TIME_MARK.search(words):  # the pickup is over: bars count from here
                bar0 = t
    first = next((s for s in segs if s["chord"]), None)
    if not bar0 and first and first["chord"].upper().startswith("N") and first["dur"] % beats:
        bar0 = first["dur"] % beats  # an opening N.C. longer or shorter than a bar holds a pickup
    return segs, t, bar0


def simplify(text):
    """The chart's lines with bar-level strummer chords, and the chords before and after."""
    head, lines = split_chart(text)
    beats, bottom = time_signature(text)
    flats = bool(re.search(r"\[[A-G]b|\[F[:\]m7]|\[Dm|\[Gm|\[Cm", text))
    segs, end, bar0 = segments(lines, beats)
    chords = [s for s in segs if s["chord"]]
    for i, s in enumerate(chords):  # cadential 6/4 (D/A then A7) is the dominant
        m = CHORD.match(s["chord"])
        if m and m[3] and m[1] in NOTES and m[3] in NOTES and (NOTES[m[3]] - NOTES[m[1]]) % 12 == 7 and i + 1 < len(chords):
            nxt = re.match(r"^([A-G][#b]?)", chords[i + 1]["chord"])
            if nxt and nxt[1] == m[3]:
                s["chord"] = chords[i + 1]["chord"]
    R = 4  # grid of quarter beats
    n = int(round(end * R))
    grid = [None] * n
    for s in chords:
        name, weight = simplify_chord(s["chord"], flats)
        for k in range(int(round(s["start"] * R)), min(n, int(round((s["start"] + s["dur"]) * R)))):
            grid[k] = (name, weight)

    def pick(a, z, nxt=None):
        total = {}
        for k in range(int(round(a * R)), min(int(round(z * R)), n)):
            if grid[k] is None:
                continue
            name, weight = grid[k]
            bonus = 1.5 if k == int(round(a * R)) else 1.0
            if nxt and name.endswith("7") and root_of(name) is not None and root_of(nxt) is not None \
                    and (root_of(name) - root_of(nxt)) % 12 == 7:
                bonus *= 1.6
            total[name] = total.get(name, 0) + weight * bonus / R
        return max(total, key=total.get) if total else None

    starts, b = [], 0.0
    offset = bar0 % beats if bar0 else 0
    if offset:
        starts.append(0.0)
        b = offset
    while b < end - 1e-6:
        starts.append(b)
        b += beats
    bounds = [(a, starts[i + 1] if i + 1 < len(starts) else end) for i, a in enumerate(starts)]
    first = [pick(a, z) for a, z in bounds]
    events = []
    for i, (a, z) in enumerate(bounds):
        length = z - a
        nxt = first[i + 1] if i + 1 < len(first) else None  # a dominant leading into the next bar counts more
        if length >= 4 and length % 2 == 0 and beats in (4, 6, 12):
            h = a + length / 2
            c1, c2 = pick(a, h), pick(h, z, nxt)
            if c2 is not None and c1 != c2:
                events += [(a, h - a, c1), (h, z - h, c2)]
                continue
        events.append((a, length, pick(a, z, nxt)))
    out = []
    for i, (a, d, c) in enumerate(events):  # a dominant on beat 3 of a 3/4 bar before its tonic stays
        nxt = events[i + 1][2] if i + 1 < len(events) else None
        if beats == 3 and d == 3 and nxt:
            last, first = pick(a + 2, a + 3, nxt), pick(a, a + 2)
            if last and last != c and last.endswith("7") and last != nxt and first != last \
                    and root_of(last) is not None and root_of(nxt) is not None and (root_of(last) - root_of(nxt)) % 12 == 7:
                out += [(a, 2, first), (a + 2, 1, last)]
                continue
        out.append((a, d, c))
    merged = []
    for e in out:
        if merged and merged[-1][2] == e[2]:
            merged[-1] = (merged[-1][0], merged[-1][1] + e[1], e[2])
        else:
            merged.append(e)
    result = []
    for li in range(len(lines)):
        ss = [s for s in segs if s["li"] == li]
        if not ss:
            continue
        timed = [s for s in ss if not s.get("pre")]
        a = timed[0]["start"] if timed else ss[0]["start"]
        z = ss[-1]["start"] + ss[-1]["dur"]
        words = []
        for s in ss:
            if s.get("pre"):  # sung before this line's first chord
                words.append((-1.0, s["text"]))
                continue
            pieces = re.findall(r"\S+\s*", s["text"]) or [""]
            lead = re.match(r"\s*", s["text"])[0]
            if lead and pieces != [""]:
                pieces[0] = lead + pieces[0]
            for j, w in enumerate(pieces):
                words.append((s["start"] + s["dur"] * j / len(pieces), w))
        evs = [(max(ea, a), min(ea + ed, z) - max(ea, a), c) for ea, ed, c in merged if min(ea + ed, z) - max(ea, a) > 1e-6]
        line, wi = "", 0
        while wi < len(words) and (words[wi][0] < 0 or words[wi][0] < (evs[0][0] if evs else 1e9) - 1e-6):
            line += words[wi][1]
            wi += 1
        for k, (ea, ed, c) in enumerate(evs):
            nxt_t = evs[k + 1][0] if k + 1 < len(evs) else 1e9
            on_bar = ea >= bar0 and abs((ea - bar0) % beats) < 1e-6
            if on_bar and ed >= beats and abs(ed % beats) < 1e-6:
                tok = "[%s]" % c if ed == beats else "[%sx%d]" % (c, ed // beats)
            elif on_bar and ed > beats:  # whole bars, then the rest: the app reads at most 12 beats in one chord
                n = int(ed // beats)
                tok = ("[%s]" % c if n == 1 else "[%sx%d]" % (c, n)) + "[%s:%s]" % (c, fmt(ed - n * beats))
            else:
                tok = "[%s:%s]" % (c, fmt(ed))
            line += tok
            while wi < len(words) and words[wi][0] < nxt_t - 1e-6:
                line += words[wi][1]
                wi += 1
        result.append(line.rstrip())
    if result and not any(TIME_MARK.search(l) for l in result):
        # The app counts bars from the start of the song unless a {n/m} follows the pickup, so a
        # pickup of 4 beats in 3/4 would put every bar a beat out of step.
        m = re.match(r"^(\[N\.?C\.?:[\d.]+\][^\[]*)(\[)", result[0])
        if m and float(re.search(r":([\d.]+)\]", m[1])[1]) % beats:
            result[0] = m[1] + "{%d/%d}" % (beats, bottom) + result[0][len(m[1]):]
    before = [s["chord"] for s in chords]
    after = [c for _, _, c in merged if c]
    return head, result, before, after


def fmt(x):
    return str(int(x)) if x == int(x) else str(x)


# Sung syllables for words a vowel count gets wrong
SUNG = {"heaven": 1, "heavens": 1, "every": 2, "evry": 2, "saviour": 2, "savior": 2, "fire": 1, "power": 1,
        "flower": 1, "flowers": 1, "heavenly": 2, "glorious": 3, "wondrous": 2, "lion": 2, "being": 2}


def syllables(word):
    w = re.sub(r"[^a-z]", "", word.lower().replace("'", "").replace("’", ""))
    if not w:
        return 0
    if w in SUNG:
        return SUNG[w]
    count = len(re.findall(r"[aeiouy]+", w))
    if w.endswith("e") and not w.endswith(("le", "ee")) and count > 1:
        count -= 1
    if w.endswith("ed") and not re.search(r"[td]ed$", w) and count > 1:
        count -= 1
    return max(1, count)


def lay_verse(lines, verse_text):
    """Verse text set under verse 1's chords and line breaks, by syllable position.
    Returns the lines and whether the syllable counts matched (if not, review the placement)."""
    items, pos = [], 0
    for li, line in enumerate(lines):
        if li:
            items.append(("nl", pos, None))
        for part in re.split(r"(\[[^\]]+\]|\{\d+/\d+\})", line):
            if part.startswith(("[", "{")):
                items.append(("chord", pos, part))
            else:
                for w in part.split():
                    pos += syllables(w)
    words = verse_text.split()
    total = sum(syllables(w) for w in words)
    scale = total / pos if pos else 1
    out, s, i = "", 0, 0
    for w in words:  # a chord goes before the word nearest its syllable position
        while i < len(items) and items[i][1] * scale < s + syllables(w) / 2:
            out += "\n" if items[i][0] == "nl" else items[i][2]
            i += 1
        out += w + " "
        s += syllables(w)
    while i < len(items):
        out += "\n" if items[i][0] == "nl" else items[i][2]
        i += 1
    return [l.rstrip() for l in out.split("\n")], total == pos


def later_verses(song_id):
    """Verses 2 on, as text, and where they come from (None if the song has none to add)."""
    own = VERSES / (song_id + ".json")
    if own.exists():
        data = json.loads(own.read_text(encoding="utf-8"))
        return [" ".join(v) for v in data["verses"]], data["source"]
    printed = SONGS / song_id / "extra-verses.json"
    if printed.exists():
        data = json.loads(printed.read_text(encoding="utf-8"))
        pages = sorted({v["pdfPage"] for v in data["verses"]})
        first, last = data["verses"][0]["number"], data["verses"][-1]["number"]
        which = "Verse %d" % first if first == last else "Verses %d–%d" % (first, last)
        return [" ".join(v["lines"]) for v in data["verses"]], {
            "label": "%s: The Public Domain Song Anthology, page %s" % (which, ", ".join(map(str, pages))),
            "url": data["book"]}
    return [], None


def uva_songs():
    for folder in sorted(SONGS.iterdir()):
        meta_file = folder / "song.json"
        if not meta_file.exists():
            continue
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        # a UVA chart that is already the second arrangement of a starter song is left alone:
        # the starter chart is the strummable one
        if meta.get("arrangementLabel") == "UVA Anthology" and not folder.name.endswith(SUFFIX) and not meta.get("songId"):
            yield folder.name, meta


def score(song_id):
    """Lower is an easier, more complete first draft: few chord changes, plain chords, verses to add."""
    text = (SONGS / song_id / "chart.txt").read_text(encoding="utf-8")
    beats, _ = time_signature(text)
    _, lines = split_chart(text)
    segs, end, _ = segments(lines, beats)
    names = [s["chord"] for s in segs if s["chord"] and not s["chord"].upper().startswith("N")]
    bars = end / beats if beats else 1
    per_bar = len(names) / bars if bars else 0
    hard = sum(1 for c in names if not EASY.match(c)) / max(1, len(names))
    halves = sum(1 for s in segs if s["chord"] and s["dur"] != int(s["dur"]))
    verses, _ = later_verses(song_id)
    value = per_bar + 2 * hard + 0.1 * halves - (0.5 if verses else 0)
    return dict(id=song_id, score=round(value, 2), per_bar=round(per_bar, 2), hard=round(hard, 2),
                verses=len(verses), time="%d/%d" % time_signature(text))


def skipped():
    """Songs left out of the queue for now, with why (strummer-skip.json)."""
    path = DATA / "strummer-skip.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def candidates():
    done = {p.name[:-len(SUFFIX)] for p in SONGS.iterdir() if p.name.endswith(SUFFIX)} | set(skipped())
    rows = [score(song_id) for song_id, _ in uva_songs() if song_id not in done]
    return sorted(rows, key=lambda r: (r["score"], r["id"]))


def draft(song_id, force=False):
    src = SONGS / song_id
    meta = json.loads((src / "song.json").read_text(encoding="utf-8"))
    if meta.get("songId"):
        raise ValueError(song_id + " is already an arrangement of " + meta["songId"] + "; draft from that song instead.")
    text = (src / "chart.txt").read_text(encoding="utf-8")
    dest = SONGS / (song_id + SUFFIX)
    if dest.exists() and not force:
        return None
    beats, unit = time_signature(text)
    head, lines, before, after = simplify(text)
    sig = "%d/%d" % (beats, unit)
    tempo = TEMPO.get(sig, 100)
    if SLOW.search(meta["title"] + " " + meta.get("by", "")):
        tempo = round(tempo * 0.85)
    verses, source = later_verses(song_id)
    strum = "D-U" if sig == "3/8" else STRUM.get(beats, STRUM[4])  # 3/8 is felt one to a bar
    out = ["--START MUSIC--", *head, "{tempo: %d}" % tempo, "{%s}" % strum, ""]
    checks = []
    if verses:
        out += ["[[Verse 1]]", *lines, ""]
        last = re.findall(r"\[([^\]:]+?)(?::[\d.]+|x\d+)?\]", lines[-1])
        for n, v in enumerate(verses, 2):
            laid, exact = lay_verse(lines, v)
            if last and laid and laid[0].startswith("[N.C."):  # keep strumming through the pickup
                laid[0] = re.sub(r"^\[N\.C\.", "[" + last[-1], laid[0])
            if not exact:
                checks.append("Verse %d: syllable count differs from verse 1; check where the chords fall." % n)
            out += ["[[Verse %d]]" % n, *laid, ""]
    else:
        out += [*lines]
        checks.append("Verse 1 only: no later verses found.")
    out.append("--END MUSIC--")
    links = list(meta["links"])
    if source and source not in links:
        links.append(source)
    new = dict(meta)
    new.update({
        "arrangement": "Simplified for strumming from the UVA Anthology chart: about one chord a bar, "
                       "a strum pattern, a starting tempo%s." % (" and the later verses" if verses else ""),
        "links": links,
        "arrangementLabel": LABEL,
        "songId": song_id,
        "tempoSuggested": True,  # the tempo is a rule-based guess until someone has played it
        "main": True,  # the song list and catalogue open this one; the UVA chart stays as an arrangement
    })
    new.pop("conversionNotes", None)
    dest.mkdir(exist_ok=True)
    (dest / "chart.txt").write_text("\n".join(out) + "\n", encoding="utf-8")
    (dest / "song.json").write_text(json.dumps(new, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return dict(id=song_id, time=sig, tempo=tempo, before=len(before), after=len(after),
                hard_before=sorted({c for c in before if not EASY.match(c) and not c.upper().startswith("N")}),
                chords_after=sorted(set(after) - {"N.C."}), verses=len(verses), checks=checks)


def write_report(rows):
    REPORT.mkdir(exist_ok=True)
    lines = ["# Strummer batch review", "",
             "For each song: open songs/<id>-strummer/chart.txt, check the chords against the melody, move any",
             "chord that falls on the wrong word, split verse and chorus if the song has one, set the tempo,",
             "fix source typos, then play it in ChordMusic. Run npm test and npm run build before committing.", ""]
    for r in rows:
        lines += ["## " + r["id"], "",
                  "- %s, tempo %d (a guess), %d chord changes → %d" % (r["time"], r["tempo"], r["before"], r["after"]),
                  "- Chords now: " + ", ".join(r["chords_after"]),
                  "- Harder chords before: " + (", ".join(r["hard_before"]) or "none"),
                  *["- Check: " + c for c in r["checks"]], ""]
    (REPORT / "review.md").write_text("\n".join(lines), encoding="utf-8")
    return REPORT / "review.md"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    ls = sub.add_parser("list", help="songs without a Strummer arrangement, easiest first")
    ls.add_argument("--limit", type=int, default=20)
    mk = sub.add_parser("make", help="draft Strummer arrangements")
    mk.add_argument("ids", nargs="*")
    mk.add_argument("--next", type=int, default=0, help="draft the next N from the list")
    mk.add_argument("--force", action="store_true", help="replace an existing draft")
    args = parser.parse_args(argv)
    if args.command == "list":
        for r in candidates()[:args.limit]:
            print("%-50s %5.2f  %s  %.2f chords a bar  %.0f%% harder chords  %d verses to add"
                  % (r["id"], r["score"], r["time"], r["per_bar"], r["hard"] * 100, r["verses"]))
        return 0
    ids = list(args.ids) + [r["id"] for r in candidates()[:args.next]]
    if not ids:
        parser.error("name songs or use --next N")
    rows = []
    for song_id in ids:
        if not (SONGS / song_id / "chart.txt").exists():
            print("No such song: " + song_id, file=sys.stderr)
            return 1
        row = draft(song_id, args.force)
        print(("Drafted " if row else "Kept existing draft of ") + song_id + SUFFIX)
        if row:
            rows.append(row)
    if rows:
        print("Review: " + str(write_report(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
