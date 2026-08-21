#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import shutil
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from PIL import Image, ImageOps

try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except Exception:
    pass

try:
    from env_utils import get_required_secret, load_dotenv
    from private_crypto import encrypt_files_to_binary_batch, encrypt_json
except ModuleNotFoundError:
    from .env_utils import get_required_secret, load_dotenv
    from .private_crypto import encrypt_files_to_binary_batch, encrypt_json


ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "raw_data"
SOURCE_PHOTOS_DIR = ROOT / "source_photos"
WORK_DIR = ROOT / "work"
PUBLIC_PHOTO_DIR = ROOT / "public_photos" / "memories"
PUBLIC_THUMB_DIR = PUBLIC_PHOTO_DIR / "thumbs"
DATA_DIR = ROOT / "data"
PRIVATE_PHOTO_DIR = ROOT / "assets" / "private"
PRIVATE_THUMB_DIR = PRIVATE_PHOTO_DIR / "thumbs"

RECORDS_CSV = RAW_DIR / "到访记录.csv"
TRAFFIC_CSV = RAW_DIR / "交通.csv"
PLACES_CSV = RAW_DIR / "地点.csv"
WEATHER_CSV = RAW_DIR / "天气.csv"
RECORDS_XLSX = WORK_DIR / "records.xlsx"
GENERATED_DATA_FILENAMES = (
    "records.enc.js",
    "traffic.enc.js",
    "record_locations.enc.js",
    "record_weather.enc.js",
    "photos.enc.js",
)

PHOTO_BASE_PATH = "assets/memories/"
SUPPORTED_PHOTO_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}
FULL_MAX_EDGE = 2200
FULL_SIZE_LIMIT = 2 * 1024 * 1024
FULL_QUALITIES = [84, 80, 76, 72, 68]
FULL_FALLBACK_EDGES = [2000, 1800, 1600]
THUMB_MAX_EDGE = 360
THUMB_QUALITY = 66
WEBP_METHOD = 4
TOLERANCE = timedelta(minutes=2)
MAX_GAP = timedelta(hours=24)

RECORD_COLUMNS = [
    "id",
    "activity",
    "place",
    "arrival",
    "departure",
    "date",
    "tz",
    "lat",
    "lng",
    "note",
    "photo_we",
    "photo_spots",
]


@dataclass
class PhotoInfo:
    source: Path
    taken_at: datetime
    kind: str
    lat: float | None
    lng: float | None


def parse_dt(value: str) -> datetime:
    return datetime.strptime(value[:19], "%Y-%m-%dT%H:%M:%S")


def norm_str(value: Any) -> str:
    return str(value).strip() if value is not None else ""


def parse_float(value: Any) -> float | None:
    text = norm_str(value)
    if not text:
        return None
    return float(text)


def load_records_csv(path: Path = RECORDS_CSV) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader, start=1):
            activity = norm_str(row.get("活动"))
            place = norm_str(row.get("地点"))
            arrival = norm_str(row.get("抵达时刻"))
            departure = norm_str(row.get("离开时刻"))
            lat = parse_float(row.get("纬度"))
            lng = parse_float(row.get("经度"))
            if not activity or not place or not arrival or not departure or lat is None or lng is None:
                continue
            records.append({
                "id": idx,
                "activity": activity,
                "place": place,
                "arrival": arrival,
                "departure": departure,
                "date": arrival[:10],
                "tz": norm_str(row.get("时区")) or "Asia/Shanghai",
                "lat": round(lat, 7),
                "lng": round(lng, 7),
                "note": norm_str(row.get("备注")) or None,
                "photo_we": None,
                "photo_spots": None,
            })
    return records


def _xlsx_value(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, list):
        return "\n".join(str(v) for v in value if v)
    return value


def _photo_cell(value: Any) -> list[str] | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    parts = [p.strip() for p in text.replace("，", "\n").replace(",", "\n").replace("；", "\n").replace(";", "\n").splitlines()]
    return [p for p in parts if p] or None


def write_records_xlsx(records: list[dict[str, Any]], path: Path = RECORDS_XLSX) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "records"
    ws.append(RECORD_COLUMNS)
    for record in records:
        ws.append([_xlsx_value(record.get(col)) for col in RECORD_COLUMNS])
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    for col in ws.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 2, 12), 34)
    wb.save(path)


def read_records_xlsx(path: Path = RECORDS_XLSX) -> list[dict[str, Any]]:
    wb = load_workbook(path)
    ws = wb.active
    headers = [str(cell.value).strip() for cell in ws[1]]
    records = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if not any(v is not None and str(v).strip() for v in row):
            continue
        rec = dict(zip(headers, row))
        for key in ("id",):
            if rec.get(key) not in (None, ""):
                rec[key] = int(rec[key])
        for key in ("lat", "lng"):
            if rec.get(key) not in (None, ""):
                rec[key] = float(rec[key])
        for key in ("note", "activity", "place", "arrival", "departure", "date", "tz"):
            rec[key] = norm_str(rec.get(key)) or None
        rec["photo_we"] = _photo_cell(rec.get("photo_we"))
        rec["photo_spots"] = _photo_cell(rec.get("photo_spots"))
        records.append({col: rec.get(col) for col in RECORD_COLUMNS})
    return records


def photo_output_name(source: Path) -> str:
    return source.with_suffix(".webp").name


def photo_asset_path(source: Path) -> str:
    return PHOTO_BASE_PATH + photo_output_name(source)


def infer_photo_kind(path: Path) -> str:
    parts = [p.lower() for p in path.parts]
    name = path.stem.lower()
    if "we" in parts or "group" in parts or "合照" in path.stem or name.startswith("we_"):
        return "we"
    return "spots"


def _gps_to_float(value: Any, ref: str) -> float:
    deg, minute, sec = value
    out = float(deg) + float(minute) / 60 + float(sec) / 3600
    return -out if ref in {"S", "W"} else out


def _extract_photo_time_and_gps(source: Path) -> tuple[datetime, float | None, float | None]:
    try:
        with Image.open(source) as img:
            exif = img.getexif()
            raw_dt = exif.get(36867) or exif.get(36868) or exif.get(306)
            taken_at = datetime.strptime(raw_dt, "%Y:%m:%d %H:%M:%S") if raw_dt else None
            gps_ifd = exif.get_ifd(34853) if exif else {}
            lat = lng = None
            if gps_ifd and 1 in gps_ifd and 2 in gps_ifd and 3 in gps_ifd and 4 in gps_ifd:
                lat = _gps_to_float(gps_ifd[2], gps_ifd[1])
                lng = _gps_to_float(gps_ifd[4], gps_ifd[3])
    except Exception:
        taken_at = None
        lat = lng = None
    if taken_at is None:
        taken_at = datetime.fromtimestamp(source.stat().st_mtime)
    return taken_at, lat, lng


def scan_photos(directory: Path = SOURCE_PHOTOS_DIR, *, offset_minutes: int = 0) -> list[PhotoInfo]:
    photos = []
    if not directory.exists():
        return photos
    offset = timedelta(minutes=offset_minutes)
    for source in sorted(p for p in directory.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED_PHOTO_EXTS):
        taken_at, lat, lng = _extract_photo_time_and_gps(source)
        photos.append(PhotoInfo(source=source, taken_at=taken_at + offset, kind=infer_photo_kind(source), lat=lat, lng=lng))
    return photos


def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    radius = 6_371_000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return radius * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def match_photos_to_records(
    records: list[dict[str, Any]],
    photos: list[PhotoInfo],
    *,
    window_minutes: int = 0,
    max_distance_meters: int = 1000,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    updated = [dict(record) for record in records]
    matched = 0
    unmatched = []
    window = timedelta(minutes=window_minutes)
    for photo in photos:
        candidates = []
        for record in updated:
            arrival = parse_dt(str(record["arrival"])) - window
            departure = parse_dt(str(record["departure"])) + window
            if not (arrival <= photo.taken_at <= departure):
                continue
            distance = None
            if photo.lat is not None and photo.lng is not None and record.get("lat") is not None and record.get("lng") is not None:
                distance = haversine_m(float(record["lat"]), float(record["lng"]), photo.lat, photo.lng)
                if distance > max_distance_meters:
                    continue
            candidates.append((distance if distance is not None else 0, record))

        if not candidates:
            unmatched.append(str(photo.source))
            continue

        _, record = sorted(candidates, key=lambda item: item[0])[0]
        key = "photo_we" if photo.kind == "we" else "photo_spots"
        current = list(record.get(key) or [])
        asset = photo_asset_path(photo.source)
        if asset not in current:
            current.append(asset)
        record[key] = current
        matched += 1

    return updated, {"matched": matched, "unmatched": unmatched}


def resize_to_max_edge(image: Image.Image, max_edge: int) -> Image.Image:
    width, height = image.size
    longest = max(width, height)
    if longest <= max_edge:
        return image.copy()
    scale = max_edge / longest
    size = (round(width * scale), round(height * scale))
    return image.resize(size, Image.Resampling.LANCZOS)


def open_image(path: Path) -> Image.Image:
    with Image.open(path) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode not in {"RGB", "RGBA"}:
            img = img.convert("RGB")
        if img.mode == "RGBA":
            bg = Image.new("RGB", img.size, (255, 255, 255))
            bg.paste(img, mask=img.getchannel("A"))
            img = bg
        return img.copy()


def save_webp_under_limit(image: Image.Image, dest: Path) -> int:
    dest.parent.mkdir(parents=True, exist_ok=True)
    attempts: list[tuple[int, int]] = [(FULL_MAX_EDGE, q) for q in FULL_QUALITIES]
    for edge in FULL_FALLBACK_EDGES:
        attempts.extend((edge, q) for q in FULL_QUALITIES)
    last_size = 0
    for edge, quality in attempts:
        candidate = resize_to_max_edge(image, edge)
        candidate.save(dest, "WEBP", quality=quality, method=WEBP_METHOD)
        last_size = dest.stat().st_size
        if last_size <= FULL_SIZE_LIMIT:
            return last_size
    return last_size


def process_photos(photos: list[PhotoInfo]) -> dict[str, Path]:
    outputs = {}
    for photo in photos:
        image = open_image(photo.source)
        name = photo_output_name(photo.source)
        full = PUBLIC_PHOTO_DIR / name
        thumb = PUBLIC_THUMB_DIR / name
        save_webp_under_limit(image, full)
        thumb_img = resize_to_max_edge(image, THUMB_MAX_EDGE)
        thumb.parent.mkdir(parents=True, exist_ok=True)
        thumb_img.save(thumb, "WEBP", quality=THUMB_QUALITY, method=WEBP_METHOD)
        outputs[name] = full
    return outputs


def fmt_temp(k: Any) -> float | None:
    try:
        return round(float(k) - 273.15, 1)
    except (TypeError, ValueError):
        return None


def build_enriched(records: list[dict[str, Any]], places_csv: Path = PLACES_CSV, weather_csv: Path = WEATHER_CSV) -> tuple[dict[str, Any], dict[str, Any]]:
    places = {}
    with places_csv.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            name = norm_str(row.get("名称"))
            if not name:
                continue
            places[name] = {
                "country": norm_str(row.get("国家或地区")),
                "admin": norm_str(row.get("行政区域")),
                "subAdmin": norm_str(row.get("次级行政区域")),
                "city": norm_str(row.get("城市/地区")),
                "district": norm_str(row.get("区")),
                "street": norm_str(row.get("街道")),
                "houseNumber": norm_str(row.get("门牌号")),
            }

    weather_by_place: dict[str, list[tuple[datetime, dict[str, Any]]]] = {}
    with weather_csv.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            place = norm_str(row.get("地点"))
            if not place:
                continue
            dt = parse_dt(norm_str(row.get("日期")))
            entry = {
                "time": dt.strftime("%m/%d %H:%M"),
                "condition": norm_str(row.get("天气状况")),
                "tempC": fmt_temp(row.get("温度 (K)")),
                "feelsLikeC": fmt_temp(row.get("体感温度 (K)")),
                "humidity": round(float(row.get("湿度") or 0), 2),
                "precipType": norm_str(row.get("降水类型")) or None,
                "precipMm": round(float(row.get("降水量 (m)") or 0) * 1000, 4),
                "precipProb": round(float(row.get("降水概率") or 0), 2),
                "uvIndex": int(float(row.get("紫外线指数") or 0)),
                "uvLevel": norm_str(row.get("紫外线等级")),
                "windDir": norm_str(row.get("风向")),
                "windKmh": round(float(row.get("风速 (km/h)") or 0), 1),
                "visibilityM": round(float(row.get("能见度 (m)") or 0)),
            }
            weather_by_place.setdefault(place, []).append((dt, entry))

    record_locations = {}
    record_weather = {}
    for record in records:
        rid = str(record["id"])
        place = record.get("place")
        if place in places:
            record_locations[rid] = places[place]
        if place in weather_by_place:
            arrival = parse_dt(str(record["arrival"]))
            departure = parse_dt(str(record["departure"]))
            matched = [entry for dt, entry in weather_by_place[place] if arrival <= dt <= departure]
            if matched:
                record_weather[rid] = matched
    return record_locations, record_weather


def build_traffic(records: list[dict[str, Any]], traffic_csv: Path = TRAFFIC_CSV) -> list[dict[str, Any]]:
    recs = []
    for record in records:
        recs.append({
            "id": record["id"],
            "place": record["place"],
            "arrival": parse_dt(str(record["arrival"])),
            "departure": parse_dt(str(record["departure"])),
            "lat": record["lat"],
            "lng": record["lng"],
            "date": record["date"],
        })
    recs.sort(key=lambda item: item["arrival"])
    gaps = []
    for idx in range(len(recs) - 1):
        if recs[idx + 1]["arrival"] - recs[idx]["departure"] > MAX_GAP:
            continue
        gaps.append({"start": recs[idx]["departure"], "end": recs[idx + 1]["arrival"], "origin": recs[idx], "dest": recs[idx + 1]})

    record_dates = {record["date"] for record in recs}
    traffic = []
    with traffic_csv.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            typ = norm_str(row.get("类型"))
            from_time = norm_str(row.get("从"))
            to_time = norm_str(row.get("至"))
            if not typ or not from_time or not to_time or from_time[:10] not in record_dates:
                continue
            f_dt = parse_dt(from_time)
            t_dt = parse_dt(to_time)
            gap = next((g for g in gaps if g["start"] - TOLERANCE <= f_dt and t_dt <= g["end"] + TOLERANCE), None)
            if not gap:
                continue
            origin = gap["origin"]
            dest = gap["dest"]
            traffic.append({
                "type": typ,
                "from_time": from_time,
                "to_time": to_time,
                "tz": norm_str(row.get("时区")) or "Asia/Shanghai",
                "duration_sec": int(float(row.get("停留时长 (s)") or 0)),
                "origin": norm_str(row.get("出发地")) or origin["place"],
                "origin_lat": origin["lat"],
                "origin_lng": origin["lng"],
                "origin_record_id": origin["id"],
                "dest": norm_str(row.get("目的地")) or dest["place"],
                "dest_lat": dest["lat"],
                "dest_lng": dest["lng"],
                "dest_record_id": dest["id"],
                "date": from_time[:10],
            })
    return traffic


def write_enc_module(path: Path, export_name: str, data: Any, password: str, salt: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    enc = encrypt_json(data, password, salt)
    path.write_text("/* auto-generated - do not edit */\n" + f"export const {export_name} = {json.dumps(enc, ensure_ascii=False)};\n", encoding="utf-8")


def opaque_name(rel_name: str) -> str:
    return hashlib.sha256(rel_name.encode("utf-8")).hexdigest()[:24] + ".enc"


def display_path(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def collect_photo_refs(records: list[dict[str, Any]]) -> set[str]:
    refs = set()
    for record in records:
        for key in ("photo_we", "photo_spots"):
            for src in record.get(key) or []:
                if isinstance(src, str) and src.startswith(PHOTO_BASE_PATH):
                    refs.add(src.removeprefix(PHOTO_BASE_PATH))
    return refs


def encrypt_photos(records: list[dict[str, Any]], password: str) -> dict[str, Any]:
    refs = collect_photo_refs(records)
    jobs = []
    names: dict[Path, tuple[str, str]] = {}
    missing = []
    for rel_name in sorted(refs):
        full_src = PUBLIC_PHOTO_DIR / rel_name
        thumb_src = PUBLIC_THUMB_DIR / rel_name
        if not full_src.exists() or not thumb_src.exists():
            parts = []
            if not full_src.exists():
                parts.append(display_path(full_src))
            if not thumb_src.exists():
                parts.append(display_path(thumb_src))
            missing.append(f"{rel_name}: " + ", ".join(parts))
            continue
        full_name = opaque_name("full/" + rel_name)
        thumb_name = opaque_name("thumb/" + rel_name)
        full_dst = PRIVATE_PHOTO_DIR / full_name
        thumb_dst = PRIVATE_THUMB_DIR / thumb_name
        jobs.extend([(full_src, full_dst), (thumb_src, thumb_dst)])
        names[full_src] = (rel_name, full_name)
        names[thumb_src] = (rel_name, thumb_name)

    if missing:
        raise SystemExit("missing processed photo outputs:\n" + "\n".join(missing))

    metas = encrypt_files_to_binary_batch(jobs, password) if jobs else {}
    manifest = {}
    for rel_name in sorted(refs):
        full_src = PUBLIC_PHOTO_DIR / rel_name
        thumb_src = PUBLIC_THUMB_DIR / rel_name
        if full_src not in metas or thumb_src not in metas:
            continue
        _, full_name = names[full_src]
        _, thumb_name = names[thumb_src]
        manifest[rel_name] = {
            "full": {"path": f"assets/private/{full_name}", "mime": "image/webp", **metas[full_src]},
            "thumb": {"path": f"assets/private/thumbs/{thumb_name}", "mime": "image/webp", **metas[thumb_src]},
        }
    return manifest


def clean_outputs() -> None:
    for name in GENERATED_DATA_FILENAMES:
        path = DATA_DIR / name
        if path.exists():
            path.unlink()
    if PRIVATE_PHOTO_DIR.exists():
        shutil.rmtree(PRIVATE_PHOTO_DIR)


def command_records_xlsx(_: argparse.Namespace) -> None:
    if RECORDS_XLSX.exists() and not getattr(_, "force", False):
        print(f"{RECORDS_XLSX.relative_to(ROOT)} already exists; use `python3 scripts/release_pipeline.py records-xlsx --force` to rebuild it")
        return
    records = load_records_csv(RECORDS_CSV)
    write_records_xlsx(records, RECORDS_XLSX)
    print(f"wrote {len(records)} records to {RECORDS_XLSX.relative_to(ROOT)}")


def command_photos(args: argparse.Namespace) -> None:
    load_dotenv()
    offset = int(os.environ.get("PHOTO_TIME_OFFSET_MINUTES", "0"))
    window = int(os.environ.get("PHOTO_MATCH_WINDOW_MINUTES", "0"))
    max_distance = int(os.environ.get("PHOTO_MAX_DISTANCE_METERS", "1000"))
    if not RECORDS_XLSX.exists():
        command_records_xlsx(args)
    records = read_records_xlsx(RECORDS_XLSX)
    photos = scan_photos(SOURCE_PHOTOS_DIR, offset_minutes=offset)
    process_photos(photos)
    updated, report = match_photos_to_records(records, photos, window_minutes=window, max_distance_meters=max_distance)
    write_records_xlsx(updated, RECORDS_XLSX)
    print(f"matched {report['matched']} photos; unmatched {len(report['unmatched'])}")
    if report["unmatched"]:
        (WORK_DIR / "unmatched_photos.txt").write_text("\n".join(report["unmatched"]) + "\n", encoding="utf-8")
        print("wrote work/unmatched_photos.txt")


def command_encrypt(_: argparse.Namespace) -> None:
    password = get_required_secret("MAP_PASSWORD")
    records = read_records_xlsx(RECORDS_XLSX)
    traffic = build_traffic(records, TRAFFIC_CSV)
    locations, weather = build_enriched(records, PLACES_CSV, WEATHER_CSV)
    clean_outputs()
    salt = os.urandom(16)
    write_enc_module(DATA_DIR / "records.enc.js", "recordsEnc", records, password, salt)
    write_enc_module(DATA_DIR / "traffic.enc.js", "trafficEnc", traffic, password, salt)
    write_enc_module(DATA_DIR / "record_locations.enc.js", "recordLocationsEnc", locations, password, salt)
    write_enc_module(DATA_DIR / "record_weather.enc.js", "recordWeatherEnc", weather, password, salt)
    photos_manifest = encrypt_photos(records, password)
    if photos_manifest:
        write_enc_module(DATA_DIR / "photos.enc.js", "photosEnc", photos_manifest, password, salt)
    print(f"encrypted records={len(records)} traffic={len(traffic)} locations={len(locations)} weather={len(weather)} photos={len(photos_manifest)}")


def command_build(args: argparse.Namespace) -> None:
    command_records_xlsx(args)
    command_photos(args)
    command_encrypt(args)


def command_verify(_: argparse.Namespace) -> None:
    required = [
        DATA_DIR / "records.enc.js",
        DATA_DIR / "traffic.enc.js",
        DATA_DIR / "record_locations.enc.js",
        DATA_DIR / "record_weather.enc.js",
    ]
    missing = [path.relative_to(ROOT) for path in required if not path.exists()]
    if missing:
        raise SystemExit("missing encrypted outputs: " + ", ".join(map(str, missing)))
    photos_manifest = DATA_DIR / "photos.enc.js"
    encrypted_photos = list(PRIVATE_PHOTO_DIR.rglob("*.enc")) if PRIVATE_PHOTO_DIR.exists() else []
    if encrypted_photos and not photos_manifest.exists():
        raise SystemExit("encrypted photos exist but data/photos.enc.js is missing")
    if photos_manifest.exists() and not encrypted_photos:
        raise SystemExit("data/photos.enc.js exists but encrypted photos are missing")
    print("encrypted outputs exist")
    print("raw inputs are ignored by .gitignore; run `git status --ignored` to audit before publishing")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the encrypted release dataset.")
    sub = parser.add_subparsers(dest="command", required=True)
    records_parser = sub.add_parser("records-xlsx", help="Convert raw_data/到访记录.csv to work/records.xlsx")
    records_parser.add_argument("--force", action="store_true", help="Overwrite work/records.xlsx if it already exists")
    records_parser.set_defaults(func=command_records_xlsx)
    sub.add_parser("photos", help="Process source_photos and write matched paths into work/records.xlsx").set_defaults(func=command_photos)
    sub.add_parser("encrypt", help="Encrypt records, traffic, locations, weather, and photos").set_defaults(func=command_encrypt)
    sub.add_parser("build", help="Run records-xlsx, photos, and encrypt").set_defaults(func=command_build)
    sub.add_parser("verify", help="Check that encrypted release outputs exist").set_defaults(func=command_verify)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
