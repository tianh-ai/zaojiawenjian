#!/usr/bin/env python3
import argparse
import re
from pathlib import Path

from docx import Document


def normalize(text: str) -> str:
    text = text.replace("\u3000", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def remove_paragraph(paragraph) -> None:
    p = paragraph._element
    p.getparent().remove(p)
    paragraph._p = paragraph._element = None


def main() -> int:
    parser = argparse.ArgumentParser(description="Remove consecutive duplicate paragraphs")
    parser.add_argument("input_docx", help="Input docx file")
    parser.add_argument("output_docx", help="Output docx file")
    args = parser.parse_args()

    doc = Document(str(Path(args.input_docx)))
    paras = list(doc.paragraphs)

    prev_norm = ""
    to_remove = []
    for p in paras:
        text = p.text.strip()
        if not text:
            prev_norm = ""
            continue
        cur_norm = normalize(text)
        if cur_norm and cur_norm == prev_norm:
            to_remove.append(p)
            continue
        prev_norm = cur_norm

    for p in to_remove:
        remove_paragraph(p)

    Path(args.output_docx).parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(Path(args.output_docx)))
    print(f"Removed {len(to_remove)} duplicate paragraphs")
    print(f"Wrote: {args.output_docx}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
