#!/usr/bin/env python3
import argparse
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable


def text_from_docx(path: Path) -> str:
    result = subprocess.run(
        ["textutil", "-convert", "txt", "-stdout", str(path)],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout


def text_from_pdf(path: Path) -> str:
    try:
        from pdfminer.high_level import extract_text
    except Exception as exc:
        raise RuntimeError("pdfminer.six is required for PDF extraction") from exc
    return extract_text(str(path))


def _has_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text))


def _concat_text(left: str, right: str) -> str:
    if not left:
        return right
    if not right:
        return left
    sep = "" if _has_cjk(left[-1]) and _has_cjk(right[0]) else " "
    return f"{left}{sep}{right}"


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
    text = text.replace("\r\n", "\n").replace("\r", "\n")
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


def read_paragraphs_from_segmented(path: Path) -> list[str]:
    paragraphs: list[str] = []
    buffer: list[str] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if re.match(r"^\[\d+\]$", line):
                if buffer:
                    paragraphs.append("\n".join(buffer).strip())
                    buffer.clear()
                continue
            if not line.strip():
                if buffer:
                    paragraphs.append("\n".join(buffer).strip())
                    buffer.clear()
                continue
            buffer.append(line.strip())
    if buffer:
        paragraphs.append("\n".join(buffer).strip())
    return [p for p in paragraphs if p]


def clean_paragraphs(paragraphs: Iterable[str], min_len: int) -> list[str]:
    cleaned: list[str] = []
    for p in paragraphs:
        text = p.strip()
        if len(text) < min_len:
            continue
        if text == "目录":
            continue
        if text == "NO_RELEVANT_EXCERPT":
            continue
        if re.search(r"\.{3,}\s*\d+$", text):
            continue
        if re.search(r"\s\d{1,4}$", text) and len(text) <= 60:
            continue
        if re.search(r"第.+[章节节]\s*.*\d+$", text):
            continue
        if re.match(r"^\d+$", text):
            continue
        cleaned.append(text)
    return cleaned


def normalize_heading(text: str) -> str:
    text = re.sub(r"^第[一二三四五六七八九十百千]+[章节部分]\s*", "", text)
    text = re.sub(r"^\d+(?:\.\d+)+\s*", "", text)
    text = re.sub(r"^[一二三四五六七八九十]+、\s*", "", text)
    text = re.sub(r"^（[一二三四五六七八九十]+）\s*", "", text)
    return text.strip()


def heading_level(text: str, title_line: str) -> int:
    if text == title_line:
        return 1
    if re.match(r"^第[一二三四五六七八九十百千]+章", text):
        return 2
    m = re.match(r"^(\d+(?:\.\d+)+)", text)
    if m:
        segs = m.group(1).split(".")
        return len(segs) + 1
    return 2


def tokens(text: str) -> set[str]:
    parts = re.findall(r"[\u4e00-\u9fff]+|[A-Za-z0-9]+", text)
    out: set[str] = set()
    for part in parts:
        if _has_cjk(part):
            if len(part) == 1:
                out.add(part)
            else:
                for i in range(len(part) - 1):
                    out.add(part[i : i + 2])
        else:
            out.add(part.lower())
    return out


def score_heading(heading: str, paragraph: str) -> float:
    h_tokens = tokens(heading)
    if not h_tokens:
        return 0.0
    p_tokens = tokens(paragraph)
    if not p_tokens:
        return 0.0
    overlap = len(h_tokens & p_tokens)
    return overlap / ((len(p_tokens) ** 0.5) + 1.0)


@dataclass
class Paragraph:
    text: str
    source: str
    order: int
    token_cache: set[str] = field(default_factory=set)


def build_paragraphs(inputs: list[Path], segmented: list[Path], min_len: int) -> list[Paragraph]:
    collected: list[Paragraph] = []
    order = 0

    for path in inputs:
        suffix = path.suffix.lower()
        if suffix == ".docx":
            text = text_from_docx(path)
        elif suffix == ".pdf":
            text = text_from_pdf(path)
        else:
            raise ValueError(f"Unsupported file type: {path}")
        paras = clean_paragraphs(split_paragraphs(text), min_len=min_len)
        for p in paras:
            order += 1
            collected.append(Paragraph(text=p, source=path.name, order=order))

    for path in segmented:
        paras = clean_paragraphs(read_paragraphs_from_segmented(path), min_len=min_len)
        for p in paras:
            order += 1
            collected.append(Paragraph(text=p, source=path.name, order=order))

    for para in collected:
        para.token_cache = tokens(para.text)
    return collected


def match_paragraphs(
    heading: str,
    paragraphs: list[Paragraph],
    used: set[int],
    max_count: int,
    min_score: float,
    allow_reuse: bool,
    merge_adjacent: bool,
    merge_gap: int,
    merge_pool_multiplier: int,
) -> list[Paragraph]:
    h_tokens = tokens(heading)
    if not h_tokens:
        return []
    scored: list[tuple[float, int]] = []
    for para in paragraphs:
        if (not allow_reuse) and para.order in used:
            continue
        overlap = len(h_tokens & para.token_cache)
        if overlap == 0:
            continue
        score = overlap / ((len(para.token_cache) ** 0.5) + 1.0)
        if score >= min_score:
            scored.append((score, para.order))
    scored.sort(reverse=True)
    picked: list[Paragraph] = []
    pool_size = max_count if not merge_adjacent else max_count * max(1, merge_pool_multiplier)
    order_map = {p.order: p for p in paragraphs}
    for _, order in scored[:pool_size]:
        para = order_map.get(order)
        if not para:
            continue
        picked.append(para)
        if not allow_reuse:
            used.add(order)
    if not merge_adjacent:
        return picked[:max_count]

    merged: list[Paragraph] = []
    indexed = sorted([(p.order, p) for p in picked], key=lambda x: x[0])
    buffer_text = ""
    buffer_source = ""
    last_idx = None
    for idx, para in indexed:
        if buffer_text and (
            para.source != buffer_source or last_idx is None or idx - last_idx > merge_gap
        ):
            merged.append(Paragraph(text=buffer_text, source=buffer_source))
            buffer_text = ""
            buffer_source = ""
            last_idx = None
        if not buffer_text:
            buffer_text = para.text
            buffer_source = para.source
        else:
            buffer_text = _concat_text(buffer_text, para.text)
        last_idx = idx
        if len(merged) >= max_count:
            break
    if buffer_text and len(merged) < max_count:
        merged.append(Paragraph(text=buffer_text, source=buffer_source))
    return merged


def write_document(
    outline_lines: list[str],
    paragraphs: list[Paragraph],
    out_path: Path,
    max_per_heading: int,
    min_score: float,
    allow_reuse: bool,
    with_source: bool,
    merge_adjacent: bool,
    merge_gap: int,
    merge_pool_multiplier: int,
) -> None:
    title_line = outline_lines[0] if outline_lines else "文档"
    used: set[int] = set()

    with out_path.open("w", encoding="utf-8") as f:
        for line in outline_lines:
            level = heading_level(line, title_line)
            heading = normalize_heading(line) if level > 1 else line
            f.write(f"{line}\n")

            if level == 1:
                continue

            picked = match_paragraphs(
                heading=heading,
                paragraphs=paragraphs,
                used=used,
                max_count=max_per_heading,
                min_score=min_score,
                allow_reuse=allow_reuse,
                merge_adjacent=merge_adjacent,
                merge_gap=merge_gap,
                merge_pool_multiplier=merge_pool_multiplier,
            )
            if not picked:
                continue

            for para in picked:
                if with_source:
                    f.write(f"{para.text}（来源：{para.source}）\n")
                else:
                    f.write(f"{para.text}\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Recompose content from sources by outline")
    parser.add_argument("--outline", required=True, help="Outline text file")
    parser.add_argument("--inputs", nargs="*", default=[], help="Input docx/pdf files")
    parser.add_argument(
        "--paragraphs",
        nargs="*",
        default=[],
        help="Pre-segmented paragraphs files (*.paragraphs.txt)",
    )
    parser.add_argument("--out", default="outputs/recomposed.txt", help="Output text file")
    parser.add_argument("--max-per-heading", type=int, default=2, help="Max paragraphs per heading")
    parser.add_argument("--min-score", type=float, default=0.2, help="Minimum match score")
    parser.add_argument("--min-para-len", type=int, default=15, help="Minimum paragraph length")
    parser.add_argument("--merge-adjacent", action="store_true", help="Merge adjacent paragraphs")
    parser.add_argument("--merge-gap", type=int, default=1, help="Max index gap to merge")
    parser.add_argument(
        "--merge-pool-multiplier",
        type=int,
        default=2,
        help="Select more candidates before merging",
    )
    parser.add_argument("--allow-reuse", action="store_true", help="Allow reusing paragraphs")
    parser.add_argument("--with-source", action="store_true", help="Append source label")
    args = parser.parse_args()

    outline_path = Path(args.outline)
    outline_lines = [line.strip() for line in outline_path.read_text(encoding="utf-8").splitlines() if line.strip()]

    input_paths = [Path(p) for p in args.inputs]
    paragraph_paths = [Path(p) for p in args.paragraphs]

    paragraphs = build_paragraphs(input_paths, paragraph_paths, min_len=args.min_para_len)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    write_document(
        outline_lines=outline_lines,
        paragraphs=paragraphs,
        out_path=out_path,
        max_per_heading=args.max_per_heading,
        min_score=args.min_score,
        allow_reuse=args.allow_reuse,
        with_source=args.with_source,
        merge_adjacent=args.merge_adjacent,
        merge_gap=args.merge_gap,
        merge_pool_multiplier=args.merge_pool_multiplier,
    )
    print(f"Wrote recomposed document to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
