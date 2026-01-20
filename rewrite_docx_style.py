#!/usr/bin/env python3
import argparse
import re
from pathlib import Path

from docx import Document


REPLACEMENTS = [
    ("我们的适配策略：", "适配策略："),
    ("我们的具体应对措施：", "具体应对措施："),
    ("我们的应对措施：", "应对措施："),
    ("我们的措施：", "措施："),
    ("我们的策略：", "策略："),
    ("我们的做法：", "做法："),
    ("综上所述，", ""),
    ("综上所述", ""),
    ("总之，", ""),
    ("总之", ""),
    ("本节将", "本节重点"),
    ("下文将", "下文重点"),
    ("下面将", "以下"),
]

CN_NUM = {
    0: "零",
    1: "一",
    2: "二",
    3: "三",
    4: "四",
    5: "五",
    6: "六",
    7: "七",
    8: "八",
    9: "九",
    10: "十",
    11: "十一",
    12: "十二",
    13: "十三",
    14: "十四",
    15: "十五",
    16: "十六",
    17: "十七",
    18: "十八",
    19: "十九",
    20: "二十",
}


def polish_text(text: str) -> str:
    if not text.strip():
        return text

    t = text
    for src, dst in REPLACEMENTS:
        t = t.replace(src, dst)

    t = re.sub(r"作为[^，。；！]*，我们", "本单位", t)
    t = re.sub(r"作为[^，。；！]*，本单位", "本单位", t)
    t = t.replace("我们深刻理解", "充分理解")
    t = t.replace("我们理解", "充分理解")
    t = t.replace("我们认为", "本单位认为")
    t = t.replace("我们建议", "提出建议")
    t = t.replace("我们如何", "本单位如何")
    t = t.replace("我们总结", "本单位总结")
    t = t.replace("我们已", "本单位已")
    t = t.replace("我们通过", "本单位通过")
    t = t.replace("我们的", "本单位的")
    t = re.sub(r"(^|[。；！\n])我们", r"\1本单位", t)
    t = re.sub(r"([，；：])我们", r"\1本单位", t)
    t = t.replace("我们将", "本单位将")
    t = t.replace("我们拟", "本单位拟")
    t = t.replace("我们对", "本单位对")
    t = t.replace("我们在", "本单位在")

    # Clean double spaces
    t = re.sub(r"[ \t]{2,}", " ", t)
    return t


def convert_heading(text: str) -> str:
    line = text.strip()
    m = re.match(r"^(\d+)\.(\d+)\s+(.+)$", line)
    if m:
        sec_num = int(m.group(2))
        title = m.group(3).strip()
        cn = CN_NUM.get(sec_num, str(sec_num))
        return f"第{cn}节 {title}"
    m = re.match(r"^(\d+)\.(\d+)\.(\d+)\s+(.+)$", line)
    if m:
        sub_num = int(m.group(3))
        title = m.group(4).strip()
        cn = CN_NUM.get(sub_num, str(sub_num))
        return f"{cn}、{title}"
    return text


def process_paragraphs(paragraphs) -> int:
    changed = 0
    for p in paragraphs:
        original = p.text
        updated = convert_heading(original)
        updated = polish_text(updated)
        if updated != original:
            p.text = updated
            changed += 1
    return changed


def process_tables(tables) -> int:
    changed = 0
    for table in tables:
        for row in table.rows:
            for cell in row.cells:
                changed += process_paragraphs(cell.paragraphs)
    return changed


def main() -> int:
    parser = argparse.ArgumentParser(description="Rewrite docx to reduce AI-style phrasing")
    parser.add_argument("input_docx", help="Input docx file")
    parser.add_argument("output_docx", help="Output docx file")
    args = parser.parse_args()

    input_path = Path(args.input_docx)
    output_path = Path(args.output_docx)

    doc = Document(str(input_path))
    changed = 0
    changed += process_paragraphs(doc.paragraphs)
    changed += process_tables(doc.tables)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output_path))
    print(f"Rewritten paragraphs: {changed}")
    print(f"Wrote: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
