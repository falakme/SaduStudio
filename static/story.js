(() => {
  const opening = document.querySelector(".opening");
  if (!opening) return;

  const frames = [...opening.querySelectorAll("[data-opening-frame]")];
  const progress = opening.querySelector(".opening-progress");
  const meters = [...progress.querySelectorAll("span")];
  const controls = opening.querySelector(".opening-controls");
  const pause = opening.querySelector("[data-opening-pause]");
  const skip = opening.querySelector("[data-opening-skip]");
  const replay = opening.querySelector("[data-opening-replay]");
  const choiceTitle = document.getElementById("opening-choice-title");
  const desertCredit = opening.querySelector('[data-opening-credit="desert"]');
  const loomCredit = opening.querySelector('[data-opening-credit="loom"]');
  const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
  const durations = [4000, 5000];
  const choices = frames.length - 1;
  let animation;
  let paused = false;

  function updatePlayback() {
    opening.dataset.paused = String(paused || document.hidden);
    pause.setAttribute("aria-label", paused ? pause.dataset.playLabel : pause.dataset.pauseLabel);
    if (paused || document.hidden) animation?.pause();
    else animation?.play();
  }

  function showScene(index) {
    animation?.cancel();
    animation = null;
    const showChoices = index === choices;
    const focusChoices = showChoices && (document.activeElement === pause || document.activeElement === skip);

    opening.dataset.scene = frames[index].dataset.openingFrame;
    frames.forEach((frame, position) => { frame.hidden = position !== index; });
    meters.forEach((meter, position) => { meter.dataset.complete = String(position < index); });
    desertCredit.hidden = index !== 0;
    loomCredit.hidden = index === 0;
    pause.hidden = skip.hidden = showChoices;
    replay.hidden = !showChoices;

    if (showChoices) {
      if (focusChoices) choiceTitle.focus({ preventScroll: true });
      return;
    }

    animation = meters[index].firstElementChild.animate(
      [{ transform: "scaleX(0)" }, { transform: "scaleX(1)" }],
      { duration: durations[index], easing: reducedMotion.matches ? "steps(1, end)" : "linear", fill: "forwards" }
    );
    animation.onfinish = () => showScene(index + 1);
    updatePlayback();
  }

  pause.addEventListener("click", () => {
    paused = !paused;
    updatePlayback();
  });
  skip.addEventListener("click", () => showScene(choices));
  replay.addEventListener("click", () => {
    paused = false;
    showScene(0);
    pause.focus({ preventScroll: true });
  });
  document.addEventListener("visibilitychange", updatePlayback);
  reducedMotion.addEventListener("change", () => {
    if (reducedMotion.matches) showScene(choices);
  });

  controls.hidden = false;
  progress.hidden = false;
  showScene(reducedMotion.matches || location.hash ? choices : 0);
})();
