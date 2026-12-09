const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { build, appModules, readSong } = require('../build.cjs');
const { prepareUpdate } = require('../tools/update-song.cjs');

test('every download carries the chart and credits and each page and catalogue link exists', (t) => {
  const out = fs.mkdtempSync(path.join(os.tmpdir(), 'chordmusic-songbook-'));
  t.after(() => fs.rmSync(out, { recursive: true, force: true }));
  const songs = build(out);
  const { zip } = appModules();
  const catalogue = JSON.parse(fs.readFileSync(path.join(out, 'catalogue.json'), 'utf8'));
  const css = fs.readFileSync(path.join(out, 'site.css'), 'utf8');
  const diagramStyles = css.match(/\.diagram-grid\s*\{([^}]+)\}/)[1];
  assert.deepEqual(catalogue.songs, songs);
  assert.ok(songs.length >= 20);
  assert.ok(new Set(songs.map(({ revision }) => revision)).size === songs.length);
  for (const song of songs) {
    const read = (name) => fs.readFileSync(path.join(out, name), 'utf8');
    const page = read(song.page);
    for (const id of ['soprano', 'baritone', 'guitar']) assert.ok(page.includes('data-instrument="' + id + '"'));
    const diagram = page.match(/<div class="chord-diagram"[^>]*>(<svg[^]*?<\/svg>)/);
    assert.ok(diagram, song.title + ' has a chord diagram');
    const diagramVariables = new Set([...diagram[1].matchAll(/var\((--[\w-]+)\)/g)].map(([, name]) => name));
    for (const name of diagramVariables) assert.ok(diagramStyles.includes(name + ':'), 'Missing diagram style ' + name);
    assert.match(page, /Sources and credits/);
    const portable = read(song.chordPro);
    assert.match(portable, /\{title:/);
    assert.ok(portable.includes(song.source.links[0].url));
    const native = zip.readZip(fs.readFileSync(path.join(out, song.chordMusic)));
    const byName = Object.fromEntries(native.map(({ name, data }) => [name.replace(/^[^/]+\//, ''), data.toString()]));
    assert.ok(byName['notes.txt'].includes(song.source.arrangement));
    assert.ok(byName['links.txt'].includes(song.source.links[0].url));
    assert.match(byName['song.ini'], /licence\s*=\s*public-domain/);
    const chartFiles = Object.keys(byName).filter((name) => name.endsWith('-song.txt'));
    assert.equal(chartFiles.length, 1);
    assert.equal(byName[chartFiles[0]], fs.readFileSync(path.join(__dirname, '..', 'songs', song.id, 'chart.txt'), 'utf8').replace(/\r\n/g, '\n'));
    assert.deepEqual(JSON.parse(byName['.songbook.json']), {
      version: 1, songId: song.songId, arrangementId: song.id, revision: song.revision
    });
    const data = JSON.parse(page.match(/id="song-data">([^]*?)<\/script>/)[1]);
    assert.equal(data.revision, song.revision);
    assert.equal(data.chordMusic, song.chordMusic);
  }
});

test('one search entry links to separate arrangements, and a native edit keeps the source credits', (t) => {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'songbook-roundtrip-'));
  t.after(() => fs.rmSync(temp, { recursive: true, force: true }));
  const root = path.join(temp, 'songs');
  const out = path.join(temp, 'site');
  const id = 'amazing-grace';
  const other = 'amazing-grace-second';
  for (const arrangement of [id, other]) {
    fs.cpSync(path.join(__dirname, '..', 'songs', id), path.join(root, arrangement), { recursive: true });
  }
  const file = path.join(root, other, 'song.json');
  const meta = JSON.parse(fs.readFileSync(file));
  meta.songId = id;
  meta.arrangementLabel = 'Second edition';
  meta.alternateTitles = ['New Britain'];
  fs.writeFileSync(file, JSON.stringify(meta));
  fs.writeFileSync(path.join(root, other, 'extra-verses.json'), JSON.stringify({
    version: 1, book: 'https://doi.org/10.32881/book2', verses: [{ number: 2, lines: ['A made-up line.'], pdfPage: 66 }]
  }));
  const entries = build(out, root);
  const catalogue = JSON.parse(fs.readFileSync(path.join(out, 'catalogue-v2.json')));
  assert.equal(catalogue.version, 2);
  assert.equal(catalogue.songs.length, 1);
  assert.deepEqual(catalogue.songs[0].arrangements.map((entry) => entry.id), [id, other]);
  assert.match(fs.readFileSync(path.join(out, 'index.html'), 'utf8'), /New Britain[^>]*">.*2 arrangements/);
  assert.match(fs.readFileSync(path.join(out, entries[0].page), 'utf8'), /\.\.\/amazing-grace-second\/index\.html/);
  const versePage = fs.readFileSync(path.join(out, entries[1].page), 'utf8');
  // The extra verse is part of the chord sheet on screen, and of the text the Copy button copies
  const sheet = versePage.match(/<div class="sheet">([^]*?)<\/div><script type="text\/plain" id="sheet-text">([^]*?)<\/script>/);
  assert.ok(sheet, 'the sheet and its copy text');
  assert.match(sheet[1], /Verse 2[^]*A&nbsp;made-up&nbsp;line\./);
  assert.match(sheet[2], /\[\[Verse 2\]\]\nA made-up line\.\n--END MUSIC--/);
  assert.match(versePage, /<button type="button" class="copy" data-copy="sheet-text">Copy chord sheet<\/button>/);
  assert.doesNotMatch(versePage, /<h2>Additional verses<\/h2>/);
  const portable = fs.readFileSync(path.join(out, entries[1].chordPro), 'utf8');
  assert.match(portable, /^\{start_of_verse: Verse 2\}\nA made-up line\.\n\{end_of_verse\}$/m);
  assert.doesNotMatch(portable, /^# A made-up line\.$/m);
  const app = appModules();
  assert.match(app.chordPro.chordProToUkemusic(portable).text, /\[\[Verse 2\]\]\nA made-up line\./);
  const source = path.join(out, entries[1].chordMusic);
  assert.equal(prepareUpdate(source, { includeNotes: true }, root, app).changes.length, 0);
  const zipFiles = app.zip.readZip(fs.readFileSync(source));
  assert.ok(zipFiles.some(({ name }) => name.endsWith('Amazing Grace (Second edition)-song.txt')));
  assert.ok(zipFiles.some(({ name, data }) => name.endsWith('/notes.txt') && data.toString().includes('A made-up line.')));
  for (const entry of zipFiles) {
    if (entry.name.endsWith('-song.txt')) entry.data = entry.data.toString().replace('{tempo: 84}', '{tempo: 90}');
    if (entry.name.endsWith('song.ini')) {
      const settings = app.ini.parse(entry.data.toString());
      settings.song.key = 'D';
      settings.song.licence = 'personal';
      entry.data = app.ini.stringify(settings);
    }
    if (entry.name.endsWith('notes.txt')) entry.data = entry.data.toString() + '\nEdited notes.\n';
  }
  const edit = path.join(temp, 'edit.zip');
  fs.writeFileSync(edit, app.zip.writeZip(zipFiles));
  const update = prepareUpdate(edit, {}, root, app);
  assert.equal(update.id, other);
  assert.match(update.text, /tempo: 90/);
  assert.equal(update.meta.settings.song.key, 'D');
  assert.equal(update.meta.settings.song.licence, 'public-domain');
  assert.deepEqual(update.meta.links, meta.links);
  assert.equal(update.meta.credit, meta.credit);
  assert.deepEqual(update.changes.map((change) => change.name), ['chart.txt', 'song.json']);
  assert.match(prepareUpdate(edit, { includeNotes: true }, root, app).notes, /Edited notes/);
  assert.throws(() => prepareUpdate(edit, { arrangement: id }, root, app), /different arrangement/);
  fs.writeFileSync(path.join(root, other, 'notes.txt'), 'Newer notes.');
  assert.throws(() => prepareUpdate(edit, {}, root, app), /has changed/);

  const oldExport = path.join(temp, 'older.zip');
  fs.writeFileSync(oldExport, app.zip.writeZip(zipFiles.filter(({ name }) => !name.endsWith('.songbook.json'))));
  assert.throws(() => prepareUpdate(oldExport, {}, root, app), /--arrangement/);
  const latest = readSong(root, other).revision;
  assert.equal(prepareUpdate(oldExport, { arrangement: other, baseRevision: latest }, root, app).id, other);
});

test('chord levels tell easy songs from jazz harmony', () => {
  const { chordLevel } = require('../build.cjs');
  assert.equal(chordLevel(['C', 'F', 'G7', 'Am', 'D/F#']).id, 'easy');
  assert.equal(chordLevel(['C', 'F', 'G7', 'Fmaj7', 'Csus4']).id, 'some');
  assert.equal(chordLevel(['Cm', 'Gb7', 'Fm7b5', 'Bb7b9', 'Edim7']).id, 'jazz');
});

test('a chart ChordMusic warns about stops the build', (t) => {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'songbook-warning-'));
  t.after(() => fs.rmSync(temp, { recursive: true, force: true }));
  const root = path.join(temp, 'songs');
  fs.cpSync(path.join(__dirname, '..', 'songs', 'amazing-grace'), path.join(root, 'amazing-grace'), { recursive: true });
  const chart = path.join(root, 'amazing-grace', 'chart.txt');
  fs.writeFileSync(chart, fs.readFileSync(chart, 'utf8').replace('--END MUSIC--', '[G:0]oops\n--END MUSIC--'));
  assert.throws(() => build(path.join(temp, 'site'), root), /amazing-grace: ChordMusic reports .*\[G:0\]/);
});

test('an arrangement marked main is the one the song list and catalogue open', (t) => {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'songbook-main-'));
  t.after(() => fs.rmSync(temp, { recursive: true, force: true }));
  const root = path.join(temp, 'songs');
  const out = path.join(temp, 'site');
  const id = 'amazing-grace';
  const easy = 'amazing-grace-strummer';
  for (const arrangement of [id, easy]) {
    fs.cpSync(path.join(__dirname, '..', 'songs', id), path.join(root, arrangement), { recursive: true });
  }
  const file = path.join(root, easy, 'song.json');
  const meta = JSON.parse(fs.readFileSync(file));
  Object.assign(meta, { songId: id, arrangementLabel: 'Strummer', main: true });
  fs.writeFileSync(file, JSON.stringify(meta));
  build(out, root);
  const catalogue = JSON.parse(fs.readFileSync(path.join(out, 'catalogue-v2.json')));
  assert.equal(catalogue.songs[0].id, id);
  assert.equal(catalogue.songs[0].page, 'songs/' + easy + '/index.html');
  assert.deepEqual(catalogue.songs[0].arrangements.map((entry) => entry.id), [easy, id]);
  assert.match(fs.readFileSync(path.join(out, 'index.html'), 'utf8'), /href="songs\/amazing-grace-strummer\/index\.html"/);
  const original = fs.readFileSync(path.join(out, 'songs', id, 'index.html'), 'utf8');
  assert.match(original, /start with the <a href="\.\.\/amazing-grace-strummer\/index\.html">Strummer arrangement<\/a>/);
  assert.match(original, /Arrangement: <a href="\.\.\/amazing-grace-strummer\/index\.html">Strummer<\/a>/);
  assert.doesNotMatch(fs.readFileSync(path.join(out, 'songs', easy, 'index.html'), 'utf8'), /start with the/);
  meta.main = 'yes';
  fs.writeFileSync(file, JSON.stringify(meta));
  assert.throws(() => build(path.join(temp, 'again'), root), /main must be true or false/);
});

test('the chord sheet on screen shows plain chord names, the Copy text keeps the counts', () => {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'songbook-sheet-'));
  const out = path.join(temp, 'site');
  build(out, path.join(__dirname, '..', 'songs'));
  const page = fs.readFileSync(path.join(out, 'songs', 'on-top-of-old-smoky-strummer', 'index.html'), 'utf8');
  const shown = page.slice(page.indexOf('<div class="sheet">'), page.indexOf('id="sheet-text"'));
  assert.doesNotMatch(shown, /class="chord">[^<]*(×|:\d)/);
  assert.match(page, /\[Fx4\]/);
});

test('a song page shows the ChordPro text, links to ChordMusic and ends with the credits', () => {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'songbook-page-'));
  const out = path.join(temp, 'site');
  build(out, path.join(__dirname, '..', 'songs'));
  const page = fs.readFileSync(path.join(out, 'songs', 'on-top-of-old-smoky-strummer', 'index.html'), 'utf8');
  assert.match(page, /<details class="chordpro">[\s\S]*\{title: On Top of Old Smoky\}/);
  assert.match(page, /id="chordpro-text"/);
  assert.match(page, /href="https:\/\/markbeachill\.github\.io\/chordmusic\/app\/\?edition=guitar#import=https:\/\/markbeachill\.github\.io\/chordmusic-songs\/songs\/on-top-of-old-smoky-strummer\/on-top-of-old-smoky-strummer\.zip">Play in ChordMusic/);
  assert.ok(page.indexOf('class="credit"') > page.indexOf('<details class="chordpro">'));
});

test('a Strummer page shows time, tempo (marked as suggested) and strum', () => {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'songbook-timing-'));
  const out = path.join(temp, 'site');
  build(out, path.join(__dirname, '..', 'songs'));
  const page = fs.readFileSync(path.join(out, 'songs', 'on-top-of-old-smoky-strummer', 'index.html'), 'utf8');
  assert.match(page, /Time 3\/4 \(3 beats a bar\) · 88 bpm \(suggested\) · Strum D-DUDU · Easy chords/);
});

test('wikipedia.json links only matched English Wikipedia articles and the page shows them', (t) => {
  const store = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'data', 'wikipedia.json'), 'utf8'));
  for (const [id, entry] of Object.entries(store)) {
    assert.ok(['matched', 'review', 'none'].includes(entry.status), id);
    if (entry.status === 'matched') assert.match(entry.url, /^https:\/\/en\.wikipedia\.org\/wiki\/[^\s"<>]+$/, id);
  }
  const out = fs.mkdtempSync(path.join(os.tmpdir(), 'chordmusic-songbook-'));
  t.after(() => fs.rmSync(out, { recursive: true, force: true }));
  build(out);
  for (const [id, entry] of Object.entries(store).filter(([, e]) => e.status === 'matched')) {
    const pageFile = path.join(out, 'songs', id, 'index.html');
    // The page escapes the address for HTML (an apostrophe becomes &#39;)
    if (fs.existsSync(pageFile)) assert.ok(fs.readFileSync(pageFile, 'utf8').includes(entry.url.replace(/'/g, '&#39;')), id);
    if (fs.existsSync(pageFile) && entry.extract) assert.ok(fs.readFileSync(pageFile, 'utf8').includes('CC BY-SA 4.0'), id);
  }
});

test('pages carry search and preview tags, and the build writes a sitemap and a 404 page', () => {
  const out = fs.mkdtempSync(path.join(os.tmpdir(), 'songbook-seo-'));
  build(out, path.join(__dirname, '..', 'songs'));
  const song = fs.readFileSync(path.join(out, 'songs', 'oh-my-darling-clementine-strummer', 'index.html'), 'utf8');
  assert.match(song, /<meta name="description" content="Oh My Darling Clementine chords for ukulele and guitar/);
  assert.match(song, /<link rel="canonical" href="https:\/\/markbeachill\.github\.io\/chordmusic-songs\/songs\/oh-my-darling-clementine-strummer\/">/);
  assert.match(song, /<meta property="og:title"/);
  assert.match(song, /"@type":"MusicComposition"/);
  assert.match(song, /class="app-pitch"/);
  assert.match(song, /data-print/);
  const sitemap = fs.readFileSync(path.join(out, 'sitemap.xml'), 'utf8');
  assert.match(sitemap, /<loc>https:\/\/markbeachill\.github\.io\/chordmusic-songs\/songs\/oh-my-darling-clementine-strummer\/<\/loc>/);
  assert.ok(fs.existsSync(path.join(out, '404.html')));
  const index = fs.readFileSync(path.join(out, 'index.html'), 'utf8');
  // "The First Noel" sorts under F, before "The Flying Trapeze" and well before "This Old Man"
  assert.ok(index.indexOf('>The First Noel<') < index.indexOf('>The Flying Trapeze<'));
  assert.ok(index.indexOf('>The Flying Trapeze<') < index.indexOf('>Frere Jacques<'));
});

test('a title with a capital after an apostrophe, or a long arrangement label, stops the build', () => {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'songbook-title-'));
  const songs = path.join(temp, 'songs');
  fs.cpSync(path.join(__dirname, '..', 'songs', 'amazing-grace'), path.join(songs, 'amazing-grace'), { recursive: true });
  const file = path.join(songs, 'amazing-grace', 'song.json');
  const meta = JSON.parse(fs.readFileSync(file, 'utf8'));
  fs.writeFileSync(file, JSON.stringify({ ...meta, title: 'Ain’T It Grand' }));
  assert.throws(() => build(path.join(temp, 'site'), songs), /apostrophe/);
  fs.writeFileSync(file, JSON.stringify({ ...meta, arrangementLabel: 'A very long label that reads like a whole credit line' }));
  assert.throws(() => build(path.join(temp, 'site'), songs), /arrangementLabel/);
});

test('collections: pages, a ZIP of their songs, the beginners list, and filters on the song list', () => {
  const out = fs.mkdtempSync(path.join(os.tmpdir(), 'songbook-collections-'));
  build(out, path.join(__dirname, '..', 'songs'));
  const catalogue = JSON.parse(fs.readFileSync(path.join(out, 'catalogue-v2.json'), 'utf8'));
  const christmas = catalogue.collections.find((c) => c.id === 'christmas');
  assert.ok(christmas && fs.existsSync(path.join(out, christmas.page)) && fs.existsSync(path.join(out, christmas.chordMusic)));
  assert.ok(catalogue.songs.find((s) => s.id === 'silent-night').collections.includes('christmas'));
  const beginners = catalogue.songs.filter((s) => s.collections.includes('beginners'));
  assert.ok(beginners.length >= 10);
  for (const song of beginners) {
    const main = song.arrangements[0];
    assert.ok(main.chordLevel === 'easy' && main.chords.length <= 4 && main.tempo && main.strum, song.id);
  }
  const index = fs.readFileSync(path.join(out, 'index.html'), 'utf8');
  for (const id of ['collection', 'beats', 'easy', 'strum']) assert.match(index, new RegExp('id="' + id + '"'));
  assert.match(index, /data-collections="[^"]*christmas/);
});

test('song pages carry the key, the transpose and Hear it tools, and the chord shapes for every key', () => {
  const out = fs.mkdtempSync(path.join(os.tmpdir(), 'songbook-tools-'));
  build(out, path.join(__dirname, '..', 'songs'));
  const page = fs.readFileSync(path.join(out, 'songs', 'oh-my-darling-clementine-strummer', 'index.html'), 'utf8');
  assert.match(page, /<p class="facts timing">Key F · /);
  assert.match(page, /class="tools" hidden data-key="F"/);
  const play = JSON.parse(/<script type="application\/json" id="play-data">(.*?)<\/script>/.exec(page)[1]);
  assert.equal(play.tempo, 108);
  assert.equal(play.beats, 3);
  assert.ok(play.runs.some(([chord, beats]) => chord === 'C7' && beats >= 3));
  const shapes = fs.readFileSync(path.join(out, 'shapes.js'), 'utf8');
  for (const chord of ['"F"', '"Gb"', '"G"', '"F#m"', '"Bb7"']) assert.ok(shapes.includes(chord), chord);
  assert.match(shapes, /window\.SongbookDiagram = module\.exports/);
});

test('song pages open on guitar, put the chords before the sheet and the extras after it', () => {
  const out = fs.mkdtempSync(path.join(os.tmpdir(), 'songbook-layout-'));
  build(out, path.join(__dirname, '..', 'songs'));
  const page = fs.readFileSync(path.join(out, 'songs', 'oh-my-darling-clementine-strummer', 'index.html'), 'utf8');
  assert.match(page, /<input type="radio" name="instrument" value="guitar" checked>/);
  assert.match(page, /<div class="diagram-grid" data-instrument="guitar" aria-label="Guitar \(EADGBE\)">/);
  assert.match(page, /data-instrument="soprano"[^>]* hidden>/);
  const at = (text) => { const i = page.indexOf(text); assert.ok(i >= 0, text); return i; };
  assert.ok(at('id="play-app"') < at('class="chords-section"'));
  assert.ok(at('class="chords-section"') < at('class="sheet-section"'));
  assert.ok(at('class="sheet-section"') < at('class="get"'));
  assert.ok(at('class="get"') < at('class="credit"'));
});
