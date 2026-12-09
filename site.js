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
const instrument = document.getElementById('instrument');
if (instrument) {
  const panels = document.querySelectorAll('[data-instrument]');
  try {
    const saved = localStorage.getItem('songbook-instrument');
    if ([...instrument.options].some((option) => option.value === saved)) instrument.value = saved;
  } catch { /* The selector also works when storage is unavailable. */ }
  const update = () => {
    for (const panel of panels) panel.hidden = panel.dataset.instrument !== instrument.value;
    try { localStorage.setItem('songbook-instrument', instrument.value); } catch { /* optional */ }
  };
  instrument.addEventListener('change', update);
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
