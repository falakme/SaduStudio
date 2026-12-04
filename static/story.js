(() => {
  const link = document.querySelector('.text-action[href="#craft-notes"]');
  const section = document.getElementById("craft-notes");
  const heading = document.getElementById("craft-title");
  if (!link || !section || !heading) return;

  link.addEventListener("click", event => {
    event.preventDefault();
    history.replaceState(null, "", "#craft-notes");
    section.scrollIntoView({
      behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth",
      block: "start"
    });
    heading.setAttribute("tabindex", "-1");
    heading.focus({ preventScroll: true });
  });
})();
