<div align="center">

# Kanji Database & Lookup Tool

**Một database kanji hợp nhất từ nhiều nguồn dữ liệu mở, kèm công cụ tra cứu dòng lệnh.**

[![Tests](https://github.com/NVL4826/hanviet-kanji/actions/workflows/test.yml/badge.svg)](https://github.com/NVL4826/hanviet-kanji/actions/workflows/test.yml)
[![Python](https://img.shields.io/badge/Python-3.12%2B-blue)](https://www.python.org/)
[![Kanji](https://img.shields.io/badge/Kanji-13%2C108-red)](#cơ-sở-dữ-liệu)
[![Vocab](https://img.shields.io/badge/Vocab-7%2C811-orange)](#cơ-sở-dữ-liệu)
[![Data: CC BY-SA 4.0](https://img.shields.io/badge/Data-CC_BY_SA_4.0-green)](https://creativecommons.org/licenses/by-sa/4.0/)

Database SQLite phủ toàn bộ 13.108 kanji với dữ liệu tiếng Nhật, Hán Việt, JLPT và WaniKani được hợp nhất
theo từng trường có chủ đích rõ ràng — cùng tool tra cứu nhanh, dễ dùng trong terminal hoặc tích hợp vào script khác.

</div>

---

## Mục lục

- [Tổng quan](#tổng-quan)
- [Tính năng](#tính-năng)
- [Yêu cầu hệ thống](#yêu-cầu-hệ-thống)
- [Bắt đầu nhanh](#bắt-đầu-nhanh)
- [Tra cứu kanji](#tra-cứu-kanji)
- [Cơ sở dữ liệu](#cơ-sở-dữ-liệu)
- [Nguồn dữ liệu](#nguồn-dữ-liệu)
- [Cập nhật nguồn](#cập-nhật-nguồn)
- [Cấu trúc thư mục](#cấu-thức-thư-mục)
- [Lưu ý về độ chính xác dữ liệu](#lưu-ý-về-độ-chính-xác-dữ-liệu)
- [Giấy phép và ghi công](#giấy-phép-và-ghi-công)

## Tổng quan

Repo này hợp nhất dữ liệu kanji từ bốn nguồn mở (OpenJLPT/KANJIDIC2, kanji-data/WaniKani, KanjidictVN
và japanese-language-data cho bộ thủ cấu thành/số Kangxi)
thành một database SQLite duy nhất tại `data/db/kanji.sqlite`, đồng thời cung cấp hai công cụ dòng lệnh
viết bằng Python thuần:

| Công cụ | Vai trò |
|---|---|
| `scripts/build_database.py` | Dựng lại toàn bộ database từ các snapshot nguồn trong `sources/`; chạy lại cho kết quả giống hệt |
| `scripts/lookup_kanji.py` | Tra cứu thông tin kanji: theo ký tự, danh sách, mức JLPT, cờ jouyou/kyouiku, hoặc tìm chuỗi con |

Phạm vi của dự án là **kanji**: ngữ pháp không nằm trong database; từ vựng được giữ lại với vai trò
là nguồn từ và câu ví dụ cho kanji.

## Tính năng

- **Phủ trọn 13.108 kanji** trong một bảng duy nhất, kèm cờ `is_jouyou` (2.136), `is_kyouiku` (1.006),
  `in_jlpt` (2.211) và `is_supplementary` (172) để lọc nhanh theo nhóm.
- **Đầy đủ thông tin mỗi kanji**: âm on/kun/nanori, nghĩa tiếng Anh, số nét, cấp học, tần suất,
  bộ thủ Kangxi và tiếng Việt, bộ thủ cấu thành (12.156 kanji), âm Hán Việt, giải nghĩa,
  nét bút, dạng chữ IDS, cấp JLPT, cùng các trường WaniKani (`wk_*`).
- **7.811 từ vựng ví dụ** (7.245 từ có câu Tatoeba kèm furigana) liên kết trực tiếp tới kanji
  qua bảng `kanji_vocab` (11.169 liên kết).
- **Tra cứu linh hoạt**: nhập trực tiếp một hoặc nhiều kanji, đọc danh sách từ file/stdin,
  lọc theo JLPT/cờ thành viên/bộ thủ cấu thành, hoặc tìm chuỗi con trong cách đọc, Hán Việt và nghĩa.
- **Hai định dạng đầu ra**: văn bản dễ đọc cho người học, JSON cho script khác sử dụng.
- **Build tái lập được**: nguồn được vendor tối thiểu trong `sources/` và ghim theo commit;
  chạy lại `build_database.py` cho file JSONL giống hệt từng byte.
- **Không phụ thuộc thứ ba**: chỉ dùng thư viện chuẩn của Python (`sqlite3`, `json`, `argparse`…).

## Yêu cầu hệ thống

| Yêu cầu | Phiên bản |
|---|---|
| Python | ≥ 3.12 |
| Thư viện ngoài | Không có |
| Dung lượng đĩa | ~100 MB (dữ liệu nguồn + database đã build) |

## Bắt đầu nhanh

```bash
# 1. Dựng lại database từ nguồn trong sources/
python3 scripts/build_database.py

# 2. Tra cứu một kanji
python3 scripts/lookup_kanji.py 日
```

Ví dụ đầu ra:

```text
日
  JLPT: N5
  Flags: jouyou, kyouiku, JLPT-list
  Strokes: 4
  Grade: 1
  Onyomi: にち, じつ
  Kunyomi: ひ, -び, -か
  Meanings (EN): day, sun, Japan, counter for days
  HanViet: nhật nhựt
  Giai nghia: [nhật] Mặt Trời | [nhật] ngày
  Radical (VN): nhật 日 (+0 nét)
  Components: 日
  Examples:
    一日【いちにち】 (N5): one day, first of month
```

## Tra cứu kanji

```bash
python3 scripts/lookup_kanji.py 日本語              # mỗi ký tự là một kanji
python3 scripts/lookup_kanji.py --format json 伊   # xuất JSON (dùng trong script khác)
python3 scripts/lookup_kanji.py --jlpt N5,N4       # mọi kanji thuộc các mức JLPT đã chọn
python3 scripts/lookup_kanji.py --jouyou --limit 10
python3 scripts/lookup_kanji.py --search nhật      # tìm chuỗi con trong đọc/Hán Việt/nghĩa/bộ
python3 scripts/lookup_kanji.py --component 言      # kanji chứa bộ thủ cấu thành 言
python3 scripts/lookup_kanji.py --example-max-level N3 日  # chỉ lấy từ ví dụ từ N5 đến N3
python3 scripts/lookup_kanji.py --exclude-examples 日      # không lấy từ ví dụ nào
python3 scripts/lookup_kanji.py --file danh-sach-kanji.txt
cat danh_sach.txt | python3 scripts/lookup_kanji.py -
```

### Tuỳ chọn dòng lệnh

| Tuỳ chọn | Mặc định | Mô tả |
|---|---|---|
| `kanji…` | — | Kanji cần tra; một chuỗi gồm nhiều ký tự cũng được; `-` đọc từ stdin |
| `--jlpt N5,N4` | — | Chỉ lấy kanji thuộc các mức JLPT này (lặp lại được) |
| `--jouyou` | tắt | Chỉ lấy kanji jouyou |
| `--kyouiku` | tắt | Chỉ lấy kanji kyouiku |
| `--supplementary` | tắt | Chỉ lấy kanji supplementary |
| `--in-jlpt` | tắt | Chỉ lấy kanji trong danh sách JLPT/Waller |
| `--search TEXT` | — | Tìm chuỗi con trong ký tự, cách đọc, Hán Việt, nghĩa tiếng Anh và tên bộ |
| `--component CHAR` | — | Chỉ lấy kanji chứa bộ thủ cấu thành này (KRADFILE), vd `--component 言` |
| `--file PATH` | — | Đọc danh sách kanji từ file (`.txt`/`.csv` mỗi dòng một kanji, hoặc `.json`) |
| `--format txt\|json` | `txt` | Định dạng đầu ra |
| `--output`, `-o` | stdout | Ghi đầu ra vào file |
| `--max-examples N` | `5` | Số từ ví dụ tối đa cho mỗi kanji (`0` = tắt) |
| `--example-jlpt N5,N4` | — | Chỉ lấy từ ví dụ thuộc các mức JLPT này (lặp lại được); kết hợp với `--example-max-level` thì lấy phần giao |
| `--example-max-level N3` | — | Chỉ lấy từ ví dụ từ N5 đến mức này (dễ hơn hoặc bằng), vd `N3` = N5,N4,N3; nhập `3` cũng được |
| `--exclude-examples`, `--no-examples` | tắt | Không lấy từ ví dụ nào; bỏ qua hẳn truy vấn examples nên nhanh hơn |
| `--limit N` | `0` | Giới hạn số kết quả khi tra theo bộ lọc/search (`0` = không giới hạn) |
| `--db PATH` | `data/db/kanji.sqlite` | Đường dẫn tới file database |

### Mã thoát

| Mã | Ý nghĩa |
|---|---|
| `0` | Thành công |
| `2` | Vẫn xuất kết quả, nhưng có ký tự không tìm thấy trong database (báo trên stderr) |
| `1` | Không có kết quả nào khớp |

### Hiệu năng

Database được mở read-only với page cache và mmap; tra cứu dùng khoá chính/index sẵn có.
Nhiều kanji được lấy bằng một truy vấn `IN (...)` theo cụm 500 ký tự và toàn bộ từ ví dụ bằng
một truy vấn join cho cả cụm — không có truy vấn riêng cho từng kanji. Trên máy thông thường:
tra 1 kanji ~0,07 giây; xuất toàn bộ 2.136 kanji jouyou kèm từ ví dụ ~0,5 giây.

## Cơ sở dữ liệu

`data/db/kanji.sqlite` gồm bốn bảng; hai bản export phẳng `kanji.jsonl` (13.108 dòng) và
`vocab.jsonl` (7.811 dòng) được sinh kèm theo. Báo cáo đối chiếu số lượng và các xung đột
giữa nguồn của lần build gần nhất nằm trong `data/db/BUILD-REPORT.md`;
bảng `meta` ghi commit đã pin của từng nguồn.

### Các bảng

| Bảng | Số dòng | Nội dung |
|---|---:|---|
| `kanji` | 13.108 | Một dòng cho mỗi kanji, đầy đủ các trường ở bảng dưới |
| `vocab` | 7.811 | Từ vựng OpenJLPT theo cấp N5–N1: `word`, `reading`, `romaji`, `meanings`, `level`, `pos`, `jmdict_id`, `examples` (câu Tatoeba kèm furigana), `other_forms`, `other_readings` |
| `kanji_vocab` | 11.169 | Liên kết kanji ↔ từ vựng chứa kanji đó (1.992 kanji có từ ví dụ) |
| `meta` | — | Commit/phiên bản đã pin của từng nguồn và thông tin lần build |

### Bảng `kanji` (28 cột)

| Nhóm | Cột | Ý nghĩa |
|---|---|---|
| Định danh | `character` | Ký tự kanji (khoá chính) |
| Phân loại | `strokes`, `grade`, `freq` | Số nét; cấp học (1–6: kyouiku, 8: jouyou còn lại, 9–10: jinmeiyō…); thứ hạng tần suất |
| Phân loại | `jlpt_level` | Cấp JLPT cuối cùng (`N1`–`N5` hoặc NULL) |
| Phân loại | `is_jouyou`, `is_kyouiku`, `in_jlpt`, `is_supplementary` | Cờ thành viên: jouyou (2.136), kyouiku (1.006), danh sách Waller (2.211), cấp được OpenJLPT bổ sung (172) |
| Đọc & nghĩa | `onyomi`, `kunyomi`, `nanori` | Âm on (hiragana), âm kun, cách đọc tên riêng — danh sách JSON |
| Đọc & nghĩa | `meanings_en` | Nghĩa tiếng Anh — danh sách JSON |
| Bộ thủ | `radical_char`, `radical_number` | Bộ Kangxi dạng ký tự và số thứ tự (số phủ đủ 13.108 kanji) |
| Bộ thủ | `components` | Bộ thủ cấu thành theo KRADFILE — danh sách JSON (12.156 kanji) |
| Tiếng Việt | `han_viet`, `han_viet_source` | Âm Hán Việt và nguồn thực tế đã dùng (`kanjidictvn` / `enriched-jouyou` / `kanjidic2`) |
| Tiếng Việt | `giai_nghia`, `net_but`, `hinh_thai` | Giải nghĩa; chuỗi ký hiệu nét bút; dạng chữ IDS |
| Tiếng Việt | `radical_vn`, `vn_source` | Tên bộ tiếng Việt, vd `nhật 日 (+0 nét)`; nguồn của nhóm trường tiếng Việt |
| WaniKani | `wk_level`, `wk_meanings`, `wk_readings_on`, `wk_readings_kun`, `wk_radicals` | Dữ liệu WaniKani (`^`/`!` là tiền tố gốc của WaniKani) |
| Nguồn gốc | `han_viet_source`, `vn_source` | Ghi nhận nguồn đã dùng cho từng dòng |

Phân bố `jlpt_level`: N1 = 1.345 · N2 = 398 · N3 = 387 · N4 = 169 · N5 = 84 · không cấp = 10.725.

### Ưu tiên nguồn khi xung đột

| Nhóm trường | Nguồn được ưu tiên |
|---|---|
| Đọc, số nét, grade, tần suất, bộ Kangxi, nanori, nghĩa tiếng Anh | OpenJLPT (KANJIDIC2 2026); kanji ngoài OpenJLPT lấy từ kanji-data |
| `jlpt_level` | OpenJLPT (đã gồm 172 kanji supplementary); nếu thiếu thì cấp Waller từ kanji-data |
| `wk_*` | kanji-data (nguồn duy nhất) |
| `radical_number`, `components` | `radical_number`: OpenJLPT, lấp bằng số Kangxi cổ điển của KANJIDIC2 khi OpenJLPT thiếu (ký tự bộ không suy ra từ số); `components`: KRADFILE qua japanese-language-data |
| `han_viet` | KanjidictVN thô; bản enrich dự phòng khi bản thô thiếu/rỗng; KANJIDIC2 (qua japanese-language-data) là tầng cuối khi cả hai thiếu (9.991 từ KanjidictVN · 1 enrich · 1.545 KANJIDIC2 · 1.571 trống) |
| Các trường tiếng Việt còn lại | Bản jouyou đã enrich trước, rồi KanjidictVN thô |

## Nguồn dữ liệu

Database được hợp nhất từ đúng các đầu vào đã vendor trong `sources/` — chỉ gồm file mà
`scripts/build_database.py` thực sự đọc, kèm giấy phép của từng nguồn; repo gốc không nằm
trong repo này. Tên thư mục, URL gốc, commit đã pin và danh sách file được tóm tắt dưới đây
(chi tiết xem [`sources/README.md`](sources/README.md)).

| Thư mục | Nguồn gốc | Commit đã pin | Giấy phép |
|---|---|---|---|
| `sources/openjlpt/` | [evanclan/OpenJLPT](https://github.com/evanclan/OpenJLPT) | `0d1d341` | CC BY-SA 4.0 |
| `sources/kanji-data/` | [davidluzgouveia/kanji-data](https://github.com/davidluzgouveia/kanji-data) | `00fd707` | MIT |
| `sources/kanjidictvn/` | [trungnt2910/KanjiDictVN](https://github.com/trungnt2910/KanjiDictVN) | không rõ (bản export) | MIT cho mã nguồn upstream; dữ liệu tiếng Việt © hvdic.thivien.net |
| `sources/enriched-jouyou/` | Dữ liệu nội bộ (trích từ `NVL4826/kanji-data-hanviet` @ `9273e11`, đã enrich thêm trường tiếng Việt) | — | Nội bộ |
| `sources/japanese-language-data/` | [jkindrix/japanese-language-data](https://github.com/jkindrix/japanese-language-data) | `04014e0` | CC BY-SA 4.0 (dữ liệu nền: EDRDG KRADFILE/RADKFILE/KANJIDIC2) |

### 1. OpenJLPT — dữ liệu tiếng Nhật và từ vựng ví dụ

- **Repo:** https://github.com/evanclan/OpenJLPT · **Commit:** `0d1d341` · **Phiên bản dữ liệu:** 0.3.0
- **Được vendor:** `data/json/kanji/n{1..5}.json` (2.383 kanji: 2.211 theo Waller + 172 supplementary),
  `data/json/vocab/n{1..5}.json` (7.811 từ), `data/json/meta.json`, kèm `LICENSE` và `NOTICE.md`.
  Dữ liệu ngữ pháp (526 điểm) không được vendor — repo này chỉ về kanji.
- **Giấy phép:** CC BY-SA 4.0 cho toàn bộ tập dữ liệu. Nguồn nền tảng: KANJIDIC2 và JMdict của EDRDG
  (CC BY-SA 4.0 — https://www.edrdg.org/), danh sách cấp JLPT của Jonathan Waller
  (CC BY — https://www.tanos.co.uk/jlpt/), câu ví dụ Tatoeba (CC BY 2.0 FR — https://tatoeba.org).

### 2. kanji-data — khung 13.108 kanji, cờ thành viên và trường WaniKani

- **Repo:** https://github.com/davidluzgouveia/kanji-data · **Commit:** `00fd707`
- **Được vendor:** `kanji.json` (13.108 mục — khung bao phủ của database), `kanji-jouyou.json` (2.136 khoá),
  `kanji-kyouiku.json` (1.006 khoá), kèm `LICENSE`.
- **Giấy phép:** MIT © 2019 David Gouveia đối với repo biên soạn; dữ liệu nền tảng vẫn theo giấy phép
  gốc của từng nguồn (KANJIDIC của EDRDG, danh sách JLPT của Jonathan Waller, nội dung WaniKani qua WaniKani API).

### 3. KanjidictVN — các trường tiếng Việt

- **Repo:** https://github.com/trungnt2910/KanjiDictVN (từ điển KANJIDIC tiếng Việt cho Yomitan;
  dựa trên KANJIDIC (English) của EDRDG và dữ liệu Từ điển Hán Nôm tại hvdic.thivien.net)
  · **Commit:** không rõ — bản export được vendor không kèm `.git` nên không xác định được commit tương ứng trong repo upstream
- **Được vendor:** `kanji_bank_1.json` (10.000 mục) và `kanji_bank_2.json` (383 mục) từ thư mục `out_vn/`
  của repo upstream — mỗi mục gồm kanji, âm Hán Việt, mảng giải nghĩa và thông tin
  (`Strokes`, `Radical`, `PenStrokes`, `Shape`, `Unicode`), kèm `LICENSE.md` của upstream.
- **Giấy phép:** mã nguồn của repo upstream thuộc giấy phép MIT © 2023 Trung Nguyen (xem
  `sources/kanjidictvn/LICENSE.md`). Theo README upstream, cách đọc và giải nghĩa tiếng Việt thuộc
  quyền của hvdic.thivien.net (© 2001–2025) và KANJIDIC (English) thuộc EDRDG theo giấy phép của họ —
  khi tái phân phối phần tiếng Việt cần tôn trọng các quyền dữ liệu này.

### 4. Bản jouyou đã enrich (`sources/enriched-jouyou/kanji-jouyou.json`)

Bản jouyou trích từ repo `NVL4826/kanji-data-hanviet` (commit `9273e11`) và đã được bổ sung các trường
tiếng Việt (`han_viet`, `giai_nghia`, `bo`, `net_but`, `hinh_thai`, `Unicode`) ở các đợt trước.
Trong build hiện tại đây là nguồn dự phòng cho `han_viet` và nguồn ưu tiên cho các trường tiếng Việt
còn lại; cột `han_viet_source`/`vn_source` ghi rõ nguồn đã dùng cho từng dòng.

### 5. japanese-language-data — bộ thủ cấu thành, số Kangxi và Hán Việt dự phòng

- **Repo:** https://github.com/jkindrix/japanese-language-data · **Commit:** `04014e0`
  (các file được vendor khớp từng byte với upstream tại commit này)
- **Được vendor và thực sự dùng:** chỉ `radicals.json` và `kanji.json` từ bản built của upstream
  (sinh ngày 2026-04-14), kèm `LICENSE` và `ATTRIBUTION.md`. Build chỉ đọc đúng vài trường:
  `kanji_to_radicals` (KRADFILE) cho cột `components`, `radical.classical` của KANJIDIC2 để lấp
  `radical_number`, và `readings_cjk.vietnamese` làm tầng dự phòng cuối cho `han_viet`.
  Các file cross-ref khác của upstream (`words.json` 23k từ JMdict common, `kanji-to-words`,
  `word-to-kanji`, `radical-to-kanji`) **không** được vendor vì trùng với dữ liệu OpenJLPT hiện có
  hoặc suy ra được từ chính hai file trên.
- **Giấy phép:** CC BY-SA 4.0. Dữ liệu nền của EDRDG (KRADFILE/RADKFILE/KANJIDIC2, qua
  scriptin/jmdict-simplified) và nghĩa bộ thủ từ Wikipedia (CC BY-SA 4.0) — xem `LICENSE` và
  `ATTRIBUTION.md` trong thư mục nguồn.

## Cập nhật nguồn

Muốn dùng bản nguồn mới hơn: clone repo gốc ở các URL trên, checkout commit mong muốn,
chép đè đúng các file tương ứng vào `sources/`, cập nhật commit đã pin trong
`scripts/build_database.py`, rồi chạy lại build và đối chiếu `data/db/BUILD-REPORT.md`.

## Cấu trúc thư mục

```text
kanji/
├── README.md                  # Tài liệu này
├── LICENSE                    # Toàn văn CC BY-SA 4.0 chính thức (tải từ creativecommons.org)
├── NOTICE.md                  # Ghi công TASL, thông báo thay đổi và giấy phép từng thành phần
├── .gitignore
├── .github/workflows/test.yml # CI: chạy unittest trên Python 3.12–3.13 khi push/PR
├── tests/                     # Test suite cho build_database.py và lookup_kanji.py
├── scripts/
│   ├── build_database.py      # Dựng database từ sources/
│   └── lookup_kanji.py        # Tool tra cứu kanji
├── sources/                   # Snapshot tối thiểu của các nguồn (xem sources/README.md)
│   ├── README.md
│   ├── openjlpt/              # OpenJLPT @ 0d1d341 — data/json/{kanji,vocab}/, LICENSE, NOTICE.md
│   ├── kanji-data/            # kanji-data @ 00fd707 — kanji.json, kanji-jouyou.json, kanji-kyouiku.json, LICENSE
│   ├── kanjidictvn/           # Export KanjidictVN — kanji_bank_1.json, kanji_bank_2.json, LICENSE.md
│   ├── enriched-jouyou/       # Bản jouyou đã enrich (đầu vào dự phòng của build)
│   └── japanese-language-data/# jkindrix @ 04014e0 — radicals.json, kanji.json, LICENSE, ATTRIBUTION.md
└── data/db/                   # Sản phẩm đã build (tạo lại bằng build_database.py)
    ├── kanji.sqlite           # Database chính: kanji, vocab, kanji_vocab, meta
    ├── kanji.jsonl            # Export phẳng bảng kanji (13.108 dòng)
    ├── vocab.jsonl            # Export phẳng bảng vocab (7.811 dòng)
    └── BUILD-REPORT.md        # Báo cáo đối chiếu nguồn khi build
```

## Lưu ý về độ chính xác dữ liệu

- **Cấp JLPT theo Waller, không chính thức.** Japan Foundation/JLPT không công bố danh sách
  từ/kanji theo cấp N5–N1; cấp độ trong database theo danh sách cộng đồng của Jonathan Waller
  (được OpenJLPT và kanji-data dùng chung, nên việc hai nguồn khớp nhau 2.211/2.211 không phải
  kiểm chứng độc lập).
- **Jouyou đúng 2.136 theo định nghĩa:** cấp 1–6 (1.006 kanji kyouiku) + cấp 8 (1.130 kanji jouyou còn lại).
  Kanji cấp 9–10 hoặc không cấp nằm ngoài jouyou chứ không phải thiếu dữ liệu.
- **Cặp biến thể chữ là hai dòng riêng:** 剥/剝 và 叱/𠮟 — dạng biến thể (剝, 𠮟) có trong OpenJLPT
  và được đánh dấu supplementary; dạng jouyou (剥, 叱) giữ giá trị kanji-data, `jlpt_level` để trống.
- Các xung đột từng được xử lý khi hợp nhất (grade lệch 59, số nét lệch 2, onyomi lệch 10 sau quy đổi
  katakana→hiragana) ghi chi tiết trong `data/db/BUILD-REPORT.md`.
- **`han_viet` lấy từ KANJIDIC2 là tầng dự phòng cuối, chất lượng thấp hơn hai tầng trên:** cách đọc
  tiếng Việt trong KANJIDIC2 thường chỉ có một âm (không có biến thể kiểu `nhật`/`nhựt`) và chưa được
  enrich thủ công; cột `han_viet_source = "kanjidic2"` đánh dấu rõ các dòng này.
- **Bộ thủ cấu thành thiếu ở 952 kanji** không có trong KRADFILE; đồng thời `radical_char` chỉ suy ra
  được cho kanji có trong OpenJLPT (2.383) — các kanji còn lại có `radical_number` nhưng không có ký tự bộ.

## Giấy phép và ghi công

Dữ liệu trong repo này tuân theo giấy phép của từng nguồn gốc (chi tiết trong mục
[Nguồn dữ liệu](#nguồn-dữ-liệu) và [`sources/README.md`](sources/README.md)):

| Thành phần | Giấy phép |
|---|---|
| Dữ liệu OpenJLPT (đọc, nghĩa, cấp JLPT, từ vựng và câu ví dụ) | CC BY-SA 4.0 |
| Repo biên soạn kanji-data (cột `wk_*` và khung 13.108 kanji) | MIT (dữ liệu nền: giấy phép gốc của EDRDG/Waller/WaniKani) |
| Export KanjidictVN (trường tiếng Việt) | MIT cho mã nguồn upstream © 2023 Trung Nguyen; dữ liệu tiếng Việt © hvdic.thivien.net (xem mục 3) |
| Bản jouyou đã enrich | Nội bộ |
| japanese-language-data (bộ thủ cấu thành, số Kangxi, Hán Việt dự phòng) | CC BY-SA 4.0 (dữ liệu nền EDRDG) |

Database hợp nhất trong repo này là **tác phẩm phái sinh đã chỉnh sửa** từ dữ liệu OpenJLPT
(các thay đổi so với bản gốc được liệt kê trong [`NOTICE.md`](NOTICE.md)); phần phái sinh từ OpenJLPT
được phát hành theo **CC BY-SA 4.0** (toàn văn giấy phép chính thức tải từ Creative Commons tại
[`LICENSE`](LICENSE) ở thư mục gốc — trùng byte với `sources/openjlpt/LICENSE`; phạm vi áp dụng
ghi trong [`NOTICE.md`](NOTICE.md)), và phải được ghi công khi tái phân phối, ví dụ:

> Contains data from [OpenJLPT](https://github.com/evanclan/OpenJLPT) (CC BY-SA 4.0), which uses
> JMdict and KANJIDIC2 (EDRDG), Jonathan Waller's JLPT lists, and Tatoeba.

Xem đầy đủ điều khoản và ghi nhận nguồn nền trong [`sources/openjlpt/NOTICE.md`](sources/openjlpt/NOTICE.md);
bản ghi công TASL và danh sách thay đổi so với bản gốc nằm trong [`NOTICE.md`](NOTICE.md) ở thư mục gốc.
