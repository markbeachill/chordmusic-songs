const filter = document.getElementById('filter');
if (filter) {
  const rows = [...document.querySelectorAll('[data-song]')];
  const count = document.getElementById('count');
  const update = () => {
    const words = filter.value.trim().toLowerCase().split(/\s+/);
    let shown = 0;
    for (const row of rows) {
      row.hidden = !words.every((word) => row.dataset.song.includes(word));
      if (!row.hidden) shown++;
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
