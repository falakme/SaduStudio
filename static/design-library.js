(() => {
  const dialog = document.querySelector(".library-confirm");
  if (!dialog) return;
  const fields = dialog.querySelector("form").elements;
  const note = dialog.querySelector("#delete-note");
  document.querySelector("#designs").addEventListener("click", event => {
    const trigger = event.target.closest("button[data-kind]");
    if (!trigger) return;
    for (const key of ["kind", "target", "stamp"]) {
      fields.namedItem(key).value = trigger.dataset[key];
    }
    dialog.querySelector("#delete-title").textContent = trigger.dataset.question;
    note.textContent = note.dataset[trigger.dataset.kind];
    dialog.showModal();
  });
})();
