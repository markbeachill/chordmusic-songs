const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { build, appModules } = require('./build.cjs');

test('every download carries the chart and credits and each page and catalogue link exists', () => {
  const out = fs.mkdtempSync(path.join(os.tmpdir(), 'chordmusic-songbook-'));
  const songs = build(out);
  const { zip } = appModules();
  const catalogue = JSON.parse(fs.readFileSync(path.join(out, 'catalogue.json'), 'utf8'));
  assert.deepEqual(catalogue.songs, songs);
  assert.ok(songs.length >= 20);
  assert.ok(new Set(songs.map(({ revision }) => revision)).size === songs.length);
  for (const song of songs) {
    const read = (name) => fs.readFileSync(path.join(out, name), 'utf8');
    const page = read(song.page);
    for (const id of ['soprano', 'baritone', 'guitar']) assert.ok(page.includes('data-instrument="' + id + '"'));
    assert.match(page, /Sources and credits/);
    const portable = read(song.chordPro);
    assert.match(portable, /\{title:/);
    assert.ok(portable.includes(song.source.links[0].url));
    const native = zip.readZip(fs.readFileSync(path.join(out, song.chordMusic)));
    const byName = Object.fromEntries(native.map(({ name, data }) => [name.replace(/^[^/]+\//, ''), data.toString()]));
    assert.ok(byName['notes.txt'].includes(song.source.arrangement));
    assert.ok(byName['links.txt'].includes(song.source.links[0].url));
    assert.match(byName['song.ini'], /licence\s*=\s*public-domain/);
    assert.equal(byName[song.title + '-song.txt'], fs.readFileSync(path.join(__dirname, 'songs', song.id, 'chart.txt'), 'utf8'));
  }
});
