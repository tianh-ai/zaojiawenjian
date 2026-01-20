#!/usr/bin/env python3
import argparse
import re
import subprocess
from pathlib import Path


def text_from_docx(path: Path) -> str:
    # Use macOS textutil to convert docx -> txt
    result = subprocess.run(
        ["textutil", "-convert", "txt", "-stdout", str(path)],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout


def text_from_pdf(path: Path) -> str:
    # Use pdfminer.six to extract text
    try:
        from pdfminer.high_level import extract_text
    except Exception as exc:
        raise RuntimeError("pdfminer.six is required for PDF extraction") from exc
    return extract_text(str(path))


def _has_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text))


def _is_heading(line: str) -> bool:
    if re.match(r"^第[一二三四五六七八九十百千]+[章节部分]", line):
        return True
    if re.match(r"^\d+(?:\.\d+)+\s*\S+", line):
        return True
    if re.match(r"^[一二三四五六七八九十]+、", line):
        return True
    if re.match(r"^（[一二三四五六七八九十]+）", line):
        return True
    return False


def _should_flush(line: str) -> bool:
    return bool(re.search(r"[。！？；:]$", line))


def split_paragraphs(text: str) -> list[str]:
    # Normalize line endings
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # Collapse repeated spaces on a line
    raw_lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]

    paragraphs: list[str] = []
    buffer: list[str] = []

    def flush() -> None:
        if buffer:
            paragraphs.append("".join(buffer).strip())
            buffer.clear()

    for line in raw_lines:
        if not line:
            flush()
            continue
        if _is_heading(line):
            flush()
            paragraphs.append(line)
            continue
        if not buffer:
            buffer.append(line)
            if _should_flush(line):
                flush()
            continue

        sep = "" if _has_cjk(buffer[-1]) and _has_cjk(line) else " "
        buffer.append(sep + line)
        if _should_flush(line) and len("".join(buffer)) >= 30:
            flush()

    flush()
    return [p for p in paragraphs if p]


def write_paragraphs(paragraphs: list[str], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        for i, para in enumerate(paragraphs, 1):
            f.write(f"[{i}]\n{para}\n\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract and segment docx/pdf into paragraphs")
    parser.add_argument("inputs", nargs="+", help="Input files (.docx/.pdf)")
    parser.add_argument("--out-dir", default="outputs", help="Output directory")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)

    for input_path in args.inputs:
        path = Path(input_path)
        if not path.exists():
            raise FileNotFoundError(f"Missing file: {path}")
        suffix = path.suffix.lower()
        if suffix == ".docx":
            text = text_from_docx(path)
        elif suffix == ".pdf":
            text = text_from_pdf(path)
        else:
            raise ValueError(f"Unsupported file type: {path}")

        paragraphs = split_paragraphs(text)
        out_path = out_dir / f"{path.name}.paragraphs.txt"
        write_paragraphs(paragraphs, out_path)
        print(f"Wrote {len(paragraphs)} paragraphs to {out_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
