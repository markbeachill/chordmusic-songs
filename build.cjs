const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');

const root = __dirname;
const instruments = [
  ['soprano', 'Ukulele (GCEA)'],
  ['baritone', 'Baritone ukulele (DGBE)'],
  ['guitar', 'Guitar (EADGBE)']
];
const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (ch) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[ch]);
const slurp = (file) => fs.readFileSync(file, 'utf8').replace(/\r\n/g, '\n');
const optional = (file) => fs.existsSync(file) ? slurp(file) : '';
const json = (value) => JSON.stringify(value, null, 2) + '\n';
// wikipedia.py records one article per song. Only matched entries with a Wikipedia address show.
const WIKIPEDIA = (() => {
  try { return JSON.parse(fs.readFileSync(path.join(root, 'wikipedia.json'), 'utf8')); } catch { return {}; }
})();
function wikipediaFor(song) {
  const found = WIKIPEDIA[song.songId || song.id];
  return found && found.status === 'matched' && /^https:\/\/en\.wikipedia\.org\/wiki\//.test(found.url) ? found : null;
}
// How hard the chords are, for players choosing a song: plain major, minor and seventh chords
// (and their slash chords), a few harder ones (sus, 6, maj7, dim…), or jazz harmony throughout.
const EASY_CHORD = /^[A-G][#b]?(m|7|m7)?$/;
const JAZZ_CHORD = /(b5|#5|b9|#9|9|11|13|m7b5|ø|dim7|aug|\+)/;
const LEVEL_LABELS = { easy: 'Easy chords', some: 'Some harder chords', jazz: 'Jazz chords' };
function chordLevel(names) {
  const bases = names.map((name) => String(name).split('/')[0]);
  const jazz = bases.filter((name) => JAZZ_CHORD.test(name.replace(/^[A-G][#b]?/, ''))).length;
  const hard = bases.filter((name) => !EASY_CHORD.test(name)).length;
  if (jazz >= 3 || jazz > bases.length / 4) return { id: 'jazz', label: 'Jazz chords' };
  if (hard) return { id: 'some', label: 'Some harder chords' };
  return { id: 'easy', label: 'Easy chords' };
}
const CHORDMUSIC_HOME = 'https://markbeachill.github.io/chordmusic/';
const CHORDMUSIC_APP = CHORDMUSIC_HOME + 'app/';
const SONGBOOK_SITE = 'https://markbeachill.github.io/chordmusic-songs/';
// A title-cased word after an apostrophe ("Ain’T", "I’Ll") is a conversion slip: keep it out
const BAD_TITLE_CAPITAL = /\p{L}['’]\p{Lu}/u;
const LABEL_LIMIT = 30;
// Sort "The First Noel" under F and "A Perfect Day" under P, as a songbook index does
const sortTitle = (title) => title.replace(/^(the|a|an)\s+/i, '').normalize('NFD').replace(/\p{M}/gu, '').replace(/[^\p{L}\p{N} ]/gu, '').toLowerCase();
const validId = (id) => typeof id === 'string' && /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(id);

// The ChordMusic checkout: CHORDMUSIC_SOURCE, or chordmusic-app here (as GitHub builds it), or a
// chordmusic folder beside this one (as on Mark's PC: cowork\chordmusic\chordmusic and \chordmusic-songs)
function appFolder() {
  if (process.env.CHORDMUSIC_SOURCE) return path.resolve(process.env.CHORDMUSIC_SOURCE);
  const candidates = [path.join(root, 'chordmusic-app'), path.join(root, '..', 'chordmusic')];
  return candidates.find((folder) => fs.existsSync(path.join(folder, 'src', 'chordpro.js'))) || candidates[0];
}

function appModules() {
  const app = appFolder();
  if (!fs.existsSync(path.join(app, 'src', 'chordpro.js'))) {
    throw new Error('Set CHORDMUSIC_SOURCE to a ChordMusic checkout with its dependencies installed. See README.md.');
  }
  const fromApp = (name) => require(path.join(app, 'src', name));
  return {
    parse: fromApp('parser.js'),
    html: fromApp('renderer-html.js'),
    diagram: fromApp('diagram-svg.js'),
    chords: fromApp('chord-library.js'),
    chordPro: fromApp('chordpro.js'),
    header: fromApp('song-header.js'),
    schedule: fromApp('playback-schedule.js'),
    syntax: fromApp('song-syntax.js'),
    zip: fromApp('zip.js'),
    ini: require(require.resolve('ini', { paths: [app] }))
  };
}

function readSong(songRoot, id) {
    if (!validId(id)) throw new Error('Invalid arrangement ID: ' + id);
    const folder = path.join(songRoot, id);
    const meta = JSON.parse(slurp(path.join(folder, 'song.json')));
    if (meta.songId !== undefined && !validId(meta.songId)) throw new Error(id + ': invalid song ID.');
    if (meta.alternateTitles !== undefined && (!Array.isArray(meta.alternateTitles)
      || meta.alternateTitles.some((title) => typeof title !== 'string' || !title.trim()))) {
      throw new Error(id + ': alternateTitles must be a list of titles.');
    }
    if (meta.arrangementLabel !== undefined && (typeof meta.arrangementLabel !== 'string' || !meta.arrangementLabel.trim())) {
      throw new Error(id + ': arrangementLabel must be text.');
    }
    if (meta.main !== undefined && typeof meta.main !== 'boolean') throw new Error(id + ': main must be true or false.');
    if (meta.tempoSuggested !== undefined && typeof meta.tempoSuggested !== 'boolean') throw new Error(id + ': tempoSuggested must be true or false.');
    for (const key of ['title', 'by', 'credit', 'arrangement']) {
      if (typeof meta[key] !== 'string' || !meta[key].trim()) throw new Error(id + ': missing ' + key);
    }
    if (/[/\\:*?"<>|\x00-\x1f]/.test(meta.title)) throw new Error(id + ': title cannot be used as a filename.');
    for (const title of [meta.title, ...(meta.alternateTitles || [])]) {
      if (BAD_TITLE_CAPITAL.test(title)) throw new Error(id + ': lower-case the letter after the apostrophe in "' + title + '".');
    }
    if (typeof meta.arrangementLabel !== 'string' || meta.arrangementLabel.trim().length > LABEL_LIMIT) {
      throw new Error(id + ': give a short arrangementLabel (up to ' + LABEL_LIMIT + ' characters), such as "Strummer" or "UVA Anthology".');
    }
    if (!meta.links?.length || meta.links.some((link) => !link.label || new URL(link.url).protocol !== 'https:')) {
      throw new Error(id + ': give every song a named HTTPS source.');
    }
    if (meta.settings?.song?.licence !== 'public-domain') throw new Error(id + ': missing public-domain credit.');
    const text = slurp(path.join(folder, 'chart.txt'));
    if (!/^--START MUSIC--\s*$/m.test(text) || !/^--END MUSIC--\s*$/m.test(text)) throw new Error(id + ': incomplete native chart.');
    const notes = optional(path.join(folder, 'notes.txt'));
    const plan = optional(path.join(folder, 'practice-plan.txt'));
    const verseText = optional(path.join(folder, 'extra-verses.json'));
    const extraVerses = verseText ? JSON.parse(verseText) : undefined;
    if (verseText && (extraVerses?.version !== 1 || extraVerses.book !== 'https://doi.org/10.32881/book2'
      || !Array.isArray(extraVerses.verses) || !extraVerses.verses.length
      || extraVerses.verses.some((verse, i) => !Number.isInteger(verse?.number) || verse.number < 2
        || (i > 0 && verse.number <= extraVerses.verses[i - 1].number)
        || !Number.isInteger(verse.pdfPage) || verse.pdfPage < 1
        || !Array.isArray(verse.lines) || !verse.lines.length
        || verse.lines.some((line) => typeof line !== 'string' || !line.trim() || /[\r\n]/.test(line))))) {
      throw new Error(id + ': invalid extra-verses.json.');
    }
    const revision = crypto.createHash('sha256').update(json({ meta, text, notes, plan, extraVerses })).digest('hex').slice(0, 16);
    return { ...meta, meta, id, songId: meta.songId || id, text, notes, plan, revision, extraVerses };
}

function groupSongs(songRoot) {
  const groups = new Map();
  for (const entry of fs.readdirSync(songRoot, { withFileTypes: true })) {
    if (!entry.isDirectory()) continue;
    const song = readSong(songRoot, entry.name);
    if (!groups.has(song.songId)) groups.set(song.songId, []);
    groups.get(song.songId).push(song);
  }
  return [...groups].map(([id, arrangements]) => {
    // The song's own folder anchors its ID; the arrangement marked "main" (such as a Strummer
    // chart beside the UVA one) comes first: the catalogue and the song list link to it
    if (!arrangements.some((song) => song.id === id)) throw new Error(id + ': add an arrangement with the song ID.');
    if (arrangements.filter((song) => song.main).length > 1) throw new Error(id + ': only one arrangement can be main.');
    arrangements.sort((a, b) => Number(Boolean(b.main)) - Number(Boolean(a.main))
      || Number(b.id === id) - Number(a.id === id) || a.id.localeCompare(b.id, 'en'));
    const first = arrangements[0];
    const alternateTitles = [...new Set(arrangements.flatMap((song) => [song.title, ...(song.alternateTitles || [])]))]
      .filter((title) => title !== first.title);
    return { id, title: first.title, by: first.by, alternateTitles, arrangements };
  }).sort((a, b) => sortTitle(a.title).localeCompare(sortTitle(b.title), 'en') || a.id.localeCompare(b.id, 'en'));
}

// Every page: title, description and canonical address for search engines, Open Graph tags for
// link previews, the ChordMusic icon, and optional structured data (schema.org JSON-LD)
const ICON = 'https://markbeachill.github.io/chordmusic/img/icon-192.png';
const GOOGLE_VERIFICATION = 'paZbd2J5Z9wIIl70C9H2t2_ucxYog1PBxstF1Z0BeBI';
function page(title, main, prefix = '', meta = {}) {
  const url = meta.path !== undefined ? SONGBOOK_SITE + meta.path : null;
  const description = meta.description ? String(meta.description).replace(/\s+/g, ' ').trim() : '';
  const head = [
    '<meta charset="utf-8">', '<meta name="viewport" content="width=device-width, initial-scale=1">',
    '<title>' + esc(title) + '</title>',
    description ? '<meta name="description" content="' + esc(description) + '">' : '',
    url ? '<link rel="canonical" href="' + esc(url) + '">' : '',
    meta.noindex ? '<meta name="robots" content="noindex">' : '',
    meta.path === '' ? '<meta name="google-site-verification" content="' + GOOGLE_VERIFICATION + '">' : '',
    '<meta property="og:site_name" content="ChordMusic Songbook">', '<meta property="og:type" content="' + (meta.type || 'website') + '">',
    '<meta property="og:title" content="' + esc(meta.ogTitle || title) + '">',
    description ? '<meta property="og:description" content="' + esc(description) + '">' : '',
    url ? '<meta property="og:url" content="' + esc(url) + '">' : '',
    '<meta property="og:image" content="' + ICON + '">', '<meta name="twitter:card" content="summary">',
    '<meta name="theme-color" content="#13568b">',
    '<link rel="icon" type="image/png" href="' + ICON + '">', '<link rel="apple-touch-icon" href="' + ICON + '">',
    '<link rel="stylesheet" href="' + prefix + 'site.css">', '<script src="' + prefix + 'site.js" defer></script>',
    meta.jsonLd ? '<script type="application/ld+json">' + JSON.stringify(meta.jsonLd).replace(/</g, '\\u003c') + '</script>' : ''
  ].filter(Boolean).join('');
  return '<!doctype html>\n<html lang="en"><head>' + head + '</head>'
    + '<body><header><div><a class="site-name" href="' + prefix + 'index.html">ChordMusic Songbook</a>'
    + '<nav aria-label="Site"><a href="' + prefix + 'index.html">Songs</a>'
    + '<a href="' + CHORDMUSIC_HOME + '">Get ChordMusic</a></nav></div></header><main>' + main
    + '</main><footer><div><p>Free public-domain chord sheets for ukulele and guitar. '
    + 'Play them along with <a href="' + CHORDMUSIC_HOME + '">ChordMusic</a>, the free, open-source app for Windows, Mac, Linux and the web.</p>'
    + '<p><a href="https://github.com/markbeachill/chordmusic-songs">Songbook source on GitHub</a> · '
    + '<a href="https://github.com/markbeachill/chordmusic-songs/issues">Report a problem with a song</a></p></div></footer></body></html>\n';
}

function diagrams(chordNames, app) {
  const panel = ([id, label], index) => {
    const library = app.chords.getBuiltInLibrary(id);
    const figures = chordNames.map((name) => {
      const definition = app.chords.getChordDefinition(library, name);
      if (!definition) return '<figure><figcaption>' + esc(name) + ' — shape unavailable</figcaption></figure>';
      return '<figure>' + app.diagram(definition, { show_fingers: true }) + '</figure>';
    }).join('');
    return '<div class="diagram-grid" data-instrument="' + id + '" aria-label="' + esc(label) + '"' + (index ? ' hidden' : '') + '>' + figures + '</div>';
  };
  return '<section><h2>Chord diagrams</h2><label for="instrument">Instrument</label><select id="instrument">'
    + instruments.map(([id, label]) => '<option value="' + id + '">' + esc(label) + '</option>').join('')
    + '</select>' + instruments.map(panel).join('') + '</section>';
}

function publicNotes(song) {
  const sources = song.links.map(({ label, url }) => label + ' | ' + url);
  return [song.title, '', song.by, song.credit, song.arrangement, '', ...sources, '', ...additionalLyrics(song), song.notes].join('\n').trim() + '\n';
}

function additionalLyrics(song) {
  if (!song.extraVerses) return [];
  const { book, verses } = song.extraVerses;
  return ['Additional verses from the printed anthology. Follow the tune above for each verse.', book, '',
    ...verses.flatMap(({ number, lines }) => ['Verse ' + number, ...lines, ''])];
}

// The chart with the extra verses added before --END MUSIC--, each as a [[Verse N]] section
function sheetWithVerses(song) {
  if (!song.extraVerses) return song.text;
  const clean = (line) => line.replace(/[\[\]{}]/g, '');
  const verses = song.extraVerses.verses.map(({ number, lines }) => ['[[Verse ' + number + ']]', ...lines.map(clean)].join('\n'));
  return song.text.replace(/\n?--END MUSIC--/, '\n\n' + verses.join('\n\n') + '\n--END MUSIC--');
}


function publishSong(song, group, app, output) {
  const dir = path.join(output, 'songs', song.id);
  fs.mkdirSync(dir, { recursive: true });
  if (/\[[^\]\r\n]+:\s*\d+\.\d+\s*\]/.test(song.text) && !app.syntax.parseChordToken('C:0.5')?.beats) {
    throw new Error(song.id + ': half-beat chord lengths need ChordMusic 5.17.0 or later. Update the pinned commit.');
  }
  const parseOptions = { useDelimiters: true, rhythmEnabled: true, tablatureEnabled: true };
  const ir = app.parse(song.text, parseOptions);
  // Every chart must read cleanly in ChordMusic: a warning there is a chord or line the app drops
  const warnings = ir.flatMap((node) => node.warnings || []);
  if (warnings.length) throw new Error(song.id + ': ChordMusic reports ' + warnings.join(' '));
  const header = app.header.readSongHeader(song.text);
  const { slots } = app.schedule.songSlots(ir, { beatsPerBar: header.beats || song.settings.song.beats_per_bar || 4 });
  const chordNames = [...new Set(slots.filter((slot) => slot.chord && !slot.rest).map((slot) => slot.chord))];
  if (!chordNames.length) throw new Error(song.id + ': no playable chords.');
  const level = chordLevel(chordNames);
  const sourceNames = song.links.map(({ label, url }) => label + ' | ' + url);
  const alternateLabel = (song.arrangementLabel || song.id).replace(/[/\\:*?"<>|\x00-\x1f]/g, '').trim() || song.id;
  const downloadTitle = song.id === group.id || group.arrangements.length === 1 ? song.title : `${song.title} (${alternateLabel})`;
  const identity = { version: 1, songId: song.songId, arrangementId: song.id, revision: song.revision };
  const base = 'songs/' + song.id + '/';
  const entry = {
    id: song.id, ...identity, title: song.title, by: song.by, label: song.arrangementLabel || song.arrangement,
    key: song.settings.song.key === 'auto' ? null : song.settings.song.key || null,
    time: header.time || null, tempo: header.tempo || song.settings.song.tempo || null,
    chordLevel: level.id,
    page: base + 'index.html', chordPro: base + song.id + '.chordpro', chordMusic: base + song.id + '.zip',
    source: { credit: song.credit, arrangement: song.arrangement, links: song.links, licence: song.settings.song.licence,
      ...(song.sourceFile ? { file: song.sourceFile } : {}),
      ...(song.sourceLicence ? { sourceLicence: song.sourceLicence } : {}) },
    ...(song.conversionNotes?.length ? { conversionNotes: song.conversionNotes } : {})
  };
  const sourceComments = ['Credits: ' + song.by, song.credit, song.arrangement, ...sourceNames,
    ...(song.extraVerses ? ['Additional verses: ' + song.extraVerses.book] : [])]
    .flatMap((line) => line.split(/\r?\n/)).map((line) => '# ' + line).join('\n') + '\n';
  const chordPro = app.chordPro.ukemusicToChordPro(ir, {
    title: song.title, composer: song.by, arranger: song.arranger || (song.sourceFile ? 'David Berger and Chuck Israels' : 'ChordMusic'),
    tempo: entry.tempo, time: entry.time, key: entry.key || ''
  });
  const verseSections = (song.extraVerses?.verses || []).map(({ number, lines }) =>
    ['{start_of_verse: Verse ' + number + '}', ...lines, '{end_of_verse}'].join('\n'));
  const chordProFile = sourceComments + (verseSections.length ? [chordPro.trimEnd(), ...verseSections].join('\n\n') + '\n' : chordPro);
  fs.writeFileSync(path.join(dir, song.id + '.chordpro'), chordProFile);
  const files = [
    { name: downloadTitle + '-song.txt', data: song.text },
    { name: 'notes.txt', data: publicNotes(song) },
    { name: 'song.ini', data: app.ini.stringify(song.settings) },
    { name: 'links.txt', data: sourceNames.join('\n') + '\n' },
    { name: '.songbook.json', data: json(identity) }
  ];
  if (song.plan) files.push({ name: 'learn/practice-plan.txt', data: song.plan });
  const date = new Date(2026, 0, 1);
  fs.writeFileSync(path.join(dir, song.id + '.zip'), app.zip.writeZip(files.map((file) => ({ ...file, name: downloadTitle + '/' + file.name })), { date }));
  const src = song.links.map(({ label, url }) => '<li><a href="' + esc(url) + '">' + esc(label) + '</a></li>').join('');
  const versions = group.arrangements.length > 1 ? '<nav aria-label="Arrangements"><h2>Arrangements</h2><ul>'
    + group.arrangements.map((other) => '<li><a href="../' + other.id + '/index.html"'
    + (other.id === song.id ? ' aria-current="page"' : '') + '>'
    + esc(other.arrangementLabel || other.arrangement) + (other === group.arrangements[0] ? ' (main)' : '') + '</a></li>').join('') + '</ul></nav>' : '';
  const lead = group.arrangements[0];
  const toMain = lead !== song ? '<p class="note">For playing along, start with the <a href="../' + lead.id + '/index.html">'
    + esc(lead.arrangementLabel || lead.arrangement) + ' arrangement</a>. This page is the '
    + esc(song.arrangementLabel || song.arrangement) + ' arrangement.</p>' : '';
  const record = { ...entry, songTitle: group.title, alternateTitles: group.alternateTitles, extraVerses: song.extraVerses };
  const data = '<script type="application/json" id="song-data">' + json(record).replace(/</g, '\\u003c') + '</script>';
  const conversion = song.conversionNotes?.length ? '<section><h2>Notes on this conversion</h2><ul>'
    + song.conversionNotes.map((note) => '<li>' + esc(note) + '</li>').join('') + '</ul></section>' : '';
  // The chord sheet on screen: the chart, then any extra verses from the printed anthology as
  // sections of their own (sung to the same tune). The Copy button copies this text, ready to
  // paste into ChordMusic.
  const sheetText = sheetWithVerses(song);
  // On screen the chords read as plain names: the bar and beat counts ([Fx4], [C:2]) stay in the
  // Copy text and downloads, where ChordMusic plays them.
  const shownText = sheetText.replace(/\[([^\]\r\n]+?)(?:x\d+|:\d+(?:\.\d+)?)\]/g, '[$1]');
  const sheetIr = shownText === song.text ? ir : app.parse(shownText, parseOptions);
  const verseNote = song.extraVerses ? '<p class="muted">Verses ' + song.extraVerses.verses.map(({ number }) => number).join(', ')
    + ' are from the <a href="' + esc(song.extraVerses.book) + '">printed anthology</a>. Sing them to the same tune.</p>' : '';
  const copyText = '<script type="text/plain" id="sheet-text">' + sheetText.replace(/<\//g, '<\\/') + '</script>';
  const chordProText = '<script type="text/plain" id="chordpro-text">' + chordProFile.replace(/<\//g, '<\\/') + '</script>';
  const chordProSection = '<section><details class="chordpro"><summary>ChordPro text</summary>'
    + '<div class="sheet-head"><p class="muted">The same song as a ChordPro file, for other chord apps.</p>'
    + '<button type="button" class="copy" data-copy="chordpro-text">Copy ChordPro</button><a href="' + song.id + '.chordpro" download>Download ChordPro</a>'
    + '<span class="copied" role="status"></span></div><pre class="sheet">' + esc(chordProFile) + '</pre></details></section>' + chordProText;
  // Beats a bar, tempo and strum from the chart; a Strummer chart's tempo is a suggestion until someone has played it
  const strumLine = /^\{((?:swing |shuffle )?[DU-]+)\}\s*$/m.exec(song.text);
  const beatsBar = entry.time ? Number(String(entry.time).split('/')[0]) : null;
  const timing = entry.time ? '<p class="muted timing">Time ' + esc(entry.time) + (beatsBar ? ' (' + (/\/8$/.test(entry.time) && beatsBar % 3 === 0 && beatsBar > 3 ? beatsBar / 3 + ' beats a bar, each split in three' : beatsBar + ' beats a bar') + ')' : '')
    + (entry.tempo ? ' · Tempo ' + esc(entry.tempo) + ' bpm' + (song.tempoSuggested ? ' (suggested; adjust to taste)' : '') : '')
    + (strumLine ? ' · Strum ' + esc(strumLine[1]) : '') + '</p>' : '';
  const main = '<h1>' + esc(group.title) + '</h1><p class="lead">' + esc(song.by) + '</p>' + toMain
    + '<p class="muted">' + esc(level.label) + ': ' + chordNames.map(esc).join(', ') + '</p>' + timing + versions + '<p class="actions">'
    + '<a href="' + CHORDMUSIC_APP + '#import=' + SONGBOOK_SITE + 'songs/' + song.id + '/' + song.id + '.zip">Play in ChordMusic</a>'
    + '<a href="' + song.id + '.zip" download>Download for ChordMusic</a><a href="' + song.id + '.chordpro" download>Download ChordPro</a></p>'
    + '<aside class="app-pitch"><p><strong>Play along with this song in ChordMusic.</strong> It plays the chords with the strum and tempo, '
    + 'shows the chord shapes as you go, and helps you practise the changes. Free and open source for Windows, Mac, Linux and the web, '
    + 'with no account and no adverts. <a href="' + CHORDMUSIC_HOME + '">Find out more</a>.</p>'
    + '<p class="muted">Play in ChordMusic opens the web player with this song. In the desktop app, choose New song, then Add from the Songbook, '
    + 'or download the ZIP and choose Import songs.</p></aside>'
    + '<section class="sheet-section"><div class="sheet-head"><h2>Chord sheet</h2>'
    + '<button type="button" class="copy" data-copy="sheet-text">Copy chord sheet</button>'
    + '<button type="button" class="copy print-button" data-print>Print</button><span class="copied" role="status"></span></div>'
    + verseNote + '<div class="sheet">' + app.html(sheetIr, { diagrams: { enable: false } }) + '</div>' + copyText + '</section>'
    + diagrams(chordNames, app) + aboutSong(song) + chordProSection + conversion
    + '<section class="credit"><h2>Sources and credits</h2><p>' + esc(song.credit) + '</p><p>'
    + esc(song.arrangement) + '</p><ul>' + src + '</ul></section>' + data;
  const isMain = song === lead;
  const instrumentsText = 'ukulele and guitar';
  const description = group.title + ' chords for ' + instrumentsText + (song.by ? ' (' + song.by + ')' : '') + '. '
    + (isMain ? '' : song.arrangementLabel + ' arrangement. ') + level.label + ': ' + chordNames.slice(0, 6).join(', ')
    + (chordNames.length > 6 ? '… ' : '. ')
    + (entry.time ? 'Time ' + entry.time + (entry.tempo ? ', ' + entry.tempo + ' bpm' : '') + (strumLine ? ', strum ' + strumLine[1] : '') + '. ' : '')
    + 'Free public-domain chord sheet with chord diagrams, ChordPro and ChordMusic downloads.';
  const jsonLd = {
    '@context': 'https://schema.org', '@type': 'MusicComposition', name: group.title,
    ...(group.alternateTitles.length ? { alternateName: group.alternateTitles } : {}),
    ...(song.by ? { composer: { '@type': 'Person', name: song.by } } : {}),
    url: SONGBOOK_SITE + 'songs/' + song.id + '/', license: 'https://creativecommons.org/publicdomain/mark/1.0/',
    ...(entry.key ? { musicalKey: entry.key } : {}),
    isPartOf: { '@type': 'WebSite', name: 'ChordMusic Songbook', url: SONGBOOK_SITE }
  };
  const pageTitle = group.title + (isMain ? '' : ' (' + song.arrangementLabel + ')') + ' chords for ukulele and guitar | ChordMusic Songbook';
  fs.writeFileSync(path.join(dir, 'index.html'), page(pageTitle, main, '../../',
    { path: 'songs/' + song.id + '/', description, type: 'music.song', ogTitle: group.title + ' chords', jsonLd }));
  return entry;
}

// The opening lines of the song's Wikipedia article (CC BY-SA 4.0, credited and linked), then the link.
// The extract is not public domain: the page says where it comes from and under which licence.
const EXTRACT_LIMIT = 320;
function aboutSong(song) {
  const found = wikipediaFor(song);
  if (!found) return '';
  const extract = typeof found.extract === 'string' ? found.extract.replace(/\s+/g, ' ').trim() : '';
  if (extract.length > EXTRACT_LIMIT) throw new Error((song.songId || song.id) + ': the Wikipedia extract is longer than ' + EXTRACT_LIMIT + ' characters.');
  return '<section class="about-song"><h2>About this song</h2>'
    + (extract ? '<blockquote cite="' + esc(found.url) + '"><p>' + esc(extract) + '</p></blockquote>' : '')
    + '<p class="muted">' + (extract ? 'From the opening of ' : 'Read about it in ') + '<a href="' + esc(found.url) + '">' + esc(found.title) + '</a> on Wikipedia'
    + (extract ? '. Wikipedia text is available under <a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a>' : '')
    + '. Wikipedia is written by volunteers and is not part of this public-domain songbook.</p></section>';
}

function build(output = path.join(root, 'dist'), songRoot = path.join(root, 'songs')) {
  const app = appModules();
  const groups = groupSongs(songRoot);
  if (!groups.length) throw new Error('The catalogue must have songs.');
  fs.mkdirSync(output, { recursive: true });
  const works = groups.map((group) => {
    const { id, title, by, alternateTitles } = group;
    const arrangements = group.arrangements.map((song) => publishSong(song, group, app, output));
    return { id, title, by, alternateTitles, page: arrangements[0].page, chordLevel: arrangements[0].chordLevel, arrangements };
  });
  const entries = works.flatMap((work) => work.arrangements);
  const items = works.map((work) => '<li data-song="' + esc([work.title, work.by, ...work.alternateTitles].join(' ')) + '"><div class="row">'
    + '<a class="song-title" href="' + work.page + '">' + esc(work.title) + '</a><span>'
    + (work.arrangements.length > 1 ? work.arrangements.length + ' arrangements' : esc(work.by))
    + ' · ' + esc(LEVEL_LABELS[work.chordLevel]) + '</span></div></li>').join('\n');
  const main = '<h1>Public-domain songs</h1><p class="lead">Browse chord sheets for guitar and ukulele. Read them online or download them in ChordPro or ChordMusic format.</p>'
    + '<aside class="app-pitch"><p><strong>Every song here plays in ChordMusic</strong>, the free, open-source app for ukulele and guitar: '
    + 'it plays the chords with the strum and tempo and helps you practise. <a href="' + CHORDMUSIC_HOME + '">Get ChordMusic</a> or '
    + '<a href="' + CHORDMUSIC_APP + '">try it in your browser</a>.</p></aside>'
    + '<p class="muted">A song is here only when it is out of copyright in the UK, where the songbook is made, and in the US, where it is hosted. '
    + 'If you think a song shouldn\'t be here, <a href="https://github.com/markbeachill/chordmusic-songs/issues">tell us on GitHub</a> and it will be taken down.</p>'
    + '<label for="filter">Find a song</label><input id="filter" type="search" placeholder="Song title or writer">'
    + '<p id="count" class="muted" aria-live="polite">' + works.length + ' songs</p><ul class="catalogue">' + items + '</ul>';
  fs.writeFileSync(path.join(output, 'index.html'), page('Free public-domain chord sheets for ukulele and guitar | ChordMusic Songbook', main, '', {
    path: '', description: works.length + ' free chord sheets for ukulele and guitar: folk songs, hymns, carols, spirituals, '
      + 'sea shanties and early popular songs, all public domain. Chord diagrams, strum patterns, ChordPro and ChordMusic downloads.',
    jsonLd: { '@context': 'https://schema.org', '@type': 'WebSite', name: 'ChordMusic Songbook', url: SONGBOOK_SITE }
  }));
  fs.writeFileSync(path.join(output, '404.html'), page('Page not found | ChordMusic Songbook',
    '<h1>Page not found</h1><p>That page isn\'t in the songbook. Songs keep their addresses, so it may never have existed.</p>'
    + '<p><a href="' + SONGBOOK_SITE + '">Browse all songs</a></p>', SONGBOOK_SITE, { noindex: true }));
  // sitemap.xml lists every page; submit it in Google Search Console (robots.txt only counts at the domain root)
  const pages = ['', ...entries.map((entry) => entry.page.replace(/index\.html$/, ''))];
  fs.writeFileSync(path.join(output, 'sitemap.xml'), '<?xml version="1.0" encoding="UTF-8"?>\n'
    + '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    + pages.map((page) => '  <url><loc>' + esc(SONGBOOK_SITE + page) + '</loc></url>').join('\n') + '\n</urlset>\n');
  fs.writeFileSync(path.join(output, 'catalogue.json'), json({ version: 1, songs: entries }));
  fs.writeFileSync(path.join(output, 'catalogue-v2.json'), json({ version: 2, songs: works }));
  fs.writeFileSync(path.join(output, 'site.css'), slurp(path.join(root, 'site.css')) + '\n' + app.html.sheetCss());
  fs.copyFileSync(path.join(root, 'site.js'), path.join(output, 'site.js'));
  fs.writeFileSync(path.join(output, '.nojekyll'), '');
  return entries;
}

if (require.main === module) console.log('Published ' + build().length + ' songs to dist/.');
module.exports = { build, appModules, appFolder, chordLevel, sheetWithVerses, readSong, validId, publicNotes, publishSong };
