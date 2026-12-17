(() => {
  const form = document.querySelector(".customer-checkout");
  if (!form) return;
  const pay = form.querySelector("button[type=submit]");
  const label = pay.textContent;
  const error = form.querySelector(".checkout-error");
  function busy(active) {
    form.setAttribute("aria-busy", String(active));
    pay.disabled = active;
    pay.textContent = active ? pay.dataset.progress : label;
  }
  window.addEventListener("pageshow", () => busy(false));
  form.addEventListener("submit", async event => {
    if (pay.disabled) return event.preventDefault();
    busy(true);
    // Current commissions have a delivery snapshot. A native POST sends
    // only the quote, its approved amount and CSRF token.
    if (!form.hasAttribute("data-needs-address")) return;
    event.preventDefault();
    error.hidden = true;
    try {
      const destination = await window.SaduAddress.read();
      if (!destination) return;
      const {csrf, quote, approved_total} = form.elements;
      const response = await fetch(form.action, {
        method: "POST",
        headers: {"Content-Type": "application/json", "X-CSRF-Token": csrf.value},
        body: JSON.stringify({...destination, quote: quote.value, approved_total: approved_total.value})
      });
      if (!response.ok) throw new Error("Checkout unavailable");
      // Re-read the server's state, including any revised delivery quote.
      window.location.replace(window.location.pathname);
    } catch {
      error.hidden = false;
    } finally {
      busy(false);
    }
  });
})();
