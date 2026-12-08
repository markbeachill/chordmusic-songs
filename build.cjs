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
  }).sort((a, b) => a.title.localeCompare(b.title, 'en') || a.id.localeCompare(b.id, 'en'));
}

function page(title, main, prefix = '') {
  return '<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
    + '<title>' + esc(title) + '</title><link rel="stylesheet" href="' + prefix + 'site.css"><script src="' + prefix + 'site.js" defer></script></head>'
    + '<body><header><div><a href="' + prefix + 'index.html">ChordMusic Songbook</a></div></header><main>' + main
    + '</main><footer><div><a href="https://markbeachill.github.io/chordmusic/">About ChordMusic</a></div></footer></body></html>\n';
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

const CHORDMUSIC_APP = 'https://markbeachill.github.io/chordmusic/app/';
const SONGBOOK_SITE = 'https://markbeachill.github.io/chordmusic-songs/';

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
  const timing = entry.time ? '<p class="muted">Time ' + esc(entry.time) + (beatsBar ? ' (' + (/\/8$/.test(entry.time) && beatsBar % 3 === 0 && beatsBar > 3 ? beatsBar / 3 + ' beats a bar, each split in three' : beatsBar + ' beats a bar') + ')' : '')
    + (entry.tempo ? ' · Tempo ' + esc(entry.tempo) + ' bpm' + (song.tempoSuggested ? ' (suggested; adjust to taste)' : '') : '')
    + (strumLine ? ' · Strum ' + esc(strumLine[1]) : '') + '</p>' : '';
  const main = '<h1>' + esc(group.title) + '</h1><p class="lead">' + esc(song.by) + '</p>' + toMain
    + '<p class="muted">' + esc(level.label) + ': ' + chordNames.map(esc).join(', ') + '</p>' + timing + versions + '<p class="actions">'
    + '<a href="' + CHORDMUSIC_APP + '#import=' + SONGBOOK_SITE + 'songs/' + song.id + '/' + song.id + '.zip">Play in ChordMusic</a>'
    + '<a href="' + song.id + '.zip" download>Download for ChordMusic</a><a href="' + song.id + '.chordpro" download>Download ChordPro</a></p>'
    + '<p class="muted">' + 'Play in ChordMusic opens the web player with this song (needs ChordMusic 5.18 or later on the website). In the apps, choose New song, then Add from the Songbook (5.19 and later), or download the ZIP and choose Import songs. The beats, strum and tempo are in the chart.</p>'
    + '<section><div class="sheet-head"><h2>Chord sheet</h2>'
    + '<button type="button" class="copy" data-copy="sheet-text">Copy chord sheet</button><span class="copied" role="status"></span></div>'
    + verseNote + '<div class="sheet">' + app.html(sheetIr, { diagrams: { enable: false } }) + '</div>' + copyText + '</section>'
    + diagrams(chordNames, app) + chordProSection + conversion
    + '<section class="credit"><h2>Sources and credits</h2>' + aboutSong(song) + '<p>' + esc(song.credit) + '</p><p>'
    + esc(song.arrangement) + '</p><ul>' + src + '</ul></section>' + data;
  fs.writeFileSync(path.join(dir, 'index.html'), page(song.title + ' | ChordMusic Songbook', main, '../../'));
  return entry;
}

function aboutSong(song) {
  const found = wikipediaFor(song);
  return found ? '<p class="about-song">About this song: <a href="' + esc(found.url) + '">' + esc(found.title) + ' on Wikipedia</a> (Wikipedia is written by volunteers and is not part of this songbook).</p>' : '';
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
    + '<p class="muted">A song is here only when it is out of copyright in the UK, where the songbook is made, and in the US, where it is hosted. '
    + 'If you think a song shouldn\'t be here, <a href="https://github.com/markbeachill/chordmusic-songs/issues">tell us on GitHub</a> and it will be taken down.</p>'
    + '<label for="filter">Find a song</label><input id="filter" type="search" placeholder="Song title or writer">'
    + '<p id="count" class="muted" aria-live="polite">' + works.length + ' songs</p><ul class="catalogue">' + items + '</ul>';
  fs.writeFileSync(path.join(output, 'index.html'), page('Public-domain songs | ChordMusic Songbook', main));
  fs.writeFileSync(path.join(output, 'catalogue.json'), json({ version: 1, songs: entries }));
  fs.writeFileSync(path.join(output, 'catalogue-v2.json'), json({ version: 2, songs: works }));
  fs.writeFileSync(path.join(output, 'site.css'), slurp(path.join(root, 'site.css')) + '\n' + app.html.sheetCss());
  fs.copyFileSync(path.join(root, 'site.js'), path.join(output, 'site.js'));
  fs.writeFileSync(path.join(output, '.nojekyll'), '');
  return entries;
}

if (require.main === module) console.log('Published ' + build().length + ' songs to dist/.');
module.exports = { build, appModules, appFolder, chordLevel, sheetWithVerses, readSong, validId, publicNotes, publishSong };
