document.addEventListener("change", (event) => {
  if (!event.target.matches("[data-measure]")) return;
  const plot = event.target.closest("[data-plot]");
  plot.querySelectorAll("[data-panel]").forEach((panel, index) => {
    panel.hidden = index !== event.target.selectedIndex;
  });
});
document.addEventListener("input", (event) => {
  if (!event.target.matches("[data-filter]")) return;
  const text = event.target.value.trim().toLowerCase();
  for (const row of event.target
    .closest("[data-report]")
    .querySelectorAll(".result")) {
    row.hidden = !row.textContent.toLowerCase().includes(text);
  }
});
