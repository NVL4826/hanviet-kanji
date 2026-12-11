#!/usr/bin/env python3
"""Build the unified kanji database from the vendored source snapshots.

Vendored source snapshots under sources/ (only the files this build reads;
see sources/README.md for upstream URLs, pinned commits and licenses):
  - sources/openjlpt/        evanclan/OpenJLPT @ 0d1d341 (KANJIDIC2/JMdict/Waller/Tatoeba, CC BY-SA 4.0)
  - sources/kanji-data/      davidluzgouveia/kanji-data @ 00fd707 (KANJIDIC + JLPT + WaniKani, MIT)
  - sources/kanjidictvn/     https://github.com/trungnt2910/KanjiDictVN export (Yomitan kanji_bank format, commit unknown)
  - sources/enriched-jouyou/ previously enriched jouyou (manual han_viet decisions)
  - sources/japanese-language-data/ jkindrix/japanese-language-data @ 04014e0
    (only radicals.json + kanji.json are read, and only for component radicals,
    classical radical numbers, and KANJIDIC2 Vietnamese readings as a last-resort
    han_viet fallback; CC BY-SA 4.0 / EDRDG)

Grammar data from OpenJLPT is intentionally NOT ingested: this database is about kanji,
vocabulary is kept only as a source of example words for kanji.

Outputs:
  data/db/kanji.sqlite
  data/db/kanji.jsonl
  data/db/vocab.jsonl
  data/db/BUILD-REPORT.md
"""

import json
import sqlite3
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "db"

# Kanji entries in OpenJLPT that use a variant codepoint instead of the jouyou form.
# Both forms exist as separate rows in kanji-data full, so no remapping is needed;
# this list is only used for the build report.
VARIANT_PAIRS = [("剥", "剝"), ("叱", "𠮟")]

KANJI_COLUMNS = [
    "character", "strokes", "grade", "freq", "jlpt_level",
    "is_supplementary", "is_jouyou", "is_kyouiku", "in_jlpt",
    "radical_char", "radical_number", "radical_vn", "components",
    "onyomi", "kunyomi", "nanori", "meanings_en",
    "han_viet", "han_viet_source", "giai_nghia", "net_but", "hinh_thai",
    "wk_level", "wk_meanings", "wk_readings_on", "wk_readings_kun", "wk_radicals",
    "vn_source",
]

KANA_EXCEPTIONS = {
    "ヵ": "ゕ", "ヶ": "け", "ヮ": "ゎ", "ヰ": "ゐ", "ヱ": "ゑ", "ヲ": "を",
}


def kata2hira(s: str) -> str:
    out = []
    for c in s:
        if c in KANA_EXCEPTIONS:
            out.append(KANA_EXCEPTIONS[c])
        elif "ァ" <= c <= "ン":
            out.append(chr(ord(c) - 0x60))
        else:
            out.append(c)
    return "".join(out)


def load_json(path: Path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


JKINDRIX_COMMIT = "04014e0 (vendored snapshot, see sources/README.md)"


def normalize_vietnamese_readings(values) -> list:
    """Normalise KANJIDIC2 Vietnamese readings to the han_viet convention:
    NFC, stripped, lowercased, de-duplicated (order preserved)."""
    out = []
    for v in values or []:
        if not isinstance(v, str):
            continue
        v = unicodedata.normalize("NFC", v).strip().lower()
        if v and v not in out:
            out.append(v)
    return out


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # ---------- Load sources ----------
    kd_full = load_json(ROOT / "sources" / "kanji-data" / "kanji.json")
    kd_jouyou = load_json(ROOT / "sources" / "kanji-data" / "kanji-jouyou.json")
    kd_kyouiku = load_json(ROOT / "sources" / "kanji-data" / "kanji-kyouiku.json")

    oj_kanji = {}
    for n in range(1, 6):
        for e in load_json(ROOT / "sources" / "openjlpt" / "data" / "json" / "kanji" / f"n{n}.json"):
            oj_kanji[e["character"]] = e
    oj_meta = load_json(ROOT / "sources" / "openjlpt" / "data" / "json" / "meta.json")

    oj_vocab = []
    for n in range(1, 6):
        oj_vocab.extend(load_json(ROOT / "sources" / "openjlpt" / "data" / "json" / "vocab" / f"n{n}.json"))

    vn_raw = {}
    for bank in ("kanji_bank_1.json", "kanji_bank_2.json"):
        for item in load_json(ROOT / "sources" / "kanjidictvn" / bank):
            vn_raw[item[0]] = item

    enriched = load_json(ROOT / "sources" / "enriched-jouyou" / "kanji-jouyou.json")

    # jkindrix/japanese-language-data: only two files are ingested, and only
    # selected fields (see README "Nguồn dữ liệu" for the rationale).
    jk_radicals_data = load_json(ROOT / "sources" / "japanese-language-data" / "radicals.json")
    components_map = jk_radicals_data.get("kanji_to_radicals") or {}
    jk_kanji_data = load_json(ROOT / "sources" / "japanese-language-data" / "kanji.json")
    jk_kanji = {
        e["character"]: e
        for e in jk_kanji_data.get("kanji", [])
        if isinstance(e, dict) and e.get("character")
    }

    jouyou_set = set(kd_jouyou)
    kyouiku_set = set(kd_kyouiku)

    # ---------- Conflict / coverage statistics (for the report) ----------
    stats = Counter()
    grade_diffs, stroke_diffs, onyomi_diffs = [], [], []
    for ch, e in oj_kanji.items():
        kd = kd_full.get(ch)
        if kd is None:
            stats["oj_kanji_not_in_kd_full"] += 1
            continue
        if e.get("grade") != kd.get("grade"):
            grade_diffs.append(ch)
        if e.get("strokes") != kd.get("strokes"):
            stroke_diffs.append(ch)
        oj_on = {kata2hira(x) for x in e.get("onyomi", [])}
        kd_on = set(kd.get("readings_on") or [])
        if oj_on != kd_on:
            onyomi_diffs.append(ch)
        if kd.get("jlpt_new") and int(e["level"][1:]) == kd["jlpt_new"]:
            stats["level_agree"] += 1
        elif kd.get("jlpt_new"):
            stats["level_disagree"] += 1

    enriched_hv_diff = sum(
        1 for ch, v in enriched.items()
        if ch in vn_raw and v.get("han_viet") != (vn_raw[ch][1] or "").split()
    )

    # Cross-check component radicals: radicals.json (KRADFILE) is authoritative
    # here; kanji.json carries the same mapping as radical_components.
    components_mismatch = [
        ch for ch, comps in components_map.items()
        if ch in jk_kanji and list(comps or []) != list(jk_kanji[ch].get("radical_components") or [])
    ]

    # ---------- Merge kanji ----------
    rows = []
    for ch, kd in kd_full.items():
        oj = oj_kanji.get(ch)
        enr = enriched.get(ch)
        vn = vn_raw.get(ch)

        jk = jk_kanji.get(ch)

        # Vietnamese fields: other fields prefer the previously enriched jouyou
        # then raw KanjidictVN. Exception (per user instruction): han_viet prefers
        # raw KanjidictVN; the enriched/manual han_viet is only a fallback when the
        # raw entry is missing or empty. As a last resort, KANJIDIC2 Vietnamese
        # readings (via jkindrix kanji.json) fill han_viet where both above miss.
        raw_han_viet = vn[1].split() if (vn is not None and vn[1]) else []
        enr_han_viet = (enr.get("han_viet") or []) if enr is not None else []
        jk_han_viet = (
            normalize_vietnamese_readings((jk.get("readings_cjk") or {}).get("vietnamese"))
            if jk is not None else []
        )
        if raw_han_viet:
            han_viet = raw_han_viet
            han_viet_source = "kanjidictvn"
        elif enr_han_viet:
            han_viet = enr_han_viet
            han_viet_source = "enriched-jouyou"
        elif jk_han_viet:
            han_viet = jk_han_viet
            han_viet_source = "kanjidic2"
        else:
            han_viet = []
            han_viet_source = None

        if enr is not None:
            giai_nghia = enr.get("giai_nghia") or []
            bo_vn = enr.get("bo") or ""
            net_but = enr.get("net_but") or ""
            hinh_thai = enr.get("hinh_thai") or ""
            vn_source = "enriched-jouyou"
        elif vn is not None:
            giai_nghia = vn[4] or []
            meta_vn = vn[5] if isinstance(vn[5], dict) else {}
            bo_vn = meta_vn.get("Radical", "")
            net_but = meta_vn.get("PenStrokes", "")
            hinh_thai = meta_vn.get("Shape", "")
            vn_source = "kanjidictvn"
        else:
            giai_nghia = []
            bo_vn = net_but = hinh_thai = ""
            vn_source = None

        if enr is not None and not bo_vn and vn is not None:
            bo_vn = (vn[5].get("Radical", "") if isinstance(vn[5], dict) else "")
        if enr is not None and not net_but and vn is not None:
            net_but = (vn[5].get("PenStrokes", "") if isinstance(vn[5], dict) else "")

        is_supp = bool(oj and oj.get("supplementary"))
        # Only the final jlpt_level column is kept (old jlpt_old and the raw
        # Waller level were dropped as redundant); in_jlpt below still records
        # Waller-list membership, and is_supplementary marks assigned levels.
        waller_level = f"N{kd['jlpt_new']}" if kd.get("jlpt_new") else None
        if oj is not None:
            jlpt_level = oj["level"]
        else:
            jlpt_level = waller_level

        if oj is not None:
            onyomi = [kata2hira(x) for x in oj.get("onyomi", [])]
            kunyomi = oj.get("kunyomi", [])
            meanings = oj.get("meanings", [])
            strokes = oj.get("strokes")
            grade = oj.get("grade")
            freq = oj.get("freq")
            radical_char = oj.get("radical")
            radical_number = oj.get("radical_number")
            nanori = oj.get("nanori") or []
        else:
            onyomi = kd.get("readings_on") or []
            kunyomi = kd.get("readings_kun") or []
            meanings = kd.get("meanings") or []
            strokes = kd.get("strokes")
            grade = kd.get("grade")
            freq = kd.get("freq")
            radical_char = None
            radical_number = None
            nanori = []

        # Fill the classical (Kangxi) radical number from KANJIDIC2 via
        # jkindrix kanji.json where OpenJLPT has none. radical_char is NOT
        # synthesised from the number: several radical variants share one
        # classical number, so the character cannot be derived unambiguously.
        if radical_number is None and jk is not None:
            classical = (jk.get("radical") or {}).get("classical")
            if classical is not None:
                radical_number = classical
                stats["radical_number_filled"] += 1

        rows.append({
            "character": ch,
            "strokes": strokes,
            "grade": grade,
            "freq": freq,
            "jlpt_level": jlpt_level,
            "is_supplementary": 1 if is_supp else 0,
            "is_jouyou": 1 if ch in jouyou_set else 0,
            "is_kyouiku": 1 if ch in kyouiku_set else 0,
            "in_jlpt": 1 if waller_level else 0,
            "radical_char": radical_char,
            "radical_number": radical_number,
            "radical_vn": bo_vn or None,
            "components": list(components_map.get(ch) or []),
            "onyomi": onyomi,
            "kunyomi": kunyomi,
            "nanori": nanori,
            "meanings_en": meanings,
            "han_viet": han_viet,
            "han_viet_source": han_viet_source,
            "giai_nghia": giai_nghia,
            "net_but": net_but or None,
            "hinh_thai": hinh_thai or None,
            "wk_level": kd.get("wk_level"),
            "wk_meanings": kd.get("wk_meanings"),
            "wk_readings_on": kd.get("wk_readings_on"),
            "wk_readings_kun": kd.get("wk_readings_kun"),
            "wk_radicals": kd.get("wk_radicals"),
            "vn_source": vn_source,
        })

    # ---------- kanji <-> vocab links (vocab words containing the kanji) ----------
    kanji_chars = {r["character"] for r in rows}
    links = set()
    for v in oj_vocab:
        word = v.get("word", "")
        for ch in set(word):
            if ch in kanji_chars:
                links.add((ch, v["id"]))

    # ---------- Write SQLite ----------
    db_path = OUT_DIR / "kanji.sqlite"
    if db_path.exists():
        db_path.unlink()
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA journal_mode=OFF")
    con.execute("PRAGMA synchronous=OFF")
    con.executescript(
        """
        CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE kanji (
            character TEXT PRIMARY KEY,
            strokes INTEGER, grade INTEGER, freq INTEGER,
            jlpt_level TEXT,
            is_supplementary INTEGER, is_jouyou INTEGER, is_kyouiku INTEGER, in_jlpt INTEGER,
            radical_char TEXT, radical_number INTEGER, radical_vn TEXT, components TEXT,
            onyomi TEXT, kunyomi TEXT, nanori TEXT, meanings_en TEXT,
            han_viet TEXT, han_viet_source TEXT, giai_nghia TEXT, net_but TEXT, hinh_thai TEXT,
            wk_level INTEGER, wk_meanings TEXT, wk_readings_on TEXT, wk_readings_kun TEXT, wk_radicals TEXT,
            vn_source TEXT
        );
        CREATE TABLE vocab (
            id TEXT PRIMARY KEY, word TEXT, reading TEXT, romaji TEXT,
            meanings TEXT, level TEXT, pos TEXT, jmdict_id INTEGER,
            examples TEXT, other_forms TEXT, other_readings TEXT
        );
        CREATE TABLE kanji_vocab (
            character TEXT, vocab_id TEXT,
            PRIMARY KEY (character, vocab_id)
        );
        CREATE INDEX idx_kanji_jlpt ON kanji(jlpt_level);
        CREATE INDEX idx_kanji_jouyou ON kanji(is_jouyou);
        CREATE INDEX idx_vocab_word ON vocab(word);
        CREATE INDEX idx_vocab_reading ON vocab(reading);
        """
    )
    meta_items = {
        "openjlpt_commit": "0d1d341 (vendored snapshot, see sources/README.md)",
        "openjlpt_version": oj_meta.get("version", ""),
        "kanjidic2_version": (oj_meta.get("sources", {}).get("kanjidic2", {}) or {}).get("database_version", ""),
        "kanji_data_commit": "00fd707 (vendored snapshot, see sources/README.md)",
        "kanjidictvn_source": "https://github.com/trungnt2910/KanjiDictVN export (sources/kanjidictvn/, commit unknown)",
        "built_from": "scripts/build_database.py",
        "openjlpt_data_license": "CC BY-SA 4.0 https://creativecommons.org/licenses/by-sa/4.0/ (see root LICENSE and NOTICE.md)",
        "japanese_language_data_commit": JKINDRIX_COMMIT,
        "japanese_language_data_license": "CC BY-SA 4.0 (EDRDG KRADFILE/RADKFILE/KANJIDIC2 underlying; see sources/japanese-language-data/LICENSE and ATTRIBUTION.md)",
        "grammar_included": "no (kanji database; OpenJLPT grammar intentionally not ingested)",
    }
    con.executemany("INSERT INTO meta VALUES (?,?)", meta_items.items())

    list_cols = {"onyomi", "kunyomi", "nanori", "meanings_en", "han_viet", "giai_nghia",
                 "wk_meanings", "wk_readings_on", "wk_readings_kun", "wk_radicals", "components"}
    cols = list(rows[0].keys()) if rows else KANJI_COLUMNS
    con.executemany(
        f"INSERT INTO kanji ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
        [
            tuple(
                json.dumps(r[c], ensure_ascii=False) if c in list_cols else r[c]
                for c in cols
            )
            for r in rows
        ],
    )
    con.executemany(
        "INSERT INTO vocab VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        [
            (
                v["id"], v.get("word"), v.get("reading"), v.get("romaji"),
                json.dumps(v.get("meanings", []), ensure_ascii=False),
                v.get("level"),
                json.dumps(v.get("pos", []), ensure_ascii=False),
                v.get("jmdict_id"),
                json.dumps(v.get("examples", []), ensure_ascii=False),
                json.dumps(v.get("other_forms", []), ensure_ascii=False),
                json.dumps(v.get("other_readings", []), ensure_ascii=False),
            )
            for v in oj_vocab
        ],
    )
    con.executemany("INSERT INTO kanji_vocab VALUES (?,?)", sorted(links))
    con.commit()

    # ---------- JSONL exports ----------
    with open(OUT_DIR / "kanji.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(OUT_DIR / "vocab.jsonl", "w", encoding="utf-8") as f:
        for v in oj_vocab:
            f.write(json.dumps(v, ensure_ascii=False) + "\n")

    # ---------- Report ----------
    def count(pred):
        return sum(1 for r in rows if pred(r))

    report = f"""# Build report — kanji database

Built by `scripts/build_database.py` from pinned sources (see `meta` table in the
SQLite file for commit hashes). Grammar is intentionally excluded.

## Counts

| Source | Entries |
|---|---|
| kanji-data full (kanji universe) | {len(kd_full)} |
| kanji-data jouyou | {len(kd_jouyou)} |
| kanji-data kyouiku | {len(kd_kyouiku)} |
| OpenJLPT kanji | {len(oj_kanji)} |
| OpenJLPT kanji supplementary (jouyou missing from Waller lists) | {sum(1 for e in oj_kanji.values() if e.get('supplementary'))} |
| OpenJLPT vocab | {len(oj_vocab)} |
| KanjidictVN entries | {len(vn_raw)} |
| kanji_vocab links | {len(links)} |
| japanese-language-data radicals | {len(jk_radicals_data.get('radicals') or [])} |
| japanese-language-data kanji | {len(jk_kanji)} |

## DB coverage

- is_jouyou: {count(lambda r: r['is_jouyou'])}
- is_kyouiku: {count(lambda r: r['is_kyouiku'])}
- in_jlpt (Waller level present): {count(lambda r: r['in_jlpt'])}
- is_supplementary: {count(lambda r: r['is_supplementary'])}
- With han_viet: {count(lambda r: bool(r['han_viet']))} (from KanjidictVN: {count(lambda r: r['han_viet_source'] == 'kanjidictvn')}, from enriched jouyou fallback: {count(lambda r: r['han_viet_source'] == 'enriched-jouyou')}, from KANJIDIC2 last-resort fallback: {count(lambda r: r['han_viet_source'] == 'kanjidic2')})
- With giai_nghia: {count(lambda r: bool(r['giai_nghia']))}
- With radical_vn: {count(lambda r: bool(r['radical_char'] or r['radical_vn']))}
- With components (KRADFILE via japanese-language-data): {count(lambda r: bool(r['components']))}
- With radical_number: {count(lambda r: r['radical_number'] is not None)} (filled from KANJIDIC2 classical number where OpenJLPT had none: {stats['radical_number_filled']})
- With net_but: {count(lambda r: bool(r['net_but']))}
- With nanori: {count(lambda r: bool(r['nanori']))}
- JLPT level distribution: {dict(Counter(r['jlpt_level'] for r in rows if r['jlpt_level']))}
- No JLPT level: {count(lambda r: not r['jlpt_level'])}

## Cross-source agreement (OpenJLPT vs kanji-data)

- JLPT level agree: {stats['level_agree']}, disagree: {stats['level_disagree']}
  (both derive from the same Waller/tanos lists, so agreement is expected, not independent validation)
- grade differs: {len(grade_diffs)} (newer KANJIDIC2 in OpenJLPT wins)
- strokes differs: {len(stroke_diffs)} {stroke_diffs}
- onyomi differs (after katakana->hiragana): {len(onyomi_diffs)} {onyomi_diffs[:10]}
- OpenJLPT kanji not found in kanji-data full: {stats['oj_kanji_not_in_kd_full']}
- Component radicals mismatch (radicals.json vs kanji.json radical_components): {len(components_mismatch)} {components_mismatch[:10]}

## Vietnamese fields

- Source priority for han_viet: raw KanjidictVN > previously enriched jouyou >
  KANJIDIC2 Vietnamese readings (last resort, via japanese-language-data kanji.json)
  (per user instruction: KanjidictVN wins over manual han_viet).
- Enriched jouyou han_viet differs from raw KanjidictVN on {enriched_hv_diff} of its
  entries; on those entries the raw KanjidictVN value is now used, and the manual
  value survives only where the raw entry is missing/empty. Where both are
  missing/empty, the KANJIDIC2 Vietnamese reading is used (NFC-normalised,
  lowercased), tagged han_viet_source = 'kanjidic2'.
- Other Vietnamese fields (giai_nghia, radical_vn, net_but, hinh_thai):
  enriched jouyou > raw KanjidictVN.
- Variant pairs present as separate rows in KANJIDIC2: {VARIANT_PAIRS}.
  OpenJLPT lists the variant form as supplementary (剝, 𠮟); the jouyou form
  (剥, 叱) has no OpenJLPT entry and keeps kanji-data values.

## Provenance / licensing

- OpenJLPT: CC BY-SA 4.0 (JMdict + KANJIDIC2/EDRDG, Waller lists CC BY, Tatoeba CC BY 2.0 FR).
  This database is an adapted derivative of the OpenJLPT data, released under CC BY-SA 4.0
  for the OpenJLPT-derived material (see root LICENSE and NOTICE.md for attribution and changes).
- kanji-data: MIT (underlying data remains KANJIDIC/JLPT/WaniKani derived).
- japanese-language-data (vendored in sources/japanese-language-data/):
  https://github.com/jkindrix/japanese-language-data @ {JKINDRIX_COMMIT.split()[0]}.
  Only radicals.json (KRADFILE component radicals) and kanji.json (KANJIDIC2
  classical radical numbers + Vietnamese readings) are ingested, under CC BY-SA 4.0
  (EDRDG underlying); see the vendored LICENSE and ATTRIBUTION.md there.
- KanjidictVN export (vendored in sources/kanjidictvn/): https://github.com/trungnt2910/KanjiDictVN
  (commit unknown — the provided export has no git history). Upstream code is MIT
  (c) 2023 Trung Nguyen, vendored as sources/kanjidictvn/LICENSE.md; per the upstream
  README the Vietnamese readings/glosses are (c) 2001-2025 hvdic.thivien.net and the
  underlying KANJIDIC (English) belongs to EDRDG under their license.
"""
    (OUT_DIR / "BUILD-REPORT.md").write_text(report, encoding="utf-8")

    con.close()
    print(f"kanji rows: {len(rows)}")
    print(f"vocab rows: {len(oj_vocab)}")
    print(f"kanji_vocab links: {len(links)}")
    print(f"Wrote {db_path} and JSONL exports + BUILD-REPORT.md in {OUT_DIR}")


if __name__ == "__main__":
    main()
