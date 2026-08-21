import { collectRecordsPhotos, resolvePhotoUrl, openPhotoLightbox, photoPlaceholderSVG } from "./photos.js";

const THUMB_SIZE = 50;
const ZOOM_THRESHOLD = 5;

let photoMarkers = [];

export function renderPhotoThumbnails(map, records, kinds, autoCluster = false) {
  if (!map || !records || !records.length || !kinds.length) return;

  const zoom = map.getZoom();
  if (zoom < ZOOM_THRESHOLD) return;

  const kindSet = new Set(kinds);
  const groups = buildPhotoGroups(records, kindSet, zoom, autoCluster);

  for (const [, items] of groups) {
    if (autoCluster) {
      const groupPhotos = items.map(it => it.photo);
      const first = items[0];
      const el = createAggregatedThumbnail(groupPhotos, items.length);
      const marker = new maplibregl.Marker({ element: el, anchor: "center" })
        .setLngLat([first.lng, first.lat])
        .addTo(map);
      photoMarkers.push(marker);
      loadThumbnailImage(el, first.photo);
    } else {
      for (const { photo, record, lng, lat } of items) {
        const allPhotos = collectRecordsPhotos([record]);
        const photoIndex = allPhotos.findIndex(p => p.src === photo.src);
        const el = createThumbnailElement(photo, allPhotos, Math.max(0, photoIndex));
        const marker = new maplibregl.Marker({ element: el, anchor: "center" })
          .setLngLat([lng, lat])
          .addTo(map);
        photoMarkers.push(marker);
        loadThumbnailImage(el, photo);
      }
    }
  }
}

export function clearPhotoThumbnails() {
  photoMarkers.forEach(m => m.remove());
  photoMarkers = [];
}

function buildPhotoGroups(records, kindSet, zoom, autoCluster) {
  const gridDeg = autoCluster ? clusterGridDeg(zoom) : 0;
  const groups = new Map();

  for (const record of records) {
    for (const photo of collectRecordsPhotos([record])) {
      if (!kindSet.has(photo.kind)) continue;
      const gLng = gridDeg ? Math.round(record.lng / gridDeg) * gridDeg : record.lng;
      const gLat = gridDeg ? Math.round(record.lat / gridDeg) * gridDeg : record.lat;
      const key = `${gLng.toFixed(7)},${gLat.toFixed(7)}`;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push({ lng: gLng, lat: gLat, photo, record });
    }
  }

  if (!autoCluster) {
    for (const [, items] of groups) {
      for (let i = 1; i < items.length; i++) {
        const angle = i * 2.4;
        const r = 0.00025 * (1 + Math.floor(i / 6));
        items[i].lng = items[0].lng + Math.cos(angle) * r;
        items[i].lat = items[0].lat + Math.sin(angle) * r;
      }
    }
  }

  return groups;
}

function clusterGridDeg(zoom) {
  const metersPerPixel = 156543 / Math.pow(2, zoom);
  const targetMeters = 20 * metersPerPixel;
  return targetMeters / 111320;
}

function createThumbnailElement(photo, allPhotos, photoIndex) {
  const el = document.createElement("div");
  el.className = "map-photo-marker photo-loading";
  el.style.width = THUMB_SIZE + "px";
  el.style.height = THUMB_SIZE + "px";
  el.title = photo.label;

  const img = document.createElement("img");
  img.className = "map-photo-img";
  img.alt = photo.label;
  img.loading = "lazy";
  img.decoding = "async";
  img.addEventListener("error", () => { el.style.display = "none"; });
  el.appendChild(img);

  const badge = document.createElement("span");
  badge.className = `map-photo-kind photo-kind photo-kind-${photo.kind}`;
  badge.textContent = photo.label;
  el.appendChild(badge);

  const mark = document.createElement("div");
  mark.className = "photo-loading-mark";
  mark.innerHTML = photoPlaceholderSVG();
  el.appendChild(mark);

  el.addEventListener("click", (e) => {
    e.stopPropagation();
    openPhotoLightbox(allPhotos, photoIndex);
  });

  return el;
}

function createAggregatedThumbnail(groupPhotos, count) {
  const photo = groupPhotos[0];
  const el = document.createElement("div");
  el.className = "map-photo-marker map-photo-cluster photo-loading";
  el.style.width = THUMB_SIZE + "px";
  el.style.height = THUMB_SIZE + "px";
  el.title = `${count} 张照片`;

  const img = document.createElement("img");
  img.className = "map-photo-img";
  img.alt = photo.label;
  img.loading = "lazy";
  img.decoding = "async";
  img.addEventListener("error", () => { el.style.display = "none"; });
  el.appendChild(img);

  const countBadge = document.createElement("span");
  countBadge.className = "map-photo-count";
  countBadge.textContent = count;
  el.appendChild(countBadge);

  const mark = document.createElement("div");
  mark.className = "photo-loading-mark";
  mark.innerHTML = photoPlaceholderSVG();
  el.appendChild(mark);

  el.addEventListener("click", (e) => {
    e.stopPropagation();
    openPhotoLightbox(groupPhotos, 0);
  });

  return el;
}

async function loadThumbnailImage(el, photo) {
  try {
    const url = await resolvePhotoUrl(photo, "thumb");
    const img = el.querySelector(".map-photo-img");
    if (img && url) img.src = url;
  } catch (e) {
    // hidden by img error listener
  } finally {
    el.classList.remove("photo-loading");
    const mark = el.querySelector(".photo-loading-mark");
    if (mark) mark.remove();
  }
}
