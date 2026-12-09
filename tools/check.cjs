#!/usr/bin/env node
// Data checks the build doesn't make, for pull requests and a weekly link check.
//
//   node tools/check.cjs            the songbook's data hangs together (no network)
//   node tools/check.cjs --online   also open every source and Wikipedia link (weekly on GitHub)
//
// Problems stop the check (exit 1). Warnings are printed (as GitHub annotations in Actions) and
// don't: a new song has no Wikipedia entry until the weekly lookup on Mark's PC has run, say.
const fs = require('node:fs');
const path = require('node:path');

const root = path.join(__dirname, '..');
const read = (file) => JSON.parse(fs.readFileSync(path.join(root, file), 'utf8'));
const inActions = Boolean(process.env.GITHUB_ACTIONS);
const problems = [];
const warnings = [];
const problem = (text) => problems.push(text);
const warn = (text) => warnings.push(text);

function songs() {
  const out = [];
  for (const entry of fs.readdirSync(path.join(root, 'songs'), { withFileTypes: true })) {
    if (!entry.isDirectory()) continue;
    const meta = JSON.parse(fs.readFileSync(path.join(root, 'songs', entry.name, 'song.json'), 'utf8'));
    out.push({ id: entry.name, songId: meta.songId || entry.name, meta });
  }
  return out;
}

function offline() {
  const all = songs();
  const songIds = new Set(all.map((song) => song.songId));
  // Strummer charts are the main arrangement of their song
  for (const song of all) {
    if (song.meta.arrangementLabel === 'Strummer' && song.meta.main !== true) problem(song.id + ': a Strummer arrangement should have "main": true.');
    if (song.meta.arrangementLabel === 'Strummer' && song.songId === song.id) problem(song.id + ': a Strummer arrangement needs the songId of the song it arranges.');
  }
  // Two songs with the same title are one song with two arrangements
  const byTitle = new Map();
  for (const song of all) {
    const key = song.meta.title.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase().replace(/[^a-z0-9]/g, '');
    if (byTitle.has(key) && byTitle.get(key) !== song.songId) problem(song.id + ': same title as ' + byTitle.get(key) + '; give it that songId.');
    else byTitle.set(key, song.songId);
  }
  // Held back for copyright: never published
  for (const held of read('data/held-back.json').songs) {
    if (all.some((song) => song.id === held.id || song.songId === held.id)) problem(held.id + ' is in data/held-back.json but also in songs/.');
  }
  // Wikipedia: one record a song, none for songs that are gone
  const wikipedia = read('data/wikipedia.json');
  for (const id of songIds) if (!wikipedia[id]) warn(id + ': no Wikipedia record yet (the weekly lookup adds it).');
  for (const [id, entry] of Object.entries(wikipedia)) {
    if (!songIds.has(id)) problem('data/wikipedia.json: ' + id + ' is not a song.');
    if (entry.status === 'matched' && !entry.extract) warn(id + ': no Wikipedia extract yet (the weekly lookup adds it).');
  }
  // Collections: every song in one, no song that isn't there
  const collections = read('data/collections.json').collections;
  const collected = new Set(collections.flatMap((c) => c.songs));
  for (const id of collected) if (!songIds.has(id)) problem('data/collections.json lists ' + id + ', which is not a song.');
  for (const id of songIds) if (!collected.has(id)) warn(id + ': not in any collection (data/collections.json).');
  // Strummer verses: each file belongs to a Strummer arrangement
  const versesDir = path.join(root, 'strummer-verses');
  for (const file of fs.existsSync(versesDir) ? fs.readdirSync(versesDir) : []) {
    const id = file.replace(/\.json$/, '');
    if (!all.some((song) => song.id === id || song.id === id + '-strummer' || song.songId === id)) problem('strummer-verses/' + file + ' has no song.');
  }
  return all;
}

async function online(all) {
  const urls = new Map();
  const add = (url, where) => { if (!urls.has(url)) urls.set(url, where); };
  for (const song of all) for (const link of song.meta.links || []) add(link.url, song.id);
  for (const [id, entry] of Object.entries(read('data/wikipedia.json'))) if (entry.status === 'matched') add(entry.url, id);
  const list = [...urls];
  console.log('Opening ' + list.length + ' links…');
  let next = 0;
  const failed = [];
  const worker = async () => {
    while (next < list.length) {
      const [url, where] = list[next++];
      let status = 0;
      for (let attempt = 0; attempt < 3 && !(status >= 200 && status < 400); attempt += 1) {
        try {
          const response = await fetch(url, { method: 'GET', redirect: 'follow', headers: { 'User-Agent': 'ChordMusicSongbook-link-check/1.0' }, signal: AbortSignal.timeout(30000) });
          status = response.status;
          await response.body?.cancel();
        } catch { status = 0; }
        if (status === 429 || status >= 500 || status === 0) await new Promise((r) => setTimeout(r, 3000 * (attempt + 1)));
      }
      if (status === 404 || status === 410) problem(where + ': ' + url + ' is gone (' + status + ').');
      else if (!(status >= 200 && status < 400)) failed.push(where + ': ' + url + ' answered ' + (status || 'nothing'));
    }
  };
  await Promise.all(Array.from({ length: 6 }, worker));
  // A site that is down or refuses robots for a day isn't the songbook's fault: warn
  for (const line of failed) warn(line);
}

(async () => {
  const all = offline();
  if (process.argv.includes('--online')) await online(all);
  for (const line of warnings) console.log(inActions ? '::warning::' + line : 'Warning: ' + line);
  for (const line of problems) console.log(inActions ? '::error::' + line : 'Problem: ' + line);
  console.log(all.length + ' arrangements checked: ' + problems.length + ' problems, ' + warnings.length + ' warnings.');
  process.exit(problems.length ? 1 : 0);
})();
