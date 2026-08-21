import csv
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import scripts.release_pipeline as rp
from scripts.release_pipeline import (
    PhotoInfo,
    build_enriched,
    clean_outputs,
    command_verify,
    encrypt_photos,
    load_records_csv,
    match_photos_to_records,
    read_records_xlsx,
    write_records_xlsx,
)


def write_csv(path, header, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
      writer = csv.writer(f)
      writer.writerow(header)
      writer.writerows(rows)


class ReleasePipelineTests(unittest.TestCase):
    def test_records_csv_to_xlsx_and_photo_matching_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            records_csv = tmp_path / "到访记录.csv"
            xlsx_path = tmp_path / "records.xlsx"
            write_csv(
                records_csv,
                ["活动", "地点", "抵达时刻", "离开时刻", "时区", "纬度", "经度", "标签", "备注"],
                [
                    ["旅行", "公园", "2026-01-01T10:00:00+0800", "2026-01-01T12:00:00+0800", "Asia/Shanghai", "22.1", "113.2", "", "晴天"],
                    ["就餐", "餐厅", "2026-01-01T13:00:00+0800", "2026-01-01T14:00:00+0800", "Asia/Shanghai", "22.2", "113.3", "", ""],
                ],
            )

            records = load_records_csv(records_csv)
            write_records_xlsx(records, xlsx_path)
            photos = [
                PhotoInfo(
                    source=tmp_path / "source_photos" / "公园1.jpg",
                    taken_at=datetime(2026, 1, 1, 10, 30),
                    kind="spots",
                    lat=None,
                    lng=None,
                ),
                PhotoInfo(
                    source=tmp_path / "source_photos" / "合照1.jpg",
                    taken_at=datetime(2026, 1, 1, 13, 30),
                    kind="we",
                    lat=None,
                    lng=None,
                ),
            ]

            updated, report = match_photos_to_records(read_records_xlsx(xlsx_path), photos)
            write_records_xlsx(updated, xlsx_path)
            roundtrip = read_records_xlsx(xlsx_path)

            self.assertEqual(report["matched"], 2)
            self.assertEqual(roundtrip[0]["photo_spots"], ["assets/memories/公园1.webp"])
            self.assertEqual(roundtrip[1]["photo_we"], ["assets/memories/合照1.webp"])

    def test_build_enriched_matches_locations_and_weather_by_place_and_time(self):
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            places_csv = tmp_path / "地点.csv"
            weather_csv = tmp_path / "天气.csv"
            write_csv(
                places_csv,
                ["名称", "纬度", "经度", "评分", "活跃范围半径", "国家或地区", "行政区域", "次级行政区域", "城市/地区", "区", "街道", "门牌号"],
                [["公园", "22.1", "113.2", "0", "100", "CN", "广东省", "", "深圳市", "南山区", "深南大道", "1号"]],
            )
            write_csv(
                weather_csv,
                ["日期", "天气状况", "温度 (K)", "体感温度 (K)", "露点 (K)", "湿度", "降水类型", "降水量 (m)", "降水概率", "紫外线指数", "紫外线等级", "风向", "风速 (km/h)", "能见度 (m)", "地点"],
                [["2026-01-01T11:00:00+0800", "clear", "300", "301", "290", "0.5", "", "0", "0", "3", "moderate", "east", "5", "10000", "公园"]],
            )
            records = [
                {
                    "id": 1,
                    "activity": "旅行",
                    "place": "公园",
                    "arrival": "2026-01-01T10:00:00+0800",
                    "departure": "2026-01-01T12:00:00+0800",
                    "date": "2026-01-01",
                    "tz": "Asia/Shanghai",
                    "lat": 22.1,
                    "lng": 113.2,
                    "note": None,
                    "photo_we": None,
                    "photo_spots": None,
                }
            ]

            locations, weather = build_enriched(records, places_csv, weather_csv)

            self.assertEqual(locations["1"]["city"], "深圳市")
            self.assertEqual(weather["1"][0]["condition"], "clear")
            self.assertEqual(weather["1"][0]["tempC"], 26.9)

    def test_encrypt_photos_fails_when_referenced_processed_photo_is_missing(self):
        records = [
            {
                "id": 1,
                "photo_we": None,
                "photo_spots": ["assets/memories/missing.webp"],
            }
        ]
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            with patch.object(rp, "PUBLIC_PHOTO_DIR", tmp_path / "public_photos" / "memories"), \
                 patch.object(rp, "PUBLIC_THUMB_DIR", tmp_path / "public_photos" / "memories" / "thumbs"), \
                 patch.object(rp, "PRIVATE_PHOTO_DIR", tmp_path / "assets" / "private"), \
                 patch.object(rp, "PRIVATE_THUMB_DIR", tmp_path / "assets" / "private" / "thumbs"):
                with self.assertRaises(SystemExit) as cm:
                    encrypt_photos(records, "password")

        self.assertIn("missing processed photo outputs", str(cm.exception))
        self.assertIn("missing.webp", str(cm.exception))

    def test_clean_outputs_only_removes_generated_outputs(self):
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            data_dir = tmp_path / "data"
            private_dir = tmp_path / "assets" / "private"
            data_dir.mkdir(parents=True)
            private_dir.mkdir(parents=True)
            keep_file = data_dir / "keep.txt"
            generated_file = data_dir / "records.enc.js"
            keep_file.write_text("keep", encoding="utf-8")
            generated_file.write_text("generated", encoding="utf-8")
            (private_dir / "photo.enc").write_text("generated", encoding="utf-8")

            with patch.object(rp, "DATA_DIR", data_dir), patch.object(rp, "PRIVATE_PHOTO_DIR", private_dir):
                clean_outputs()

            self.assertTrue(keep_file.exists())
            self.assertFalse(generated_file.exists())
            self.assertFalse(private_dir.exists())

    def test_verify_requires_photo_manifest_and_encrypted_photos_to_match(self):
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            data_dir = tmp_path / "data"
            private_dir = tmp_path / "assets" / "private"
            data_dir.mkdir(parents=True)
            private_dir.mkdir(parents=True)
            for name in (
                "records.enc.js",
                "traffic.enc.js",
                "record_locations.enc.js",
                "record_weather.enc.js",
            ):
                (data_dir / name).write_text("generated", encoding="utf-8")

            with patch.object(rp, "DATA_DIR", data_dir), \
                 patch.object(rp, "PRIVATE_PHOTO_DIR", private_dir), \
                 patch.object(rp, "ROOT", tmp_path):
                command_verify(None)
                (data_dir / "photos.enc.js").write_text("manifest", encoding="utf-8")
                with self.assertRaises(SystemExit) as cm:
                    command_verify(None)
                self.assertIn("data/photos.enc.js exists but encrypted photos are missing", str(cm.exception))

                (private_dir / "photo.enc").write_text("photo", encoding="utf-8")
                command_verify(None)

                (data_dir / "photos.enc.js").unlink()
                with self.assertRaises(SystemExit) as cm:
                    command_verify(None)
                self.assertIn("encrypted photos exist but data/photos.enc.js is missing", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
