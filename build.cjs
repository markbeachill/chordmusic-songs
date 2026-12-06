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

function appModules() {
  const app = path.resolve(process.env.CHORDMUSIC_SOURCE || path.join(root, 'chordmusic-app'));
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
    zip: fromApp('zip.js'),
    ini: require(require.resolve('ini', { paths: [app] }))
  };
}

function readSongs(songRoot) {
  const readSong = (entry) => {
    const id = entry.name;
    const folder = path.join(songRoot, id);
    const meta = JSON.parse(slurp(path.join(folder, 'song.json')));
    if (!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(id)) throw new Error(id + ': invalid song ID.');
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
    const revision = crypto.createHash('sha256').update(json({ meta, text, notes, plan })).digest('hex').slice(0, 16);
    return { ...meta, id, text, notes, plan, revision };
  };
  const songs = fs.readdirSync(songRoot, { withFileTypes: true }).filter((entry) => entry.isDirectory()).map(readSong);
  const titles = new Set(songs.map(({ title }) => title.toLowerCase()));
  if (!songs.length || titles.size !== songs.length) throw new Error('The catalogue must have songs with unique titles.');
  return songs.sort((a, b) => a.title.localeCompare(b.title, 'en'));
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

function publishSong(song, app, output) {
  const dir = path.join(output, 'songs', song.id);
  fs.mkdirSync(dir, { recursive: true });
  const ir = app.parse(song.text, { useDelimiters: true, rhythmEnabled: true, tablatureEnabled: true });
  const header = app.header.readSongHeader(song.text);
  const { slots } = app.schedule.songSlots(ir, { beatsPerBar: header.beats || song.settings.song.beats_per_bar || 4 });
  const chordNames = [...new Set(slots.filter((slot) => slot.chord && !slot.rest).map((slot) => slot.chord))];
  if (!chordNames.length) throw new Error(song.id + ': no playable chords.');
  const sourceNames = song.links.map(({ label, url }) => label + ' | ' + url);
  const fullNotes = [song.title, '', song.by, song.credit, song.arrangement, '', ...sourceNames, '', song.notes].join('\n').trim() + '\n';
  const sourceComments = ['Credits: ' + song.by, song.credit, song.arrangement, ...sourceNames]
    .flatMap((line) => line.split(/\r?\n/)).map((line) => '# ' + line).join('\n') + '\n';
  fs.writeFileSync(path.join(dir, song.id + '.chordpro'), sourceComments + app.chordPro.ukemusicToChordPro(ir, {
    title: song.title, composer: song.by, arranger: song.sourceFile ? 'David Berger and Chuck Israels' : 'ChordMusic',
    tempo: header.tempo || song.settings.song.tempo, time: header.time, key: song.settings.song.key === 'auto' ? '' : song.settings.song.key
  }));
  const files = [
    { name: song.title + '-song.txt', data: song.text },
    { name: 'notes.txt', data: fullNotes },
    { name: 'song.ini', data: app.ini.stringify(song.settings) },
    { name: 'links.txt', data: sourceNames.join('\n') + '\n' }
  ];
  if (song.plan) files.push({ name: 'learn/practice-plan.txt', data: song.plan });
  const date = new Date(2026, 0, 1);
  fs.writeFileSync(path.join(dir, song.id + '.zip'), app.zip.writeZip(files.map((file) => ({ ...file, name: song.title + '/' + file.name })), { date }));
  const src = song.links.map(({ label, url }) => '<li><a href="' + esc(url) + '">' + esc(label) + '</a></li>').join('');
  const main = '<h1>' + esc(song.title) + '</h1><p class="lead">' + esc(song.by) + '</p><p class="actions">'
    + '<a href="' + song.id + '.chordpro" download>Download ChordPro</a><a href="' + song.id + '.zip" download>Download ChordMusic</a></p>'
    + '<p class="muted">Use Import songs in ChordMusic to open the ZIP.</p><section><h2>Chord sheet</h2><div class="sheet">'
    + app.html(ir, { diagrams: { enable: false } }) + '</div></section>'
    + diagrams(chordNames, app) + '<section class="credit"><h2>Sources and credits</h2><p>' + esc(song.credit) + '</p><p>'
    + esc(song.arrangement) + '</p><ul>' + src + '</ul></section>';
  fs.writeFileSync(path.join(dir, 'index.html'), page(song.title + ' | ChordMusic Songbook', main, '../../'));
  const base = 'songs/' + song.id + '/';
  return {
    id: song.id, title: song.title, by: song.by, revision: song.revision,
    page: base + 'index.html', chordPro: base + song.id + '.chordpro', chordMusic: base + song.id + '.zip',
    source: { credit: song.credit, arrangement: song.arrangement, links: song.links, ...(song.sourceFile ? { file: song.sourceFile } : {}) }
  };
}

function build(output = path.join(root, 'dist')) {
  const app = appModules();
  const songs = readSongs(path.join(root, 'songs'));
  fs.mkdirSync(output, { recursive: true });
  const entries = songs.map((song) => publishSong(song, app, output));
  const items = entries.map((entry) => '<li data-song="' + esc((entry.title + ' ' + entry.by).toLowerCase()) + '"><div class="row">'
    + '<a class="song-title" href="' + entry.page + '">' + esc(entry.title) + '</a><span>' + esc(entry.by) + '</span></div></li>').join('\n');
  const main = '<h1>Public-domain songs</h1><p class="lead">Browse chord sheets for guitar and ukulele. Read them online or download them in ChordPro or ChordMusic format.</p>'
    + '<label for="filter">Find a song</label><input id="filter" type="search" placeholder="Song title or writer">'
    + '<p id="count" class="muted" aria-live="polite">' + entries.length + ' songs</p><ul class="catalogue">' + items + '</ul>';
  fs.writeFileSync(path.join(output, 'index.html'), page('Public-domain songs | ChordMusic Songbook', main));
  fs.writeFileSync(path.join(output, 'catalogue.json'), json({ version: 1, songs: entries }));
  fs.writeFileSync(path.join(output, 'site.css'), slurp(path.join(root, 'site.css')) + '\n' + app.html.sheetCss());
  fs.copyFileSync(path.join(root, 'site.js'), path.join(output, 'site.js'));
  fs.writeFileSync(path.join(output, '.nojekyll'), '');
  return entries;
}

if (require.main === module) console.log('Published ' + build().length + ' songs to dist/.');
module.exports = { build, appModules };
