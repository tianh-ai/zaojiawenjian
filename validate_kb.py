#!/usr/bin/env python3
"""
知识库验证工具
检验 OCR、文档解析、存档分类等各模块是否正确
"""

import os
import sys
from pathlib import Path
from collections import defaultdict
import json

WORKSPACE = Path(__file__).parent
INPUT_DIR = WORKSPACE / "ragtest" / "input"
OUTPUT_DIR = WORKSPACE / "ragtest" / "output"

# 存档关键词
ARCHIVE_KEYWORDS = [
    '身份证', '营业执照', '资质证书', '资格证', '执业证', '职称证',
    '安全生产许可证', '建造师证', '造价师证', '工程师证', '技术员证',
    '毕业证', '学位证', '培训证', '上岗证', '特种作业证',
    '人员证', '注册证', '登记证', '许可证', '从业资格',
    '财务报表', '财务报告', '资产负债表', '利润表', '现金流量表',
    '审计报告', '验资报告', '纳税证明', '完税证明', '银行流水',
    '截图', '企查查', '天眼查', '信用中国',
    '中标通知书', '业绩证明', '获奖证书', '专利证书',
    '照片', '签名', '头像',
]


def check_file_status(txt_file: Path) -> dict:
    """检查单个文件状态"""
    try:
        content = txt_file.read_text(encoding='utf-8')
        size = len(content)
        
        status = {
            "name": txt_file.stem,
            "size": size,
            "status": "unknown",
            "issues": []
        }
        
        # 检查 OCR 失败
        if "OCR 识别失败" in content:
            status["status"] = "ocr_failed"
            status["issues"].append("OCR 识别失败")
            return status
        
        # 检查存档文件
        if content.startswith("【存档文件】"):
            status["status"] = "archive"
            return status
        
        # 检查内容过少
        if size < 100:
            status["status"] = "too_small"
            status["issues"].append(f"内容过少 ({size} 字符)")
            return status
        
        # 检查空行过多
        lines = content.split('\n')
        non_empty_lines = [l for l in lines if l.strip()]
        if len(non_empty_lines) < len(lines) * 0.3:
            status["issues"].append("空行过多")
        
        # 检查乱码（简单检测）
        weird_chars = sum(1 for c in content if ord(c) > 0xFFFF or (ord(c) < 32 and c not in '\n\r\t'))
        if weird_chars > len(content) * 0.1:
            status["issues"].append("可能存在乱码")
        
        # 正常
        if not status["issues"]:
            status["status"] = "ok"
        else:
            status["status"] = "warning"
        
        return status
        
    except Exception as e:
        return {
            "name": txt_file.stem,
            "size": 0,
            "status": "error",
            "issues": [str(e)]
        }


def run_validation():
    """运行完整验证"""
    print("=" * 60)
    print("知识库验证工具")
    print("=" * 60)
    print()
    
    if not INPUT_DIR.exists():
        print("❌ 输入目录不存在")
        return
    
    # 统计
    stats = defaultdict(list)
    total = 0
    
    print("正在检查文件...")
    for txt_file in sorted(INPUT_DIR.glob("*.txt")):
        total += 1
        status = check_file_status(txt_file)
        stats[status["status"]].append(status)
    
    print(f"\n📊 检查完成，共 {total} 个文件\n")
    
    # 汇总报告
    print("=" * 60)
    print("验证结果汇总")
    print("=" * 60)
    
    status_labels = {
        "ok": ("✅ 正常", "green"),
        "archive": ("📁 存档文件", "blue"),
        "warning": ("⚠️ 有警告", "yellow"),
        "too_small": ("📄 内容过少", "orange"),
        "ocr_failed": ("❌ OCR失败", "red"),
        "error": ("💥 读取错误", "red"),
    }
    
    for status_key, (label, _) in status_labels.items():
        count = len(stats[status_key])
        pct = count / total * 100 if total > 0 else 0
        print(f"  {label}: {count} 个 ({pct:.1f}%)")
    
    # OCR 失败详情
    if stats["ocr_failed"]:
        print("\n" + "=" * 60)
        print("❌ OCR 失败文件清单 (需要重新上传)")
        print("=" * 60)
        
        # 分类
        categories = {
            "证件类": [],
            "照片/签名": [],
            "其他": []
        }
        
        for item in stats["ocr_failed"]:
            name = item["name"]
            if any(k in name for k in ['证', '执业', '资质', '许可']):
                categories["证件类"].append(name)
            elif any(k in name for k in ['照片', '签名', '头像']):
                categories["照片/签名"].append(name)
            else:
                categories["其他"].append(name)
        
        for cat, files in categories.items():
            if files:
                print(f"\n【{cat}】({len(files)} 个)")
                for f in sorted(files)[:20]:
                    print(f"  - {f}")
                if len(files) > 20:
                    print(f"  ... 还有 {len(files) - 20} 个")
    
    # 内容过少详情
    if stats["too_small"]:
        print("\n" + "=" * 60)
        print("📄 内容过少文件 (可能需要检查)")
        print("=" * 60)
        for item in stats["too_small"][:20]:
            print(f"  - {item['name']} ({item['size']} 字符)")
        if len(stats["too_small"]) > 20:
            print(f"  ... 还有 {len(stats['too_small']) - 20} 个")
    
    # 保存报告
    report = {
        "total": total,
        "summary": {k: len(v) for k, v in stats.items()},
        "ocr_failed": [s["name"] for s in stats["ocr_failed"]],
        "too_small": [s["name"] for s in stats["too_small"]],
    }
    
    report_file = WORKSPACE / "validation_report.json"
    report_file.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"\n📝 详细报告已保存到: {report_file}")
    
    return stats


def test_ocr():
    """测试 OCR 功能"""
    print("\n" + "=" * 60)
    print("测试 OCR 功能")
    print("=" * 60)
    
    try:
        from paddleocr import PaddleOCR
        import logging
        logging.getLogger('ppocr').setLevel(logging.ERROR)
        
        print("初始化 PaddleOCR...")
        ocr = PaddleOCR(lang='ch')
        print("✅ PaddleOCR 初始化成功")
        
        # 创建测试图片
        test_image = WORKSPACE / "test_ocr.png"
        if not test_image.exists():
            # 用 PIL 创建一个简单的测试图片
            try:
                from PIL import Image, ImageDraw, ImageFont
                img = Image.new('RGB', (200, 50), color='white')
                draw = ImageDraw.Draw(img)
                draw.text((10, 10), "测试文字 OCR", fill='black')
                img.save(test_image)
                print(f"✅ 创建测试图片: {test_image}")
            except:
                print("⚠️ 无法创建测试图片，跳过 OCR 测试")
                return False
        
        # 测试 OCR
        result = ocr.ocr(str(test_image))
        if result and result[0]:
            text = '\n'.join([line[1][0] for line in result[0]])
            print(f"✅ OCR 识别结果: {text}")
            return True
        else:
            print("⚠️ OCR 未识别到文字")
            return False
            
    except Exception as e:
        print(f"❌ OCR 测试失败: {e}")
        return False


def test_pdf_extraction():
    """测试 PDF 文本提取"""
    print("\n" + "=" * 60)
    print("测试 PDF 文本提取")
    print("=" * 60)
    
    try:
        import fitz
        print("✅ PyMuPDF (fitz) 可用")
        
        # 查找一个 PDF 文件测试
        pdf_files = list(WORKSPACE.glob("**/*.pdf"))[:1]
        if pdf_files:
            pdf_file = pdf_files[0]
            doc = fitz.open(pdf_file)
            text = ""
            for page in doc:
                text += page.get_text()
            doc.close()
            print(f"✅ PDF 提取测试: {pdf_file.name}")
            print(f"   提取了 {len(text)} 个字符")
            return True
        else:
            print("⚠️ 没有找到 PDF 文件进行测试")
            return True
            
    except Exception as e:
        print(f"❌ PDF 测试失败: {e}")
        return False


def test_docx_extraction():
    """测试 DOCX 文本提取"""
    print("\n" + "=" * 60)
    print("测试 DOCX 文本提取")
    print("=" * 60)
    
    try:
        from docx import Document
        print("✅ python-docx 可用")
        return True
    except Exception as e:
        print(f"❌ DOCX 测试失败: {e}")
        return False


def test_hybrid_search():
    """测试混合搜索"""
    print("\n" + "=" * 60)
    print("测试混合搜索")
    print("=" * 60)
    
    try:
        sys.path.insert(0, str(WORKSPACE))
        from hybrid_search import HybridSearchEngine
        
        engine = HybridSearchEngine(str(WORKSPACE / "ragtest"))
        print("✅ HybridSearchEngine 初始化成功")
        
        # 测试 FTS
        result = engine.fts_search("投标", limit=3)
        print(f"✅ FTS 搜索测试: 找到 {len(result)} 个结果")
        
        return True
    except Exception as e:
        print(f"❌ 混合搜索测试失败: {e}")
        return False


def main():
    """主函数"""
    import argparse
    parser = argparse.ArgumentParser(description="知识库验证工具")
    parser.add_argument("--all", action="store_true", help="运行所有测试")
    parser.add_argument("--ocr", action="store_true", help="测试 OCR")
    parser.add_argument("--search", action="store_true", help="测试搜索")
    parser.add_argument("--files", action="store_true", help="验证文件")
    args = parser.parse_args()
    
    if args.all or (not args.ocr and not args.search and not args.files):
        # 默认运行所有
        run_validation()
        test_pdf_extraction()
        test_docx_extraction()
        test_hybrid_search()
        # test_ocr()  # OCR 测试较慢，默认跳过
    else:
        if args.files:
            run_validation()
        if args.ocr:
            test_ocr()
        if args.search:
            test_hybrid_search()
    
    print("\n" + "=" * 60)
    print("验证完成")
    print("=" * 60)


if __name__ == "__main__":
    main()
