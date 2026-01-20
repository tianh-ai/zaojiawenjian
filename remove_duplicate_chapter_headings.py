#!/usr/bin/env python3
import argparse
import re
from pathlib import Path

from docx import Document


CHAPTER_RE = re.compile(r"^第[一二三四五六七八九十]+章\s+.+$")


def normalize(text: str) -> str:
    text = text.replace("\u3000", " ")
    text = re.sub(r"\\s+", " ", text)
    return text.strip()


def remove_paragraph(paragraph) -> None:
    p = paragraph._element
    p.getparent().remove(p)
    paragraph._p = paragraph._element = None


def find_prev_non_empty(paragraphs, idx):
    for i in range(idx - 1, -1, -1):
        text = paragraphs[i].text.strip()
        if text:
            return i, text
    return None, ""


def find_next_non_empty(paragraphs, idx):
    for i in range(idx + 1, len(paragraphs)):
        text = paragraphs[i].text.strip()
        if text:
            return i, text
    return None, ""


def main() -> int:
    parser = argparse.ArgumentParser(description="Remove duplicate chapter headings")
    parser.add_argument("input_docx", help="Input docx file")
    parser.add_argument("output_docx", help="Output docx file")
    args = parser.parse_args()

    input_path = Path(args.input_docx)
    output_path = Path(args.output_docx)

    doc = Document(str(input_path))
    paras = list(doc.paragraphs)
    to_remove = []
    seen = set()

    for idx, p in enumerate(paras):
        text = p.text.strip()
        if not CHAPTER_RE.match(text):
            continue
        key = normalize(text)
        if key in seen:
            to_remove.append(p)
            continue
        seen.add(key)

    for p in to_remove:
        remove_paragraph(p)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output_path))
    print(f"Removed {len(to_remove)} duplicate chapter headings")
    print(f"Wrote: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
