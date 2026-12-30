// A table where tapping a row opens that market's page. Python draws the table. This only listens.
export default function ({ data, parentElement, setTriggerValue }) {
  let box = parentElement.querySelector('.mt-rows');
  if (!box) { box = document.createElement('div'); box.className = 'mt-rows x'; parentElement.appendChild(box); }
  if (box.drawn !== data.html) { box.innerHTML = data.html; box.drawn = data.html; }
  const open = (e) => { const row = e.target.closest('tr[data-open]'); if (row) { row.classList.add('going'); setTriggerValue('open', row.dataset.open); } };
  box.onclick = open;
  box.onkeydown = (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(e); } };
}
