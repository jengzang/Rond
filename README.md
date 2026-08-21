# Rond 停留展示台

把手机里 **Rond** App 记录的生活轨迹——停留过的地方、往返的交通方式、那一刻的天气、拍下的照片——加密备份下来，做成一个只属于你的私人足迹网站。它把 Rond 导出的到访、交通、地点、天气 CSV，以及本地源照片，构建成可以托管到公开仓库的加密静态资源，用地图、时间线和排行榜多维度回看。

> 重要：这是“静态加密展示”，不是服务端登录系统。加密数据和加密照片可以公开托管，但密码必须足够长，并且不要把 `.env`、原始 CSV、源照片提交到仓库。

## 最终可提交什么

可以提交：

- `index.html`、`map.html`、`timeline.html`、`leaderboard.html`
- `css/`、`js/`、`scripts/`、`tests/`
- `data/*.enc.js`
- `assets/private/**/*.enc`
- `.env.example`、`README.md`、`Makefile`、`requirements.txt`

不能提交：

- `.env`
- `raw_data/*`
- `source_photos/*`
- `work/*`
- `public_photos/*`

这些目录已经由 `.gitignore` 保护。发布前仍建议运行 `git status --ignored` 自查。

## 原始数据依赖

把导出软件生成的 CSV 放到 `raw_data/`，文件名保持不变：

| 文件 | 用途 | 生成结果 |
| --- | --- | --- |
| `raw_data/到访记录.csv` | 原始到访记录，包含活动、地点、抵达/离开时间、经纬度、备注 | `work/records.xlsx`，最终加密为 `data/records.enc.js` |
| `raw_data/交通.csv` | 原始交通段，包含类型、从/至时间、时区、时长、出发地、目的地 | 匹配相邻到访记录的时间空隙，最终加密为 `data/traffic.enc.js` |
| `raw_data/地点.csv` | 地点详情，包含地点名称、行政区、城市、街道、门牌号 | 按地点名称精确匹配到 record，最终加密为 `data/record_locations.enc.js` |
| `raw_data/天气.csv` | 逐时天气，包含时间、天气、温度、湿度、风、降水、地点 | 按地点名称 + record 时间范围匹配，最终加密为 `data/record_weather.enc.js` |

源照片放到：

```text
source_photos/
```

可以直接把照片复制进来，也可以用子目录区分类型：

```text
source_photos/
├── spots/
│   ├── park-1.jpg
│   └── museum.heic
└── we/
    └── group-1.jpg
```

照片类型规则：

- 路径里包含 `we`、文件名以 `we_` 开头、或文件名包含 `合照` → 写入 `photo_we`
- 其他照片 → 写入 `photo_spots`

## 数据流程

推荐流程是：

```text
raw_data/到访记录.csv
  -> work/records.xlsx
  -> 照片流水线把 assets/memories/*.webp 路径补进 xlsx
  -> data/records.enc.js

raw_data/交通.csv
  -> 根据 records 的相邻时间空隙匹配起终点
  -> data/traffic.enc.js

raw_data/地点.csv
  -> 按 record.place 精确匹配
  -> data/record_locations.enc.js

raw_data/天气.csv
  -> 按 record.place + arrival/departure 时间范围匹配
  -> data/record_weather.enc.js

source_photos/*
  -> public_photos/memories/*.webp 和 thumbs/*.webp
  -> assets/private/**/*.enc
  -> data/photos.enc.js
```

`work/records.xlsx` 是中间编辑表。照片流水线会把照片路径写入它的 `photo_we` / `photo_spots` 两列。你可以打开这个 xlsx 检查、删除误匹配、或手动移动照片列，然后再加密。

## 第一次使用

创建虚拟环境并安装依赖：

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

创建本地 `.env`：

```bash
make env
```

或手动复制：

```bash
cp .env.example .env
```

然后编辑 `.env`：

```bash
MAP_PASSWORD=换成很长的私密密码
PHOTO_TIME_OFFSET_MINUTES=0
PHOTO_MATCH_WINDOW_MINUTES=0
PHOTO_MAX_DISTANCE_METERS=1000
```

配置说明：

- `MAP_PASSWORD`：加密和浏览器解密使用的密码。不要提交。
- `PHOTO_TIME_OFFSET_MINUTES`：照片时间整体偏移。相机时间慢 8 分钟就填 `8`，快 8 分钟就填 `-8`。
- `PHOTO_MATCH_WINDOW_MINUTES`：给每条到访记录前后扩展多少分钟参与匹配。时间准确时用 `0`。
- `PHOTO_MAX_DISTANCE_METERS`：如果照片有 GPS EXIF，时间匹配后还会检查距离，超过这个距离会拒绝匹配。

## 常用命令

从原始到访记录生成 xlsx：

```bash
make records-xlsx
```

如果 `work/records.xlsx` 已存在，默认不会覆盖。确认要从 `raw_data/到访记录.csv` 重新生成时：

```bash
make records-xlsx FORCE=1
```

处理并匹配照片：

```bash
make photos
```

这个命令会：

- 递归扫描 `source_photos/`
- 读取 EXIF 拍摄时间；没有 EXIF 时用文件修改时间
- 尝试读取 GPS EXIF
- 生成 WebP 主图和缩略图到 `public_photos/memories/`
- 按时间范围自动匹配 record
- 把照片路径写回 `work/records.xlsx`
- 无法匹配的照片写入 `work/unmatched_photos.txt`

如果 `work/records.xlsx` 里引用了某张照片，但 `public_photos/memories/` 中缺少对应主图或缩略图，`make encrypt` 会直接失败并列出缺失文件，避免发布时静默丢照片。

检查并编辑 `work/records.xlsx` 后，生成最终加密发布资源：

```bash
make encrypt
```

一键执行首次构建：

```bash
make build
```

注意：`make build` 会先尝试生成 `work/records.xlsx`；如果 xlsx 已存在，它不会覆盖，适合反复构建。

运行测试：

```bash
make test
```

检查加密产物是否存在，并确认照片 manifest 与加密照片文件成对出现：

```bash
make verify
```

本地预览：

```bash
make serve
```

然后打开 `http://localhost:8000/map.html`，输入 `.env` 里的 `MAP_PASSWORD`。

## 照片和地点如何关联

照片不是直接挂在地点上，而是挂在 record 上：

```text
photo -> record -> place / lat / lng
```

自动匹配优先使用时间：

```text
record.arrival - PHOTO_MATCH_WINDOW_MINUTES
<= photo.taken_at + PHOTO_TIME_OFFSET_MINUTES
<= record.departure + PHOTO_MATCH_WINDOW_MINUTES
```

如果照片有 GPS EXIF，还会计算照片坐标到 record 坐标的距离；距离大于 `PHOTO_MAX_DISTANCE_METERS` 时不匹配。

匹配后，xlsx 中会出现类似：

```text
photo_spots = assets/memories/park-1.webp
photo_we    = assets/memories/group-1.webp
```

这些路径只是逻辑路径。明文 WebP 在 `public_photos/`，被 gitignore；最终提交的是 `assets/private/*.enc` 和 `data/photos.enc.js`。

## 加密输出说明

`make encrypt` 会读取：

- `work/records.xlsx`
- `raw_data/交通.csv`
- `raw_data/地点.csv`
- `raw_data/天气.csv`
- `public_photos/memories/`

并输出：

- `data/records.enc.js`
- `data/traffic.enc.js`
- `data/record_locations.enc.js`
- `data/record_weather.enc.js`
- `data/photos.enc.js`，如果 records 里有照片引用
- `assets/private/*.enc`
- `assets/private/thumbs/*.enc`

加密方式：

- PBKDF2-SHA256
- 1,200,000 iterations
- AES-256-GCM
- JSON 数据会 gzip 后加密
- 照片文件加密为二进制 `.enc`

## 发布前检查

提交前至少运行：

```bash
make test
make verify
git status --ignored
```

确认 `git status` 里没有 `.env`、`raw_data/`、`source_photos/`、`work/`、`public_photos/` 的可提交文件。`data/photos.enc.js` 在没有照片时可以不存在；有照片时它必须和 `assets/private/**/*.enc` 一起提交。

## GitHub Pages

这个仓库可以直接作为静态站部署。GitHub Pages 只需要发布仓库根目录即可，因为原始数据和源照片不会进入 git。

如果你将来要更严格，可以改成只发布构建出的 `dist/`，但当前模板已经通过 `.gitignore` 把敏感输入隔离。
