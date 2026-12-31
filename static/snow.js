(() => {
  if (!document.body || !document.getElementById('home')) return;
  if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const layer = document.createElement('div');
  layer.id = 'kouplabSnow';
  layer.setAttribute('aria-hidden', 'true');
  const count = window.innerWidth < 640 ? 18 : 34;
  for (let i = 0; i < count; i++) {
    const flake = document.createElement('i');
    flake.className = 'snowflake';
    flake.style.setProperty('--x', `${Math.random() * 100}%`);
    flake.style.setProperty('--s', `${2 + Math.random() * 3}px`);
    flake.style.setProperty('--o', `${0.35 + Math.random() * 0.5}`);
    flake.style.setProperty('--d', `${9 + Math.random() * 13}s`);
    flake.style.setProperty('--delay', `${-Math.random() * 20}s`);
    flake.style.setProperty('--drift', `${-35 + Math.random() * 70}px`);
    layer.appendChild(flake);
  }
  document.body.appendChild(layer);
})();
