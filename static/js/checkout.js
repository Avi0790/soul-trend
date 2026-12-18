// Show the delivery fee and the new total as soon as a zone is picked. The server works out the real total.
const total = document.querySelector('[data-total]');
const delivery = document.querySelector('[data-delivery]');
const zones = document.querySelectorAll('input[name="delivery_zone"]');
const format = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 }); // groups like 1,25,000

function update() {
  const zone = document.querySelector('input[name="delivery_zone"]:checked');
  const fee = zone ? Number(zone.dataset.fee) : 0;
  delivery.textContent = zone ? `Rs. ${format.format(fee)}` : '\u2014';
  total.textContent = `Rs. ${format.format(Number(total.dataset.items) + fee)}`;
}
zones.forEach((zone) => zone.addEventListener('change', update));
update();
