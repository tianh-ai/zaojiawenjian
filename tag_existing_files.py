#!/usr/bin/env python3
import argparse
from pathlib import Path

CATEGORY_KEYWORDS = {
    "招标文件": ["招标", "招标文件", "采购文件", "磋商", "竞争性", "询价"],
    "投标文件": ["投标", "投标文件", "响应文件", "投标书", "报价"],
    "合同文件": ["合同", "协议", "补充协议", "条款"],
    "资料文件": ["资料", "说明", "附件", "清单", "模板"],
    "财务": ["财务", "审计", "报表", "发票", "税", "账", "预算"],
    "法律": ["法律", "法规", "合规", "司法", "判例", "条例"],
    "规范": ["规范", "标准", "规程", "办法", "指南"],
    "图纸": ["图纸", "设计", "cad", "dwg", "施工图"],
    "公司管理": ["管理", "制度", "流程", "组织", "岗位", "手册"],
}


def suggest_category(name: str) -> str | None:
    scores = {cat: 0 for cat in CATEGORY_KEYWORDS}
    for cat, keywords in CATEGORY_KEYWORDS.items():
        for kw in keywords:
            if kw in name:
                scores[cat] += 1
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else None


def apply_category_tag(txt_path: Path, category: str, force: bool) -> bool:
    try:
        content = txt_path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return False
    if content.startswith("【分类】"):
        if not force:
            return False
        content = "\n".join(content.splitlines()[1:])
    tagged = f"【分类】{category}\n{content}"
    try:
        txt_path.write_text(tagged, encoding="utf-8")
        return True
    except Exception:
        return False


def iter_txt_files(paths: list[Path]) -> list[Path]:
    files = []
    for base in paths:
        if base.is_file() and base.suffix.lower() == ".txt":
            files.append(base)
        elif base.is_dir():
            files.extend([p for p in base.rglob("*.txt") if p.is_file()])
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description="Batch tag existing txt files with category headers.")
    parser.add_argument("--dir", action="append", dest="dirs", default=[], help="Directory to scan (repeatable)")
    parser.add_argument("--category", default=None, help="Force all files to this category")
    parser.add_argument("--dry-run", action="store_true", help="Show actions without writing")
    parser.add_argument("--force", action="store_true", help="Overwrite existing category tags")
    args = parser.parse_args()

    default_dirs = [
        Path("/Volumes/SSD/知识库/input"),
        Path("/Volumes/SSD/知识库/input_source"),
    ]
    dirs = [Path(d) for d in args.dirs] if args.dirs else default_dirs
    files = iter_txt_files(dirs)

    tagged = 0
    skipped = 0
    no_match = 0
    failed = 0

    for txt_path in files:
        category = args.category or suggest_category(txt_path.stem)
        if not category:
            no_match += 1
            continue
        if args.dry_run:
            tagged += 1
            continue
        ok = apply_category_tag(txt_path, category, args.force)
        if ok:
            tagged += 1
        else:
            skipped += 1

    total = len(files)
    print(f"scanned: {total}")
    print(f"tagged: {tagged}")
    print(f"skipped: {skipped}")
    print(f"no_match: {no_match}")
    print(f"failed: {failed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
