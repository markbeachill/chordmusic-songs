# ChordMusic Songbook

A public catalogue of reviewed songs for guitar and ukulele. Each song has a web preview, the original ChordMusic chart with its settings and notes, and a ChordPro export for other players.

## Update the songbook

Add a folder under `songs/` or edit an existing one. Use a permanent lower-case ID with hyphens. Each folder contains:

- `chart.txt` — the ChordMusic chart. This is the file to edit when changing the arrangement.
- `song.json` — title, authorship, arrangement credits, exact source links and playback settings. Keep the public-domain licence field and the source file name where applicable.
- Optional `notes.txt` or `practice-plan.txt`.

Push the update with GitHub Desktop or open a pull request. GitHub Actions validates the charts and builds the website, both downloads and `catalogue.json`. The revision in the catalogue changes when the song or its credits change. Links to already published songs stay the same.

In GitHub, set **Settings → Pages → Source** to **GitHub Actions**. Run **Publish songbook** from the Actions tab after enabling Pages. The workflow uses the public ChordMusic converter pinned in `.github/workflows/pages.yml`.

## Build locally

Set `CHORDMUSIC_SOURCE` to a ChordMusic checkout with its npm dependencies installed. If it is unset, the builder looks for `chordmusic-app` alongside this README. Then run:

```text
npm test
npm run build
```

Open `dist/index.html` to preview the built site. Individual ChordMusic ZIPs can be opened with **Import songs** in the desktop and web apps. `catalogue.json` is the public index for a future in-app browser.

## Credits

Each song page, ChordPro download and ChordMusic ZIP includes the available authorship and edition credits. The four anthology arrangements credit David Berger and Chuck Israels, *The Public Domain Song Anthology*, University of Virginia (2020). The [UVA Dataverse dataset](https://doi.org/10.18130/V3/C4RD06) provides the MusicXML under CC0. The original archive remains with the university. The other charts come from the ChordMusic public-domain starter library and link to a historical source or related reference.

The website and the ChordMusic app are separate projects. See the [ChordMusic source repo](https://github.com/markbeachill/chordmusic) for the converter and its licence.
