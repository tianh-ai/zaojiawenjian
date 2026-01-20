#!/usr/bin/env python3
import argparse
import re
from pathlib import Path

from docx import Document


NUM_MAP = {
    "一": "（一）",
    "二": "（二）",
    "三": "（三）",
    "四": "（四）",
    "五": "（五）",
    "六": "（六）",
    "七": "（七）",
    "八": "（八）",
    "九": "（九）",
    "十": "（十）",
}

TARGET_SECTION = "二、对入围制、多项目、全周期及地点分散挑战的认知"
TARGET_SUBS = {
    "一、对“入围制”下长期、稳定、高标准服务要求的认知与承诺",
    "二、对“多项目”并行实施下的资源统筹与协同管理挑战的认知与对策",
    "三、对“全周期”造价咨询服务的系统性、连贯性及风险管控要求的认知与部署",
    "四、对“地点分散”带来的管理半径延伸、沟通效率及现场核查挑战的认知与解决方案",
}


def fix_section_levels(doc: Document) -> int:
    changed = 0
    in_target = False
    for p in doc.paragraphs:
        text = p.text.strip()
        if text == TARGET_SECTION:
            in_target = True
            continue
        if in_target:
            if text in TARGET_SUBS:
                m = re.match(r"^([一二三四五六七八九十])、", text)
                if m:
                    replacement = NUM_MAP.get(m.group(1))
                    if replacement:
                        p.text = replacement + text[len(m.group(0)) :]
                        changed += 1
                continue
            if re.match(r"^[一二三四五六七八九十]+、", text):
                in_target = False
    return changed


def main() -> int:
    parser = argparse.ArgumentParser(description="Fix heading levels for specific sections")
    parser.add_argument("input_docx", help="Input docx file")
    parser.add_argument("output_docx", help="Output docx file")
    args = parser.parse_args()

    doc = Document(str(Path(args.input_docx)))
    changed = fix_section_levels(doc)
    Path(args.output_docx).parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(Path(args.output_docx)))
    print(f"Updated headings: {changed}")
    print(f"Wrote: {args.output_docx}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
