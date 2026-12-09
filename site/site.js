// The song list: search words, plus the collection, time, easy-chords and strum filters
const filter = document.getElementById('filter');
if (filter) {
  const rows = [...document.querySelectorAll('[data-song]')];
  const count = document.getElementById('count');
  const searchable = (text) => text.normalize('NFD').toLowerCase().replace(/\p{M}/gu, '').replace(/[‘’]/g, "'");
  const names = rows.map((row) => searchable(row.dataset.song));
  const field = (id) => document.getElementById(id);
  const controls = ['collection', 'beats', 'easy', 'strum'].map(field).filter(Boolean);
  const update = () => {
    const words = searchable(filter.value.trim()).split(/\s+/);
    const collection = field('collection')?.value || '';
    const beats = field('beats')?.value || '';
    const easy = field('easy')?.checked;
    const strum = field('strum')?.checked;
    let shown = 0;
    for (const [index, row] of rows.entries()) {
      row.hidden = !(words.every((word) => names[index].includes(word))
        && (!collection || row.dataset.collections.split(' ').includes(collection))
        && (!beats || row.dataset.beats === beats)
        && (!easy || row.dataset.level === 'easy')
        && (!strum || row.dataset.strum === 'yes'));
      if (!row.hidden) shown += 1;
    }
    count.textContent = shown + (shown === 1 ? ' song' : ' songs');
  };
  filter.addEventListener('input', update);
  for (const control of controls) control.addEventListener('change', update);
  // A link such as index.html#collection=christmas opens the list filtered
  const wanted = /collection=([a-z0-9-]+)/.exec(location.hash);
  if (wanted && field('collection')) { field('collection').value = wanted[1]; }
  update();
}
// The instrument for the chord shapes, Hear it and Play in ChordMusic: guitar unless the visitor
// picked another one here (remembered on this device). Before 2026-12-09 the page saved its
// ukulele default on every visit under another key, so that old key is not read.
const INSTRUMENT_KEY = 'songbook-picked-instrument';
const instrumentInputs = [...document.querySelectorAll('input[name="instrument"]')];
const currentInstrument = () => (instrumentInputs.find((input) => input.checked) || {}).value || 'guitar';
if (instrumentInputs.length) {
  const panels = document.querySelectorAll('[data-instrument]');
  const playApp = document.getElementById('play-app');
  try {
    const saved = localStorage.getItem(INSTRUMENT_KEY);
    const match = instrumentInputs.find((input) => input.value === saved);
    if (match) match.checked = true;
  } catch { /* The buttons also work when storage is unavailable. */ }
  const update = () => {
    const id = currentInstrument();
    for (const panel of panels) panel.hidden = panel.dataset.instrument !== id;
    // The web player takes ?edition=guitar or ?edition=ukulele
    if (playApp) playApp.href = playApp.href.replace(/\?edition=[a-z]+/, '?edition=' + (id === 'guitar' ? 'guitar' : 'ukulele'));
  };
  for (const input of instrumentInputs) input.addEventListener('change', () => {
    try { localStorage.setItem(INSTRUMENT_KEY, currentInstrument()); } catch { /* optional */ }
    update();
  });
  update();
}
// The Copy button: copies the chord sheet as ChordMusic text (the chart and any extra verses)
for (const button of document.querySelectorAll('button[data-copy]')) {
  const source = document.getElementById(button.dataset.copy);
  const status = button.parentElement.querySelector('.copied');
  button.addEventListener('click', async () => {
    const text = source ? source.textContent.replace(/<\\\//g, '</') : '';
    let done = false;
    try { await navigator.clipboard.writeText(text); done = true; } catch {
      const area = document.createElement('textarea');
      area.value = text; area.setAttribute('readonly', ''); area.style.position = 'fixed'; area.style.opacity = '0';
      document.body.appendChild(area); area.select();
      try { done = document.execCommand('copy'); } catch { done = false; }
      area.remove();
    }
    if (status) status.textContent = done ? 'Copied' : 'Could not copy: select the sheet and copy it instead';
  });
}
// The Print button prints the chord sheet and chord shapes (see the print styles in site.css)
for (const button of document.querySelectorAll('button[data-print]')) button.addEventListener('click', () => window.print());

// Song page tools: transpose, capo and Hear it. They need the chord shapes (shapes.js, loaded
// the first time someone uses them). Chord names are spelled as ChordMusic spells them.
const tools = document.querySelector('.tools');
if (tools) {
  tools.hidden = false;
  const SHARP = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
  const FLAT = ['C', 'Db', 'D', 'Eb', 'E', 'F', 'Gb', 'G', 'Ab', 'A', 'Bb', 'B'];
  const MAJOR = ['C', 'Db', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'Ab', 'A', 'Bb', 'B'];
  const MINOR = ['C', 'C#', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'G#', 'A', 'Bb', 'B'];
  const INDEX = { Cb: 11, Fb: 4, 'E#': 5, 'B#': 0 };
  SHARP.forEach((n, i) => { INDEX[n] = i; });
  FLAT.forEach((n, i) => { INDEX[n] = i; });
  const move = (note, k, list) => (INDEX[note] === undefined ? note : list[((INDEX[note] + k) % 12 + 12) % 12]);
  const transposeChord = (name, k) => {
    const m = /^([A-G][#b]?)([^/]*)(?:\/([A-G][#b]?)(.*))?$/.exec(name);
    if (!m || !k) return name;
    const minor = /^m(?!aj)/.test(m[2]);
    return move(m[1], k, minor ? MINOR : MAJOR) + m[2] + (m[3] ? '/' + move(m[3], k, MAJOR) + (m[4] || '') : '');
  };
  const chordSpans = [...document.querySelectorAll('.sheet .chord')];
  for (const span of chordSpans) span.dataset.original = span.textContent;
  const grids = [...document.querySelectorAll('.diagram-grid')];
  const originalNames = [...new Set(chordSpans.map((s) => s.dataset.original).filter((n) => /^[A-G]/.test(n)))];
  const keyNote = document.getElementById('key-note');
  const output = document.getElementById('transpose');
  const capoSelect = document.getElementById('capo');
  const songKey = tools.dataset.key;
  let semitones = 0;
  let shapesReady = null;
  const loadShapes = () => shapesReady || (shapesReady = new Promise((resolve, reject) => {
    const script = document.createElement('script');
    script.src = (document.querySelector('link[rel="stylesheet"]').getAttribute('href') || '').replace(/site\.css$/, '') + 'shapes.js';
    script.onload = () => resolve(window.SONGBOOK_SHAPES);
    script.onerror = () => { shapesReady = null; reject(new Error('shapes')); };
    document.head.appendChild(script);
  }));
  // The shift the player's hands play: the song moved by Transpose, then down by the capo
  const shapeShift = () => semitones - Number(capoSelect.value || 0);
  // Keep the chord line lined up: a longer or shorter name takes or gives spaces after it
  const setChord = (span, name) => {
    const before = span.textContent.length;
    span.textContent = name;
    const next = span.nextSibling;
    if (next && next.nodeType === 3) {
      const delta = name.length - before;
      if (delta > 0) next.textContent = next.textContent.replace(new RegExp('^ {0,' + delta + '}'), (gap) => (gap.length > 1 ? gap.slice(delta) || ' ' : gap));
      else if (delta < 0) next.textContent = ' '.repeat(-delta) + next.textContent;
    }
  };
  const redraw = async () => {
    const shift = shapeShift();
    output.textContent = (semitones > 0 ? '+' : '') + semitones;
    for (const span of chordSpans) setChord(span, transposeChord(span.dataset.original, shift));
    const capo = Number(capoSelect.value || 0);
    const sounding = songKey ? transposeChord(songKey, semitones) : '';
    const shapesKey = songKey ? transposeChord(songKey, shift) : '';
    keyNote.textContent = !semitones && !capo ? ''
      : (sounding ? 'Sounds in ' + sounding + '. ' : '') + (capo ? 'Capo on fret ' + capo + ', play the ' + (shapesKey ? shapesKey + ' ' : '') + 'shapes shown. ' : '')
        + 'Copy, Print and the downloads keep the original key.';
    if (!grids.length) return;
    let data;
    try { data = await loadShapes(); } catch { keyNote.textContent += ' (Chord shapes could not be loaded.)'; return; }
    for (const grid of grids) {
      const shapes = data.shapes[grid.dataset.instrument] || {};
      grid.innerHTML = originalNames.map((name) => {
        const moved = transposeChord(name, shift);
        const d = shapes[moved];
        if (!d || !window.SongbookDiagram) return '<figure><figcaption>' + moved + ' — shape unavailable</figcaption></figure>';
        return '<figure>' + window.SongbookDiagram({ frets: d[0], fingers: d[1], barre: d[2], base_fret: d[3], name: moved }, { show_fingers: true }) + '</figure>';
      }).join('');
    }
  };
  for (const button of tools.querySelectorAll('[data-transpose]')) {
    button.addEventListener('click', () => { semitones = Math.max(-11, Math.min(11, semitones + Number(button.dataset.transpose))); redraw(); });
  }
  capoSelect.addEventListener('change', redraw);
  // A link can open the song transposed: …/index.html#transpose=2&capo=3
  const fromHash = (name) => Number((new RegExp(name + '=(-?\\d+)').exec(location.hash) || [])[1] || 0);
  if (fromHash('transpose') || fromHash('capo')) {
    semitones = Math.max(-11, Math.min(11, fromHash('transpose')));
    capoSelect.value = String(Math.max(0, Math.min(7, fromHash('capo'))));
    tools.open = true;
    redraw();
  }

  // Hear it: plucked strings strummed in the chart's pattern, at the chosen tempo, on the
  // instrument picked under Chords. A rough guide to the sound of the song, not the app.
  const play = JSON.parse(document.getElementById('play-data')?.textContent || 'null');
  const hear = document.getElementById('hear');
  const tempoInput = document.getElementById('hear-tempo');
  let audio = null;
  let stopAt = 0;
  let timer = null;
  const pluck = (ctx, when, midi, gain, length) => {
    const osc = ctx.createOscillator();
    const env = ctx.createGain();
    const filter = ctx.createBiquadFilter();
    osc.type = 'sawtooth';
    osc.frequency.value = 440 * 2 ** ((midi - 69) / 12);
    filter.type = 'lowpass';
    filter.frequency.setValueAtTime(3200, when);
    filter.frequency.exponentialRampToValueAtTime(700, when + Math.min(0.5, length));
    env.gain.setValueAtTime(0.0001, when);
    env.gain.exponentialRampToValueAtTime(gain, when + 0.005);
    env.gain.exponentialRampToValueAtTime(0.0001, when + length);
    osc.connect(filter).connect(env).connect(ctx.destination);
    osc.start(when);
    osc.stop(when + length + 0.05);
  };
  const stop = () => {
    if (timer) clearTimeout(timer);
    timer = null;
    if (audio) { audio.close(); audio = null; }
    hear.textContent = '▶ Hear it';
    hear.setAttribute('aria-pressed', 'false');
  };
  const start = async () => {
    let data;
    try { data = await loadShapes(); } catch { keyNote.textContent = 'Chord shapes could not be loaded.'; return; }
    const instrument = currentInstrument();
    const strings = data.strings[instrument];
    const shapes = data.shapes[instrument] || {};
    const tempo = Math.max(40, Math.min(240, Number(tempoInput.value) || play.tempo));
    const beat = 60 / tempo;
    audio = new (window.AudioContext || window.webkitAudioContext)();
    const t0 = audio.currentTime + 0.15;
    let pos = 0;   // in beats from the start
    const shift = shapeShift();
    const capo = Number(capoSelect.value || 0);
    for (const [chord, beats, pattern] of play.runs) {
      const shape = chord ? shapes[transposeChord(chord, shift)] : null;
      const notes = shape ? shape[0].map((fret, i) => (fret >= 0 ? strings[i] + fret + capo : null)).filter((n) => n !== null) : [];
      // The bar's strum, one step at a time: D down, U up, X a chuck, ">" accents the stroke before it
      const steps = [];
      for (const ch of String(pattern || 'D')) {
        if (ch === '>') { if (steps.length) steps[steps.length - 1].accent = true; } else if (!/\s|\|/.test(ch)) steps.push({ stroke: ch, accent: false });
      }
      const perBeat = Math.max(1, Math.round(steps.length / play.beats));
      const stepBeats = 1 / perBeat;
      // The strokes that fall in this stretch, placed by where they are in the bar
      for (let k = Math.ceil(pos * perBeat - 1e-6); k < (pos + beats) * perBeat - 1e-6; k += 1) {
        const at = k * stepBeats;
        const cell = steps[((k % steps.length) + steps.length) % steps.length] || { stroke: 'D' };
        const swing = play.feel !== 'straight' && perBeat === 2 && k % 2 === 1 ? 0.16 : 0;
        const when = t0 + (at + swing) * beat;
        if (!notes.length || !/[DUM]/i.test(cell.stroke)) continue;
        const order = cell.stroke === 'U' ? [...notes].reverse() : notes;
        const loud = (cell.accent ? 0.16 : 0.1) / Math.sqrt(order.length);
        const ring = cell.stroke === 'M' ? 0.15 : Math.min(1.6, beat * 1.2);
        order.forEach((note, s) => pluck(audio, when + s * 0.012, note, loud, ring));
      }
      pos += beats;
    }
    const t = t0 + pos * beat;
    stopAt = t;
    hear.textContent = '■ Stop';
    hear.setAttribute('aria-pressed', 'true');
    timer = setTimeout(stop, (stopAt - audio.currentTime + 1) * 1000);
  };
  if (play && hear) { hear.hidden = false; hear.addEventListener('click', () => (audio ? stop() : start())); }
}
