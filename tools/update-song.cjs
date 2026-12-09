const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const { spawnSync } = require('node:child_process');
const { parseArgs } = require('node:util');
const { appModules, readSong, validId, publicNotes, publishSong } = require('../build.cjs');

const songRoot = path.join(__dirname, '..', 'songs');
const playbackFields = ['transpose', 'key', 'tempo', 'time', 'beats_per_bar', 'capo', 'first_note', 'instrument'];
const arrangementSections = ['playback', 'rhythm', 'diagrams', 'shapes', 'versions'];
const clean = (text) => text.replace(/^\uFEFF/, '').replace(/\r\n?/g, '\n');
const read = (file) => clean(fs.readFileSync(file, 'utf8'));
const toJSON = (value) => JSON.stringify(value, null, 2) + '\n';

function readExport(source, zip) {
  if (fs.statSync(source).isDirectory()) {
    const filenames = fs.readdirSync(source, { withFileTypes: true }).filter((file) => file.isFile());
    const charts = filenames.filter(({ name }) => /-song\.txt$/i.test(name));
    if (charts.length !== 1) throw new Error('Choose a folder containing exactly one ChordMusic song.');
    const file = (name) => {
      const match = filenames.find((item) => item.name.toLowerCase() === name);
      return match && read(path.join(source, match.name));
    };
    return { chart: file(charts[0].name.toLowerCase()), ini: file('song.ini'), notes: file('notes.txt'), identity: file('.songbook.json') };
  }
  if (!/\.(zip|ukelib)$/i.test(source)) throw new Error('Choose a native ChordMusic ZIP, library pack or song folder.');
  const entries = zip.readZip(fs.readFileSync(source));
  const charts = entries.filter(({ name }) => /-song\.txt$/i.test(name) && !/(^|\/)(\.history|__MACOSX|exports)\//i.test(name));
  if (charts.length !== 1) throw new Error('Choose an export containing exactly one ChordMusic song.');
  const folder = path.posix.dirname(charts[0].name);
  const file = (names) => {
    const matches = entries.filter(({ name }) => path.posix.dirname(name) === folder && names.includes(path.posix.basename(name).toLowerCase()));
    if (matches.length > 1) throw new Error('The export contains duplicate ' + names[0] + ' files.');
    return matches[0] && clean(matches[0].data.toString('utf8'));
  };
  return { chart: clean(charts[0].data.toString('utf8')), ini: file(['song.ini']), notes: file(['notes.txt']),
    identity: file(['.songbook.json', 'songbook.json']) };
}

function mergeSettings(current, input, ini) {
  const output = structuredClone(current);
  const incoming = ini.parse(input, { prototype: false });
  if (!incoming.song || typeof incoming.song !== 'object') throw new Error('The exported song.ini needs a [song] section.');
  for (const field of playbackFields) {
    if (!Object.hasOwn(incoming.song, field)) {
      delete output.song[field];
    } else {
      const value = incoming.song[field];
      if (!['string', 'number', 'boolean'].includes(typeof value)) throw new Error('Invalid song.ini value for ' + field);
      output.song[field] = typeof value === 'string' && /^-?\d+$/.test(value) ? Number(value) : value;
    }
  }
  for (const section of arrangementSections) {
    const fields = incoming[section];
    if (fields === undefined) {
      delete output[section];
    } else {
      if (!fields || typeof fields !== 'object' || Array.isArray(fields)) throw new Error('Invalid section in song.ini: ' + section);
      // Preserve the original JSON types when the INI contains the same value.
      output[section] = Object.fromEntries(Object.entries(fields).map(([key, value]) => {
        const old = current[section]?.[key];
        return [key, old !== undefined && String(old) === String(value) ? old : value];
      }));
    }
  }
  return output;
}

function prepareUpdate(source, options, root = songRoot, app = appModules()) {
  const exported = readExport(source, app.zip);
  const identity = exported.identity === undefined ? {} : JSON.parse(exported.identity);
  if (exported.identity !== undefined && (identity?.version !== 1 || !validId(identity.songId)
    || !validId(identity.arrangementId) || !/^[0-9a-f]{16}$/.test(identity.revision))) {
    throw new Error('The export has invalid songbook identity data.');
  }
  const id = options.arrangement || identity.arrangementId;
  if (!validId(id)) throw new Error('Give the published arrangement ID with --arrangement.');
  if (identity.arrangementId && identity.arrangementId !== id) throw new Error('This export identifies a different arrangement.');
  const current = readSong(root, id);
  if (identity.songId && identity.songId !== current.songId) throw new Error('This export identifies a different song.');
  if ((identity.revision && identity.revision !== current.revision) || (options.baseRevision && options.baseRevision !== current.revision)) {
    throw new Error('The arrangement has changed since this export. Review the published chart before updating it.');
  }
  const meta = { ...current.meta };
  if (exported.ini !== undefined) meta.settings = mergeSettings(meta.settings, exported.ini, app.ini);
  const text = exported.chart;
  let notes = current.notes;
  if (options.includeNotes && exported.notes !== undefined) {
    const prefix = publicNotes({ ...current, notes: '' }).trimEnd();
    notes = exported.notes.startsWith(prefix + '\n') || exported.notes === prefix
      ? exported.notes.slice(prefix.length).replace(/^\n{1,2}/, '') : exported.notes;
  }
  const changes = [
    { name: 'chart.txt', before: current.text, after: text },
    { name: 'song.json', before: toJSON(current.meta), after: toJSON(meta) },
    { name: 'notes.txt', before: current.notes, after: notes }
  ].filter(({ before, after }) => before !== after);
  return { id, changes, meta, text, notes, current };
}

function validateUpdate(update, staging, app) {
  const { id, current, meta, text, notes } = update;
  const folder = path.join(staging, id);
  fs.mkdirSync(folder);
  fs.writeFileSync(path.join(folder, 'chart.txt'), text);
  fs.writeFileSync(path.join(folder, 'song.json'), toJSON(meta));
  fs.writeFileSync(path.join(folder, 'notes.txt'), notes);
  if (current.plan) fs.writeFileSync(path.join(folder, 'practice-plan.txt'), current.plan);
  if (current.extraVerses) fs.writeFileSync(path.join(folder, 'extra-verses.json'), toJSON(current.extraVerses));
  const song = readSong(staging, id);
  publishSong(song, { title: song.title, alternateTitles: [], arrangements: [song] }, app, path.join(staging, 'preview'));
}

function showDiff(changes, staging) {
  const before = path.join(staging, 'before');
  const after = path.join(staging, 'after');
  fs.mkdirSync(before);
  fs.mkdirSync(after);
  for (const change of changes) {
    fs.writeFileSync(path.join(before, change.name), change.before);
    fs.writeFileSync(path.join(after, change.name), change.after);
    const result = spawnSync('git', ['diff', '--no-index', '--no-ext-diff', '--no-textconv', '--', 'before/' + change.name, 'after/' + change.name],
      { cwd: staging, stdio: 'inherit' });
    if (result.status !== 0 && result.status !== 1) throw new Error('Could not show the diff. Check that Git is available.');
  }
}

function run(argv) {
  const { values, positionals } = parseArgs({ args: argv, allowPositionals: true, options: {
    arrangement: { type: 'string' }, 'base-revision': { type: 'string' }, 'include-notes': { type: 'boolean' },
    apply: { type: 'boolean' }, help: { type: 'boolean', short: 'h' }
  } });
  const usage = 'node update-song.cjs <export.zip or song folder> [--arrangement ID] [--base-revision HASH] [--include-notes] [--apply]';
  if (values.help) { console.log(usage); return; }
  if (positionals.length !== 1) throw new Error(usage);
  const app = appModules();
  const update = prepareUpdate(positionals[0], {
    arrangement: values.arrangement, baseRevision: values['base-revision'], includeNotes: values['include-notes']
  }, songRoot, app);
  if (!update.changes.length) { console.log('No changes for ' + update.id + '.'); return; }
  const staging = fs.mkdtempSync(path.join(os.tmpdir(), 'songbook-update-'));
  try {
    validateUpdate(update, staging, app);
    showDiff(update.changes, staging);
    if (values.apply) {
      if (readSong(songRoot, update.id).revision !== update.current.revision) {
        throw new Error('The arrangement changed while the update was being prepared. Run the preview again.');
      }
      for (const change of update.changes) fs.writeFileSync(path.join(songRoot, update.id, change.name), change.after);
      console.log('Updated ' + update.id + '. Review and commit the changes in Git.');
    } else {
      console.log('Preview only. Add --apply to update ' + update.id + '.');
    }
  } finally {
    fs.rmSync(staging, { recursive: true, force: true });
  }
}

if (require.main === module) {
  try { run(process.argv.slice(2)); } catch (error) { console.error(error.message); process.exitCode = 1; }
}

module.exports = { prepareUpdate };
