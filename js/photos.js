const PHOTO_KINDS = [
  { key: "photo_we", kind: "we", label: "合照" },
  { key: "photo_spots", kind: "spots", label: "景点" },
];

let photoResolver = null;

export function setPhotoResolver(resolver) {
  photoResolver = typeof resolver === "function" ? resolver : null;
}

function toPhotoList(value) {
  if (!value) return [];
  if (Array.isArray(value)) return value.filter(Boolean).map(String);
  if (typeof value === "string") {
    const text = value.trim();
    if (!text) return [];
    return text
      .split(/[\n,，;；]+/)
      .map(s => s.trim())
      .filter(Boolean);
  }
  return [];
}

function isExternalOrAbsolute(src) {
  return /^(https?:)?\/\//.test(src) || src.startsWith("/") || src.startsWith("data:");
}

export function getPhotoThumbSrc(src) {
  if (!src) return "";
  if (isExternalOrAbsolute(src)) return src;

  const marker = "assets/memories/";
  if (src.startsWith(marker + "thumbs/")) return src;
  if (src.startsWith(marker)) return marker + "thumbs/" + src.slice(marker.length);

  const slash = src.lastIndexOf("/");
  if (slash === -1) return "thumbs/" + src;
  return src.slice(0, slash + 1) + "thumbs/" + src.slice(slash + 1);
}

export function getPhotoFullSrc(src) {
  if (!src) return "";
  const marker = "assets/memories/thumbs/";
  if (src.startsWith(marker)) return "assets/memories/" + src.slice(marker.length);
  return src;
}

export function collectRecordPhotos(record) {
  if (!record || typeof record !== "object") return [];

  const photos = [];
  for (const config of PHOTO_KINDS) {
    for (const src of toPhotoList(record[config.key])) {
      const fullSrc = getPhotoFullSrc(src);
      photos.push({
        src: fullSrc,
        thumbSrc: getPhotoThumbSrc(fullSrc),
        kind: config.kind,
        label: config.label,
        recordId: record.id ?? null,
      });
    }
  }
  return photos;
}

export async function resolvePhotoUrl(photo, variant) {
  if (photoResolver) {
    const resolved = await photoResolver(photo, variant);
    if (resolved) return resolved;
  }
  return variant === "thumb" ? photo.thumbSrc : photo.src;
}

let _photoMarkId = 0;

export function photoPlaceholderSVG() {
  const id = ++_photoMarkId;
  return `<svg viewBox="0 0 36 40" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
    <defs>
      <linearGradient id="pmg${id}" x1="20%" y1="0%" x2="80%" y2="100%">
        <stop offset="0%" stop-color="#67e8f9"/><stop offset="100%" stop-color="#6366f1"/>
      </linearGradient>
    </defs>
    <rect x="5" y="7" width="26" height="26" rx="6" fill="rgba(15,23,42,.88)" stroke="url(#pmg${id})" stroke-width="2"/>
    <circle cx="13" cy="16" r="3" fill="#f8fafc"/>
    <path d="M8 28l7-8 5 5 3-4 5 7H8z" fill="url(#pmg${id})"/>
  </svg>`;
}

function setImageLoading(img, isLoading) {
  const parent = img.closest(".photo-thumb");

  if (parent) {
    if (isLoading) {
      parent.classList.add("photo-loading");
      if (!parent.querySelector(".photo-loading-mark")) {
        const el = document.createElement("div");
        el.className = "photo-loading-mark";
        el.innerHTML = photoPlaceholderSVG();
        parent.appendChild(el);
      }
    } else {
      parent.classList.remove("photo-loading");
      const el = parent.querySelector(".photo-loading-mark");
      if (el) el.remove();
    }
    return;
  }

  // standalone img (lightbox) - insert loading mark as a sibling
  let mark = img.parentElement.querySelector(".photo-lb-mark");
  if (!mark) {
    mark = document.createElement("div");
    mark.className = "photo-lb-mark";
    mark.innerHTML = photoPlaceholderSVG();
    img.insertAdjacentElement("afterend", mark);
  }
  if (isLoading) {
    img.style.opacity = "0";
    mark.style.display = "";
  } else {
    img.style.opacity = "";
    mark.style.display = "none";
  }
}

async function loadPhotoImage(img, photo, variant, fallbackSrc = "") {
  try {
    setImageLoading(img, true);
    const src = await resolvePhotoUrl(photo, variant);
    if (src) img.src = src;
  } catch (e) {
    if (fallbackSrc) img.src = fallbackSrc;
    img.dispatchEvent(new Event("error"));
  } finally {
    setImageLoading(img, false);
  }
}

export function collectRecordsPhotos(records, limit = Infinity) {
  const seen = new Set();
  const out = [];
  for (const record of records || []) {
    for (const photo of collectRecordPhotos(record)) {
      const key = `${photo.kind}:${photo.src}`;
      if (seen.has(key)) continue;
      seen.add(key);
      out.push(photo);
      if (out.length >= limit) return out;
    }
  }
  return out;
}

export function countRecordsPhotos(records) {
  return collectRecordsPhotos(records).length;
}

export function hasPhotos(record, kind = null) {
  const photos = collectRecordPhotos(record);
  return kind ? photos.some(photo => photo.kind === kind) : photos.length > 0;
}

export function createPhotoGallery(records, options = {}) {
  const max = options.max ?? 12;
  const allPhotos = collectRecordsPhotos(records);
  if (!allPhotos.length) return null;

  const shown = allPhotos.slice(0, max);
  const moreCount = Math.max(0, allPhotos.length - shown.length);
  const gallery = document.createElement("div");
  gallery.className = "photo-gallery";

  const title = document.createElement("div");
  title.className = "photo-gallery-title";
  title.textContent = options.title || "照片";
  gallery.appendChild(title);

  const grid = document.createElement("div");
  grid.className = "photo-gallery-grid";
  gallery.appendChild(grid);

  shown.forEach((photo, index) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "photo-thumb";
    btn.title = `${photo.label} ${index + 1}`;
    btn.dataset.fullSrc = photo.src;
    btn.dataset.index = String(index);

    const img = document.createElement("img");
    img.alt = photo.label;
    img.loading = "lazy";
    img.decoding = "async";
    img.addEventListener("error", () => {
      btn.style.display = "none";
    });
    btn.appendChild(img);

    const badge = document.createElement("span");
    badge.className = `photo-kind photo-kind-${photo.kind}`;
    badge.textContent = photo.label;
    btn.appendChild(badge);

    btn.addEventListener("click", () => openPhotoLightbox(allPhotos, index));
    grid.appendChild(btn);
    loadPhotoImage(img, photo, "thumb", photo.thumbSrc);
  });

  if (moreCount) {
    const more = document.createElement("div");
    more.className = "photo-more";
    more.textContent = `+${moreCount}`;
    grid.appendChild(more);
  }

  return gallery;
}

export function appendPhotoGallery(container, records, options = {}) {
  if (!container) return null;
  const gallery = createPhotoGallery(records, options);
  if (gallery) container.appendChild(gallery);
  return gallery;
}

export function photoGalleryHtml(record, options = {}) {
  const photos = collectRecordPhotos(record);
  if (!photos.length) return "";

  const title = options.title || "照片";
  const items = photos.map((photo, index) => (
    `<button type="button" class="photo-thumb" data-photo-full="${escapeAttr(photo.src)}" data-photo-thumb="${escapeAttr(photo.thumbSrc)}" data-photo-kind="${escapeAttr(photo.kind)}" data-photo-label="${escapeAttr(photo.label)}" data-photo-record-id="${escapeAttr(photo.recordId ?? "")}" data-photo-index="${index}" title="${escapeAttr(photo.label)} ${index + 1}">` +
      `<img alt="${escapeAttr(photo.label)}" loading="lazy" decoding="async">` +
      `<span class="photo-kind photo-kind-${escapeAttr(photo.kind)}">${escapeHtml(photo.label)}</span>` +
    `</button>`
  )).join("");

  return (
    `<div class="dt-row dt-row-photo">` +
      `<span class="dt-label">${escapeHtml(title)}</span>` +
      `<div class="photo-gallery photo-gallery-inline"><div class="photo-gallery-grid">${items}</div></div>` +
    `</div>`
  );
}

export function bindPhotoLightbox(root = document) {
  root.querySelectorAll("[data-photo-full]").forEach((el) => {
    if (el.dataset.photoBound === "1") return;
    el.dataset.photoBound = "1";
    el.addEventListener("click", () => {
      const grid = el.closest(".photo-gallery-grid");
      const siblings = grid ? grid.querySelectorAll("[data-photo-full]") : [el];
      const allPhotos = Array.from(siblings).map((sib) => ({
        src: sib.dataset.photoFull,
        thumbSrc: sib.dataset.photoThumb || getPhotoThumbSrc(sib.dataset.photoFull),
        kind: sib.dataset.photoKind || "",
        label: sib.dataset.photoLabel || sib.title || "照片",
        recordId: sib.dataset.photoRecordId || null,
      }));
      const idx = Array.from(siblings).indexOf(el);
      openPhotoLightbox(allPhotos, Math.max(0, idx));
    });
    const photo = {
      src: el.dataset.photoFull,
      thumbSrc: el.dataset.photoThumb || getPhotoThumbSrc(el.dataset.photoFull),
      kind: el.dataset.photoKind || "",
      label: el.dataset.photoLabel || el.title || "照片",
      recordId: el.dataset.photoRecordId || null,
    };
    const img = el.querySelector("img");
    if (img) {
      img.addEventListener("error", () => {
        el.style.display = "none";
      });
      loadPhotoImage(img, photo, "thumb", photo.thumbSrc);
    }
  });
}

let _lbKeyHandler = null;

export function openPhotoLightbox(photos, startIndex = 0) {
  const list = (photos || []).filter(photo => photo && photo.src);
  if (!list.length) return;

  let index = Math.min(Math.max(startIndex, 0), list.length - 1);
  let el = document.getElementById("photoLightbox");
  if (!el) {
    el = document.createElement("div");
    el.id = "photoLightbox";
    el.className = "photo-lightbox";
    el.innerHTML =
      '<div class="photo-lightbox-bg"></div>' +
      '<button class="photo-lightbox-close" type="button" aria-label="关闭">✕</button>' +
      '<button class="photo-lightbox-nav photo-lightbox-prev" type="button" aria-label="上一张">‹</button>' +
      '<img class="photo-lightbox-img" alt="照片">' +
      '<button class="photo-lightbox-nav photo-lightbox-next" type="button" aria-label="下一张">›</button>' +
      '<div class="photo-lightbox-count"></div>';
    document.body.appendChild(el);
  }

  const img = el.querySelector(".photo-lightbox-img");
  const count = el.querySelector(".photo-lightbox-count");
  const prev = el.querySelector(".photo-lightbox-prev");
  const next = el.querySelector(".photo-lightbox-next");

  let currentIndex = index;
  const close = () => {
    el.style.display = "none";
    if (_lbKeyHandler) {
      document.removeEventListener("keydown", _lbKeyHandler, true);
      _lbKeyHandler = null;
    }
  };
  const show = (nextIndex) => {
    currentIndex = (nextIndex + list.length) % list.length;
    const photo = list[currentIndex];
    img.alt = photo.label || "照片";
    count.textContent = `${currentIndex + 1} / ${list.length}`;
    prev.style.display = list.length > 1 ? "" : "none";
    next.style.display = list.length > 1 ? "" : "none";
    img.removeAttribute("src");
    loadPhotoImage(img, photo, "full", photo.src);
  };

  if (_lbKeyHandler) document.removeEventListener("keydown", _lbKeyHandler, true);
  _lbKeyHandler = (e) => {
    if (e.key === "ArrowLeft") { e.preventDefault(); e.stopPropagation(); show(currentIndex - 1); }
    else if (e.key === "ArrowRight") { e.preventDefault(); e.stopPropagation(); show(currentIndex + 1); }
    else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(); }
  };
  document.addEventListener("keydown", _lbKeyHandler, true);

  el.querySelector(".photo-lightbox-bg").onclick = close;
  el.querySelector(".photo-lightbox-close").onclick = close;
  prev.onclick = () => show(currentIndex - 1);
  next.onclick = () => show(currentIndex + 1);
  el.style.display = "flex";

  if (!el.hasAttribute("tabindex")) el.setAttribute("tabindex", "-1");
  el.focus();

  show(currentIndex);
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function escapeAttr(value) {
  return escapeHtml(value);
}
