(() => {
  const form = document.querySelector(".customer-checkout");
  if (!form) return;
  const route = form.querySelector('[name="route"]');
  const address = form.querySelector(".checkout-address");
  const addressField = form.querySelector('[name="address"]');
  const region = form.querySelector('[name="shipping_region"]');
  const approval = form.querySelector('[name="approved_total"]');
  const delivery = document.getElementById("checkout-delivery-total");
  const total = document.getElementById("checkout-grand-total");
  const format = fils => form.dataset.locale === "ar"
    ? `${(fils / 100).toLocaleString("ar-AE")} د.إ`
    : `AED ${(fils / 100).toLocaleString("en-AE", { maximumFractionDigits: 2 })}`;
  const update = () => {
    const isDelivery = route.value !== "pickup";
    const fee = window.shippingEstimate(route.value, region.value, Number(form.dataset.itemFils), form.dataset);
    const amount = Number(form.dataset.itemFils) + fee;
    // The server issues a new quote before it accepts a changed delivery fee.
    const reprice = fee !== Number(form.dataset.quotedDelivery);
    form.querySelector('[data-confirm]').hidden = reprice;
    form.querySelector('[data-reprice]').hidden = !reprice;
    form.querySelector('.reprice-note').hidden = !reprice;
    form.querySelector('.checkout-testing').hidden = reprice;
    document.querySelector('[data-current-total]').hidden = reprice;
    document.querySelector('[data-preview-total]').hidden = !reprice;
    address.hidden = !isDelivery;
    addressField.required = isDelivery;
    form.querySelector('.shipping-region').hidden = route.value !== 'international';
    form.querySelector('.checkout-rate-note').hidden = route.value !== 'international';
    document.getElementById('chosen-route').textContent = route.selectedOptions[0].text;
    form.querySelector('output').value = format(amount);
    delivery.textContent = format(fee);
    total.textContent = format(amount);
    approval.value = String(amount);
  };
  route.addEventListener("change", update);
  region.addEventListener("change", update);
  update();
})();
