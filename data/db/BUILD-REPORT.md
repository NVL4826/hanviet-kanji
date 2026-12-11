# Build report — kanji database

Built by `scripts/build_database.py` from pinned sources (see `meta` table in the
SQLite file for commit hashes). Grammar is intentionally excluded.

## Counts

| Source | Entries |
|---|---|
| kanji-data full (kanji universe) | 13108 |
| kanji-data jouyou | 2136 |
| kanji-data kyouiku | 1006 |
| OpenJLPT kanji | 2383 |
| OpenJLPT kanji supplementary (jouyou missing from Waller lists) | 172 |
| OpenJLPT vocab | 7811 |
| KanjidictVN entries | 10383 |
| kanji_vocab links | 11169 |
| japanese-language-data radicals | 253 |
| japanese-language-data kanji | 13108 |

## DB coverage

- is_jouyou: 2136
- is_kyouiku: 1006
- in_jlpt (Waller level present): 2211
- is_supplementary: 172
- With han_viet: 11537 (from KanjidictVN: 9991, from enriched jouyou fallback: 1, from KANJIDIC2 last-resort fallback: 1545)
- With giai_nghia: 8875
- With radical_vn: 10383
- With components (KRADFILE via japanese-language-data): 12156
- With radical_number: 13108 (filled from KANJIDIC2 classical number where OpenJLPT had none: 10725)
- With net_but: 10349
- With nanori: 1071
- JLPT level distribution: {'N5': 84, 'N4': 169, 'N1': 1345, 'N2': 398, 'N3': 387}
- No JLPT level: 10725

## Cross-source agreement (OpenJLPT vs kanji-data)

- JLPT level agree: 2211, disagree: 0
  (both derive from the same Waller/tanos lists, so agreement is expected, not independent validation)
- grade differs: 59 (newer KANJIDIC2 in OpenJLPT wins)
- strokes differs: 2 ['衷', '稽']
- onyomi differs (after katakana->hiragana): 10 ['貞', '尺', '旺', '剝', '𠮟', '布', '瓶', '打', '馬', '八']
- OpenJLPT kanji not found in kanji-data full: 0
- Component radicals mismatch (radicals.json vs kanji.json radical_components): 0 []

## Vietnamese fields

- Source priority for han_viet: raw KanjidictVN > previously enriched jouyou >
  KANJIDIC2 Vietnamese readings (last resort, via japanese-language-data kanji.json)
  (per user instruction: KanjidictVN wins over manual han_viet).
- Enriched jouyou han_viet differs from raw KanjidictVN on 498 of its
  entries; on those entries the raw KanjidictVN value is now used, and the manual
  value survives only where the raw entry is missing/empty. Where both are
  missing/empty, the KANJIDIC2 Vietnamese reading is used (NFC-normalised,
  lowercased), tagged han_viet_source = 'kanjidic2'.
- Other Vietnamese fields (giai_nghia, radical_vn, net_but, hinh_thai):
  enriched jouyou > raw KanjidictVN.
- Variant pairs present as separate rows in KANJIDIC2: [('剥', '剝'), ('叱', '𠮟')].
  OpenJLPT lists the variant form as supplementary (剝, 𠮟); the jouyou form
  (剥, 叱) has no OpenJLPT entry and keeps kanji-data values.

## Provenance / licensing

- OpenJLPT: CC BY-SA 4.0 (JMdict + KANJIDIC2/EDRDG, Waller lists CC BY, Tatoeba CC BY 2.0 FR).
  This database is an adapted derivative of the OpenJLPT data, released under CC BY-SA 4.0
  for the OpenJLPT-derived material (see root LICENSE and NOTICE.md for attribution and changes).
- kanji-data: MIT (underlying data remains KANJIDIC/JLPT/WaniKani derived).
- japanese-language-data (vendored in sources/japanese-language-data/):
  https://github.com/jkindrix/japanese-language-data @ 04014e0.
  Only radicals.json (KRADFILE component radicals) and kanji.json (KANJIDIC2
  classical radical numbers + Vietnamese readings) are ingested, under CC BY-SA 4.0
  (EDRDG underlying); see the vendored LICENSE and ATTRIBUTION.md there.
- KanjidictVN export (vendored in sources/kanjidictvn/): https://github.com/trungnt2910/KanjiDictVN
  (commit unknown — the provided export has no git history). Upstream code is MIT
  (c) 2023 Trung Nguyen, vendored as sources/kanjidictvn/LICENSE.md; per the upstream
  README the Vietnamese readings/glosses are (c) 2001-2025 hvdic.thivien.net and the
  underlying KANJIDIC (English) belongs to EDRDG under their license.
