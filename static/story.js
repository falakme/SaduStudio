(() => {
  const story = document.getElementById("sadu-story");
  const chapters = [...story.querySelectorAll("[data-chapter]")];
  const steps = [...story.querySelectorAll("[data-step]")];
  const pause = document.getElementById("pause-story");
  const enter = document.getElementById("enter-studio");
  const duration = Number(story.dataset.chapterMs);
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  let current = 0;
  let elapsed = 0;
  let playing = !reduced.matches;
  let previous = performance.now();

  function show() {
    chapters.forEach((chapter, index) => { chapter.hidden = index !== current; });
    steps.forEach((step, index) => {
      step.setAttribute("aria-current", index === current ? "step" : "false");
    });
    pause.setAttribute("aria-label", playing ? pause.dataset.pause : pause.dataset.play);
    pause.dataset.playing = String(playing);
    progress();
  }

  function progress() {
    steps.forEach((step, index) => {
      step.querySelector("progress").value = index < current ? 100 : index > current ? 0 : elapsed / duration * 100;
    });
  }

  steps.forEach((step, index) => step.addEventListener("click", () => {
    current = index;
    elapsed = 0;
    previous = performance.now();
    show();
  }));
  pause.addEventListener("click", () => {
    playing = !playing;
    previous = performance.now();
    show();
  });
  reduced.addEventListener("change", event => {
    if (event.matches) {
      playing = false;
      show();
    }
  });
  document.addEventListener("visibilitychange", () => { previous = performance.now(); });
  story.querySelector(".story-controls").hidden = false;
  show();

  const timer = window.setInterval(() => {
    const now = performance.now();
    if (playing && !document.hidden) {
      elapsed += now - previous;
      if (elapsed >= duration) {
        if (current === chapters.length - 1) {
          window.clearInterval(timer);
          window.location.assign(enter.href);
        } else {
          elapsed -= duration;
          current++;
          show();
        }
      }
      progress();
    }
    previous = now;
  }, 100);
})();
