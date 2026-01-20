import os
import shutil
import subprocess
import tempfile
from pathlib import Path
import yaml

IMAGE_EXTENSIONS = ['.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.tif', '.webp']

ARCHIVE_ONLY_KEYWORDS = [
    '身份证', '营业执照', '资质证书', '资格证', '执业证', '职称证',
    '安全生产许可证', '建造师证', '造价师证', '工程师证', '技术员证',
    '毕业证', '学位证', '培训证', '上岗证', '特种作业证',
    '人员证', '注册证', '登记证', '许可证', '从业资格',
    '财务报表', '财务报告', '资产负债表', '利润表', '现金流量表',
    '审计报告', '验资报告', '纳税证明', '完税证明', '银行流水',
    '社保证明', '公积金', '缴费证明',
    '截图', '网页截图', '系统截图', '业绩截图', '中标截图',
    '信用截图', '企查查', '天眼查', '国家企业信用', '信用中国',
    '公示截图', '查询截图', '网站截图',
    '合同封面', '中标通知书', '业绩证明', '项目证明', '获奖证书',
    '荣誉证书', '专利证书', '软著证书', '检测报告封面',
]

OCR_ONLY_KEYWORDS = [
    "身份证", "营业执照", "资质证书", "资格证", "执业证", "职称证",
    "安全生产许可证", "建造师证", "造价师证", "工程师证", "技术员证",
    "毕业证", "学位证", "培训证", "上岗证", "特种作业证",
]

WORKSPACE = Path(__file__).resolve().parent
KB_ROOT = Path(os.environ.get("KB_ROOT", "/Volumes/SSD/知识库"))
RULES_FILE = KB_ROOT / "rules.yaml"
MARKER_BIN = WORKSPACE / ".venv_marker" / "bin" / "marker_single"


def _default_rules():
    return {
        "archive_only_keywords": ARCHIVE_ONLY_KEYWORDS,
        "ocr_only_keywords": OCR_ONLY_KEYWORDS,
        "image_policy": "archive",
        "pdf_scanned_policy": "archive",
    }


def set_kb_root(path):
    global KB_ROOT, RULES_FILE
    KB_ROOT = Path(path)
    RULES_FILE = KB_ROOT / "rules.yaml"


def load_rules():
    defaults = _default_rules()
    rules = {}
    if RULES_FILE.exists():
        try:
            rules = yaml.safe_load(RULES_FILE.read_text(encoding="utf-8")) or {}
        except Exception:
            rules = {}
    changed = False
    for key, value in defaults.items():
        if key not in rules:
            rules[key] = value
            changed = True
    if changed:
        save_rules(rules)
    return rules


def save_rules(rules):
    RULES_FILE.parent.mkdir(parents=True, exist_ok=True)
    RULES_FILE.write_text(
        yaml.safe_dump(rules, allow_unicode=True, default_flow_style=False),
        encoding="utf-8",
    )


def is_archive_only_file(file_path):
    rules = load_rules()
    path = Path(file_path)
    if path.suffix.lower() in IMAGE_EXTENSIONS and rules.get("image_policy", "archive") == "archive":
        return True
    filename = path.stem.lower()
    for keyword in rules.get("archive_only_keywords", []):
        if keyword in filename:
            return True
    return False


def should_ocr_for_image(file_path):
    rules = load_rules()
    filename = Path(file_path).stem.lower()
    return any(keyword in filename for keyword in rules.get("ocr_only_keywords", []))


def create_archive_summary(file_path):
    rules = load_rules()
    file_path = Path(file_path)
    filename = file_path.stem

    file_type = "文件"
    if file_path.suffix.lower() in IMAGE_EXTENSIONS:
        file_type = "图片"
    for keyword in rules.get("archive_only_keywords", []):
        if keyword in filename:
            file_type = keyword
            break

    year_match = __import__("re").search(r'(20\d{2})', filename)
    year_info = f"({year_match.group(1)}年)" if year_match else ""

    summary = f"""【存档文件】{filename}

文件类型：{file_type}
文件名称：{filename}{year_info}
原始文件：{file_path.name}
文件格式：{file_path.suffix.upper()}
存档说明：此文件为{file_type}类文件，已完整存档。内容无需解析，调用时直接引用原文件即可。

---
备注：如需查看完整内容，请打开原始文件：{file_path}
"""
    return summary


def _convert_pdf_with_marker(file_path):
    if not MARKER_BIN.exists():
        return None
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            cmd = [
                str(MARKER_BIN),
                str(file_path),
                "--output_format",
                "markdown",
                "--output_dir",
                tmpdir,
                "--disable_image_extraction",
                "--disable_tqdm",
            ]
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=1800,
            )
            if result.returncode != 0:
                return None
            base = Path(file_path).stem
            md_path = Path(tmpdir) / base / f"{base}.md"
            if not md_path.exists():
                return None
            return md_path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return None


def convert_file_to_txt(file_path, output_dir, force_ocr=False):
    file_path = Path(file_path)
    output_dir = Path(output_dir)

    if not force_ocr and is_archive_only_file(file_path):
        if file_path.suffix.lower() in IMAGE_EXTENSIONS and should_ocr_for_image(file_path):
            pass
        else:
            summary = create_archive_summary(file_path)
            txt_path = output_dir / (file_path.stem + '.txt')
            txt_path.parent.mkdir(parents=True, exist_ok=True)
            txt_path.write_text(summary, encoding='utf-8')
            return txt_path

    if file_path.suffix.lower() == '.txt':
        output_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy(file_path, output_dir / file_path.name)
        return output_dir / file_path.name

    if file_path.suffix.lower() == '.pdf':
        text = ""
        try:
            import fitz
            doc = fitz.open(file_path)
            for page in doc:
                text += page.get_text()
            doc.close()
        except Exception:
            import subprocess
            txt_path = output_dir / (file_path.stem + '.txt')
            result = subprocess.run(
                ["pdftotext", "-layout", str(file_path), str(txt_path)],
                capture_output=True,
                text=True
            )
            if result.returncode == 0 and txt_path.exists():
                return txt_path

        if len(text.strip()) < 100:
            rules = load_rules()
            if rules.get("pdf_scanned_policy", "archive") == "archive" and not should_ocr_for_image(file_path):
                summary = create_archive_summary(file_path)
                txt_path = output_dir / (file_path.stem + '.txt')
                txt_path.write_text(summary, encoding='utf-8')
                return txt_path
            if should_ocr_for_image(file_path):
                pdf_backend = os.environ.get("OCR_PDF_BACKEND", "auto").lower()
                marker_text = None
                if pdf_backend in {"auto", "marker"}:
                    marker_text = _convert_pdf_with_marker(file_path)
                if marker_text:
                    text = marker_text
                elif pdf_backend in {"auto", "paddle"}:
                    try:
                        from pdf2image import convert_from_path
                        from paddleocr import PaddleOCR
                        import logging
                        logging.getLogger('ppocr').setLevel(logging.ERROR)

                        ocr = PaddleOCR(lang='ch')
                        images = convert_from_path(str(file_path), dpi=200)

                        ocr_text = []
                        for i, img in enumerate(images):
                            with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp:
                                img.save(tmp.name, 'PNG')
                                result = ocr.ocr(tmp.name)
                                if result and result[0]:
                                    page_text = '\n'.join([line[1][0] for line in result[0]])
                                    ocr_text.append(f"--- 第 {i+1} 页 ---\n{page_text}")
                                Path(tmp.name).unlink()

                        if ocr_text:
                            text = '\n\n'.join(ocr_text)
                    except Exception:
                        pass
            else:
                summary = create_archive_summary(file_path)
                txt_path = output_dir / (file_path.stem + '.txt')
                txt_path.write_text(summary, encoding='utf-8')
                return txt_path

        txt_path = output_dir / (file_path.stem + '.txt')
        txt_path.write_text(text, encoding='utf-8')
        return txt_path

    if file_path.suffix.lower() in ['.docx', '.doc']:
        try:
            from docx import Document
            doc = Document(file_path)
            text = '\n'.join([p.text for p in doc.paragraphs])
        except Exception:
            import subprocess
            result = subprocess.run(
                ["textutil", "-convert", "txt", "-stdout", str(file_path)],
                capture_output=True,
                text=True
            )
            text = result.stdout if result.returncode == 0 else ""

        txt_path = output_dir / (file_path.stem + '.txt')
        txt_path.write_text(text, encoding='utf-8')
        return txt_path

    if file_path.suffix.lower() in IMAGE_EXTENSIONS:
        if not should_ocr_for_image(file_path):
            summary = create_archive_summary(file_path)
            txt_path = output_dir / (file_path.stem + '.txt')
            txt_path.write_text(summary, encoding='utf-8')
            return txt_path
        try:
            from paddleocr import PaddleOCR
            import logging
            logging.getLogger('ppocr').setLevel(logging.ERROR)
            ocr = PaddleOCR(lang='ch')
            result = ocr.ocr(str(file_path))
            if result and result[0]:
                text = '\n'.join([line[1][0] for line in result[0]])
            else:
                text = f"【图片文件】{file_path.name}\n\n图片内容无法识别或为空白图片。"
            txt_path = output_dir / (file_path.stem + '.txt')
            txt_path.write_text(text, encoding='utf-8')
            return txt_path
        except Exception as e:
            txt_path = output_dir / (file_path.stem + '.txt')
            txt_path.write_text(f"【图片文件】{file_path.name}\n\nOCR 识别失败: {e}", encoding='utf-8')
            return txt_path

    return None


def scan_directory(dir_path, extensions=None):
    if extensions is None:
        extensions = ['.txt', '.pdf', '.docx', '.doc'] + IMAGE_EXTENSIONS
    dir_path = Path(dir_path)
    files = []
    if dir_path.exists():
        for ext in extensions:
            files.extend(dir_path.glob(f'**/*{ext}'))
            files.extend(dir_path.glob(f'**/*{ext.upper()}'))
    return list(set(files))


def get_existing_files(input_dir):
    existing = set()
    if Path(input_dir).exists():
        for f in Path(input_dir).glob("*.txt"):
            existing.add(f.stem)
    return existing


def filter_duplicate_files(files, existing_files=None, input_dir=None):
    if existing_files is None:
        existing_files = get_existing_files(input_dir)
    new_files = []
    duplicate_files = []
    for f in files:
        file_stem = Path(f).stem
        if file_stem in existing_files:
            duplicate_files.append(f)
        else:
            new_files.append(f)
    return new_files, duplicate_files


def get_subdirectories(path):
    path = Path(path)
    dirs = []
    if path.exists() and path.is_dir():
        try:
            for item in sorted(path.iterdir()):
                if item.is_dir() and not item.name.startswith('.'):
                    dirs.append(item)
        except PermissionError:
            pass
    return dirs
