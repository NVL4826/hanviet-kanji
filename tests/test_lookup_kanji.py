#!/usr/bin/env python3
"""Test suite cho scripts/lookup_kanji.py.

Chạy bằng stdlib unittest (repo không có pytest/coverage):
    python3 -m unittest discover -s tests -v

Gồm: unit test hàm thuần, test fetch_* trên DB tổng hợp tạm, và test CLI
(subprocess) trên DB thật + DB tổng hợp. Không test nào ghi vào DB gốc.
"""
import importlib.util
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "lookup_kanji.py"
REAL_DB = ROOT / "data" / "db" / "kanji.sqlite"

spec = importlib.util.spec_from_file_location("lookup_kanji", SCRIPT)
lk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lk)

MISSING_CHAR = "𐀀"  # ký tự ngoài DB (kiểm chứng thực tế: không tồn tại)


def run_cli(args, input_text=None):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, args)],
        capture_output=True, text=True, input=input_text, cwd=str(ROOT),
    )


def run_json(args, input_text=None):
    r = run_cli(["--format", "json", *args], input_text=input_text)
    return r, (json.loads(r.stdout) if r.returncode in (0, 2) and r.stdout.strip() else None)


def kanji_row(character, **kw):
    row = {c: None for c in lk.KANJI_COLUMNS}
    row["character"] = character
    for k, v in kw.items():
        row[k] = v
    return row


def make_synthetic_db(path: Path) -> Path:
    """DB tối thiểu với dữ liệu có kiểm soát cho các nhánh biên."""
    con = sqlite3.connect(path)
    cols = ", ".join(lk.KANJI_COLUMNS)
    con.execute(f"CREATE TABLE kanji ({', '.join(c + ' TEXT' if c not in ('strokes','grade','freq','radical_number','wk_level','is_supplementary','is_jouyou','is_kyouiku','in_jlpt') else c + ' INTEGER' for c in lk.KANJI_COLUMNS)}, PRIMARY KEY(character))")
    con.execute("CREATE TABLE vocab (id TEXT PRIMARY KEY, word TEXT, reading TEXT, romaji TEXT, meanings TEXT, level TEXT, pos TEXT, examples TEXT, other_forms TEXT, other_readings TEXT)")
    con.execute("CREATE TABLE kanji_vocab (character TEXT, vocab_id TEXT, PRIMARY KEY(character, vocab_id))")
    con.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")

    rows = [
        kanji_row("日", strokes=4, grade=1, freq=1, jlpt_level="N5",
                  is_jouyou=1, is_kyouiku=1, in_jlpt=1, is_supplementary=0,
                  radical_char="日", radical_number=72, radical_vn="nhật 日 (+0 nét)",
                  components='["日"]',
                  onyomi='["にち"]', kunyomi='["ひ"]', nanori='[]',
                  meanings_en='["day"]', han_viet='["nhật"]',
                  han_viet_source="kanjidictvn", giai_nghia='["[nhật] ngày"]',
                  net_but="丨フ一一", wk_level=2, wk_meanings='["Sun"]',
                  wk_readings_on='["にち"]', wk_readings_kun='["!ひ"]', wk_radicals='["Sun"]'),
        kanji_row("本", strokes=5, jlpt_level="N5", is_jouyou=1, is_kyouiku=1, in_jlpt=1,
                  components='["木", "一"]',
                  meanings_en='["book"]', han_viet='["bản"]', onyomi='["ほん"]'),
        kanji_row("語", strokes=14, jlpt_level="N3", is_jouyou=1, in_jlpt=1,
                  components='["言", "口", "五"]',
                  meanings_en='["language"]', han_viet='["ngữ"]'),
        # jlpt_level NULL, không cờ, không bộ Kangxi, han_viet rỗng, không ví dụ
        kanji_row("贅", strokes=18, jlpt_level=None,
                  is_jouyou=0, is_kyouiku=0, in_jlpt=0, is_supplementary=0,
                  radical_char=None, radical_number=18, radical_vn="chuế 贅",
                  onyomi='["せい"]', meanings_en='["luxury"]', han_viet='[]',
                  han_viet_source=None),
        # supplementary + han_viet_source enriched (hiện dòng HanViet source ở txt)
        kanji_row("分", strokes=4, jlpt_level="N5", is_supplementary=1, is_jouyou=1,
                  meanings_en='["part"]', han_viet='["phân"]',
                  han_viet_source="enriched-jouyou"),
    ]
    con.executemany(f"INSERT INTO kanji ({cols}) VALUES ({','.join('?'*len(lk.KANJI_COLUMNS))})",
                    [[r[c] for c in lk.KANJI_COLUMNS] for r in rows])

    vocab = [
        # cho 日: đủ 5 mức + 1 mức NULL (xếp cuối), thứ tự chèn đảo ngược để
        # chứng minh ORDER BY dễ->khó hoạt động
        ("v-n1", "日々", "ひび", "r", '["daily"]', "N1", '["n"]', "[]", "[]", "[]"),
        ("v-null", "日影", "", "r", "[]", None, "[]", "[]", "[]", "[]"),
        ("v-n3", "日本", "にっぽん", "r", '["Japan"]', "N3", '["n"]',
         '[{"ja": "日本です。", "en": "It is Japan."}]', "[]", "[]"),
        ("v-n5", "一日", "いちにち", "r", '["one day"]', "N5", '["n"]',
         '[{"furigana": "{一日|いちにち}です。", "ja": "一日です。"}]', "[]", "[]"),
        # cho 本: chỉ có N1 (để test giao rỗng với <=N3)
        ("v-hon-n1", "本気", "ほんき", "r", '["serious"]', "N1", '["adj"]', "[]", "[]", "[]"),
    ]
    con.executemany("INSERT INTO vocab VALUES (?,?,?,?,?,?,?,?,?,?)", vocab)
    links = [("日", "v-n1"), ("日", "v-null"), ("日", "v-n3"), ("日", "v-n5"), ("本", "v-hon-n1")]
    con.executemany("INSERT INTO kanji_vocab VALUES (?,?)", links)
    con.commit()
    con.close()
    return path


class SyntheticDBMixin:
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.db = make_synthetic_db(Path(self._tmp.name) / "syn.sqlite")

    def run_db(self, args, input_text=None):
        return run_cli(["--db", self.db, *args], input_text=input_text)

    def run_db_json(self, args, input_text=None):
        r = self.run_db(["--format", "json", *args], input_text=input_text)
        data = json.loads(r.stdout) if r.stdout.strip() else None
        return r, data


# ---------------------------------------------------------------------------
# Hàm thuần
# ---------------------------------------------------------------------------
class TestParseJlpt(unittest.TestCase):
    def test_none_and_empty(self):
        self.assertEqual(lk.parse_jlpt(None), [])
        self.assertEqual(lk.parse_jlpt([]), [])
        self.assertEqual(lk.parse_jlpt([""]), [])
        self.assertEqual(lk.parse_jlpt(["  , "]), [])

    def test_basic_and_case(self):
        self.assertEqual(lk.parse_jlpt(["N5,N4"]), ["N5", "N4"])
        self.assertEqual(lk.parse_jlpt(["n5"]), ["N5"])
        self.assertEqual(lk.parse_jlpt(["N3 N2"]), ["N3", "N2"])

    def test_digit_shorthand(self):
        for d in "12345":
            self.assertEqual(lk.parse_jlpt([d]), ["N" + d])

    def test_multiple_values_and_dedupe(self):
        self.assertEqual(lk.parse_jlpt(["N5", "N4,N5", "5"]), ["N5", "N4"])

    def test_invalid_exits(self):
        for bad in (["N9"], ["0"], ["N0"], ["6"], ["N6"], ["abc"], ["N10"], ["12"]):
            with self.subTest(bad=bad):
                with self.assertRaises(SystemExit):
                    lk.parse_jlpt(bad)


class TestLevelsAtMost(unittest.TestCase):
    def test_all_levels(self):
        self.assertEqual(lk.levels_at_most("N5"), ["N5"])
        self.assertEqual(lk.levels_at_most("N4"), ["N5", "N4"])
        self.assertEqual(lk.levels_at_most("N3"), ["N5", "N4", "N3"])
        self.assertEqual(lk.levels_at_most("N2"), ["N5", "N4", "N3", "N2"])
        self.assertEqual(lk.levels_at_most("N1"), ["N5", "N4", "N3", "N2", "N1"])


class TestCharsFromTokens(unittest.TestCase):
    def test_each_char(self):
        self.assertEqual(lk.chars_from_tokens("日本語"), ["日", "本", "語"])

    def test_separators_space_comma_semicolon(self):
        self.assertEqual(lk.chars_from_tokens("日 本,語;分"), ["日", "本", "語", "分"])
        self.assertEqual(lk.chars_from_tokens("日,本"), ["日", "本"])

    def test_empty_and_whitespace(self):
        self.assertEqual(lk.chars_from_tokens(""), [])
        self.assertEqual(lk.chars_from_tokens("  \n "), [])

    def test_non_kanji_chars_kept(self):
        # explicit input không lọc: ký tự lạ thành candidate -> missing
        self.assertEqual(lk.chars_from_tokens("A日"), ["A", "日"])


class TestDedupePreserve(unittest.TestCase):
    def test_preserve_order(self):
        self.assertEqual(lk.dedupe_preserve(["日", "本", "日", "語", "本"]), ["日", "本", "語"])

    def test_empty(self):
        self.assertEqual(lk.dedupe_preserve([]), [])


class TestDecodeRow(unittest.TestCase):
    def test_list_column_parsed(self):
        row = {"onyomi": '["にち"]', "character": "日", "wk_level": 2}
        self.assertEqual(lk.decode_row(row, {"onyomi"})["onyomi"], ["にち"])

    def test_non_list_column_untouched(self):
        row = {"character": "[x]" if False else "日"}
        self.assertEqual(lk.decode_row(row, {"onyomi"}), {"character": "日"})

    def test_invalid_json_kept_as_string(self):
        self.assertEqual(lk.decode_row({"onyomi": "[không-hợp-lệ"}, {"onyomi"})["onyomi"], "[không-hợp-lệ")

    def test_null_literal_decodes_to_none(self):
        # DB thật lưu "null" (string) cho wk_* ở nhiều dòng; phải decode thành None
        self.assertIsNone(lk.decode_row({"wk_meanings": "null"}, {"wk_meanings"})["wk_meanings"])

    def test_none_and_non_string(self):
        self.assertEqual(lk.decode_row({"onyomi": None}, {"onyomi"})["onyomi"], None)
        self.assertEqual(lk.decode_row({"onyomi": 5}, {"onyomi"})["onyomi"], 5)
        self.assertEqual(lk.decode_row({"onyomi": "abc"}, {"onyomi"})["onyomi"], "abc")


class TestFlagText(unittest.TestCase):
    def base(self, **kw):
        r = {"is_jouyou": 0, "is_kyouiku": 0, "in_jlpt": 0, "is_supplementary": 0}
        r.update(kw)
        return r

    def test_none(self):
        self.assertEqual(lk.flag_text(self.base()), "-")

    def test_each_and_all(self):
        self.assertEqual(lk.flag_text(self.base(is_jouyou=1)), "jouyou")
        self.assertEqual(lk.flag_text(self.base(is_kyouiku=1)), "kyouiku")
        self.assertEqual(lk.flag_text(self.base(in_jlpt=1)), "JLPT-list")
        self.assertEqual(lk.flag_text(self.base(is_supplementary=1)), "supplementary")
        self.assertEqual(
            lk.flag_text(self.base(is_jouyou=1, is_kyouiku=1, in_jlpt=1, is_supplementary=1)),
            "jouyou, kyouiku, JLPT-list, supplementary")


class TestOpenDb(unittest.TestCase):
    def test_missing_db_exits(self):
        with self.assertRaises(SystemExit) as cm:
            lk.open_db(Path("/nonexistent/kanji.sqlite"))
        self.assertIn("Không tìm thấy database", str(cm.exception))


class TestCharsFromFile(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def write(self, name, content, encoding="utf-8"):
        p = self.dir / name
        p.write_text(content, encoding=encoding)
        return p

    def test_txt_lines(self):
        p = self.write("l.txt", "日\n本\n語\n")
        self.assertEqual(lk.chars_from_file(p), ["日", "本", "語"])

    def test_txt_multi_char_line_and_header_blank(self):
        p = self.write("l.txt", "kanji\nKanji\n\n日本\n")
        self.assertEqual(lk.chars_from_file(p), ["日", "本"])

    def test_csv_first_column_only_mixed_junk(self):
        p = self.write("l.csv", "日,day\n本,book\nx語y,lang\n")
        self.assertEqual(lk.chars_from_file(p), ["日", "本", "語"])

    def test_uppercase_suffix_txt_still_text_path(self):
        p = self.write("l.TXT", "日\n")
        self.assertEqual(lk.chars_from_file(p), ["日"])

    def test_json_list_strings(self):
        p = self.write("l.json", '["日", "日本"]')
        self.assertEqual(lk.chars_from_file(p), ["日", "日", "本"])

    def test_json_list_dicts(self):
        p = self.write("l.json", '[{"Character": "日本"}, {"character": "語"}, {"other": "分"}, 42, null]')
        self.assertEqual(lk.chars_from_file(p), ["日", "本", "語"])

    def test_json_dict_keys(self):
        p = self.write("l.json", '{"日": 1, "本": 2}')
        self.assertEqual(lk.chars_from_file(p), ["日", "本"])

    def test_json_uppercase_suffix(self):
        p = self.write("l.JSON", '["日"]')
        self.assertEqual(lk.chars_from_file(p), ["日"])

    def test_bom(self):
        p = self.write("bom.txt", "日\n本\n", encoding="utf-8-sig")
        self.assertEqual(lk.chars_from_file(p), ["日", "本"])

    def test_json_string_top_level(self):
        p = self.write("l.json", '"日本"')
        self.assertEqual(lk.chars_from_file(p), ["日", "本"])


class TestRenderTxt(unittest.TestCase):
    def rec(self, ch="日", **kw):
        r = {c: None for c in lk.KANJI_COLUMNS}
        r.update(character=ch, is_jouyou=0, is_kyouiku=0, in_jlpt=0, is_supplementary=0,
                 onyomi=[], kunyomi=[], nanori=[], meanings_en=[], han_viet=[],
                 giai_nghia=[], wk_meanings=[], wk_readings_on=[], wk_readings_kun=[],
                 wk_radicals=[])
        r.update(kw)
        return r

    def test_minimal_kanji_only_char_line(self):
        self.assertEqual(lk.render_txt([self.rec()], {}), "日\n")

    def test_full_fields_and_flags(self):
        r = self.rec(jlpt_level="N5", strokes=4, grade=1, freq=1, is_jouyou=1,
                     onyomi=["にち"], han_viet=["nhật"], han_viet_source="enriched-jouyou",
                     radical_char="日", radical_number=72)
        out = lk.render_txt([r], {})
        self.assertIn("  JLPT: N5", out)
        self.assertIn("  Flags: jouyou", out)
        self.assertIn("  HanViet source: enriched-jouyou", out)
        self.assertIn("  Radical (Kangxi): 日 #72", out)

    def test_kanjidictvn_source_hidden(self):
        out = lk.render_txt([self.rec(han_viet_source="kanjidictvn")], {})
        self.assertNotIn("HanViet source", out)

    def test_no_radical_char_shows_number_only(self):
        out = lk.render_txt([self.rec(radical_number=72)], {})
        self.assertIn("  Radical (Kangxi): #72", out)

    def test_components_line_rendered_and_omitted_when_empty(self):
        out = lk.render_txt([self.rec(components=["言", "口", "五"])], {})
        self.assertIn("  Components: 言 口 五", out)
        self.assertNotIn("Components", lk.render_txt([self.rec(components=[])], {}))
        self.assertNotIn("Components", lk.render_txt([self.rec()], {}))

    def test_examples_render_levels_and_reading(self):
        ex = {"word": "一日", "reading": "いちにち", "level": "N5",
              "meanings": ["one day"], "examples": [{"furigana": "{一日|いちにち}です。"}]}
        out = lk.render_txt([self.rec()], {"日": [ex]})
        self.assertIn("  Examples:", out)
        self.assertIn("一日【いちにち】 (N5): one day", out)
        self.assertIn("{一日|いちにち}です。", out)

    def test_example_no_reading_no_level_no_meaning_ja_fallback(self):
        ex = {"word": "語", "reading": "", "level": None, "meanings": [],
              "examples": [{"ja": "日本語です。"}]}
        out = lk.render_txt([self.rec("語")], {"語": [ex]})
        self.assertIn("    語\n", out)
        self.assertIn("日本語です。", out)
        self.assertNotIn("【", out)

    def test_empty_rows(self):
        self.assertEqual(lk.render_txt([], {}), "")


# ---------------------------------------------------------------------------
# fetch_* trên DB tổng hợp
# ---------------------------------------------------------------------------
class TestFetchSynthetic(SyntheticDBMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.con = lk.open_db(self.db)
        self.addCleanup(self.con.close)

    def test_explicit_order_preserved_not_db_order(self):
        rows, missing = lk.fetch_kanji(self.con, ["語", "日", "本"], [], [], None, 0)
        self.assertEqual([r["character"] for r in rows], ["語", "日", "本"])
        self.assertEqual(missing, [])

    def test_explicit_missing(self):
        rows, missing = lk.fetch_kanji(self.con, ["日", MISSING_CHAR], [], [], None, 0)
        self.assertEqual([r["character"] for r in rows], ["日"])
        self.assertEqual(missing, [MISSING_CHAR])

    def test_list_columns_decoded(self):
        rows, _ = lk.fetch_kanji(self.con, ["日"], [], [], None, 0)
        self.assertEqual(rows[0]["onyomi"], ["にち"])
        self.assertEqual(rows[0]["han_viet"], ["nhật"])

    def test_empty_han_viet_decodes_to_empty_list(self):
        rows, _ = lk.fetch_kanji(self.con, ["贅"], [], [], None, 0)
        self.assertEqual(rows[0]["han_viet"], [])
        self.assertIsNone(rows[0]["jlpt_level"])

    def test_filter_excludes_explicit_and_clears_missing(self):
        rows, missing = lk.fetch_kanji(self.con, ["日"], ["N3"], [], None, 0)
        self.assertEqual(rows, [])
        self.assertEqual(missing, [])  # bị lọc != "missing"

    def test_flag_filter(self):
        rows, _ = lk.fetch_kanji(self.con, [], [], [("is_supplementary", 1)], None, 0)
        self.assertEqual([r["character"] for r in rows], ["分"])

    def test_jlpt_filter_and_ordering_null_last(self):
        rows, _ = lk.fetch_kanji(self.con, [], ["N5", "N3"], [], None, 0)
        levels = [r["jlpt_level"] for r in rows]
        self.assertEqual(levels, sorted(levels, key=lambda x: lk.JLPT_RANK[x]))
        rows_all, _ = lk.fetch_kanji(self.con, [], [], [], "贅", 0)
        self.assertEqual([r["character"] for r in rows_all], ["贅"])

    def test_limit_filtered_query(self):
        rows, _ = lk.fetch_kanji(self.con, [], ["N5"], [], None, 1)
        self.assertEqual(len(rows), 1)

    def test_search_each_column(self):
        cases = [
            ("日", "日"),          # character (có thể trúng nhiều, ít nhất chứa 日)
            ("にち", "日"),         # onyomi
            ("せい", "贅"),         # onyomi của 贅
            ("nhật", "日"),        # han_viet / radical_vn
            ("luxury", "贅"),      # meanings_en
            ("chuế 贅", "贅"),     # radical_vn
            ("bản", "本"),         # han_viet
        ]
        for term, expect in cases:
            with self.subTest(term=term):
                rows, _ = lk.fetch_kanji(self.con, [], [], [], term, 0)
                self.assertIn(expect, [r["character"] for r in rows])

    def test_search_no_match(self):
        rows, _ = lk.fetch_kanji(self.con, [], [], [], "zzzznope", 0)
        self.assertEqual(rows, [])

    def test_search_percent_escaped(self):
        rows, _ = lk.fetch_kanji(self.con, [], [], [], "%", 0)
        self.assertEqual(rows, [])  # % literal, không khớp mọi dòng

    def test_component_filter(self):
        rows, _ = lk.fetch_kanji(self.con, [], [], [], None, 0, component="言")
        self.assertEqual([r["character"] for r in rows], ["語"])
        rows, _ = lk.fetch_kanji(self.con, [], [], [], None, 0, component="口")
        self.assertEqual([r["character"] for r in rows], ["語"])
        rows, _ = lk.fetch_kanji(self.con, [], [], [], None, 0, component="日")
        self.assertEqual([r["character"] for r in rows], ["日"])

    def test_component_filter_excludes_explicit_and_clears_missing(self):
        rows, missing = lk.fetch_kanji(
            self.con, ["日"], [], [], None, 0, component="言")
        self.assertEqual(rows, [])
        self.assertEqual(missing, [])

    def test_component_decoded_as_list(self):
        rows, _ = lk.fetch_kanji(self.con, ["語"], [], [], None, 0)
        self.assertEqual(rows[0]["components"], ["言", "口", "五"])


class TestFetchExamplesSynthetic(SyntheticDBMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.con = lk.open_db(self.db)
        self.addCleanup(self.con.close)

    def test_default_order_easy_to_hard_null_last(self):
        ex = lk.fetch_examples(self.con, ["日"], 10)
        levels = [e["level"] for e in ex["日"]]
        self.assertEqual(levels, ["N5", "N3", "N1", None])

    def test_none_levels_means_unlimited(self):
        ex = lk.fetch_examples(self.con, ["日"], 10, None)
        self.assertEqual(len(ex["日"]), 4)

    def test_empty_list_levels_means_none(self):
        # [] (giới hạn rỗng) khác None (không giới hạn)
        ex = lk.fetch_examples(self.con, ["日"], 10, [])
        self.assertEqual(ex["日"], [])

    def test_zero_and_negative_max_skips(self):
        self.assertEqual(lk.fetch_examples(self.con, ["日"], 0)["日"], [])
        self.assertEqual(lk.fetch_examples(self.con, ["日"], -1)["日"], [])

    def test_max_truncates(self):
        self.assertEqual(len(lk.fetch_examples(self.con, ["日"], 2)["日"]), 2)
        self.assertEqual(len(lk.fetch_examples(self.con, ["日"], 1)["日"]), 1)

    def test_level_filter(self):
        ex = lk.fetch_examples(self.con, ["日"], 10, ["N1", "N5"])
        self.assertEqual([e["level"] for e in ex["日"]], ["N5", "N1"])

    def test_kanji_without_examples(self):
        ex = lk.fetch_examples(self.con, ["贅"], 5)
        self.assertEqual(ex["贅"], [])

    def test_empty_chars(self):
        self.assertEqual(lk.fetch_examples(self.con, [], 5), {})

    def test_more_than_chunk_chars(self):
        # >CHUNK ký tự: vòng lặp chunk thứ hai của fetch_examples vẫn trả kết quả
        chars = [chr(0x4E00 + i) for i in range(600)] + ["日"]
        ex = lk.fetch_examples(self.con, chars, 5)
        self.assertEqual(len(ex["日"]), 4)

    def test_vocab_list_columns_decoded(self):
        ex = lk.fetch_examples(self.con, ["日"], 10, ["N5"])
        self.assertEqual(ex["日"][0]["meanings"], ["one day"])
        self.assertEqual(ex["日"][0]["examples"][0]["furigana"], "{一日|いちにち}です。")


class TestChunkBoundarySynthetic(SyntheticDBMixin, unittest.TestCase):
    def test_more_than_chunk_kanji_preserves_order(self):
        con = lk.open_db(self.db)
        self.addCleanup(con.close)
        # thêm 600 kanji phụ (vượt CHUNK=500)
        extra = [kanji_row(chr(0x4E00 + i), jlpt_level="N5") for i in range(600)]
        cols = ", ".join(lk.KANJI_COLUMNS)
        con2 = sqlite3.connect(self.db)
        con2.executemany(f"INSERT OR IGNORE INTO kanji ({cols}) VALUES ({','.join('?'*len(lk.KANJI_COLUMNS))})",
                         [[r[c] for c in lk.KANJI_COLUMNS] for r in extra])
        con2.commit(); con2.close()
        con.close()
        con = lk.open_db(self.db); self.addCleanup(con.close)
        chars = [chr(0x4E00 + i) for i in reversed(range(600))]
        rows, missing = lk.fetch_kanji(con, chars, [], [], None, 0)
        self.assertEqual([r["character"] for r in rows], chars)
        self.assertEqual(missing, [])


# ---------------------------------------------------------------------------
# CLI trên DB thật
# ---------------------------------------------------------------------------
class TestCliRealDb(unittest.TestCase):
    def test_single_kanji_txt_default(self):
        r = run_cli(["日"])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(r.stdout.startswith("日\n"))
        self.assertIn("JLPT: N5", r.stdout)
        self.assertIn("Examples:", r.stdout)

    def test_single_kanji_json_fields(self):
        r, data = run_json(["日"])
        self.assertEqual(r.returncode, 0)
        self.assertEqual(len(data), 1)
        rec = data[0]
        self.assertEqual(rec["character"], "日")
        self.assertEqual(rec["jlpt_level"], "N5")
        self.assertEqual(rec["han_viet"], ["nhật", "nhựt"])
        self.assertIn("examples", rec)
        # mặc định 5 examples, N5 dễ nhất trước
        self.assertEqual(len(rec["examples"]), 5)
        self.assertTrue(all(e["level"] == "N5" for e in rec["examples"]))

    def test_multiple_args_and_string_arg_order(self):
        r, data = run_json(["--exclude-examples", "語", "日", "本"])
        self.assertEqual([x["character"] for x in data], ["語", "日", "本"])
        r, data = run_json(["--exclude-examples", "日本語"])
        self.assertEqual([x["character"] for x in data], ["日", "本", "語"])

    def test_duplicate_input_deduped(self):
        r, data = run_json(["--exclude-examples", "日", "日", "日本"])
        self.assertEqual([x["character"] for x in data], ["日", "本"])

    def test_comma_semicolon_args(self):
        r, data = run_json(["--exclude-examples", "日,本", "語;分"])
        self.assertEqual([x["character"] for x in data], ["日", "本", "語", "分"])

    def test_missing_kanji_only_exit1(self):
        r = run_cli([MISSING_CHAR])
        self.assertEqual(r.returncode, 1)
        self.assertIn("Không tìm thấy kanji nào khớp.", r.stderr)
        self.assertEqual(r.stdout, "")

    def test_missing_mixed_exit2_and_stderr(self):
        r, data = run_json(["--exclude-examples", "日", MISSING_CHAR])
        self.assertEqual(r.returncode, 2)
        self.assertIn(MISSING_CHAR, r.stderr)
        self.assertEqual([x["character"] for x in data], ["日"])

    def test_no_args_exit2(self):
        r = run_cli([])
        self.assertEqual(r.returncode, 2)
        self.assertIn("cần truyền kanji", r.stderr)

    def test_help_exit0(self):
        r = run_cli(["--help"])
        self.assertEqual(r.returncode, 0)
        self.assertIn("--example-max-level", r.stdout)

    def test_invalid_format_exit2(self):
        r = run_cli(["--format", "bad", "日"])
        self.assertEqual(r.returncode, 2)

    def test_invalid_max_examples_value_exit2(self):
        r = run_cli(["--max-examples", "abc", "日"])
        self.assertEqual(r.returncode, 2)

    def test_invalid_jlpt_exit1(self):
        for bad in ("N9", "9", "N0", "abc"):
            with self.subTest(bad=bad):
                r = run_cli(["--jlpt", bad, "日"])
                self.assertEqual(r.returncode, 1)
                self.assertIn("Mức JLPT không hợp lệ", r.stderr)

    def test_invalid_example_jlpt_exit1(self):
        r = run_cli(["--example-jlpt", "N9", "日"])
        self.assertEqual(r.returncode, 1)

    def test_jlpt_filter_counts_and_levels(self):
        r, data = run_json(["--exclude-examples", "--jlpt", "N5"])
        self.assertEqual(r.returncode, 0)
        self.assertEqual(len(data), 84)
        self.assertTrue(all(x["jlpt_level"] == "N5" for x in data))

    def test_jlpt_multiple_repeat_and_digit(self):
        r, data = run_json(["--exclude-examples", "--jlpt", "N5", "--jlpt", "4", "--limit", "1000"])
        levels = {x["jlpt_level"] for x in data}
        self.assertEqual(levels, {"N5", "N4"})
        self.assertEqual(len(data), 84 + 169)

    def test_jlpt_comma_and_lowercase(self):
        r, data = run_json(["--exclude-examples", "--jlpt", "n5,n4", "--limit", "5"])
        self.assertEqual(len(data), 5)

    def test_jouyou_kyouiku_supplementary_in_jlpt_flags(self):
        checks = [
            (["--jouyou"], "is_jouyou"),
            (["--kyouiku"], "is_kyouiku"),
            (["--supplementary"], "is_supplementary"),
            (["--in-jlpt"], "in_jlpt"),
        ]
        for flag, col in checks:
            with self.subTest(flag=flag):
                r, data = run_json(["--exclude-examples", *flag, "--limit", "3"])
                self.assertEqual(r.returncode, 0)
                self.assertEqual(len(data), 3)
                self.assertTrue(all(x[col] == 1 for x in data))

    def test_supplementary_total_count(self):
        r, data = run_json(["--exclude-examples", "--supplementary"])
        self.assertEqual(len(data), 172)

    def test_component_filter_real_db(self):
        r, data = run_json(["--exclude-examples", "--component", "言"])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(data)
        self.assertIn("語", [x["character"] for x in data])
        self.assertTrue(all("言" in (x["components"] or []) for x in data))

    def test_component_filter_with_limit_and_txt(self):
        r = run_cli(["--component", "言", "--limit", "3"])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Components:", r.stdout)
        self.assertIn("言 口 五", r.stdout)

    def test_component_no_match_exit1(self):
        r, data = run_json(["--exclude-examples", "--component", "%"])
        self.assertEqual(r.returncode, 1)
        self.assertIsNone(data)

    def test_combined_filters_intersect(self):
        r, data = run_json(["--exclude-examples", "--jlpt", "N5", "--kyouiku", "--limit", "1000"])
        self.assertTrue(all(x["jlpt_level"] == "N5" and x["is_kyouiku"] == 1 for x in data))
        self.assertGreater(len(data), 0)

    def test_explicit_plus_nonmatching_filter_exit1(self):
        r = run_cli(["--jlpt", "N1", "日"])
        self.assertEqual(r.returncode, 1)
        self.assertIn("Không tìm thấy kanji nào khớp.", r.stderr)

    def test_explicit_plus_matching_filter_ok(self):
        r = run_cli(["--jlpt", "N5", "日"])
        self.assertEqual(r.returncode, 0)

    def test_search_meaning_en(self):
        r, data = run_json(["--exclude-examples", "--search", "counter for days"])
        self.assertEqual([x["character"] for x in data], ["日"])

    def test_search_han_viet_and_character(self):
        r, data = run_json(["--exclude-examples", "--search", "nhật", "--limit", "5"])
        self.assertIn("日", [x["character"] for x in data])
        self.assertEqual(len(data), 5)

    def test_search_no_result_exit1(self):
        r = run_cli(["--search", "zzzznope"])
        self.assertEqual(r.returncode, 1)

    def test_search_percent_is_literal(self):
        r, data = run_json(["--exclude-examples", "--search", "%"])
        self.assertEqual(r.returncode, 0)
        self.assertLess(len(data), 20)  # không phải khớp mọi dòng
        self.assertTrue(any("1%" in m or m == "%" for x in data for m in (x["meanings_en"] or [])))

    def test_limit_with_filter(self):
        r, data = run_json(["--exclude-examples", "--search", "nhật", "--limit", "2"])
        self.assertEqual(len(data), 2)

    def test_limit_with_explicit_chars(self):
        r, data = run_json(["--exclude-examples", "--limit", "2", "日本語"])
        self.assertEqual([x["character"] for x in data], ["日", "本"])

    def test_null_jlpt_kanji_txt_has_no_jlpt_line(self):
        r = run_cli(["贅"])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("JLPT:", r.stdout)
        self.assertNotIn("Flags:", r.stdout)

    def test_empty_han_viet_kanji(self):
        # 礇: không có ở cả 3 tầng (KanjidictVN/enriched/KANJIDIC2) -> vẫn trống
        r, data = run_json(["礇"])
        self.assertEqual(r.returncode, 0)
        self.assertEqual(data[0]["han_viet"], [])
        rtxt = run_cli(["礇"])
        self.assertNotIn("HanViet:", rtxt.stdout)

    def test_kanjidic2_fallback_han_viet(self):
        # 鯵: trống ở KanjidictVN+enriched -> lấp bởi KANJIDIC2 (tầng 3)
        r, data = run_json(["鯵"])
        self.assertEqual(r.returncode, 0)
        self.assertEqual(data[0]["han_viet"], ["tham"])
        self.assertEqual(data[0]["han_viet_source"], "kanjidic2")
        rtxt = run_cli(["鯵"])
        self.assertIn("HanViet: tham", rtxt.stdout)
        self.assertIn("HanViet source: kanjidic2", rtxt.stdout)

    def test_kanji_without_examples_txt_no_examples_section(self):
        # 㐂: không có ví dụ nào trong DB thật (kiểm chứng bằng kanji_vocab)
        r = run_cli(["㐂"])
        self.assertEqual(r.returncode, 0)
        self.assertNotIn("Examples:", r.stdout)
        # các trường wk_* lưu "null" trong DB phải decode thành None, không render "n, u, l, l"
        self.assertNotIn("n, u, l, l", r.stdout)
        _, data = run_json(["㐂"])
        self.assertIsNone(data[0]["wk_meanings"])
        self.assertEqual(data[0]["examples"], [])

    def test_large_batch_order_over_chunk(self):
        con = sqlite3.connect(f"file:{REAL_DB}?mode=ro", uri=True)
        chars = [r[0] for r in con.execute("SELECT character FROM kanji LIMIT 600")]
        con.close()
        chars.reverse()
        r, data = run_json(["--exclude-examples", "".join(chars)])
        self.assertEqual(r.returncode, 0)
        self.assertEqual([x["character"] for x in data], chars)


class TestCliExamplesOptions(unittest.TestCase):
    def test_default_five(self):
        _, data = run_json(["日"])
        self.assertEqual(len(data[0]["examples"]), 5)

    def test_max_examples_values(self):
        for n in (1, 3, 20):
            with self.subTest(n=n):
                _, data = run_json(["--max-examples", str(n), "日"])
                self.assertEqual(len(data[0]["examples"]), min(n, 73))

    def test_max_examples_larger_than_available(self):
        _, data = run_json(["--max-examples", "3", "語"])
        self.assertLessEqual(len(data[0]["examples"]), 3)
        _, data = run_json(["--max-examples", "100", "語"])
        self.assertGreater(len(data[0]["examples"]), 3)  # 語 có nhiều ví dụ hơn 3

    def test_max_examples_zero_and_negative(self):
        for n in ("0", "-1"):
            with self.subTest(n=n):
                _, data = run_json(["--max-examples", n, "日"])
                self.assertEqual(data[0]["examples"], [])

    def test_exclude_and_alias_override_max(self):
        for flag in ("--exclude-examples", "--no-examples"):
            with self.subTest(flag=flag):
                _, data = run_json([flag, "--max-examples", "5", "日"])
                self.assertEqual(data[0]["examples"], [])
                rtxt = run_cli([flag, "日"])
                self.assertNotIn("Examples:", rtxt.stdout)

    def test_example_jlpt_single(self):
        _, data = run_json(["--example-jlpt", "N1", "--max-examples", "50", "日"])
        self.assertTrue(data[0]["examples"])
        self.assertTrue(all(e["level"] == "N1" for e in data[0]["examples"]))

    def test_example_jlpt_repeat_and_digit_and_comma(self):
        _, data = run_json(["--example-jlpt", "5", "--example-jlpt", "N4", "--max-examples", "100", "日"])
        levels = {e["level"] for e in data[0]["examples"]}
        self.assertEqual(levels, {"N5", "N4"})

    def test_example_max_level_boundaries(self):
        _, d5 = run_json(["--example-max-level", "N5", "--max-examples", "100", "日"])
        self.assertTrue(all(e["level"] == "N5" for e in d5[0]["examples"]))
        _, d1 = run_json(["--example-max-level", "N1", "--max-examples", "100", "日"])
        self.assertEqual({e["level"] for e in d1[0]["examples"]}, {"N5", "N4", "N3", "N2", "N1"})
        _, d3 = run_json(["--example-max-level", "3", "--max-examples", "100", "日"])
        self.assertTrue(all(e["level"] in ("N5", "N4", "N3") for e in d3[0]["examples"]))

    def test_example_filters_intersection_nonempty(self):
        _, data = run_json(["--example-jlpt", "N5", "--example-max-level", "N3",
                            "--max-examples", "100", "日"])
        self.assertTrue(data[0]["examples"])
        self.assertTrue(all(e["level"] == "N5" for e in data[0]["examples"]))

    def test_example_filters_intersection_empty(self):
        # N1 ∩ (≤N3) = [] -> không có ví dụ nhưng kanji vẫn trả về, exit 0
        r, data = run_json(["--example-jlpt", "N1", "--example-max-level", "N3", "日"])
        self.assertEqual(r.returncode, 0)
        self.assertEqual(data[0]["character"], "日")
        self.assertEqual(data[0]["examples"], [])

    def test_example_max_level_multiple_values_error_exit2(self):
        r = run_cli(["--example-max-level", "N5,N4", "日"])
        self.assertEqual(r.returncode, 2)
        self.assertIn("--example-max-level nhận đúng một mức", r.stderr)

    def test_example_max_level_invalid_exit1(self):
        r = run_cli(["--example-max-level", "N9", "日"])
        self.assertEqual(r.returncode, 1)


class TestCliInputSources(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def write(self, name, content):
        p = self.dir / name
        p.write_text(content, encoding="utf-8")
        return p

    def test_file_txt(self):
        p = self.write("l.txt", "kanji\n日,day\n\n本\n")
        r, data = run_json(["--exclude-examples", "--file", p])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([x["character"] for x in data], ["日", "本"])

    def test_file_csv(self):
        p = self.write("l.csv", "日\n本\n語\n")
        r, data = run_json(["--exclude-examples", "--file", p])
        self.assertEqual([x["character"] for x in data], ["日", "本", "語"])

    def test_file_json_list_and_dict_items(self):
        p = self.write("l.json", '["日", {"Character": "本"}, {"character": "語"}]')
        r, data = run_json(["--exclude-examples", "--file", p])
        self.assertEqual([x["character"] for x in data], ["日", "本", "語"])

    def test_file_json_dict_keys(self):
        p = self.write("l.json", '{"日": 1, "本": 2}')
        r, data = run_json(["--exclude-examples", "--file", p])
        self.assertEqual([x["character"] for x in data], ["日", "本"])

    def test_file_missing_clear_error_no_traceback(self):
        r = run_cli(["--file", self.dir / "nonexistent.txt"])
        self.assertEqual(r.returncode, 1)
        self.assertIn("Không đọc được file", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_file_invalid_json_clear_error_no_traceback(self):
        p = self.write("bad.json", "{invalid")
        r = run_cli(["--file", p])
        self.assertEqual(r.returncode, 1)
        self.assertIn("Không đọc được file", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_file_plus_explicit_args_combined(self):
        p = self.write("l.txt", "本\n")
        r, data = run_json(["--exclude-examples", "--file", p, "日"])
        self.assertEqual([x["character"] for x in data], ["日", "本"])

    def test_file_empty_no_other_input_exit2(self):
        p = self.write("empty.txt", "\n\n")
        r = run_cli(["--file", p])
        self.assertEqual(r.returncode, 2)

    def test_stdin_dash(self):
        r, data = run_json(["--exclude-examples", "-"], input_text="日\n本\n")
        self.assertEqual([x["character"] for x in data], ["日", "本"])

    def test_stdin_dash_mid_args(self):
        r, data = run_json(["--exclude-examples", "日", "-", "本"], input_text="語\n")
        self.assertEqual([x["character"] for x in data], ["日", "語", "本"])

    def test_stdin_dash_twice_second_reads_eof(self):
        r, data = run_json(["--exclude-examples", "-", "-"], input_text="日\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([x["character"] for x in data], ["日"])

    def test_stdin_empty_no_other_input_exit2(self):
        r = run_cli(["-"], input_text="")
        self.assertEqual(r.returncode, 2)


class TestCliOutputAndDb(SyntheticDBMixin, unittest.TestCase):
    def test_output_file_json(self):
        out = Path(self._tmp.name) / "out.json"
        r = run_cli(["--format", "json", "--output", out, "日"])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "")
        data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(data[0]["character"], "日")

    def test_output_short_flag_txt(self):
        out = Path(self._tmp.name) / "out.txt"
        r = run_cli(["-o", out, "日"])
        self.assertEqual(r.returncode, 0)
        self.assertIn("JLPT: N5", out.read_text(encoding="utf-8"))

    def test_db_missing_exit1_clear_message(self):
        r = run_cli(["--db", Path(self._tmp.name) / "no.sqlite", "日"])
        self.assertEqual(r.returncode, 1)
        self.assertIn("Không tìm thấy database", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_db_custom_synthetic(self):
        r, data = self.run_db_json(["--exclude-examples", "贅"])
        self.assertEqual(r.returncode, 0)
        self.assertIsNone(data[0]["jlpt_level"])
        self.assertEqual(data[0]["han_viet"], [])

    def test_synthetic_txt_null_fields_omitted(self):
        r = self.run_db(["贅"])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("JLPT:", r.stdout)
        self.assertNotIn("Flags:", r.stdout)
        self.assertNotIn("Examples:", r.stdout)

    def test_synthetic_examples_intersection_empty(self):
        # 本 chỉ có ví dụ N1; giao N1 ∩ ≤N3 = []
        r, data = self.run_db_json(["--example-jlpt", "N1", "--example-max-level", "N3", "本"])
        self.assertEqual(r.returncode, 0)
        self.assertEqual(data[0]["examples"], [])

    def test_synthetic_examples_order_and_filters(self):
        _, data = self.run_db_json(["--max-examples", "10", "日"])
        self.assertEqual([e["level"] for e in data[0]["examples"]], ["N5", "N3", "N1", None])
        _, data = self.run_db_json(["--example-max-level", "N5", "--max-examples", "10", "日"])
        self.assertEqual([e["level"] for e in data[0]["examples"]], ["N5"])

    def test_synthetic_exclude_examples_txt(self):
        r = self.run_db(["--exclude-examples", "日"])
        self.assertNotIn("Examples:", r.stdout)
        r2 = self.run_db(["日"])
        self.assertIn("Examples:", r2.stdout)
        self.assertIn("{一日|いちにち}です。", r2.stdout)

    def test_synthetic_search_per_column(self):
        cases = [("luxury", "贅"), ("bản", "本"), ("せい", "贅"), ("nhật 日", "日")]
        for term, expect in cases:
            with self.subTest(term=term):
                _, data = self.run_db_json(["--exclude-examples", "--search", term])
                self.assertIn(expect, [x["character"] for x in data])


if __name__ == "__main__":
    unittest.main(verbosity=2)
