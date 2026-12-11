#!/usr/bin/env python3
"""Test suite cho scripts/build_database.py.

Chạy bằng cả unittest lẫn pytest (thống nhất phong cách với test_lookup_kanji.py):
    python3 -m unittest discover -s tests -v
    python3 -m pytest tests/

Mọi build đều dùng nguồn tổng hợp trong TemporaryDirectory và đầu ra hướng
sang thư mục tạm bằng cách monkeypatch hai hằng số module `ROOT` (thư mục
chứa sources/) và `OUT_DIR` của module build_database đã import in-process.
Không test nào ghi vào data/db/ thật; test tích hợp đọc sources/ thật nhưng
chỉ ghi ra thư mục tạm.
"""
import importlib.util
import io
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "build_database.py"

spec = importlib.util.spec_from_file_location("build_database", SCRIPT)
bd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bd)

LIST_COLS = {"onyomi", "kunyomi", "nanori", "meanings_en", "han_viet",
             "giai_nghia", "wk_meanings", "wk_readings_on", "wk_readings_kun",
             "wk_radicals", "components"}
KANJI_COLUMNS = [
    "character", "strokes", "grade", "freq", "jlpt_level",
    "is_supplementary", "is_jouyou", "is_kyouiku", "in_jlpt",
    "radical_char", "radical_number", "radical_vn", "components",
    "onyomi", "kunyomi", "nanori", "meanings_en",
    "han_viet", "han_viet_source", "giai_nghia", "net_but", "hinh_thai",
    "wk_level", "wk_meanings", "wk_readings_on", "wk_readings_kun",
    "wk_radicals", "vn_source",
]
VOCAB_COLUMNS = ["id", "word", "reading", "romaji", "meanings", "level",
                 "pos", "jmdict_id", "examples", "other_forms", "other_readings"]

MISSING = object()  # sentinel: phân biệt "không truyền" với giá trị None thật


# ---------------------------------------------------------------------------
# Builder các entry nguồn tổng hợp (đúng schema script đọc)
# ---------------------------------------------------------------------------
def kd_entry(**over):
    e = {
        "strokes": 5, "grade": 1, "freq": 100,
        "jlpt_old": 4, "jlpt_new": None,  # jlpt_old phải bị loại khỏi đầu ra
        "meanings": ["meaning-kd"], "readings_on": ["かん"],
        "readings_kun": ["ひと.つ"],
        "wk_level": 3, "wk_meanings": ["wk-meaning"],
        "wk_readings_on": ["かん"], "wk_readings_kun": ["!ひと"],
        "wk_radicals": ["wk-radical"],
    }
    e.update(over)
    return e


def oj_entry(character, level="N5", **over):
    e = {
        "character": character, "level": level,
        "strokes": 5, "grade": 1, "freq": 100,
        "radical": character, "radical_number": 214,
        "onyomi": ["カン"], "kunyomi": ["かん.す"],
        "meanings": ["meaning-oj"], "nanori": ["なのり"],
    }
    e.update(over)
    return e


def vn_item(character, han="hán", giai=MISSING, meta=MISSING):
    """Item kanji_bank 6 phần tử: [char, han_viet(str), _, _, giai_nghia(list), meta(dict)]."""
    if giai is MISSING:
        giai = ["giai-vn"]
    if meta is MISSING:
        meta = {"Strokes": "5", "Radical": "vn-bo", "PenStrokes": "vn-net",
                "Shape": "vn-hinh", "Unicode": "U+6F22"}
    return [character, han, "", "", giai, meta]


def enr_entry(**over):
    e = {
        "han_viet": ["hán-enr"], "giai_nghia": ["giai-enr"],
        "bo": "bo-enr", "net_but": "net-enr", "hinh_thai": "hinh-enr",
        "Unicode": "U+6F22",
    }
    e.update(over)
    return e


def vocab_entry(vid, word, level="N5", **over):
    v = {
        "id": vid, "word": word, "reading": "よみ", "romaji": "romaji",
        "meanings": ["meaning"], "level": level, "pos": ["n"],
        "jmdict_id": 12345,
        "examples": [{"ja": "例文です。", "en": "An example.",
                      "tatoeba_id": 42}],
    }
    v.update(over)
    return v


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def jk_entry(character, classical=None, vietnamese=None, **over):
    """Entry kanji.json của jkindrix (chỉ các field build đọc được bơm vào)."""
    e = {
        "character": character,
        "radical": {"classical": classical, "nelson": None},
        "radical_components": [],
        "readings_cjk": {"vietnamese": vietnamese or []},
    }
    e.update(over)
    return e


def write_sources(root, *, kd_full=None, jouyou=(), kyouiku=(),
                  oj_kanji=None, oj_vocab=None, oj_meta=MISSING,
                  vn_banks=None, enriched=None, jk_radicals=None, jk_kanji=None):
    """Ghi cây sources/ tổng hợp đúng layout script đọc, dưới `root`."""
    src = root / "sources"
    write_json(src / "kanji-data" / "kanji.json", kd_full or {})
    write_json(src / "kanji-data" / "kanji-jouyou.json",
               {ch: {} for ch in jouyou})
    write_json(src / "kanji-data" / "kanji-kyouiku.json",
               {ch: {} for ch in kyouiku})
    oj_kanji = oj_kanji or {}
    for n in range(1, 6):
        write_json(src / "openjlpt" / "data" / "json" / "kanji" / f"n{n}.json",
                   oj_kanji.get(n, []))
    if oj_meta is MISSING:
        oj_meta = {"version": "test-1.0",
                   "sources": {"kanjidic2": {"database_version": "2099-001"}}}
    write_json(src / "openjlpt" / "data" / "json" / "meta.json", oj_meta)
    oj_vocab = oj_vocab or {}
    for n in range(1, 6):
        write_json(src / "openjlpt" / "data" / "json" / "vocab" / f"n{n}.json",
                   oj_vocab.get(n, []))
    if vn_banks is None:
        vn_banks = [[], []]
    for i, bank in enumerate(vn_banks, start=1):
        write_json(src / "kanjidictvn" / f"kanji_bank_{i}.json", bank)
    write_json(src / "enriched-jouyou" / "kanji-jouyou.json", enriched or {})
    if jk_radicals is None:
        jk_radicals = {"metadata": {}, "radicals": [], "kanji_to_radicals": {}}
    write_json(src / "japanese-language-data" / "radicals.json", jk_radicals)
    if jk_kanji is None:
        jk_kanji = {"metadata": {}, "kanji": []}
    write_json(src / "japanese-language-data" / "kanji.json", jk_kanji)
    return root


def decoded(row):
    """Decode các cột list JSON trong row SQLite thô thành list thật."""
    r = dict(row)
    for c in LIST_COLS & r.keys():
        if isinstance(r[c], str):
            r[c] = json.loads(r[c])
    return r


# ---------------------------------------------------------------------------
# Base: mỗi test một thư mục tạm + patch ROOT/OUT_DIR khi gọi build()
# ---------------------------------------------------------------------------
class BuildBase(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmpdir.cleanup)
        self.tmp = Path(self._tmpdir.name)
        self.src_root = self.tmp / "root"
        self.out_dir = self.tmp / "out"
        self._orig_root, self._orig_out = bd.ROOT, bd.OUT_DIR

    def build(self, root=None):
        """Gọi bd.main() in-process; root=None giữ ROOT thật (test tích hợp)."""
        buf = io.StringIO()
        try:
            if root is not None:
                bd.ROOT = root
            bd.OUT_DIR = self.out_dir
            with redirect_stdout(buf):
                bd.main()
        finally:
            bd.ROOT, bd.OUT_DIR = self._orig_root, self._orig_out
        return buf.getvalue()

    def build_synth(self):
        return self.build(root=self.src_root)

    # --- đọc đầu ra ---
    def db_connect(self):
        con = sqlite3.connect(self.out_dir / "kanji.sqlite")
        con.row_factory = sqlite3.Row
        self.addCleanup(con.close)
        return con

    def kanji_rows(self):
        con = self.db_connect()
        return {r["character"]: decoded(r)
                for r in con.execute("SELECT * FROM kanji")}

    def kanji_rows_ordered(self):
        con = self.db_connect()
        return [decoded(r) for r in con.execute("SELECT * FROM kanji")]

    def meta(self):
        con = self.db_connect()
        return dict(con.execute("SELECT key, value FROM meta"))

    def links(self):
        con = self.db_connect()
        return {tuple(r) for r in con.execute(
            "SELECT character, vocab_id FROM kanji_vocab")}

    def vocab_db(self):
        con = self.db_connect()
        return [dict(r) for r in con.execute("SELECT * FROM vocab")]

    def kanji_jsonl(self):
        text = (self.out_dir / "kanji.jsonl").read_text(encoding="utf-8")
        return [json.loads(x) for x in text.splitlines() if x.strip()]

    def vocab_jsonl(self):
        text = (self.out_dir / "vocab.jsonl").read_text(encoding="utf-8")
        return [json.loads(x) for x in text.splitlines() if x.strip()]

    def report(self):
        return (self.out_dir / "BUILD-REPORT.md").read_text(encoding="utf-8")


def minimal_sources(**kw):
    """Fixture tối thiểu: 1 kanji 日 có ở cả 4 nguồn; kw ghi đè từng phần."""
    kw.setdefault("kd_full", {"日": kd_entry(jlpt_new=5)})
    kw.setdefault("jouyou", ["日"])
    kw.setdefault("kyouiku", ["日"])
    kw.setdefault("oj_kanji", {5: [oj_entry("日", "N5")]})
    kw.setdefault("enriched", {"日": enr_entry()})
    kw.setdefault("vn_banks", [[vn_item("日")], []])
    return kw


# ---------------------------------------------------------------------------
# Hàm thuần kata2hira / load_json
# ---------------------------------------------------------------------------
class TestKata2Hira(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(bd.kata2hira(""), "")

    def test_katakana_to_hiragana(self):
        self.assertEqual(bd.kata2hira("ニチジツ"), "にちじつ")
        self.assertEqual(bd.kata2hira("ァ"), "ぁ")

    def test_exceptions(self):
        self.assertEqual(bd.kata2hira("ヵヶヮヰヱヲ"), "ゕけゎゐゑを")

    def test_hiragana_ascii_and_long_vowel_unchanged(self):
        self.assertEqual(bd.kata2hira("にちABC123ー・"), "にちABC123ー・")

    def test_mixed(self):
        self.assertEqual(bd.kata2hira("カンかんヶ"), "かんかんけ")


class TestLoadJson(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmpdir.cleanup)
        self.dir = Path(self._tmpdir.name)

    def test_valid(self):
        p = self.dir / "x.json"
        p.write_text('{"日": [1, 2]}', encoding="utf-8")
        self.assertEqual(bd.load_json(p), {"日": [1, 2]})

    def test_missing_file(self):
        with self.assertRaises(FileNotFoundError):
            bd.load_json(self.dir / "nonexistent.json")

    def test_invalid_json(self):
        p = self.dir / "bad.json"
        p.write_text("{không hợp lệ", encoding="utf-8")
        with self.assertRaises(json.JSONDecodeError):
            bd.load_json(p)


# ---------------------------------------------------------------------------
# Fixture giàu: hợp nhất nhiều nguồn trên cùng tập kanji có kiểm soát
# ---------------------------------------------------------------------------
def rich_sources():
    kd = {}
    kd["日"] = kd_entry(strokes=4, grade=1, freq=1, jlpt_new=5,
                        meanings=["day-kd"], readings_on=["にち"],
                        readings_kun=["ひ"], wk_level=1,
                        wk_meanings=["Sun"], wk_readings_on=["にち"],
                        wk_readings_kun=["!ひ"], wk_radicals=["Sun"])
    kd["本"] = kd_entry(strokes=5, grade=2, freq=20, jlpt_new=4,
                        meanings=["book-kd"], readings_on=["ほん"],
                        readings_kun=["もと"])  # wk_* bị xoá dưới đây (missing key)
    for k in ("wk_level", "wk_meanings", "wk_readings_on",
              "wk_readings_kun", "wk_radicals"):
        del kd["本"][k]
    kd["語"] = kd_entry(strokes=9, grade=3, jlpt_new=3,
                        meanings=["language-kd"], readings_on=None,
                        readings_kun=["かた.る"])
    kd["漢"] = kd_entry(strokes=13, grade=1, jlpt_new=1,
                        meanings=["kan-kd"], readings_on=["かん"])
    kd["字"] = kd_entry(strokes=6, grade=8, wk_level=None, wk_meanings=None,
                        wk_readings_on=None, wk_readings_kun=None,
                        wk_radicals=None)
    del kd["字"]["jlpt_new"]  # missing key (không chỉ None)
    kd["贅"] = kd_entry(strokes=18, grade=9, meanings=None,
                        readings_on=["せい"], readings_kun=None)
    kd["剥"] = kd_entry(strokes=10, grade=8, jlpt_new=None,
                        readings_on=["はく"], readings_kun=["は.ぐ"],
                        meanings=["peel-kd"])  # biến thể jouyou, không có OJ
    kd["剝"] = kd_entry(strokes=10, grade=9, jlpt_new=None,
                        readings_on=["はく"], meanings=["peel-variant-kd"])
    kd["力"] = kd_entry(strokes=2, grade=1, jlpt_new=5,
                        readings_on=["りょく"], readings_kun=["ちから"])
    kd["勉"] = kd_entry(strokes=10, grade=4, jlpt_new=5,
                        readings_on=["べん"])
    kd["勤"] = kd_entry(strokes=12, grade=6, jlpt_new=5,
                        readings_on=["きん"])

    oj_n1_ji = oj_entry("字", "N1", supplementary=True, strokes=6, grade=8)
    del oj_n1_ji["onyomi"]          # missing key ở cả stats lẫn merge
    oj_n1_ji["nanori"] = None       # null -> []
    oj_n2_kan = oj_entry("漢", "N2", supplementary=False, strokes=13, grade=1)
    del oj_n2_kan["nanori"]         # missing -> []
    oj_kanji = {
        1: [oj_n1_ji,
            oj_entry("剝", "N1", supplementary=True, strokes=10, grade=9,
                     onyomi=["ハク"], nanori=[])],
        2: [oj_n2_kan],
        3: [oj_entry("山", "N3")],    # chỉ có ở OJ, không có trong khung kd
        5: [oj_entry("日", "N5", strokes=5, grade=2, freq=11,
                     radical="日", radical_number=72,
                     onyomi=["ニチ", "ヵ"], kunyomi=["ひ", "-び", "ひ.ま"],
                     meanings=["day"], nanori=["あき"])],
    }

    enriched = {
        "日": enr_entry(han_viet=["nhật-enr"], giai_nghia=["giai-enr-日"],
                        bo="bo-enr-日", net_but="net-enr-日",
                        hinh_thai="hinh-enr-日"),
        "漢": enr_entry(giai_nghia=None, bo="", hinh_thai=""),
        "剥": enr_entry(han_viet=["bác-enr"], giai_nghia=["giai-enr-剥"],
                        bo="bo-enr-剥", net_but="net-enr-剥",
                        hinh_thai="hinh-enr-剥"),
        "力": enr_entry(han_viet=["lực"], giai_nghia=[], bo="", net_but="",
                        hinh_thai=""),
        "勉": enr_entry(han_viet=["miễn"], giai_nghia=[], bo="",
                        net_but="net-enr-勉", hinh_thai="hinh-enr-勉"),
        "勤": enr_entry(han_viet=["cần"], giai_nghia=["giai-enr-勤"],
                        bo="bo-enr-勤", net_but=None, hinh_thai="hinh-enr-勤"),
        "川": enr_entry(),  # chỉ có ở enriched, không có trong khung -> bị loại
    }
    del enriched["漢"]["han_viet"]  # missing key
    del enriched["漢"]["net_but"]   # missing -> fallback vn PenStrokes

    bank1 = [
        vn_item("日", han="nhật nhựt", giai=["giai-vn-日"],
                meta={"Radical": "vn-bo-日", "PenStrokes": "vn-net-日",
                      "Shape": "vn-hinh-日"}),
        vn_item("本", han="bản", giai=["giai-vn-本"],
                meta={"Radical": "vn-bo-本", "PenStrokes": "vn-net-本",
                      "Shape": "vn-hinh-本"}),
        vn_item("贅", han=None, giai=None, meta="not-a-dict"),
    ]
    bank2 = [
        vn_item("漢", han="", giai=["giai-vn-漢"],
                meta={"Radical": "vn-bo-漢", "PenStrokes": "vn-net-漢",
                      "Shape": "vn-hinh-漢"}),
        vn_item("剝", han="bác", giai=["giai-vn-剝"],
                meta={"Radical": "vn-bo-剝", "PenStrokes": "vn-net-剝"}),
        vn_item("力", han="", giai=["giai-vn-力"],
                meta={"Radical": "vn-bo-力", "PenStrokes": "vn-net-力",
                      "Shape": "vn-hinh-力"}),
        vn_item("勉", han="miễn", giai=["giai-vn-勉"], meta=[]),
        vn_item("勤", han="cần", giai=["giai-vn-勤"], meta=None),
        vn_item("田", han="điền"),  # chỉ có ở KanjidictVN -> bị loại khỏi khung
    ]

    v5 = vocab_entry("v5", "ひらがな", level="N1")
    del v5["word"]  # thiếu word: không link, word=None trong DB
    v7 = {"id": "v7", "word": "山力"}  # tối thiểu id+word, thiếu mọi field phụ
    oj_vocab = {
        1: [v5, v7],
        2: [vocab_entry("v4", "漢字贅𐀀", level="N2")],
        3: [vocab_entry("v1", "日本語", level="N3")],
        4: [vocab_entry("v3", "abc", level="N4")],
        5: [vocab_entry("v2", "日々", level="N5"),
            vocab_entry("v6", "日本", level="N5")],
    }
    return dict(
        kd_full=kd,
        jouyou=["日", "本", "語", "漢", "字", "剥", "力", "勉", "勤"],
        kyouiku=["日", "本"],
        oj_kanji=oj_kanji, oj_vocab=oj_vocab,
        enriched=enriched, vn_banks=[bank1, bank2],
    )


class TestRichBuild(BuildBase):
    def setUp(self):
        super().setUp()
        write_sources(self.src_root, **rich_sources())
        self.stdout = self.build_synth()
        self.rows = self.kanji_rows()
        self.report_text = self.report()

    # --- khung & hợp nhất ---
    def test_frame_is_kd_full_order_and_exact_membership(self):
        self.assertEqual(list(self.rows),
                         ["日", "本", "語", "漢", "字", "贅", "剥", "剝",
                          "力", "勉", "勤"])
        for ch in ("山", "川", "田"):  # OJ-only / enriched-only / vn-only
            self.assertNotIn(ch, self.rows)
        self.assertEqual(self.stdout.count("kanji rows: 11"), 1)

    def test_openjlpt_wins_over_kd(self):
        r = self.rows["日"]
        self.assertEqual((r["strokes"], r["grade"], r["freq"]), (5, 2, 11))
        self.assertEqual(r["radical_char"], "日")
        self.assertEqual(r["radical_number"], 72)
        self.assertEqual(r["meanings_en"], ["day"])
        self.assertEqual(r["nanori"], ["あき"])

    def test_kd_fallback_when_no_openjlpt(self):
        r = self.rows["本"]
        self.assertEqual((r["strokes"], r["grade"], r["freq"]), (5, 2, 20))
        self.assertIsNone(r["radical_char"])
        self.assertIsNone(r["radical_number"])
        self.assertEqual(r["meanings_en"], ["book-kd"])
        self.assertEqual(r["nanori"], [])

    def test_kd_null_lists_become_empty(self):
        r = self.rows["贅"]
        self.assertEqual(r["onyomi"], ["せい"])
        self.assertEqual(r["kunyomi"], [])
        self.assertEqual(r["meanings_en"], [])
        self.assertEqual(self.rows["語"]["onyomi"], [])

    def test_variant_pair(self):
        jouyou_form = self.rows["剥"]   # không có entry OJ nào
        self.assertIsNone(jouyou_form["jlpt_level"])
        self.assertIsNone(jouyou_form["radical_char"])
        self.assertEqual(jouyou_form["meanings_en"], ["peel-kd"])
        variant = self.rows["剝"]       # supplementary ở OJ
        self.assertEqual(variant["jlpt_level"], "N1")
        self.assertEqual(variant["is_supplementary"], 1)
        self.assertEqual(variant["onyomi"], ["はく"])

    # --- han_viet priority ---
    def test_han_viet_priority(self):
        cases = {
            # raw & enriched đều có -> raw thắng
            "日": (["nhật", "nhựt"], "kanjidictvn"),
            "勉": (["miễn"], "kanjidictvn"),
            "本": (["bản"], "kanjidictvn"),
            # raw rỗng/missing -> fallback enriched
            "剥": (["bác-enr"], "enriched-jouyou"),
            "力": (["lực"], "enriched-jouyou"),
            # cả hai thiếu/rỗng/null -> [] + None
            "漢": ([], None),   # enriched missing key, raw ""
            "贅": ([], None),   # raw null, enriched absent
            "語": ([], None),   # cả hai absent
            "字": ([], None),
        }
        for ch, (hv, src) in cases.items():
            with self.subTest(ch=ch):
                self.assertEqual(self.rows[ch]["han_viet"], hv)
                self.assertEqual(self.rows[ch]["han_viet_source"], src)

    # --- các field VN khác: enriched thắng, fallback bo/net_but khi enriched rỗng ---
    def test_vietnamese_fields_enriched_wins(self):
        r = self.rows["日"]
        self.assertEqual(r["giai_nghia"], ["giai-enr-日"])
        self.assertEqual(r["radical_vn"], "bo-enr-日")
        self.assertEqual(r["net_but"], "net-enr-日")
        self.assertEqual(r["hinh_thai"], "hinh-enr-日")
        self.assertEqual(r["vn_source"], "enriched-jouyou")

    def test_vietnamese_fields_enriched_empty_still_wins_for_giai(self):
        # enriched hiện diện nhưng giai rỗng -> [] (KHÔNG fallback sang vn)
        self.assertEqual(self.rows["漢"]["giai_nghia"], [])
        self.assertEqual(self.rows["勉"]["giai_nghia"], [])

    def test_vietnamese_fallback_bo_net_but_from_vn_but_not_hinh_thai(self):
        kan = self.rows["漢"]  # bo "", net_but missing, hinh_thai ""
        self.assertEqual(kan["radical_vn"], "vn-bo-漢")
        self.assertEqual(kan["net_but"], "vn-net-漢")
        self.assertIsNone(kan["hinh_thai"])  # Shape KHÔNG được fallback
        ryoku = self.rows["力"]
        self.assertEqual(ryoku["radical_vn"], "vn-bo-力")
        self.assertEqual(ryoku["net_but"], "vn-net-力")
        self.assertIsNone(ryoku["hinh_thai"])

    def test_vietnamese_fallback_meta_non_dict(self):
        # vn[5] là list/None -> meta {} -> bo/net rỗng thành None
        self.assertIsNone(self.rows["勉"]["radical_vn"])  # bo="" + meta=[]
        self.assertEqual(self.rows["勉"]["net_but"], "net-enr-勉")  # enr có sẵn
        self.assertIsNone(self.rows["勤"]["net_but"])     # net=None + meta=None
        self.assertEqual(self.rows["勤"]["radical_vn"], "bo-enr-勤")

    def test_vietnamese_only_sources(self):
        hon = self.rows["本"]  # chỉ vn (enriched absent)
        self.assertEqual(hon["giai_nghia"], ["giai-vn-本"])
        self.assertEqual(hon["radical_vn"], "vn-bo-本")
        self.assertEqual(hon["net_but"], "vn-net-本")
        self.assertEqual(hon["hinh_thai"], "vn-hinh-本")
        self.assertEqual(hon["vn_source"], "kanjidictvn")
        zui = self.rows["贅"]  # vn[4]=None, vn[5] không phải dict
        self.assertEqual(zui["giai_nghia"], [])
        self.assertIsNone(zui["radical_vn"])
        self.assertIsNone(zui["net_but"])
        self.assertIsNone(zui["hinh_thai"])
        self.assertEqual(zui["vn_source"], "kanjidictvn")
        go = self.rows["語"]   # cả enriched lẫn vn đều absent
        self.assertEqual(go["giai_nghia"], [])
        self.assertIsNone(go["radical_vn"])
        self.assertIsNone(go["vn_source"])

    # --- JLPT & cờ phân loại ---
    def test_jlpt_level_precedence(self):
        cases = {
            "日": "N5",   # OJ (khớp waller)
            "漢": "N2",   # OJ thắng waller N1
            "本": "N4",   # chỉ waller (kd jlpt_new)
            "語": "N3",   # chỉ waller
            "力": "N5",   # chỉ waller
            "字": "N1",   # chỉ OJ, waller absent (supplementary)
            "剝": "N1",   # chỉ OJ
            "贅": None,   # không có ở đâu
            "剥": None,
        }
        for ch, lvl in cases.items():
            with self.subTest(ch=ch):
                self.assertEqual(self.rows[ch]["jlpt_level"], lvl)

    def test_flags(self):
        cases = {  # (is_jouyou, is_kyouiku, in_jlpt, is_supplementary)
            "日": (1, 1, 1, 0),
            "本": (1, 1, 1, 0),
            "語": (1, 0, 1, 0),   # jouyou nhưng không kyouiku
            "字": (1, 0, 0, 1),   # jouyou + supplementary, có jlpt_level nhưng in_jlpt=0
            "剝": (0, 0, 0, 1),   # supplementary mà không jouyou
            "贅": (0, 0, 0, 0),
            "剥": (1, 0, 0, 0),   # jouyou không OJ/waller -> không jlpt
        }
        for ch, exp in cases.items():
            with self.subTest(ch=ch):
                r = self.rows[ch]
                got = (r["is_jouyou"], r["is_kyouiku"], r["in_jlpt"],
                       r["is_supplementary"])
                self.assertEqual(got, exp)

    def test_jlpt_distribution_in_report(self):
        self.assertIn("'N5': 4, 'N4': 1, 'N3': 1, 'N2': 1, 'N1': 2",
                      self.report_text)
        self.assertIn("- No JLPT level: 2", self.report_text)

    # --- chuẩn hoá ---
    def test_onyomi_katakana_to_hiragana_including_exception(self):
        self.assertEqual(self.rows["日"]["onyomi"], ["にち", "ゕ"])  # ヵ -> ゕ
        self.assertEqual(self.rows["漢"]["onyomi"], ["かん"])        # カン
        self.assertEqual(self.rows["剝"]["onyomi"], ["はく"])

    def test_kunyomi_dot_preserved(self):
        self.assertIn("ひ.ま", self.rows["日"]["kunyomi"])
        self.assertEqual(self.rows["語"]["kunyomi"], ["かた.る"])  # từ kd

    def test_openjlpt_missing_optional_keys_default(self):
        ji = self.rows["字"]   # onyomi missing, nanori null ở OJ
        self.assertEqual(ji["onyomi"], [])
        self.assertEqual(ji["nanori"], [])
        kan = self.rows["漢"]  # nanori missing
        self.assertEqual(kan["nanori"], [])

    # --- wk_* ---
    def test_wk_passthrough(self):
        r = self.rows["日"]
        self.assertEqual(r["wk_level"], 1)
        self.assertEqual(r["wk_meanings"], ["Sun"])
        self.assertEqual(r["wk_readings_on"], ["にち"])
        self.assertEqual(r["wk_readings_kun"], ["!ひ"])
        self.assertEqual(r["wk_radicals"], ["Sun"])

    def test_wk_missing_keys_become_none(self):
        r = self.rows["本"]  # kd thiếu mọi key wk_*
        for c in ("wk_level", "wk_meanings", "wk_readings_on",
                  "wk_readings_kun", "wk_radicals"):
            with self.subTest(col=c):
                self.assertIsNone(r[c])

    def test_wk_null_values_become_none(self):
        r = self.rows["字"]  # wk_* = None tường minh trong kd
        for c in ("wk_level", "wk_meanings", "wk_readings_on",
                  "wk_readings_kun", "wk_radicals"):
            with self.subTest(col=c):
                self.assertIsNone(r[c])

    # --- schema / meta ---
    def test_kanji_schema_exact_columns_types_pk(self):
        con = self.db_connect()
        info = con.execute("PRAGMA table_info(kanji)").fetchall()
        self.assertEqual([r["name"] for r in info], KANJI_COLUMNS)
        self.assertEqual(len(info), 28)
        int_cols = {"strokes", "grade", "freq", "wk_level", "is_supplementary",
                    "is_jouyou", "is_kyouiku", "in_jlpt", "radical_number"}
        for r in info:
            with self.subTest(col=r["name"]):
                self.assertEqual(r["type"],
                                 "INTEGER" if r["name"] in int_cols else "TEXT")
        self.assertEqual([r["name"] for r in info if r["pk"]], ["character"])
        for forbidden in ("jlpt_old", "waller_level", "unicode", "Unicode",
                          "words", "oj_words"):
            self.assertNotIn(forbidden, [r["name"] for r in info])

    def test_tables_and_indexes_exist(self):
        con = self.db_connect()
        tables = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertTrue({"kanji", "vocab", "kanji_vocab", "meta"} <= tables)
        indexes = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='index'")}
        self.assertTrue({"idx_kanji_jlpt", "idx_kanji_jouyou",
                         "idx_vocab_word", "idx_vocab_reading"} <= indexes)
        vinfo = con.execute("PRAGMA table_info(vocab)").fetchall()
        self.assertEqual([r["name"] for r in vinfo], VOCAB_COLUMNS)
        kinfo = con.execute("PRAGMA table_info(kanji_vocab)").fetchall()
        self.assertEqual([r["name"] for r in kinfo], ["character", "vocab_id"])
        minfo = con.execute("PRAGMA table_info(meta)").fetchall()
        self.assertEqual([r["name"] for r in minfo], ["key", "value"])

    def test_meta_values(self):
        self.assertEqual(self.meta(), {
            "openjlpt_commit": "0d1d341 (vendored snapshot, see sources/README.md)",
            "openjlpt_version": "test-1.0",
            "kanjidic2_version": "2099-001",
            "kanji_data_commit": "00fd707 (vendored snapshot, see sources/README.md)",
            "kanjidictvn_source": "https://github.com/trungnt2910/KanjiDictVN export (sources/kanjidictvn/, commit unknown)",
            "built_from": "scripts/build_database.py",
            "openjlpt_data_license": "CC BY-SA 4.0 https://creativecommons.org/licenses/by-sa/4.0/ (see root LICENSE and NOTICE.md)",
            "japanese_language_data_commit": "04014e0 (vendored snapshot, see sources/README.md)",
            "japanese_language_data_license": "CC BY-SA 4.0 (EDRDG KRADFILE/RADKFILE/KANJIDIC2 underlying; see sources/japanese-language-data/LICENSE and ATTRIBUTION.md)",
            "grammar_included": "no (kanji database; OpenJLPT grammar intentionally not ingested)",
        })

    def test_db_list_columns_stored_as_json_text(self):
        con = self.db_connect()
        raw = dict(con.execute(
            "SELECT * FROM kanji WHERE character='日'").fetchone())
        self.assertIsInstance(raw["onyomi"], str)
        self.assertEqual(json.loads(raw["onyomi"]), ["にち", "ゕ"])
        self.assertEqual(json.loads(raw["wk_meanings"]), ["Sun"])
        hon = dict(con.execute(
            "SELECT * FROM kanji WHERE character='本'").fetchone())
        self.assertEqual(hon["wk_meanings"], "null")  # None dumps thành "null"
        self.assertIsNone(hon["wk_level"])            # cột INTEGER giữ NULL

    def test_every_db_row_round_trips(self):
        for ch, r in self.rows.items():
            with self.subTest(ch=ch):
                for c in LIST_COLS:
                    if r[c] is not None:
                        self.assertIsInstance(r[c], list)

    # --- vocab & links ---
    def test_vocab_links_exact(self):
        self.assertEqual(self.links(), {
            ("日", "v1"), ("本", "v1"), ("語", "v1"),
            ("日", "v2"),                      # 日々: lặp 日 chỉ link 1 lần
            ("漢", "v4"), ("字", "v4"), ("贅", "v4"),  # 𐀀 ngoài khung bị bỏ
            ("日", "v6"), ("本", "v6"),          # cùng word, id khác
            ("力", "v7"),                      # 山 không trong khung kd
        })

    def test_vocab_rows_levels_examples_defaults(self):
        by_id = {v["id"]: v for v in self.vocab_db()}
        self.assertEqual(set(by_id), {"v1", "v2", "v3", "v4", "v5", "v6", "v7"})
        self.assertEqual(by_id["v1"]["level"], "N3")
        self.assertEqual(json.loads(by_id["v1"]["examples"]),
                         [{"ja": "例文です。", "en": "An example.",
                           "tatoeba_id": 42}])
        self.assertEqual(json.loads(by_id["v1"]["meanings"]), ["meaning"])
        self.assertEqual(json.loads(by_id["v1"]["pos"]), ["n"])
        self.assertIsNone(by_id["v5"]["word"])       # word missing -> NULL
        v7 = by_id["v7"]                             # tối thiểu id+word
        self.assertIsNone(v7["level"])
        self.assertIsNone(v7["reading"])
        self.assertEqual(json.loads(v7["meanings"]), [])
        self.assertEqual(json.loads(v7["examples"]), [])
        self.assertEqual(json.loads(v7["other_forms"]), [])

    # --- đầu ra phụ ---
    def test_kanji_jsonl(self):
        rows = self.kanji_jsonl()
        self.assertEqual(len(rows), 11)
        self.assertEqual([r["character"] for r in rows],
                         list(self.rows))  # thứ tự khung kd_full
        for r in rows:
            self.assertEqual(list(r), KANJI_COLUMNS)
            for forbidden in ("jlpt_old", "waller_level", "unicode",
                              "Unicode", "words"):
                self.assertNotIn(forbidden, r)
        self.assertEqual(rows[0]["han_viet"], ["nhật", "nhựt"])
        self.assertIsNone(rows[1]["wk_level"])  # 本: wk_* missing trong kd

    def test_vocab_jsonl_order_and_verbatim(self):
        rows = self.vocab_jsonl()
        # thứ tự nối n1..n5 của OJ vocab
        self.assertEqual([v["id"] for v in rows],
                         ["v5", "v7", "v4", "v1", "v3", "v2", "v6"])
        self.assertEqual(rows[3]["word"], "日本語")
        self.assertNotIn("word", rows[0])  # ghi nguyên dict gốc, kể cả thiếu key

    def test_report_counts_and_coverage(self):
        t = self.report_text
        for needle in (
            "| kanji-data full (kanji universe) | 11 |",
            "| kanji-data jouyou | 9 |",
            "| kanji-data kyouiku | 2 |",
            "| OpenJLPT kanji | 5 |",
            "| OpenJLPT kanji supplementary (jouyou missing from Waller lists) | 2 |",
            "| OpenJLPT vocab | 7 |",
            "| KanjidictVN entries | 9 |",
            "| kanji_vocab links | 10 |",
            "- is_jouyou: 9",
            "- is_kyouiku: 2",
            "- in_jlpt (Waller level present): 7",
            "- is_supplementary: 2",
            "- With han_viet: 7 (from KanjidictVN: 5, from enriched jouyou fallback: 2, from KANJIDIC2 last-resort fallback: 0)",
            "- With giai_nghia: 5",
            "- With radical_vn: 8",
            "- With net_but: 7",
            "- With nanori: 1",
            "JLPT level agree: 1, disagree: 1",
            "- grade differs: 1 (newer KANJIDIC2 in OpenJLPT wins)",
            "- strokes differs: 1 ['日']",
            "- onyomi differs (after katakana->hiragana): 2 ['字', '日']",
            "- OpenJLPT kanji not found in kanji-data full: 1",
            "Enriched jouyou han_viet differs from raw KanjidictVN on 3 of its",
            "Variant pairs present as separate rows in KANJIDIC2: [('剥', '剝'), ('叱', '𠮟')].",
            "## Provenance / licensing",
            "CC BY-SA 4.0",
            "https://github.com/trungnt2910/KanjiDictVN",
            "Grammar is intentionally excluded.",
        ):
            with self.subTest(needle=needle[:50]):
                self.assertIn(needle, t)

    def test_stdout_summary(self):
        self.assertIn("vocab rows: 7", self.stdout)
        self.assertIn("kanji_vocab links: 10", self.stdout)
        self.assertIn(str(self.out_dir), self.stdout)

    # --- idempotent ---
    def test_rebuild_idempotent(self):
        before_db = self.kanji_rows_ordered(), self.vocab_db(), \
            sorted(self.links()), self.meta()
        kanji_bytes = (self.out_dir / "kanji.jsonl").read_bytes()
        vocab_bytes = (self.out_dir / "vocab.jsonl").read_bytes()
        report_bytes = (self.out_dir / "BUILD-REPORT.md").read_bytes()
        self.build_synth()  # lần 2: nhánh xoá DB cũ
        self.assertEqual((self.kanji_rows_ordered(), self.vocab_db(),
                          sorted(self.links()), self.meta()), before_db)
        self.assertEqual((self.out_dir / "kanji.jsonl").read_bytes(), kanji_bytes)
        self.assertEqual((self.out_dir / "vocab.jsonl").read_bytes(), vocab_bytes)
        self.assertEqual((self.out_dir / "BUILD-REPORT.md").read_bytes(),
                         report_bytes)


# ---------------------------------------------------------------------------
# Fixture tập trung từng nhánh/lỗi
# ---------------------------------------------------------------------------
class TestFocusedBuilds(BuildBase):
    def write_minimal(self, **kw):
        write_sources(self.src_root, **minimal_sources(**kw))

    def test_kanji_columns_constant_matches_row_keys(self):
        self.assertEqual(len(bd.KANJI_COLUMNS), 28)
        self.assertEqual(bd.KANJI_COLUMNS, KANJI_COLUMNS)

    def test_duplicate_openjlpt_entry_last_level_wins(self):
        # cùng ký tự ở n1 rồi n5: vòng lặp 1..5 ghi đè -> level N5 của dòng sau
        self.write_minimal(oj_kanji={
            1: [oj_entry("日", "N1", meanings=["first"])],
            5: [oj_entry("日", "N5", meanings=["last"])],
        })
        self.build_synth()
        r = self.kanji_rows()["日"]
        self.assertEqual(r["jlpt_level"], "N5")
        self.assertEqual(r["meanings_en"], ["last"])

    def test_duplicate_vn_entry_bank2_and_last_in_bank_win(self):
        self.write_minimal(vn_banks=[
            [vn_item("日", han="bank1-a"), vn_item("日", han="bank1-b")],
            [vn_item("日", han="bank2")],
        ])
        self.build_synth()
        self.assertEqual(self.kanji_rows()["日"]["han_viet"], ["bank2"])

    def test_duplicate_vocab_id_raises_integrity_error(self):
        self.write_minimal(oj_vocab={
            5: [vocab_entry("dup", "日本語"), vocab_entry("dup", "日本")]})
        with self.assertRaises(sqlite3.IntegrityError):
            self.build_synth()
        # main() không đóng connection khi insert lỗi: đóng các connection
        # còn sót để tránh ResourceWarning dội sang test khác.
        import gc
        for obj in gc.get_objects():
            if isinstance(obj, sqlite3.Connection):
                obj.close()
        gc.collect()

    def test_vocab_missing_id_raises_key_error_before_db(self):
        v = vocab_entry("x", "日本語")
        del v["id"]
        self.write_minimal(oj_vocab={5: [v]})
        with self.assertRaises(KeyError):
            self.build_synth()
        self.assertFalse((self.out_dir / "kanji.sqlite").exists())

    def test_openjlpt_missing_level_raises_key_error(self):
        e = oj_entry("日", "N5")
        del e["level"]
        self.write_minimal(oj_kanji={5: [e]})  # kd jlpt_new=5 -> chạm nhánh stats
        with self.assertRaises(KeyError):
            self.build_synth()

    def test_openjlpt_entry_only_required_keys(self):
        self.write_minimal(
            kd_full={"日": kd_entry(jlpt_new=None)},
            oj_kanji={5: [{"character": "日", "level": "N4"}]},
            enriched={}, vn_banks=[[], []])
        self.build_synth()
        r = self.kanji_rows()["日"]
        self.assertEqual(r["jlpt_level"], "N4")
        self.assertEqual(r["in_jlpt"], 0)  # có level OJ nhưng không waller
        for c in ("strokes", "grade", "freq", "radical_char", "radical_number"):
            self.assertIsNone(r[c], c)
        for c in ("onyomi", "kunyomi", "meanings_en", "nanori"):
            self.assertEqual(r[c], [], c)

    def test_kd_entry_empty_dict_no_openjlpt(self):
        self.write_minimal(kd_full={"日": {}}, oj_kanji={},
                           enriched={}, vn_banks=[[], []])
        self.build_synth()
        r = self.kanji_rows()["日"]
        self.assertIsNone(r["strokes"])
        self.assertIsNone(r["jlpt_level"])
        self.assertEqual(r["onyomi"], [])
        self.assertIsNone(r["wk_meanings"])
        self.assertIsNone(r["vn_source"])

    def test_meta_missing_version_and_sources(self):
        self.write_minimal(oj_meta={})
        self.build_synth()
        m = self.meta()
        self.assertEqual(m["openjlpt_version"], "")
        self.assertEqual(m["kanjidic2_version"], "")

    def test_meta_kanjidic2_null(self):
        self.write_minimal(oj_meta={"version": "v9",
                                    "sources": {"kanjidic2": None}})
        self.build_synth()
        m = self.meta()
        self.assertEqual(m["openjlpt_version"], "v9")
        self.assertEqual(m["kanjidic2_version"], "")

    def test_meta_sources_without_kanjidic2_key(self):
        self.write_minimal(oj_meta={"sources": {"waller": {}}})
        self.build_synth()
        self.assertEqual(self.meta()["kanjidic2_version"], "")

    def test_unknown_extra_fields_dropped_from_kanji_but_kept_in_vocab_jsonl(self):
        self.write_minimal(
            kd_full={"日": kd_entry(jlpt_new=5, future_field="x")},
            oj_vocab={5: [vocab_entry("vx", "日本語", extra_field="keep-jsonl")]})
        self.build_synth()
        self.assertEqual(list(self.kanji_rows()["日"]), KANJI_COLUMNS)
        self.assertEqual(self.vocab_jsonl()[0]["extra_field"], "keep-jsonl")
        self.assertNotIn("extra_field", self.vocab_db()[0])

    def test_empty_sources_build_empty_database(self):
        # Hồi quy: trước đây `cols = list(rows[0].keys())` crash IndexError
        # và để lại DB dở dang khi khung kanji rỗng.
        write_sources(self.src_root)
        self.build_synth()
        con = self.db_connect()
        self.assertEqual(con.execute("SELECT COUNT(*) FROM kanji").fetchone()[0], 0)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM vocab").fetchone()[0], 0)
        self.assertEqual(self.kanji_jsonl(), [])
        self.assertEqual(self.vocab_jsonl(), [])
        self.assertIn("| kanji-data full (kanji universe) | 0 |", self.report())
        info = con.execute("PRAGMA table_info(kanji)").fetchall()
        self.assertEqual([r["name"] for r in info], KANJI_COLUMNS)

    def test_raw_han_viet_null_with_enriched_falls_back(self):
        # Hồi quy: enriched_hv_diff từng crash AttributeError trên vn[1]=None
        # dù nhánh merge chính đã guard trường hợp này.
        self.write_minimal(vn_banks=[[vn_item("日", han=None)], []])
        self.build_synth()
        r = self.kanji_rows()["日"]
        self.assertEqual(r["han_viet"], ["hán-enr"])
        self.assertEqual(r["han_viet_source"], "enriched-jouyou")

    def test_out_dir_created_with_parents(self):
        self.write_minimal()
        self.out_dir = self.tmp / "deep" / "nested" / "out"
        self.build_synth()
        self.assertTrue((self.out_dir / "kanji.sqlite").exists())

    def test_missing_required_source_files(self):
        rel_files = [
            "sources/kanji-data/kanji.json",
            "sources/kanji-data/kanji-jouyou.json",
            "sources/kanji-data/kanji-kyouiku.json",
            "sources/openjlpt/data/json/kanji/n3.json",
            "sources/openjlpt/data/json/meta.json",
            "sources/openjlpt/data/json/vocab/n2.json",
            "sources/kanjidictvn/kanji_bank_1.json",
            "sources/kanjidictvn/kanji_bank_2.json",
            "sources/enriched-jouyou/kanji-jouyou.json",
            "sources/japanese-language-data/radicals.json",
            "sources/japanese-language-data/kanji.json",
        ]
        for rel in rel_files:
            with self.subTest(file=rel):
                with tempfile.TemporaryDirectory() as td:
                    root = Path(td) / "root"
                    out = Path(td) / "out"
                    write_sources(root, **minimal_sources())
                    (root / rel).unlink()
                    orig = (bd.ROOT, bd.OUT_DIR)
                    try:
                        bd.ROOT, bd.OUT_DIR = root, out
                        with redirect_stdout(io.StringIO()):
                            with self.assertRaises(FileNotFoundError):
                                bd.main()
                    finally:
                        bd.ROOT, bd.OUT_DIR = orig
                    self.assertFalse((out / "kanji.sqlite").exists())
                    self.assertFalse((out / "kanji.jsonl").exists())

    def test_invalid_json_source(self):
        self.write_minimal()
        bad = self.src_root / "sources" / "enriched-jouyou" / "kanji-jouyou.json"
        bad.write_text("{ hỏng", encoding="utf-8")
        with self.assertRaises(json.JSONDecodeError):
            self.build_synth()
        self.assertFalse((self.out_dir / "kanji.sqlite").exists())


# ---------------------------------------------------------------------------
# japanese-language-data: components + radical_number fill + han_viet tier 3
# ---------------------------------------------------------------------------
class TestJapaneseLanguageData(BuildBase):
    def build_custom(self, *, mismatch=False):
        write_sources(
            self.src_root,
            kd_full={
                "日": kd_entry(jlpt_new=5),
                "本": kd_entry(),
                "語": kd_entry(),
                "鯵": kd_entry(),
                "川": kd_entry(),
            },
            oj_kanji={5: [oj_entry("日", "N5", radical="日", radical_number=72)]},
            enriched={
                "日": enr_entry(),
                "本": enr_entry(han_viet=["bản-enr"]),
                "川": enr_entry(han_viet=["xuyên-enr"]),
            },
            vn_banks=[[
                vn_item("日", han="nhật"),
                vn_item("川", han="xuyên-raw"),
                vn_item("語", han=""),  # raw rỗng -> rơi xuống enriched/jk
            ], []],
            jk_radicals={
                "metadata": {},
                "radicals": [{"radical": "日", "classical_number": 72,
                              "stroke_count": 4, "meanings": ["sun"], "kanji": []}],
                "kanji_to_radicals": {
                    "日": ["日"], "本": ["木", "一"], "語": ["言", "口", "五"],
                    # 鯵 cố ý thiếu -> components []
                },
            },
            jk_kanji={"metadata": {}, "kanji": [
                jk_entry("日", classical=999, vietnamese=["JK-NHAT"],
                         radical_components=["日"]),
                jk_entry("本", classical=75, vietnamese=["bản-jk"],
                         radical_components=["木", "一"]),
                jk_entry("語", classical=149,
                         vietnamese=["Ngu\u031b\u0303", "NGỮ", " ngữ ", ""],
                         radical_components=(["言"] if mismatch else ["言", "口", "五"])),
                jk_entry("鯵", classical=195, vietnamese=["Tham"]),
                jk_entry("川", classical=47, vietnamese=["xuyên-jk"]),
            ]},
        )
        self.build_synth()
        return self.kanji_rows()

    def test_components_assigned_and_missing_is_empty_list(self):
        rows = self.build_custom()
        self.assertEqual(rows["日"]["components"], ["日"])
        self.assertEqual(rows["語"]["components"], ["言", "口", "五"])
        self.assertEqual(rows["鯵"]["components"], [])

    def test_radical_number_filled_only_when_openjlpt_missing(self):
        rows = self.build_custom()
        # 日: OJ có radical_number=72 -> không bị jk classical=999 ghi đè
        self.assertEqual(rows["日"]["radical_number"], 72)
        self.assertEqual(rows["日"]["radical_char"], "日")
        # 語/鯵: không OJ -> lấp từ classical của jk, nhưng radical_char
        # KHÔNG được suy ra từ số (nhiều biến thể cùng số Kangxi)
        self.assertEqual(rows["語"]["radical_number"], 149)
        self.assertIsNone(rows["語"]["radical_char"])
        self.assertEqual(rows["鯵"]["radical_number"], 195)
        self.assertIsNone(rows["鯵"]["radical_char"])

    def test_han_viet_priority_three_tiers(self):
        rows = self.build_custom()
        self.assertEqual(rows["日"]["han_viet"], ["nhật"])  # raw thắng enriched+jk
        self.assertEqual(rows["日"]["han_viet_source"], "kanjidictvn")
        self.assertEqual(rows["川"]["han_viet"], ["xuyên-raw"])
        self.assertEqual(rows["本"]["han_viet"], ["bản-enr"])  # enriched thắng jk
        self.assertEqual(rows["本"]["han_viet_source"], "enriched-jouyou")
        # 語: raw rỗng + không enriched -> tầng 3, NFC+lowercase+dedupe
        self.assertEqual(rows["語"]["han_viet"], ["ngữ"])
        self.assertEqual(rows["語"]["han_viet_source"], "kanjidic2")
        self.assertEqual(rows["鯵"]["han_viet"], ["tham"])
        self.assertEqual(rows["鯵"]["han_viet_source"], "kanjidic2")

    def test_normalize_vietnamese_readings(self):
        self.assertEqual(
            bd.normalize_vietnamese_readings(
                [" Á ", "A\u0301", "", None, 5, "á", "  "]),
            ["á"])
        self.assertEqual(bd.normalize_vietnamese_readings(None), [])
        self.assertEqual(bd.normalize_vietnamese_readings([]), [])

    def test_radical_number_stays_none_when_classical_missing(self):
        write_sources(
            self.src_root,
            kd_full={"与": kd_entry(jlpt_new=None)},
            jk_kanji={"metadata": {}, "kanji": [
                jk_entry("与", classical=None, vietnamese=[])]},
        )
        self.build_synth()
        r = self.kanji_rows()["与"]
        self.assertIsNone(r["radical_number"])
        self.assertIsNone(r["radical_char"])
        self.assertEqual(r["han_viet"], [])
        self.assertIsNone(r["han_viet_source"])

    def test_report_counts_components_tier3_and_mismatch(self):
        self.build_custom(mismatch=True)
        report = self.report()
        self.assertIn("With components (KRADFILE via japanese-language-data): 3", report)
        self.assertIn("from KANJIDIC2 last-resort fallback: 2", report)
        self.assertIn("Component radicals mismatch (radicals.json vs kanji.json "
                      "radical_components): 1", report)
        self.assertIn("| japanese-language-data radicals | 1 |", report)
        self.assertIn("| japanese-language-data kanji | 5 |", report)


# ---------------------------------------------------------------------------
# CLI qua subprocess trên bản copy script (kiểm chứng __main__ + ROOT mặc định)
# ---------------------------------------------------------------------------
class TestCopiedScriptCli(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmpdir.cleanup)
        self.root = Path(self._tmpdir.name)
        (self.root / "scripts").mkdir(parents=True)
        shutil.copyfile(SCRIPT, self.root / "scripts" / "build_database.py")
        write_sources(self.root, **minimal_sources())
        self.script = self.root / "scripts" / "build_database.py"

    def test_cli_builds_into_data_db_under_copied_root(self):
        r = subprocess.run([sys.executable, str(self.script)],
                           capture_output=True, text=True, cwd=str(self.root))
        self.assertEqual(r.returncode, 0, r.stderr)
        out = self.root / "data" / "db"
        for name in ("kanji.sqlite", "kanji.jsonl", "vocab.jsonl",
                     "BUILD-REPORT.md"):
            self.assertTrue((out / name).exists(), name)
        self.assertIn("kanji rows: 1", r.stdout)

    def test_cli_missing_source_exits_nonzero_with_traceback(self):
        (self.root / "sources" / "kanji-data" / "kanji.json").unlink()
        r = subprocess.run([sys.executable, str(self.script)],
                           capture_output=True, text=True, cwd=str(self.root))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("FileNotFoundError", r.stderr)
        self.assertFalse((self.root / "data" / "db" / "kanji.sqlite").exists())


# ---------------------------------------------------------------------------
# Tích hợp: build từ sources/ thật ra thư mục tạm (chỉ đọc nguồn thật)
# ---------------------------------------------------------------------------
class TestRealSourcesIntegration(BuildBase):
    def test_build_from_real_sources(self):
        self.build()  # ROOT giữ nguyên thật, OUT_DIR đã trỏ sang tmp
        con = self.db_connect()
        n_kanji = con.execute("SELECT COUNT(*) FROM kanji").fetchone()[0]
        n_vocab = con.execute("SELECT COUNT(*) FROM vocab").fetchone()[0]
        n_links = con.execute("SELECT COUNT(*) FROM kanji_vocab").fetchone()[0]
        self.assertEqual((n_kanji, n_vocab, n_links), (13108, 7811, 11169))
        self.assertEqual(len(self.kanji_jsonl()), 13108)
        self.assertEqual(len(self.vocab_jsonl()), 7811)
        m = self.meta()
        self.assertEqual(m["openjlpt_version"], "0.3.0")
        self.assertEqual(m["kanjidic2_version"], "2026-272")
        rows = self.kanji_rows()
        self.assertEqual(rows["日"]["han_viet"], ["nhật", "nhựt"])
        self.assertEqual(rows["日"]["han_viet_source"], "kanjidictvn")
        # japanese-language-data enrichment (A+B)
        self.assertEqual(rows["日"]["components"], ["日"])
        self.assertEqual(
            sum(1 for r in rows.values() if r["components"]), 12156)
        self.assertEqual(
            sum(1 for r in rows.values() if r["radical_number"] is not None),
            13108)
        self.assertEqual(rows["鯵"]["han_viet"], ["tham"])
        self.assertEqual(rows["鯵"]["han_viet_source"], "kanjidic2")
        self.assertEqual(
            m["japanese_language_data_commit"],
            "04014e0 (vendored snapshot, see sources/README.md)")
        self.assertEqual(rows["日"]["jlpt_level"], "N5")
        self.assertIsNone(rows["剥"]["jlpt_level"])      # biến thể jouyou
        self.assertEqual(rows["剝"]["is_supplementary"], 1)
        self.assertIn("| kanji-data full (kanji universe) | 13108 |",
                      self.report())


if __name__ == "__main__":
    unittest.main(verbosity=2)
