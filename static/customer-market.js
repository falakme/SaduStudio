(() => {
  const form = document.querySelector(".customer-checkout");
  if (!form) return;
  const route = form.querySelector('[name="route"]');
  const address = form.querySelector(".checkout-address");
  const addressField = form.querySelector('[name="address"]');
  const approval = form.querySelector('[name="approved_total"]');
  const delivery = document.getElementById("checkout-delivery-total");
  const total = document.getElementById("checkout-grand-total");
  const format = fils => form.dataset.locale === "ar"
    ? `${(fils / 100).toLocaleString("ar-AE")} د.إ`
    : `AED ${(fils / 100).toLocaleString("en-AE", { maximumFractionDigits: 0 })}`;
  const update = () => {
    const isUae = route.value === "uae";
    const fee = isUae ? Number(form.dataset.deliveryFils) : 0;
    const amount = Number(form.dataset.itemFils) + fee;
    address.hidden = !isUae;
    addressField.required = isUae;
    delivery.textContent = format(fee);
    total.textContent = format(amount);
    approval.value = String(amount);
  };
  route.addEventListener("change", update);
  update();
})();
