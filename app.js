document.querySelectorAll("form[data-confirm]").forEach(f => f.addEventListener("submit", e => {
  if (!confirm(f.dataset.confirm)) e.preventDefault();
}));
const all = document.getElementById("all");
if (all) all.addEventListener("click", () => document.querySelectorAll('input[value="P"]').forEach(r => r.checked = true));
