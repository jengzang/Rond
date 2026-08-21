import assert from "node:assert/strict";
import {
  collectRecordPhotos,
  getPhotoThumbSrc,
  getPhotoFullSrc,
  hasPhotos,
} from "../js/photos.js";

const emptyRecords = [
  {},
  { photo_we: null, photo_spots: null },
  { photo_we: [], photo_spots: "" },
];

for (const record of emptyRecords) {
  assert.deepEqual(collectRecordPhotos(record), []);
  assert.equal(hasPhotos(record), false);
}

const photos = collectRecordPhotos({
  id: 7,
  photo_we: "assets/memories/合照1.jpg",
  photo_spots: [
    "assets/memories/景点1.jpg",
    "https://example.com/full.jpg",
  ],
});

assert.deepEqual(photos, [
  {
    src: "assets/memories/合照1.jpg",
    thumbSrc: "assets/memories/thumbs/合照1.jpg",
    kind: "we",
    label: "合照",
    recordId: 7,
  },
  {
    src: "assets/memories/景点1.jpg",
    thumbSrc: "assets/memories/thumbs/景点1.jpg",
    kind: "spots",
    label: "景点",
    recordId: 7,
  },
  {
    src: "https://example.com/full.jpg",
    thumbSrc: "https://example.com/full.jpg",
    kind: "spots",
    label: "景点",
    recordId: 7,
  },
]);

assert.equal(getPhotoThumbSrc("assets/memories/dir/x.jpg"), "assets/memories/thumbs/dir/x.jpg");
assert.equal(getPhotoFullSrc("assets/memories/thumbs/dir/x.jpg"), "assets/memories/dir/x.jpg");
assert.equal(hasPhotos({ photo_spots: ["assets/memories/a.jpg"] }, "spots"), true);
assert.equal(hasPhotos({ photo_spots: ["assets/memories/a.jpg"] }, "we"), false);

console.log("photos tests passed");
