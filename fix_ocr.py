#!/usr/bin/env python3
"""
批量重新 OCR 失败的文件
"""

import os
import sys
from pathlib import Path
import logging

# 禁用 PaddleOCR 日志
logging.getLogger('ppocr').setLevel(logging.ERROR)

WORKSPACE = Path(__file__).parent
INPUT_DIR = WORKSPACE / "ragtest" / "input"

# 图片扩展名
IMAGE_EXTENSIONS = ['.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.tif', '.webp']


def find_failed_files():
    """查找 OCR 失败的文件"""
    failed = []
    
    for txt_file in INPUT_DIR.glob("*.txt"):
        try:
            content = txt_file.read_text(encoding='utf-8')
            # 检查是否 OCR 失败
            if "OCR 识别失败" in content or len(content.strip()) < 50:
                # 查找对应的原始图片
                stem = txt_file.stem
                for ext in IMAGE_EXTENSIONS:
                    # 在各种可能的位置查找原始文件
                    possible_paths = [
                        WORKSPACE / f"{stem}{ext}",
                        WORKSPACE / "uploads" / f"{stem}{ext}",
                    ]
                    for p in possible_paths:
                        if p.exists():
                            failed.append({
                                "txt": txt_file,
                                "original": p,
                                "reason": "OCR 失败" if "OCR 识别失败" in content else "内容过少"
                            })
                            break
        except:
            pass
    
    return failed


def re_ocr_file(image_path: Path, output_path: Path) -> bool:
    """重新 OCR 单个文件"""
    try:
        from paddleocr import PaddleOCR
        
        ocr = PaddleOCR(lang='ch')
        result = ocr.ocr(str(image_path))
        
        if result and result[0]:
            text = '\n'.join([line[1][0] for line in result[0]])
            output_path.write_text(text, encoding='utf-8')
            return True
        else:
            output_path.write_text(f"【图片文件】{image_path.name}\n\n图片内容无法识别或为空白图片。", encoding='utf-8')
            return False
    except Exception as e:
        output_path.write_text(f"【图片文件】{image_path.name}\n\nOCR 识别失败: {e}", encoding='utf-8')
        return False


def main():
    print("=== 批量重新 OCR 工具 ===\n")
    
    # 统计当前失败文件
    print("扫描 OCR 失败的文件...")
    
    failed_count = 0
    small_count = 0
    
    for txt_file in INPUT_DIR.glob("*.txt"):
        try:
            content = txt_file.read_text(encoding='utf-8')
            if "OCR 识别失败" in content:
                failed_count += 1
            elif len(content.strip()) < 100 and not content.startswith("【存档文件】"):
                small_count += 1
        except:
            pass
    
    print(f"  OCR 失败: {failed_count} 个")
    print(f"  内容过少: {small_count} 个")
    print()
    
    if failed_count == 0 and small_count == 0:
        print("✅ 没有需要重新处理的文件")
        return
    
    # 测试 OCR 是否工作
    print("测试 PaddleOCR...")
    try:
        from paddleocr import PaddleOCR
        ocr = PaddleOCR(lang='ch')
        print("✅ PaddleOCR 初始化成功\n")
    except Exception as e:
        print(f"❌ PaddleOCR 初始化失败: {e}")
        return
    
    # 显示失败文件示例
    print("失败文件示例:")
    count = 0
    for txt_file in INPUT_DIR.glob("*.txt"):
        if count >= 10:
            break
        try:
            content = txt_file.read_text(encoding='utf-8')
            if "OCR 识别失败" in content:
                print(f"  - {txt_file.name}")
                count += 1
        except:
            pass
    
    print(f"\n注意：原始图片文件需要存在才能重新 OCR")
    print("如果原始文件已删除，需要重新上传\n")


if __name__ == "__main__":
    main()
