let loadingEl = null;

export function showLoading(text = "正在解密 Rond 数据") {
  if (loadingEl) return;

  loadingEl = document.createElement("div");
  loadingEl.className = "app-loading-overlay";
  loadingEl.innerHTML = `
    <div class="app-loading-mark" aria-hidden="true">
      <span class="app-loading-ring"></span>
      <span class="app-loading-core"></span>
    </div>
    <div class="app-loading-text">${text}<span class="app-loading-dots"></span></div>
  `;

  let dots = 0;
  const dotEl = loadingEl.querySelector(".app-loading-dots");
  const dotTimer = setInterval(function () {
    dots = (dots + 1) % 4;
    dotEl.textContent = ".".repeat(dots);
  }, 400);
  loadingEl._dotTimer = dotTimer;
  document.body.appendChild(loadingEl);
}

export function hideLoading() {
  if (!loadingEl) return;
  clearInterval(loadingEl._dotTimer);
  loadingEl.classList.add("hidden");
  setTimeout(function () {
    if (loadingEl) {
      loadingEl.remove();
      loadingEl = null;
    }
  }, 260);
}
