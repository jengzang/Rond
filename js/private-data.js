const PBKDF2_ITERATIONS = 1200000;
const TEXT_ENCODER = new TextEncoder();
const TEXT_DECODER = new TextDecoder();

let dataPassword = null;
let photosManifest = {};
let photoNamespace = "";
let keyMaterialCache = new Map();
let keyCache = new Map();
let blobUrlCache = new Map();

function base64ToBuf(b64) {
  const bin = atob(b64);
  const buf = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) buf[i] = bin.charCodeAt(i);
  return buf;
}

function normalizePhotoName(src) {
  if (!src || typeof src !== "string") return "";
  const noQuery = src.split("?")[0].split("#")[0];
  const fullPrefix = "assets/memories/";
  const thumbPrefix = "assets/memories/thumbs/";
  if (noQuery.startsWith(thumbPrefix)) return noQuery.slice(thumbPrefix.length);
  if (noQuery.startsWith(fullPrefix)) return noQuery.slice(fullPrefix.length);
  const slash = noQuery.lastIndexOf("/");
  return slash >= 0 ? noQuery.slice(slash + 1) : noQuery;
}

async function getKeyMaterial(password) {
  let promise = keyMaterialCache.get(password);
  if (!promise) {
    promise = crypto.subtle.importKey(
      "raw",
      TEXT_ENCODER.encode(password),
      "PBKDF2",
      false,
      ["deriveKey"]
    );
    keyMaterialCache.set(password, promise);
  }
  return promise;
}

async function getAesKey(password, saltB64) {
  const cacheKey = `${password}\n${saltB64}`;
  let promise = keyCache.get(cacheKey);
  if (!promise) {
    promise = (async () => crypto.subtle.deriveKey(
      { name: "PBKDF2", salt: base64ToBuf(saltB64), iterations: PBKDF2_ITERATIONS, hash: "SHA-256" },
      await getKeyMaterial(password),
      { name: "AES-GCM", length: 256 },
      false,
      ["decrypt"]
    ))();
    keyCache.set(cacheKey, promise);
  }
  return promise;
}

async function inflateGzip(buf) {
  if (typeof DecompressionStream === "undefined") {
    throw new Error("当前浏览器不支持 gzip 解压，请使用新版 Chrome、Edge、Safari 或 Firefox。");
  }
  const blob = new Blob([new Uint8Array(buf)]);
  const stream = blob.stream().pipeThrough(new DecompressionStream("gzip"));
  return new Response(stream).arrayBuffer();
}

export async function decryptBytes(encData, password, encryptedBytes = null) {
  if (typeof crypto === "undefined" || typeof crypto.subtle === "undefined") {
    throw new Error("Web Crypto API 不可用：请在安全上下文（HTTPS 或 localhost）中访问此页面。");
  }
  if (!encData || !encData.salt || !encData.iv) {
    throw new Error("Encrypted payload is missing salt or iv");
  }

  const ciphertext = encryptedBytes || base64ToBuf(encData.ciphertext);
  const key = await getAesKey(password, encData.salt);
  let plain = await crypto.subtle.decrypt(
    { name: "AES-GCM", iv: base64ToBuf(encData.iv) },
    key,
    ciphertext
  );

  if (encData.gzip) {
    plain = await inflateGzip(plain);
  }
  return plain;
}

export async function decryptJson(encData, password) {
  const buf = await decryptBytes(encData, password);
  return JSON.parse(TEXT_DECODER.decode(buf));
}

export async function initPrivateData(options) {
  const {
    password,
    namespace = "",
    recordsEnc,
    trafficEnc,
    recordLocationsEnc,
    recordWeatherEnc,
    photosEnc = null,
  } = options || {};

  if (!password) throw new Error("Password is required");

  const jobs = [
    decryptJson(recordsEnc, password),
    decryptJson(trafficEnc, password),
    decryptJson(recordLocationsEnc, password),
    decryptJson(recordWeatherEnc, password),
  ];

  if (photosEnc) jobs.push(decryptJson(photosEnc, password));
  const [records, traffic, recordLocations, recordWeather, manifest = {}] = await Promise.all(jobs);

  dataPassword = password;
  photoNamespace = namespace;
  photosManifest = manifest || {};

  return { records, traffic, recordLocations, recordWeather, photosManifest };
}

export function configurePrivatePhotos({ password, manifest, namespace = "" } = {}) {
  dataPassword = password || dataPassword;
  photosManifest = manifest || {};
  photoNamespace = namespace;
}

export function hasPrivatePhoto(src, variant = "full") {
  const name = normalizePhotoName(src);
  return Boolean(name && photosManifest[name] && photosManifest[name][variant]);
}

export async function resolvePrivatePhoto(src, variant = "full") {
  const name = normalizePhotoName(src);
  if (!name) return "";

  const entry = photosManifest[name] && photosManifest[name][variant];
  if (!entry) return "";
  if (!dataPassword) throw new Error("Photo password is not initialized");

  const cacheKey = `${photoNamespace}:${variant}:${name}`;
  if (blobUrlCache.has(cacheKey)) return blobUrlCache.get(cacheKey);

  const res = await fetch(toPageRelativePath(entry.path));
  if (!res.ok) throw new Error(`Failed to fetch encrypted photo: ${entry.path}`);
  const encryptedBytes = await res.arrayBuffer();
  const plain = await decryptBytes(entry, dataPassword, encryptedBytes);
  const url = URL.createObjectURL(new Blob([plain], { type: entry.mime || "image/webp" }));
  blobUrlCache.set(cacheKey, url);
  return url;
}

let _siteBasePath = null;

function getSiteBasePath() {
  if (_siteBasePath !== null) return _siteBasePath;
  try {
    const moduleDir = new URL(".", import.meta.url).pathname;
    const parts = moduleDir.split("/").filter(Boolean);
    parts.pop(); // this module lives in js/ — site root is one level up
    _siteBasePath = parts.length ? "/" + parts.join("/") + "/" : "/";
  } catch (e) {
    _siteBasePath = "/";
  }
  return _siteBasePath;
}

function toPageRelativePath(path) {
  if (!path || /^(https?:)?\/\//.test(path) || path.startsWith("/") || path.startsWith("data:")) {
    return path;
  }

  const siteBase = getSiteBasePath();
  const pagePath = window.location.pathname;
  const relPage = siteBase !== "/" && pagePath.startsWith(siteBase)
    ? pagePath.slice(siteBase.length)
    : pagePath;

  const pageDirDepth = relPage.split("/").filter(Boolean).slice(0, -1).length;
  if (pageDirDepth > 0 && (path.startsWith("assets/") || path.startsWith("data/"))) {
    return "../".repeat(pageDirDepth) + path;
  }
  return path;
}

export function clearPrivatePhotoCache() {
  for (const url of blobUrlCache.values()) URL.revokeObjectURL(url);
  blobUrlCache.clear();
}
