// Conversion bridge for the Python batch runner. Use the same parser and
// exporter as the songbook so both downloads can be generated from one chart.
const fs = require('node:fs');
const path = require('node:path');

try {
  const { kind, filename, text, title, kind_aliases } = JSON.parse(fs.readFileSync(0, 'utf8'));
  const app = path.resolve(process.env.CHORDMUSIC_SOURCE || path.join(__dirname, '..', 'chordmusic-app'));
  const fromApp = (name) => require(path.join(app, 'src', name));
  const chordpro = fromApp('chordpro');
  const header = fromApp('song-header');
  let song;
  if (kind === 'musicxml') {
    const { DOMParser } = require(require.resolve('@xmldom/xmldom', { paths: [app] }));
    const { readLeadSheet } = fromApp('musicxml-import');
    song = readLeadSheet(text, filename, DOMParser, { kindAliases: kind_aliases });
  } else {
    const imported = chordpro.chordProToUkemusic(text);
    song = { text: imported.text, title: imported.meta?.title,
      settings: fromApp('chordpro-import').importSettings(imported.meta || {}),
      warnings: ['Confirm chord lengths and the opening tempo before publishing.'] };
  }
  const chartTitle = title || song.title;
  const ir = fromApp('parser')(song.text, { useDelimiters: true, rhythmEnabled: true, tablatureEnabled: true });
  if (!ir.some((node) => node.type === 'chord' && !node.noChord)) throw new Error('The chart has no playable chords.');
  if (!ir.some((node) => node.type === 'lyric' && node.content.trim())) throw new Error('The chart has no sung words.');
  const time = header.readSongHeader(song.text);
  const { slots } = fromApp('playback-schedule').songSlots(ir, { beatsPerBar: time.beats || song.settings?.song?.beats_per_bar || 4 });
  const beats = slots.reduce((sum, slot) => sum + slot.len, 0);
  if (song.duration !== undefined && beats !== song.duration) throw new Error('Playback duration differs from the MusicXML score.');
  process.stdout.write(JSON.stringify({ ...song, title: chartTitle, beats,
    chordpro: chordpro.ukemusicToChordPro(ir, { title: chartTitle, tempo: time.tempo, time: time.time }) }));
} catch (error) {
  process.stderr.write(String(error.message) + '\n');
  process.exitCode = 1;
}
