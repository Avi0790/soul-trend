// Ask before anything that can't be undone: <form data-confirm="Cancel order #12?">
document.addEventListener('submit', (event) => {
  const question = event.target.dataset.confirm;
  if (question && !window.confirm(question)) event.preventDefault();
});

// Product pictures: if one is missing on the server, show the plain tile instead of a broken image
document.addEventListener('error', (event) => {
  if (event.target.matches?.('img[data-picture]')) event.target.classList.add('is-missing');
}, true);

// Home page: the bar lies over the hero, then follows the scroll and turns white before the title reaches it
const bar = document.querySelector('.over-hero .site-nav');
const title = document.querySelector('.hero .band-text');
if (bar && title) {
  bar.classList.add('follows');
  const check = () => bar.classList.toggle('past', title.getBoundingClientRect().top <= bar.offsetHeight + 8);
  document.addEventListener('scroll', check, { passive: true });
  window.addEventListener('resize', check);
  check();
}

// Product rails scroll by touch, trackpad or keyboard. The arrows are an extra for a mouse.
document.querySelectorAll('[data-rail]').forEach((section) => {
  const rail = section.querySelector('.rail');
  const arrows = section.querySelector('.arrows');
  const update = () => {
    const end = rail.scrollWidth - rail.clientWidth;
    arrows.hidden = end < 2;
    arrows.querySelector('[data-step="-1"]').disabled = rail.scrollLeft < 2;
    arrows.querySelector('[data-step="1"]').disabled = rail.scrollLeft > end - 2;
  };
  arrows.addEventListener('click', (event) => {
    const button = event.target.closest('button');
    if (!button) return;
    const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    rail.scrollBy({ left: Number(button.dataset.step) * rail.clientWidth * 0.75, behavior: calm ? 'auto' : 'smooth' });
  });
  rail.addEventListener('scroll', update, { passive: true });
  new ResizeObserver(update).observe(rail);
  update();
});
