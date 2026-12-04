/* Small, dependency-free keyboard enhancement for opted-in horizontal choices. */
(() => {
  const groupSelector = '[data-refinement="roving-group"]';
  const itemSelector = ":scope > button, :scope > [role='button']";
  const keys = new Set(["ArrowLeft", "ArrowRight", "Home", "End"]);

  function enabledItems(group) {
    return Array.from(group.querySelectorAll(itemSelector)).filter(item =>
      !item.disabled && item.getAttribute("aria-disabled") !== "true" &&
      !item.hidden && !item.closest("[hidden]")
    );
  }

  document.addEventListener("keydown", event => {
    if (!keys.has(event.key)) return;
    const group = event.target.closest(groupSelector);
    if (!group) return;
    const items = enabledItems(group);
    const current = items.indexOf(event.target.closest("button, [role='button']"));
    if (current < 0 || items.length < 2) return;

    let next;
    if (event.key === "Home") next = 0;
    else if (event.key === "End") next = items.length - 1;
    else {
      const rtl = getComputedStyle(group).direction === "rtl";
      const forward = rtl ? event.key === "ArrowLeft" : event.key === "ArrowRight";
      next = (current + (forward ? 1 : -1) + items.length) % items.length;
    }
    event.preventDefault();
    items[next].focus();
  });
})();
