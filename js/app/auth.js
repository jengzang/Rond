import { initData, startMap } from "./map-main.js";
import { initPasswordAuth } from "../auth.js";

var AUTH_KEY = "map-auth";

export function initAuth() {
  initPasswordAuth({
    storageKey: AUTH_KEY,
    loadingText: "正在解密 Rond 数据",
    onUnlock: initData,
    onSuccess: startMap,
  });
}
