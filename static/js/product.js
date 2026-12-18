// Keep the quantity box and the stock note in step with the chosen size or colour
const note = document.querySelector('[data-stock-note]');
const quantity = document.getElementById('quantity');
document.querySelectorAll('input[name="variant"]').forEach((radio) => {
  radio.addEventListener('change', () => {
    const stock = Number(radio.dataset.stock);
    quantity.max = Math.min(stock, 20);
    if (Number(quantity.value) > stock) quantity.value = stock;
    note.textContent = stock <= 3 ? `Only ${stock} left` : '';
  });
});
