# ChordMusic Songbook

A public catalogue of songs for guitar and ukulele. Each arrangement has a web preview, a ChordMusic download with settings and notes, and a ChordPro export. Automatically converted anthology arrangements show their conversion notes.

## What's where

| Folder or file | What it is |
|---|---|
| `songs/` | One folder per arrangement: `chart.txt`, `song.json`, optional notes and extra verses |
| `data/` | Songbook-wide data: `collections.json`, `wikipedia.json` (+ `wikipedia-review.json`), `held-back.json`, `strummer-skip.json` |
| `strummer-verses/` | Sourced later verses for Strummer arrangements |
| `site/` | The site's stylesheet and script |
| `build.cjs` | Builds `dist/`: pages, downloads, catalogues, sitemap |
| `tools/` | Scripts: `strummer.py`, `wikipedia.py`, `import_songs.py`, `consume_uva.py`, `review_uva_verses.py`, `update-song.cjs`, `check.cjs` |
| `tests/` | `test.cjs` (build, `npm test`) and the Python tests (`python -m unittest discover -s tests`) |
| `wikipedia-pass.ps1` | The scheduled Wikipedia pass on Mark's PC (stays here: the Windows task runs it by this path) |
| `chordmusic-version.txt` | The ChordMusic release the site is built with |
| `docs/` | Copyright briefing and status notes |

Run the scripts from this folder, for example `python tools/strummer.py list`.

## Checks

- **Every pull request** runs the Python tests, `npm test`, `node tools/check.cjs` and the build (`.github/workflows/check.yml`). The data check stops on a Strummer chart that isn't the main arrangement, two songs with the same title, a held-back song in `songs/`, a Wikipedia record or collection entry for a song that doesn't exist, or a `strummer-verses` file with no song. It warns (without failing) about songs with no Wikipedia record or extract yet, or in no collection.
- **Every Monday** `node tools/check.cjs --online` opens every source and Wikipedia link (`links.yml`). A link that is gone fails the run, so GitHub emails you; a site that is down for a day only warns.
- **On the 1st of each month** `bump-chordmusic.yml` tries the latest ChordMusic release. If the tests and build pass it opens a pull request that changes `chordmusic-version.txt`; if they fail it opens an issue. For the pull request, allow it under **Settings → Actions → General → Allow GitHub Actions to create and approve pull requests** (otherwise it opens an issue naming the branch).

## Update the songbook

Add a folder under `songs/` or edit an existing one. Use a permanent lower-case arrangement ID with hyphens. Each folder contains:

- `chart.txt` — the ChordMusic chart. This is the file to edit when changing the arrangement.
- `song.json` — title, authorship, arrangement credits, exact source links and playback settings. Keep the public-domain licence field and the source file name where applicable.
- Optional `notes.txt` or `practice-plan.txt`.

To offer another arrangement of an existing song, give it its own folder and set `songId` in its `song.json` to the original folder's ID. Use `arrangementLabel` for a short source or edition label, such as “UVA Anthology”. A song can also have a list of `alternateTitles` that the website includes in its search. The original folder remains the main page and both arrangements have their own stable links and downloads.

Push the update with GitHub Desktop or open a pull request. GitHub Actions validates the charts and builds the website, both downloads and `catalogue.json`. The revision in the catalogue changes when the song or its credits change. Links to already published songs stay the same.

In GitHub, set **Settings → Pages → Source** to **GitHub Actions**. Run **Publish songbook** from the Actions tab after enabling Pages. The workflow builds with the ChordMusic release named in `chordmusic-version.txt` and runs all the tests and the data check first.

## Build locally

Set `CHORDMUSIC_SOURCE` to a ChordMusic checkout (the release in `chordmusic-version.txt`, or later) with its npm dependencies installed. If it is unset, the builder looks for `chordmusic-app` alongside this README, then for a `chordmusic` folder beside this one. Then run:

```text
npm test
npm run build
```

Open `dist/index.html` to preview the built site. Individual ChordMusic ZIPs can be opened with **Import songs** in the desktop and web apps.

## Update a published arrangement from ChordMusic

Edit and save the song in ChordMusic. Give the script the song folder or a native ZIP or library pack containing just that song. Use the arrangement ID from the song page URL. Set `CHORDMUSIC_SOURCE` as for a local build.

```powershell
node tools/update-song.cjs "C:\path\to\edited-song.zip" --arrangement amazing-grace
node tools/update-song.cjs "C:\path\to\edited-song.zip" --arrangement amazing-grace --apply
```

The first command validates the chart and previews a diff. The second writes the updated chart and arrangement settings. Songbook credits, source links and rights stay in `song.json`. Include `--include-notes` if you want to publish the exported notes too. Review the resulting changes in GitHub Desktop, then commit and push.

Songbook ZIPs have a `.songbook.json` file with the song ID, arrangement ID and revision. When that file is present, the script can select the arrangement and detect a stale export. When ChordMusic drops it during re-export, supply the ID explicitly. If you recorded the original revision when you downloaded the song, supply it as `--base-revision HASH` to get the same stale-update check.

## Make Strummer arrangements

The UVA anthology charts follow the melody: a chord on nearly every note, slash chords and jazz harmony, usually verse 1 only, and no strum or tempo, so ChordMusic strums once per chord. `strummer.py` drafts a second arrangement of a UVA song for ukulele and guitar players, in a folder beside it (`songs/<id>-strummer/`, `songId` set to the UVA folder, label **Strummer**, `"main": true`). The song list and the catalogue open the Strummer chart first. The UVA arrangement stays as it is, at its own link, and points players to the Strummer one. In any song, `"main": true` in one arrangement's `song.json` makes it the one the song list opens.

The draft has about one chord a bar (two in 4/4 when the harmony moves half way), plain chords instead of slash chords and extensions, a strum pattern for the time signature, a starting tempo and the later verses. Verses come from the song's `extra-verses.json` (the printed anthology), or from `strummer-verses/<id>.json` for another public-domain text. That file gives the verses from verse 2 on and a `source` with a label and HTTPS link, which is added to the credits. Use only texts that are public domain in both the UK and the US.

Later verses are copied from a downloaded copy of a period source, never from memory, and keep the wording and dialect as printed (historical accuracy matters more than modern spelling). A racial slur in a period text is kept with the first letter and asterisks for the rest (d*****), and the PR that adds it lists the word. The label of each `source` says which verses it covers and any change made. Songs with no verifiable text, no verse tune in the chart (chorus-only charts), or a rights problem are left with verse 1 only; [docs/strummer-verses-status.md](docs/strummer-verses-status.md) lists them and why.

Work in batches of about ten:

```powershell
python .\tools\strummer.py list --limit 20       # UVA songs without a Strummer arrangement, easiest first
python .\tools\strummer.py make --next 10        # draft the next ten (or name the songs)
```

The draft is a starting point. `.strummer/review.md` lists each song's chords and what to check. For each chart, check the chords against the melody, move any chord that lands on the wrong word in the later verses, split verse and chorus where the song has one, set the tempo and fix typos from the source. Then play it in ChordMusic and run `npm test` and `npm run build`. The script never replaces a draft that already exists, so a reviewed chart is safe. Use `--force` to start a song again.

## Read the catalogue from ChordMusic

Fetch `catalogue-v2.json` from the root of the published Songbook site. It has a top-level `version` of 2 and a `songs` array. Each song has an ID, title, alternate titles, main page and an `arrangements` array. Each arrangement has an ID, label, revision, source credits, key, time, tempo, `chordLevel` (`easy`, `some` or `jazz`) and both download paths. Unspecified key, time and tempo are `null`. Resolve relative download paths against the catalogue URL. Fetch the selected arrangement's `chordMusic` URL and pass the ZIP to the app's existing song importer. `catalogue.json` remains available as a flat list of arrangements for existing readers.

Each song page also embeds its own arrangement record in the `application/json` element with ID `song-data`. Its paths are relative to the site root, like the paths in the catalogue.

## Bring a song into ChordMusic

There are four ways, from easiest. Full steps for players are in ChordMusic's `docs/how-to/add-songs-from-the-songbook.md`.

1. **In the app (ChordMusic 5.19 and later, website and desktop):** New song, then **Add from the Songbook**. The app reads `catalogue-v2.json`, searches it and imports the chosen arrangement's ZIP. It needs the internet and fetches only this site.
2. **Play in ChordMusic** on a song page opens the web player at `app/?edition=guitar#import=<ZIP address>` (ChordMusic 5.18 and later). The edition follows the instrument picked on the page (guitar unless the visitor picks Ukulele or Baritone): the player recommends that instrument to a first-time visitor and offers to switch to it otherwise. Only ZIPs at `https://markbeachill.github.io/chordmusic-songs/songs/<id>/<id>.zip` are accepted.
3. **Download for ChordMusic** gives the ZIP: use Import songs or Add songs from files. It is the exact file, so it works offline and on phones.
4. **ChordPro:** **Copy ChordPro** or **Download ChordPro** on the song page, then New song, Paste from a website (or Add songs from files). Beats, tempo, strum and swing come across.

Changes to `catalogue-v2.json` or to the ZIP path (`songs/<id>/<id>.zip`) must keep these working: the app and the `#import=` link depend on both.

## Collections and filters

`data/collections.json` groups songs into collections (Christmas, hymns and spirituals, sea songs, folk and campfire…): an ID, a title, a one-line description and the song IDs (the main folder names). A song can be in several. **First songs for beginners** is worked out by the build: the main arrangement has easy chords, at most four of them, a strum line and a tempo. Each collection gets a page at `collections/<id>/` and a ZIP of all its songs (the main arrangement of each), which ChordMusic's Import songs (desktop) or Add songs from files (web player) opens in one go. The song list can be filtered by collection, time (beats a bar), easy chords and "with strum and tempo"; `index.html#collection=christmas` opens it filtered. `catalogue-v2.json` lists the collections and gives each song its `collections`, and each arrangement its `chords` and `strum`. The build stops if a collection lists a song ID that doesn't exist.

## Transpose, capo and Hear it

A song page reads, top to bottom: title and writer, other arrangements, one line of facts (key, time, tempo, strum, chord level), the buttons (Play in ChordMusic, Hear it, Print), the chords for one instrument (Guitar by default; Ukulele and Baritone buttons switch it, remembered on the device), the chord sheet, then About this song, Play along in ChordMusic (with the downloads, Copy and the ChordPro text) and Sources and credits.

Each song page has **Transpose** (up or down a semitone at a time), **Capo** (frets 1 to 7: the sheet and diagrams show the shapes to play with the capo on) and **Hear it**, which strums the chords in the chart's pattern at the chosen tempo on the instrument picked under Chords. These tools sit behind **Change key, capo or tempo** under the buttons. It's a rough guide to the sound, not ChordMusic's player. A link can open a song transposed: `…/index.html#transpose=2&capo=3`. Copy, Print and the downloads keep the original key. The page shows the key: `settings.song.key` in `song.json` when set, otherwise the build takes the last chord (or the first, when the song ends on a seventh). The chord shapes for every songbook chord in all twelve keys, and ChordMusic's diagram drawing, are in `shapes.js`, which a song page loads only when someone uses these tools.

## About this song (Wikipedia)

`data/wikipedia.json` records each song's English Wikipedia article (`python tools/wikipedia.py find`) and the article's opening sentence or two (`python tools/wikipedia.py extracts`, at most about 300 characters). The song page shows the extract under **About this song**, names and links the article and the CC BY-SA 4.0 licence, and says that Wikipedia text is not part of the public-domain songbook. Wikipedia can't be reached from GitHub's or Claude's cloud, so both commands run on Mark's PC: the weekly scheduled pass (`wikipedia-pass.ps1 -Weekly`) looks up new songs and fills missing extracts, and pushes to `wikipedia-updates` for a pull request. To correct a wrong article, set its `title`, `url` and `extract` by hand with `"manual": true`; the lookup never changes the article of a manual entry.

## Search engines and link previews

Every page has a description, a canonical address, Open Graph tags (for previews in chats and social media) and schema.org data; song pages describe the song as a `MusicComposition`. The build writes `sitemap.xml` and `404.html`. GitHub Pages serves this site under `markbeachill.github.io/chordmusic-songs/`, where a `robots.txt` would be ignored, so give the sitemap to search engines directly: in Google Search Console add the URL-prefix property `https://markbeachill.github.io/chordmusic-songs/` (the home page carries the same verification tag as the ChordMusic site), then submit `sitemap.xml`. Bing Webmaster Tools can import it from Google.

Titles use normal title case ("Streets of Laredo", "Ain’t We Got Fun"): the build stops if a letter after an apostrophe is a capital. Each arrangement needs a short `arrangementLabel` (30 characters at most), which the Arrangements list and the app show.

## Credits

Songs still in copyright in the UK or the US are held back; `data/held-back.json` lists them and why, and the importers skip them. For what "public domain" means for this songbook in the UK, the US and elsewhere, and which songs are affected, see [Copyright and distribution](docs/copyright-and-distribution.md). It is a plain-English briefing, not legal advice.

Each song page, ChordPro download and ChordMusic ZIP includes the available authorship and edition credits. The anthology arrangements credit David Berger and Chuck Israels, *The Public Domain Song Anthology*, University of Virginia (2020). The [UVA Dataverse dataset](https://doi.org/10.18130/V3/C4RD06) provides the MusicXML under CC0. The original archive remains with the university. The other charts come from the ChordMusic public-domain starter library and link to a historical source or related reference.

The website and the ChordMusic app are separate projects. See the [ChordMusic source repo](https://github.com/markbeachill/chordmusic) for the converter and its licence.

## Import a batch of candidates

Run the importer from the songbook folder. It uses Python 3.10 or newer and, for conversion, Node.js plus the ChordMusic checkout that contains the MusicXML importer. Install the app checkout's npm dependencies first if they are missing.

In PowerShell:

```powershell
$env:CHORDMUSIC_SOURCE = 'C:\path\to\chordmusic'
python .\tools\import_songs.py --uva-dir 'C:\path\to\doi-10.18130-v3-c4rd06'
```

Repeat the command to process the next 50 scores. The default batch order is by source filename. Scores already used by the catalogue are skipped. The report and drafts go under `.song-import/`, which Git ignores. Open `translation-issues.json` there. It keeps separate `warnings` and `failures` lists, source files and links, and the latest batch counts. Scores without printed lyrics are listed as exclusions. Use `--limit 5` for a smaller batch or `--retry` to include entries marked `error` or `review`. `progress.json` tracks source IDs and the reason an item needs review, so reopening the catalogue or changing its order does not duplicate an import.

To record public catalogue references:

```powershell
python .\tools\import_songs.py --source chordhop --source plink
```

This saves up to 50 new links per source and leaves the sites' arrangements on the original sites. The ChordHop discovery starts with folk songs and follows its category links as needed. If ChordHop returns HTTP 403 or can’t be reached, the importer uses a saved list of 40 public links from its Folk Song and Folk Ballad pages. It keeps the same progress record. After those links run out, save another ChordHop category page as HTML from your browser and run `python .\tools\import_songs.py --source chordhop --index-html path-to-saved-index.html`. Use `--index-html` with one source at a time. If a source runs out, the next batch will be smaller or empty.

To start from the beginning, run `python .\tools\import_songs.py --restart`. It archives the old progress, report and drafts under `.song-import/archive/`. Run the usual import command next. Previously published charts are still skipped.

When you have permission to redistribute a specific ChordHop or Plink arrangement, list it in an approved manifest. The manifest is a JSON array with a source, stable ID, title, chart page, credit, licence, link documenting the permission, and either a local file or an original download URL. It can include both file and download URL to preserve the latter while using the former.

```json
[
  {
    "source": "plink",
    "id": "example-arrangement",
    "title": "Example Song",
    "url": "https://example.org/songs/example",
    "credit": "Example arranger, Example Song",
    "licence": "permission",
    "rights_url": "https://example.org/redistribution-permission",
    "file": "example.chordpro"
  }
]
```

```powershell
python .\tools\import_songs.py --source plink --approved .\approved.json
```

Use `cc0`, `public-domain` or `permission` only where the source evidence supports it. The importer accepts ChordPro and MusicXML files. It also handles plain `.plink` files with one chord per bar and explicit lyric anchors. Use a ChordPro export or manual conversion for other Plink notation.

Use `--retry-failures --limit 100` to rerun only prior failures and review entries without advancing to a new batch. After a chord converter update, use `--retry-chords --limit 100` with the same UVA folder to revisit scores held specifically for chord symbols. Unsupported shapes include the bar number and MusicXML chord form in `progress.json`.

A `draft` has a `chart.chordpro` with source comments, a native `chart.txt`, notes and metadata. A `review` entry needs manual work, such as resolving ambiguous playback jumps or simultaneous chord symbols. The script repairs redundant or missing final-ending brackets and records its assumptions as warnings. Review timing, lyrics, credits and sharing rights before moving a draft into the public `songs/` folder. Keep separate source-labelled arrangements in separate folders. For a draft that qualifies for the public-domain catalogue, set `settings.song.licence` to `public-domain` in its `song.json`. The site rebuilds both public downloads from the approved native chart.  Use an exact original download link in the credits when one is available. The importer does not publish or push files.

Run `python -m unittest discover -s tests` to check discovery, resuming and draft creation.

## Add converted UVA drafts to the catalogue

```powershell
python tools/consume_uva.py
python tools/consume_uva.py --apply
```

The first command reports how many arrangements would be added. The second adds the successful UVA drafts from the translation log, keeps conversion warnings and UVA credits, and links each arrangement to its source score search. Previously added scores are skipped, so running it again preserves edits. Failures and scores without sung words stay in the import log.

The anthology charts use half-beat chord lengths (`[F:1.5]`) and 9/8 or 12/8, which need ChordMusic 5.17.0 or later. The build stops if the ChordMusic it uses can't read them, or if ChordMusic reports a problem with any chart, so a download never drops a chord.

## Review extra anthology verses

Download the [full anthology book PDF](https://doi.org/10.32881/book2). The individual score PDFs in the Dataverse archive can omit the separately printed verses. Use the MusicXML files from the extracted archive alongside the full book.

```powershell
python -m pip install pdfplumber
python .\tools\review_uva_verses.py --pdf "C:\path\to\anthology.pdf" --uva-dir "C:\path\to\doi-10.18130-v3-c4rd06" --song blow-the-man-down
```

Omit `--song` to check the whole dataset. To check an exact page, add `--page` with the PDF viewer's one-based page number. In the linked Wikimedia edition, use `--page 66` for *Blow the Man Down*.

The script writes `.song-import/uva-verse-review.json`, with the MusicXML lyric streams, matched PDF pages, candidate verse lines and warnings. It marks verse numbers already present in the MusicXML and flags repeated-line shorthand for review. Page matching uses printed headings and looks for numbered verse blocks. Unnumbered verses and unlabelled continuation pages can need a manual check.

Check each verse you want to add against the PDF, correct its `lines` and set `"approved": true` for that verse. Write out any omitted refrain lines before approving. Apply the checked verses and rebuild:

```powershell
python .\tools\review_uva_verses.py --apply-review .song-import\uva-verse-review.json
npm run build
```

The apply step adds or updates `extra-verses.json` in each matching song folder. The build puts the lyrics on the song page, in the ChordMusic notes and in numbered verse sections in ChordPro. The extra verse sections have lyrics only. The original timed chart still plays the MusicXML arrangement. Review and commit the songbook changes before publishing.
