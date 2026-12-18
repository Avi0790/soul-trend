const toggle = document.querySelector('.filter-toggle');
const layout = document.querySelector('.sale-layout');

function setFilters(shown) {
  layout.classList.toggle('filters-hidden', !shown);
  toggle.textContent = shown ? 'Hide filters' : 'Show filters';
  toggle.setAttribute('aria-expanded', String(shown));
}
setFilters(!window.matchMedia('(max-width: 800px)').matches);
toggle.addEventListener('click', () => setFilters(layout.classList.contains('filters-hidden')));

const clock = document.querySelector('[data-ends]');
if (clock) {
  const ends = new Date(clock.dataset.ends).getTime();
  const two = (n) => String(n).padStart(2, '0');
  const tick = () => {
    const left = Math.max(0, Math.floor((ends - Date.now()) / 1000));
    if (!left) {
      clock.textContent = 'This sale has ended';
      return;
    }
    const days = Math.floor(left / 86400);
    const time = [Math.floor((left % 86400) / 3600), Math.floor((left % 3600) / 60), left % 60].map(two).join(':');
    clock.textContent = `Ends in ${days ? `${days}d ` : ''}${time}`;
    setTimeout(tick, 1000);
  };
  tick();
}
