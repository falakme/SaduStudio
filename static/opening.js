(() => {
  const opening = document.querySelector(".loom-opening");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  let seen = false;
  try {
    seen = sessionStorage.getItem("loom-shown") === "1";
    sessionStorage.setItem("loom-shown", "1");
  } catch { /* The opening also works with storage disabled. */ }
  const replay = new URLSearchParams(location.search).get("intro") === "1";
  if ((seen && !replay) || location.hash || reduced.matches) {
    opening.remove();
    return;
  }

  opening.hidden = false;
  const controller = new AbortController();
  const {signal} = controller;
  function finish() {
    controller.abort();
    opening.remove();
  }

  function skip() {
    if (opening.classList.contains("is-leaving")) return;
    opening.classList.add("is-leaving");
    // A tap during the final dissolve should never brighten the screen again.
    const opacity = Number(getComputedStyle(opening).opacity);
    const fade = opening.animate([{opacity}, {opacity: 0}], {
      duration: 360 * opacity, easing: "ease-out", fill: "forwards",
    });
    fade.onfinish = finish;
  }

  opening.addEventListener("animationend", event => {
    // Pseudo-elements also report the opening itself as their event target.
    if (event.target === opening && event.animationName === "loom-unveil") finish();
  }, {signal});
  opening.addEventListener("click", skip, {signal});
  document.addEventListener("keydown", event => {
    if (event.key === "Escape") skip();
  }, {signal});
  document.addEventListener("focusin", event => {
    if (!opening.contains(event.target)) skip();
  }, {signal});
  window.addEventListener("scroll", skip, {signal, passive: true});
  reduced.addEventListener("change", finish, {signal});
})();
