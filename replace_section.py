#!/usr/bin/env python3
import argparse
import re
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.text.paragraph import Paragraph


def load_lines(text_path: Path) -> list[str]:
    text = text_path.read_text(encoding="utf-8")
    return [line.strip() for line in text.splitlines() if line.strip()]


def remove_paragraph(paragraph) -> None:
    p = paragraph._element
    p.getparent().remove(p)
    paragraph._p = paragraph._element = None


def insert_paragraph_after(paragraph, text: str) -> Paragraph:
    new_p = OxmlElement("w:p")
    paragraph._p.addnext(new_p)
    new_para = Paragraph(new_p, paragraph._parent)
    if text:
        new_para.add_run(text)
    return new_para


def replace_block(
    doc: Document,
    start_pattern: str,
    end_pattern: str,
    lines: list[str],
    start_seq_len: int,
) -> bool:
    start_re = re.compile(start_pattern)
    end_re = re.compile(end_pattern)

    paras = list(doc.paragraphs)
    start_idx = None
    end_idx = None

    if start_seq_len > 0:
        seq = lines[:start_seq_len]
        for i in range(len(paras) - len(seq) + 1):
            if all(paras[i + j].text.strip() == seq[j] for j in range(len(seq))):
                start_idx = i
                break
    if start_idx is None:
        for i, p in enumerate(paras):
            if start_re.match(p.text.strip()):
                start_idx = i
                break
    if start_idx is None:
        return False

    for j in range(start_idx + 1, len(paras)):
        if end_re.match(paras[j].text.strip()):
            end_idx = j
            break
    if end_idx is None:
        end_idx = len(paras)

    # Remove old block
    for p in paras[start_idx:end_idx]:
        remove_paragraph(p)

    # Insert new block at start_idx position
    anchor = doc.paragraphs[start_idx - 1] if start_idx > 0 else None
    last = anchor
    if last is None:
        last = doc.add_paragraph("")
        last.text = ""
    for line in lines:
        last = insert_paragraph_after(last, line)

    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Replace a section block in docx")
    parser.add_argument("input_docx", help="Input docx file")
    parser.add_argument("output_docx", help="Output docx file")
    parser.add_argument("replacement_txt", help="Replacement text file")
    parser.add_argument("--start", required=True, help="Start regex for the block")
    parser.add_argument("--end", required=True, help="End regex for the block (next heading)")
    parser.add_argument("--start-seq-len", type=int, default=0, help="Match start by sequence length")
    args = parser.parse_args()

    input_path = Path(args.input_docx)
    output_path = Path(args.output_docx)
    replacement_path = Path(args.replacement_txt)

    lines = load_lines(replacement_path)
    if not lines:
        raise ValueError("Replacement text is empty")

    doc = Document(str(input_path))
    ok = replace_block(doc, args.start, args.end, lines, args.start_seq_len)
    if not ok:
        raise ValueError("Start pattern not found in document")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output_path))
    print(f"Wrote: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
