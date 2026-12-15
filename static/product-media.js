function watchMedia(image) {
  const showUnavailable = () => {
    if (!image.isConnected) return;
    const notice = document.createElement("span");
    notice.className = "product-media-unavailable";
    notice.textContent = image.dataset.mediaUnavailable;
    image.replaceWith(notice);
  };

  if (image.complete && !image.naturalWidth) showUnavailable();
  else image.addEventListener("error", showUnavailable, { once: true });
}
document.querySelectorAll(".product-media-frame > img").forEach(watchMedia);
