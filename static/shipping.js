// Match the server's estimate: regional base plus 5% of the item, rounded up to AED 5.
window.shippingEstimate = (route, region, item, rates) => {
  if (route === 'pickup') return 0;
  if (route === 'uae') return Number(rates.uae);
  return Math.ceil((Number(rates[region]) + Math.ceil(item / 20)) / 500) * 500;
};
