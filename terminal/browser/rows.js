// A list where tapping a row or a name opens its page. Python draws it. This only listens. A link inside a row still works as a link.
export default function ({ data, parentElement, setTriggerValue }) {
  let box = parentElement.querySelector('.mt-rows');
  if (!box) { box = document.createElement('div'); box.className = 'mt-rows x'; parentElement.appendChild(box); }
  if (box.drawn !== data.html) { box.innerHTML = data.html; box.drawn = data.html; }
  const open = (e) => { const row = e.target.closest('a, [data-open]'); if (row?.dataset.open) { row.classList.add('going'); setTriggerValue('open', row.dataset.open); return true; } };
  box.onclick = open;
  box.onkeydown = (e) => { if ((e.key === 'Enter' || e.key === ' ') && open(e)) e.preventDefault(); };
}
