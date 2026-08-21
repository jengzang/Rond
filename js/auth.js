import { showLoading, hideLoading } from "./app/loading.js";

export function initPasswordAuth(options) {
  const {
    storageKey,
    loadingText = "正在解密数据",
    onUnlock,
    onSuccess = null,
  } = options || {};

  const pwOverlay = document.getElementById("pwOverlay");
  const pwInput = document.getElementById("pwInput");
  const pwBtn = document.getElementById("pwBtn");
  const pwError = document.getElementById("pwError");
  let verifying = false;

  if (!pwOverlay || !pwInput || !pwBtn || !pwError) {
    throw new Error("Password overlay elements are missing");
  }

  async function tryDecrypt(password) {
    if (verifying || !password) return;
    verifying = true;
    pwBtn.disabled = true;
    pwError.textContent = "";

    try {
      showLoading(loadingText);
      await onUnlock(password);
      hideLoading();
      sessionStorage.setItem(storageKey, password);
      pwOverlay.classList.add("hidden");
      if (onSuccess) onSuccess(password);
    } catch (e) {
      hideLoading();
      sessionStorage.removeItem(storageKey);
      pwInput.classList.add("error");
      if (!window.isSecureContext || typeof crypto.subtle === "undefined") {
        pwError.textContent = "当前页面非安全上下文，Web Crypto API 不可用。请使用 HTTPS 或 localhost 访问。";
      } else {
        pwError.textContent = "密码错误";
      }
      setTimeout(() => pwInput.classList.remove("error"), 300);
      pwInput.value = "";
      pwBtn.disabled = false;
      pwInput.focus();
    } finally {
      verifying = false;
    }
  }

  pwBtn.addEventListener("click", () => tryDecrypt(pwInput.value.trim()));
  pwInput.addEventListener("keydown", e => { if (e.key === "Enter") tryDecrypt(pwInput.value.trim()); });
  pwInput.addEventListener("input", () => {
    pwError.textContent = "";
    if (pwInput.value.trim().length >= 6) tryDecrypt(pwInput.value.trim());
  });

  const savedPw = sessionStorage.getItem(storageKey);
  if (savedPw) tryDecrypt(savedPw);
}
