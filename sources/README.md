# Nguồn dữ liệu đã vendor (`sources/`)

Thư mục này chứa **snapshot tối thiểu** của các nguồn bên ngoài — chỉ gồm đúng các file mà
`scripts/build_database.py` đọc, cộng file giấy phép/ghi công của từng nguồn. Repo gốc của các
nguồn **không** nằm trong repo này; muốn đối chiếu hoặc cập nhật dữ liệu thì lấy từ các URL dưới đây
rồi thay thế các file tương ứng trong thư mục này (và cập nhật commit đã pin trong
`scripts/build_database.py` cho khớp).

| Thư mục | Nguồn gốc | Commit đã pin | Giấy phép | File được vendor |
|---|---|---|---|---|
| `openjlpt/` | https://github.com/evanclan/OpenJLPT | `0d1d341` (dữ liệu 0.3.0) | CC BY-SA 4.0 — xem `openjlpt/LICENSE`, `openjlpt/NOTICE.md` | `data/json/kanji/n{1..5}.json`, `data/json/vocab/n{1..5}.json`, `data/json/meta.json` |
| `kanji-data/` | https://github.com/davidluzgouveia/kanji-data | `00fd707` | MIT © 2019 David Gouveia — xem `kanji-data/LICENSE` (dữ liệu nền tảng: KANJIDIC/EDRDG, danh sách JLPT của Jonathan Waller, WaniKani API) | `kanji.json`, `kanji-jouyou.json`, `kanji-kyouiku.json` |
| `kanjidictvn/` | [trungnt2910/KanjiDictVN](https://github.com/trungnt2910/KanjiDictVN) (từ điển KANJIDIC tiếng Việt cho Yomitan; dựa trên KANJIDIC của EDRDG và dữ liệu Từ điển Hán Nôm hvdic.thivien.net) | không rõ — bản export được vendor không kèm `.git` | MIT © 2023 Trung Nguyen cho mã nguồn upstream (xem `kanjidictvn/LICENSE.md`); cách đọc/giải nghĩa tiếng Việt thuộc © 2001–2025 hvdic.thivien.net theo README upstream | `kanji_bank_1.json`, `kanji_bank_2.json`, `LICENSE.md` |
| `enriched-jouyou/` | Dữ liệu nội bộ có từ trước: bản jouyou trích từ repo `NVL4826/kanji-data-hanviet` (commit `9273e11`) rồi enrich thêm trường tiếng Việt ở các đợt trước | — | Nội bộ (dùng làm phương án dự phòng cho `han_viet` và nguồn ưu tiên cho các trường tiếng Việt còn lại) | `kanji-jouyou.json` |
| `japanese-language-data/` | [jkindrix/japanese-language-data](https://github.com/jkindrix/japanese-language-data) (tập dữ liệu built sẵn, aggregated từ JMdict/KANJIDIC2/KRADFILE/Waller/Tatoeba) | `04014e0` (các file khớp từng byte với upstream tại commit này) | CC BY-SA 4.0 — xem `japanese-language-data/LICENSE`, `japanese-language-data/ATTRIBUTION.md` (dữ liệu nền: KRADFILE/RADKFILE/KANJIDIC2 của EDRDG, qua scriptin/jmdict-simplified; nghĩa bộ thủ Wikipedia CC BY-SA 4.0) | `radicals.json`, `kanji.json` |

## Ghi công bắt buộc

Dữ liệu OpenJLPT là phái sinh của dữ liệu CC BY-SA 4.0. Khi tái phân phối database này cần ghi công,
ví dụ: *Contains data from [OpenJLPT](https://github.com/evanclan/OpenJLPT) (CC BY-SA 4.0), which uses
JMdict and KANJIDIC2 (EDRDG), Jonathan Waller's JLPT lists, and Tatoeba.* — và phát hành phần phái sinh
theo CC BY-SA 4.0. Chi tiết xem `openjlpt/NOTICE.md`. Phần `kanji-data/` phải kèm thông báo bản quyền
và giấy phép MIT trong `kanji-data/LICENSE`. Phần bộ thủ cấu thành, số Kangxi và Hán Việt dự phòng từ
`japanese-language-data/` phải kèm ghi công theo `japanese-language-data/ATTRIBUTION.md` của upstream
(gồm EDRDG cho KRADFILE/RADKFILE/KANJIDIC2).
