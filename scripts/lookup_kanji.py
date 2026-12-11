#!/usr/bin/env python3
"""General kanji lookup against data/db/kanji.sqlite.

Prints information stored in the unified database for the requested kanji:
readings, meanings, strokes/grade/frequency, JLPT level, flags
(jouyou/kyouiku/Waller/supplementary), radical info, Vietnamese fields
(han_viet, giai_nghia, bo thu, net but, hinh thai), nanori, WaniKani
fields, and example vocabulary linked to each kanji.

Usage examples:
    lookup_kanji.py 日 本 語            # explicit kanji (chars or strings)
    lookup_kanji.py 日本語              # each character is looked up
    lookup_kanji.py --jlpt N5,N4        # all kanji with those JLPT levels
    lookup_kanji.py --jouyou            # all jouyou kanji
    lookup_kanji.py --search ご         # substring search over readings/meanings/han_viet
    lookup_kanji.py --component 日       # kanji containing this component radical
    lookup_kanji.py --example-max-level N3 日  # examples only up to N3 (N5..N3)
    lookup_kanji.py --example-jlpt N5 日        # examples only from N5 vocab
    lookup_kanji.py --exclude-examples 日        # no example vocabulary at all
    lookup_kanji.py --file danh-sach-kanji.txt
    cat kanji.txt | lookup_kanji.py -   # read input from stdin
    lookup_kanji.py --format json 日    # machine-readable output

Performance notes: the database is opened read-only with a tuned page
cache; lookups use the PRIMARY KEY / existing indexes; multiple kanji are
fetched with a single chunked IN (...) query and example words with a
single join query per chunk (no per-kanji queries).
"""

import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "data" / "db" / "kanji.sqlite"

KANJI_COLUMNS = [
    "character", "strokes", "grade", "freq", "jlpt_level",
    "is_supplementary", "is_jouyou", "is_kyouiku", "in_jlpt",
    "radical_char", "radical_number", "radical_vn", "components",
    "onyomi", "kunyomi", "nanori", "meanings_en",
    "han_viet", "han_viet_source", "giai_nghia", "net_but", "hinh_thai",
    "wk_level", "wk_meanings", "wk_readings_on", "wk_readings_kun", "wk_radicals",
    "vn_source",
]
LIST_COLUMNS = {
    "onyomi", "kunyomi", "nanori", "meanings_en", "han_viet", "giai_nghia",
    "wk_meanings", "wk_readings_on", "wk_readings_kun", "wk_radicals", "components",
}
VOCAB_LIST_COLUMNS = {"meanings", "pos", "examples", "other_forms", "other_readings"}
JLPT_RANK = {"N5": 0, "N4": 1, "N3": 2, "N2": 3, "N1": 4}
# CJK ranges (+ iteration mark / zero) used to extract kanji from list files.
KANJI_RE = re.compile(
    "[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0002a6df\U0002a700-\U0002b73f\U0002b740-\U0002b81f\U0002b820-\U0002ceaf\u3005\u3007]"
)
CHUNK = 500


def open_db(path: Path) -> sqlite3.Connection:
    if not path.is_file():
        sys.exit(f"Không tìm thấy database: {path}\nHãy chạy scripts/build_database.py trước.")
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA cache_size=-16384")   # 16 MiB page cache
    con.execute("PRAGMA mmap_size=268435456")  # mmap up to 256 MiB
    con.execute("PRAGMA temp_store=MEMORY")
    con.execute("PRAGMA query_only=ON")
    return con


def decode_row(row: dict, list_cols) -> dict:
    out = {}
    for k, v in row.items():
        if k in list_cols and isinstance(v, str) and (v.startswith("[") or v == "null"):
            try:
                v = json.loads(v)
            except json.JSONDecodeError:
                pass
        out[k] = v
    return out


def parse_jlpt(values) -> list:
    levels = []
    for value in values or []:
        for tok in re.split(r"[,\s]+", value.strip()):
            if not tok:
                continue
            tok = tok.upper()
            if tok.isdigit() and tok in "12345":
                tok = "N" + tok
            if tok not in JLPT_RANK:
                sys.exit(f"Mức JLPT không hợp lệ: {tok!r} (dùng N1..N5)")
            if tok not in levels:
                levels.append(tok)
    return levels


def chars_from_tokens(text: str) -> list:
    """Each character of each token is a kanji candidate (explicit input)."""
    chars = []
    for tok in re.split(r"[\s,;]+", text):
        chars.extend(tok)
    return chars


def chars_from_file(path: Path) -> list:
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".json":
        data = json.loads(text)
        if isinstance(data, dict):
            return list(data.keys())
        chars = []
        for item in data:
            if isinstance(item, str):
                chars.extend(item)
            elif isinstance(item, dict):
                chars.extend(str(item.get("Character") or item.get("character") or ""))
        return chars
    chars = []
    for line in text.splitlines():
        token = line.strip().split(",")[0].strip()
        if not token or token.lower() == "kanji":
            continue
        chars.extend(KANJI_RE.findall(token))
    return chars


def dedupe_preserve(chars) -> list:
    return list(dict.fromkeys(chars))


def fetch_kanji(con, chars, jlpt_levels, flags, search, limit, component=None):
    """Fetch kanji rows.

    Explicit `chars`: one chunked IN query, input order preserved.
    Otherwise: one filtered query ordered by JLPT level / radical / strokes.
    `flags` is a list of (column, value) equality conditions.
    """
    where, params = [], []
    if jlpt_levels:
        where.append(f"jlpt_level IN ({','.join('?' * len(jlpt_levels))})")
        params.extend(jlpt_levels)
    for col, val in flags:
        where.append(f"{col} = ?")
        params.append(val)
    if search:
        pattern = "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        cols = ("character", "onyomi", "kunyomi", "han_viet", "meanings_en", "radical_vn")
        where.append("(" + " OR ".join(f"{c} LIKE ? ESCAPE '\\'" for c in cols) + ")")
        params.extend([pattern] * len(cols))
    if component:
        # components is a JSON array text like '["｜", "一", "口"]'; match the
        # whole quoted token so a component cannot match inside another token.
        esc = component.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        where.append("components LIKE ? ESCAPE '\\'")
        params.append(f'%"{esc}"%')

    order_case = (
        "CASE jlpt_level WHEN 'N5' THEN 0 WHEN 'N4' THEN 1 WHEN 'N3' THEN 2 "
        "WHEN 'N2' THEN 3 WHEN 'N1' THEN 4 ELSE 5 END, "
        "radical_number IS NULL, radical_number, strokes IS NULL, strokes, character"
    )
    cols_sql = ", ".join(KANJI_COLUMNS)
    found = {}

    if chars:
        for i in range(0, len(chars), CHUNK):
            chunk = chars[i:i + CHUNK]
            w = [f"character IN ({','.join('?' * len(chunk))})"] + where
            cur = con.execute(
                f"SELECT {cols_sql} FROM kanji WHERE {' AND '.join(w)}",
                [*chunk, *params],
            )
            for row in cur:
                found[row["character"]] = decode_row(dict(row), LIST_COLUMNS)
        rows = [found[c] for c in chars if c in found]
        missing = [c for c in chars if c not in found]
        # chars filtered out by jlpt/flags/search are not "missing"
        if where:
            missing = []
    else:
        sql = f"SELECT {cols_sql} FROM kanji"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += f" ORDER BY {order_case}"
        if limit:
            sql += " LIMIT ?"
            params.append(limit)
        rows = [decode_row(dict(r), LIST_COLUMNS) for r in con.execute(sql, params)]
        missing = []
    return rows, missing


def levels_at_most(level: str) -> list:
    """JLPT levels at most as hard as `level` (N5 .. level)."""
    return [lv for lv in ("N5", "N4", "N3", "N2", "N1") if JLPT_RANK[lv] <= JLPT_RANK[level]]


def fetch_examples(con, chars, max_examples, example_levels=None):
    """One join query per chunk for all chars; returns {char: [vocab, ...]}.

    If `example_levels` is given, only vocabulary at those JLPT levels is
    returned. `max_examples <= 0` skips the query entirely (fast path used
    by --exclude-examples).
    """
    result = {c: [] for c in chars}
    if not chars or max_examples <= 0 or example_levels == []:
        return result
    vocab_cols = ["id", "word", "reading", "romaji", "meanings", "level", "pos",
                  "examples", "other_forms", "other_readings"]
    select = ", ".join(f"v.{c}" for c in vocab_cols)
    level_sql = ""
    level_params = []
    if example_levels is not None:
        level_sql = f" AND v.level IN ({','.join('?' * len(example_levels))})"
        level_params = list(example_levels)
    for i in range(0, len(chars), CHUNK):
        chunk = chars[i:i + CHUNK]
        sql = (
            f"SELECT kv.character AS _char, {select} FROM kanji_vocab kv "
            "JOIN vocab v ON v.id = kv.vocab_id "
            f"WHERE kv.character IN ({','.join('?' * len(chunk))}){level_sql} "
            "ORDER BY kv.character, "
            "CASE v.level WHEN 'N5' THEN 0 WHEN 'N4' THEN 1 WHEN 'N3' THEN 2 "
            "WHEN 'N2' THEN 3 WHEN 'N1' THEN 4 ELSE 5 END, "
            "LENGTH(v.word), v.word"
        )
        for row in con.execute(sql, [*chunk, *level_params]):
            rec = decode_row(
                {k: row[k] for k in vocab_cols}, VOCAB_LIST_COLUMNS
            )
            lst = result[row["_char"]]
            if len(lst) < max_examples:
                lst.append(rec)
    return result


def flag_text(rec) -> str:
    flags = []
    if rec["is_jouyou"]:
        flags.append("jouyou")
    if rec["is_kyouiku"]:
        flags.append("kyouiku")
    if rec["in_jlpt"]:
        flags.append("JLPT-list")
    if rec["is_supplementary"]:
        flags.append("supplementary")
    return ", ".join(flags) if flags else "-"


def render_txt(rows, examples_by_char) -> str:
    blocks = []
    for rec in rows:
        ch = rec["character"]
        lines = [ch]
        def add(label, value):
            if value not in (None, "", []):
                lines.append(f"  {label}: {value}")

        add("JLPT", rec["jlpt_level"])
        add("Flags", flag_text(rec) if any(rec[k] for k in
            ("is_jouyou", "is_kyouiku", "in_jlpt", "is_supplementary")) else None)
        add("Strokes", rec["strokes"])
        add("Grade", rec["grade"])
        add("Freq", rec["freq"])
        add("Onyomi", ", ".join(rec["onyomi"] or []))
        add("Kunyomi", ", ".join(rec["kunyomi"] or []))
        add("Nanori", ", ".join(rec["nanori"] or []))
        add("Meanings (EN)", ", ".join(rec["meanings_en"] or []))
        add("HanViet", " ".join(rec["han_viet"] or []))
        add("Giai nghia", " | ".join(rec["giai_nghia"] or []))
        add("Radical (VN)", rec["radical_vn"])
        if rec["radical_char"]:
            radical_text = f"{rec['radical_char']} #{rec['radical_number']}" \
                if rec["radical_number"] is not None else rec["radical_char"]
        elif rec["radical_number"] is not None:
            radical_text = f"#{rec['radical_number']}"
        else:
            radical_text = None
        add("Radical (Kangxi)", radical_text)
        add("Components", " ".join(rec.get("components") or []))
        add("Net but", rec["net_but"])
        add("Hinh thai", rec["hinh_thai"])
        add("WK level", rec["wk_level"])
        add("WK meanings", ", ".join(rec["wk_meanings"] or []))
        add("WK readings on", ", ".join(rec["wk_readings_on"] or []))
        add("WK readings kun", ", ".join(rec["wk_readings_kun"] or []))
        add("WK radicals", ", ".join(rec["wk_radicals"] or []))
        add("HanViet source", rec["han_viet_source"] if rec["han_viet_source"] != "kanjidictvn" else None)

        exs = examples_by_char.get(ch) or []
        if exs:
            lines.append("  Examples:")
            for v in exs:
                desc = f"    {v['word']}"
                if v.get("reading"):
                    desc += f"【{v['reading']}】"
                if v.get("level"):
                    desc += f" ({v['level']})"
                meanings = v.get("meanings") or []
                if meanings:
                    desc += ": " + ", ".join(meanings)
                lines.append(desc)
                for ex in (v.get("examples") or [])[:1]:
                    ja = ex.get("furigana") or ex.get("ja") or ""
                    if ja:
                        lines.append(f"      {ja}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        description="Tra cứu thông tin kanji trong data/db/kanji.sqlite",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    p.add_argument("kanji", nargs="*", help="kanji cần tra (một chuỗi gồm nhiều ký tự cũng được); '-' = đọc từ stdin")
    p.add_argument("--jlpt", action="append", metavar="N5,N4",
                   help="chỉ lấy kanji thuộc các mức JLPT này (lặp lại được)")
    p.add_argument("--jouyou", action="store_true", help="chỉ lấy kanji jouyou")
    p.add_argument("--kyouiku", action="store_true", help="chỉ lấy kanji kyouiku")
    p.add_argument("--supplementary", action="store_true", help="chỉ lấy kanji supplementary")
    p.add_argument("--in-jlpt", action="store_true", help="chỉ lấy kanji trong danh sách JLPT/Waller")
    p.add_argument("--search", metavar="TEXT",
                   help="tìm chuỗi con trong ký tự/đọc/han_viet/nghĩa tiếng Anh/tên bộ")
    p.add_argument("--component", metavar="CHAR",
                   help="chỉ lấy kanji chứa bộ thủ cấu thành này, vd --component 日")
    p.add_argument("--file", type=Path, help="file danh sách kanji (txt/csv mỗi dòng một kanji, hoặc json)")
    p.add_argument("--db", type=Path, default=DEFAULT_DB, help="đường dẫn kanji.sqlite")
    p.add_argument("--format", choices=["txt", "json"], default="txt", help="định dạng đầu ra")
    p.add_argument("--output", "-o", type=Path, help="ghi đầu ra vào file thay vì stdout")
    p.add_argument("--max-examples", type=int, default=5,
                   help="số từ ví dụ tối đa cho mỗi kanji (0 = tắt)")
    p.add_argument("--example-jlpt", action="append", metavar="N5,N4",
                   help="chỉ lấy từ ví dụ thuộc các mức JLPT này (lặp lại được)")
    p.add_argument("--example-max-level", metavar="N3",
                   help="chỉ lấy từ ví dụ từ N5 đến mức này (dễ hơn hoặc bằng), vd N3 = N5,N4,N3")
    p.add_argument("--exclude-examples", "--no-examples", action="store_true",
                   help="không lấy từ ví dụ nào (bỏ qua truy vấn examples)")
    p.add_argument("--limit", type=int, default=0,
                   help="giới hạn số kanji trả về khi tra theo bộ lọc/search (0 = không giới hạn)")
    args = p.parse_args(argv)

    chars = []
    for a in args.kanji:
        if a == "-":
            chars.extend(chars_from_tokens(sys.stdin.read()))
        else:
            chars.extend(chars_from_tokens(a))
    if args.file:
        try:
            chars.extend(chars_from_file(args.file))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            sys.exit(f"Không đọc được file danh sách kanji {args.file}: {exc}")
    chars = dedupe_preserve(chars)

    jlpt_levels = parse_jlpt(args.jlpt)

    example_levels = parse_jlpt(args.example_jlpt) or None
    if args.example_max_level:
        parsed = parse_jlpt([args.example_max_level])
        if len(parsed) != 1:
            p.error("--example-max-level nhận đúng một mức, vd N3")
        at_most = levels_at_most(parsed[0])
        if example_levels:
            keep = set(at_most)
            example_levels = [lv for lv in ("N5", "N4", "N3", "N2", "N1")
                              if lv in keep and lv in example_levels]
        else:
            example_levels = at_most
    flags = []
    if args.jouyou:
        flags.append(("is_jouyou", 1))
    if args.kyouiku:
        flags.append(("is_kyouiku", 1))
    if args.in_jlpt:
        flags.append(("in_jlpt", 1))
    if args.supplementary:
        flags.append(("is_supplementary", 1))

    if not chars and not jlpt_levels and not flags and not args.search and not args.component:
        p.error("cần truyền kanji, --file, hoặc một bộ lọc (--jlpt/--jouyou/--kyouiku/--search/--component)")

    con = open_db(args.db)
    try:
        rows, missing = fetch_kanji(
            con, chars, jlpt_levels, flags, args.search, args.limit,
            component=args.component,
        )
        if chars and args.limit:
            rows = rows[:args.limit]
        effective_max = 0 if args.exclude_examples else args.max_examples
        examples = fetch_examples(
            con, [r["character"] for r in rows], effective_max, example_levels
        )
    finally:
        con.close()

    if not rows:
        print("Không tìm thấy kanji nào khớp.", file=sys.stderr)
        return 1
    if missing:
        print(f"Không tìm thấy trong DB: {' '.join(missing)}", file=sys.stderr)

    for rec in rows:
        rec["examples"] = examples.get(rec["character"], [])

    if args.format == "json":
        out = json.dumps(rows, ensure_ascii=False, indent=2) + "\n"
    else:
        out = render_txt(rows, examples)

    if args.output:
        args.output.write_text(out, encoding="utf-8")
    else:
        sys.stdout.write(out)
    return 2 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
