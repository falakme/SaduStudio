const opening = document.querySelector(".loom-opening");
try {
  if (sessionStorage.getItem("loom-shown") || location.hash) opening.remove();
  sessionStorage.setItem("loom-shown","1");
} catch { /* The opening also works with storage disabled. */ }
opening.addEventListener("click",()=>opening.remove());
opening.addEventListener("animationend",event=>{
  if (event.target === opening) opening.remove();
});
