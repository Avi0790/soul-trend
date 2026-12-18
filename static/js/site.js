// Ask before anything that can't be undone: <form data-confirm="Cancel order #12?">
document.addEventListener('submit', (event) => {
  const question = event.target.dataset.confirm;
  if (question && !window.confirm(question)) event.preventDefault();
});

// Product pictures: if one is missing on the server, show the plain tile instead of a broken image
document.addEventListener('error', (event) => {
  if (event.target.matches?.('img[data-picture]')) event.target.classList.add('is-missing');
}, true);
