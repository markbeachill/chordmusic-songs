const filter = document.getElementById('filter');
if (filter) {
  const rows = [...document.querySelectorAll('[data-song]')];
  const count = document.getElementById('count');
  const searchable = (text) => text.normalize('NFD').toLowerCase().replace(/\p{M}/gu, '').replace(/[‘’]/g, "'");
  const names = rows.map((row) => searchable(row.dataset.song));
  const update = () => {
    const words = searchable(filter.value.trim()).split(/\s+/);
    let shown = 0;
    for (const [index, row] of rows.entries()) {
      row.hidden = !words.every((word) => names[index].includes(word));
      if (!row.hidden) shown += 1;
    }
    count.textContent = shown + (shown === 1 ? ' song' : ' songs');
  };
  filter.addEventListener('input', update);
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
