# NOTICE — Attribution and licensing

## Tác phẩm phái sinh và ghi công (CC BY-SA 4.0)

Phần dữ liệu phái sinh từ [OpenJLPT](https://github.com/evanclan/OpenJLPT) trong repo này
(snapshot tại `sources/openjlpt/`, và các trường được hợp nhất vào `data/db/`) được phát hành
theo giấy phép **CC BY-SA 4.0** — xem file `LICENSE` ở thư mục gốc và bản văn toàn văn tại
`sources/openjlpt/LICENSE` (hoặc https://creativecommons.org/licenses/by-sa/4.0/).

Ghi công yêu cầu (TASL):

- **Tác giả/nguồn được ghi công:** OpenJLPT; JMdict và KANJIDIC2 (Electronic Dictionary Research
  and Development Group — EDRDG); Jonathan Waller (danh sách cấp JLPT); Tatoeba (câu ví dụ).
- **Thông báo bản quyền và miễn trừ bảo hành:** giữ nguyên văn bản giấy phép tại
  `sources/openjlpt/LICENSE`, bao gồm điều khoản miễn trừ bảo hành (mục 7 của CC BY-SA 4.0);
  xem thêm `sources/openjlpt/NOTICE.md` của upstream.
- **Liên kết nguồn:** https://github.com/evanclan/OpenJLPT · https://www.edrdg.org/ ·
  https://www.tanos.co.uk/jlpt/ · https://tatoeba.org
- **Tên và liên kết giấy phép:** Creative Commons Attribution-ShareAlike 4.0 International,
  https://creativecommons.org/licenses/by-sa/4.0/
- **Đã chỉnh sửa:** xem mục dưới.

Câu ghi công mẫu:

> Contains data from [OpenJLPT](https://github.com/evanclan/OpenJLPT) (CC BY-SA 4.0), which uses
> JMdict and KANJIDIC2 (EDRDG), Jonathan Waller's JLPT lists, and Tatoeba.

## Thay đổi so với bản gốc OpenJLPT

Database trong repo này là **bản phái sinh đã chỉnh sửa** từ dữ liệu OpenJLPT, với các thay đổi chính:

- Hợp nhất dữ liệu OpenJLPT với kanji-data (khung 13.108 kanji, trường WaniKani, cờ jouyou/kyouiku)
  và KanjidictVN (các trường tiếng Việt) tại `scripts/build_database.py`; trường nào thắng khi xung
  đột được ghi trong `data/db/BUILD-REPORT.md`.
- Bổ sung chọn lọc từ [japanese-language-data](https://github.com/jkindrix/japanese-language-data)
  (`@04014e0`, chỉ `radicals.json` + `kanji.json`): bộ thủ cấu thành KRADFILE (cột `components`),
  số Kangxi cổ điển lấp chỗ `radical_number` còn trống, và cách đọc tiếng Việt của KANJIDIC2 làm
  tầng dự phòng cuối cho `han_viet` (đã chuẩn hoá NFC/lowercase, đánh dấu `han_viet_source =
  "kanjidic2"`). Các trường còn lại của nguồn này không được đưa vào database.
- Chuẩn hoá âm on về hiragana khi hợp nhất; loại bỏ các trường trùng lặp của schema
  (`jlpt_old`, `waller_level`, `unicode`, `oj_words`) và bổ sung các cột cờ/provenance
  (`is_jouyou`, `is_kyouiku`, `in_jlpt`, `is_supplementary`, `han_viet_source`, `vn_source`).
- Cố ý loại dữ liệu ngữ pháp khỏi database (phạm vi dự án là kanji; từ vựng giữ lại làm nguồn ví dụ).
- Chỉ phát hành snapshot tối thiểu của OpenJLPT tại `sources/openjlpt/` (các file JSON kanji/vocab
  theo cấp và `meta.json`) thay vì toàn bộ repo upstream, tại commit `0d1d341`.

## Các thành phần nguồn khác

| Thành phần | Giấy phép |
|---|---|
| Snapshot `sources/openjlpt/` và phần phái sinh từ đó trong `data/db/` | CC BY-SA 4.0 (xem trên) |
| `sources/kanji-data/` và các cột `wk_*` | MIT © 2019 David Gouveia (xem `sources/kanji-data/LICENSE`); dữ liệu nền: KANJIDIC của EDRDG, danh sách JLPT của Jonathan Waller, nội dung WaniKani |
| `sources/kanjidictvn/` (xuất xứ https://github.com/trungnt2910/KanjiDictVN) | Mã nguồn upstream: MIT © 2023 Trung Nguyen (xem `sources/kanjidictvn/LICENSE.md`); cách đọc/giải nghĩa tiếng Việt: © 2001–2025 hvdic.thivien.net; KANJIDIC (English) thuộc EDRDG theo giấy phép của họ |
| `sources/enriched-jouyou/` | Dữ liệu nội bộ |
| `sources/japanese-language-data/` (chỉ `radicals.json`, `kanji.json`) | CC BY-SA 4.0 (© các đóng góp viên của jkindrix/japanese-language-data; dùng tại commit `04014e0`, xem `sources/japanese-language-data/LICENSE` và `ATTRIBUTION.md`); dữ liệu nền: KRADFILE/RADKFILE/KANJIDIC2 của EDRDG (qua scriptin/jmdict-simplified), nghĩa bộ thủ từ Wikipedia “Kangxi radicals” CC BY-SA 4.0 |
| Mã nguồn trong `scripts/` | Không thuộc phạm vi giấy phép dữ liệu CC BY-SA ở trên |

## Các lưu ý

- Repo này không ngụ ý được bất kỳ tác giả nguồn nào bảo trợ hay chứng thực.
- Giấy phép EDRDG (áp dụng cho KRADFILE/RADKFILE/KANJIDIC2) yêu cầu các ứng dụng từ điển hướng web
  cập nhật dữ liệu tối thiểu hằng tháng — nếu tái phân phối dưới dạng web service, cần lưu ý nghĩa vụ này.
- Không áp dụng biện pháp quản lý quyền kỹ thuật số (DRM) hay điều khoản bổ sung nào nhằm hạn chế
  các quyền mà CC BY-SA 4.0 cấp cho thành phần dữ liệu OpenJLPT.
