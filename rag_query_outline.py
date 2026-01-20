#!/usr/bin/env python3
import argparse
import re
import subprocess
from pathlib import Path


def slugify(text: str, max_len: int = 60) -> str:
    cleaned = re.sub(r"[\\s/\\\\:]+", "_", text.strip())
    cleaned = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9_\\-\\.]+", "", cleaned)
    return cleaned[:max_len] or "item"


def run_query(
    python_bin: str,
    root: Path,
    method: str,
    query: str,
    response_type: str,
    verbose: bool,
) -> str:
    cmd = [
        python_bin,
        "-m",
        "graphrag",
        "query",
        "--root",
        str(root),
        "--method",
        method,
        "--query",
        query,
        "--response-type",
        response_type,
    ]
    if verbose:
        cmd.append("--verbose")
    result = subprocess.run(cmd, check=True, capture_output=True, text=True)
    return result.stdout.strip()


def main() -> int:
    parser = argparse.ArgumentParser(description="Query GraphRAG by outline headings")
    parser.add_argument("--outline", required=True, help="Outline text file")
    parser.add_argument("--root", default="ragtest", help="GraphRAG project root")
    parser.add_argument("--method", default="local", choices=["local", "global", "drift", "basic"])
    parser.add_argument("--out-dir", default="ragtest/query_outputs", help="Output directory")
    parser.add_argument(
        "--response-type",
        default=(
            "Return verbatim excerpts only. No paraphrase, no summaries, no headings, no numbering."
        ),
        help="GraphRAG response-type hint",
    )
    parser.add_argument("--python-bin", default=".venv312/bin/python", help="Python executable")
    parser.add_argument("--skip-first", action="store_true", help="Skip the first outline line")
    parser.add_argument("--start", type=int, default=1, help="Start index (1-based)")
    parser.add_argument("--end", type=int, default=0, help="End index (inclusive, 0=all)")
    parser.add_argument("--only-missing", action="store_true", help="Skip existing outputs")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing outputs")
    parser.add_argument("--verbose", action="store_true", help="Verbose GraphRAG logging")
    args = parser.parse_args()

    outline_path = Path(args.outline)
    root_path = Path(args.root)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    lines = [line.strip() for line in outline_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if args.skip_first and lines:
        lines = lines[1:]

    combined_path = out_dir / "paragraphs.txt"
    combined_path.write_text("", encoding="utf-8")

    total = len(lines)
    start = max(1, args.start)
    end = args.end if args.end > 0 else total
    end = min(end, total)

    for idx, line in enumerate(lines, 1):
        if idx < start or idx > end:
            continue
        slug = slugify(line)
        out_path = out_dir / f"{idx:03d}_{slug}.txt"
        if args.only_missing and out_path.exists() and not args.overwrite:
            continue
        try:
            output = run_query(
                python_bin=args.python_bin,
                root=root_path,
                method=args.method,
                query=line,
                response_type=args.response_type,
                verbose=args.verbose,
            )
        except subprocess.CalledProcessError as exc:
            output = f"NO_RELEVANT_EXCERPT (query failed: {exc})"

        out_path.write_text(output, encoding="utf-8")
        with combined_path.open("a", encoding="utf-8") as f:
            if output.strip() != "NO_RELEVANT_EXCERPT":
                f.write(output)
                f.write("\n\n")

    print(f"Wrote outputs to {out_dir}")
    print(f"Combined paragraphs file: {combined_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
