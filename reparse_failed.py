#!/usr/bin/env python3
"""
自动重新解析 OCR 失败的文件
1. 在指定目录查找原始图片
2. 自动匹配并重新 OCR
"""

import os
import sys
import json
import logging
from pathlib import Path
from difflib import SequenceMatcher

# 禁用日志
logging.getLogger('ppocr').setLevel(logging.ERROR)
os.environ['GLOG_minloglevel'] = '3'

WORKSPACE = Path(__file__).parent
INPUT_DIR = WORKSPACE / "ragtest" / "input"
IMAGE_EXTENSIONS = ['.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.tif', '.webp', '.JPG', '.JPEG', '.PNG']


def get_failed_files() -> list:
    """获取 OCR 失败的文件列表"""
    failed = []
    for txt_file in INPUT_DIR.glob("*.txt"):
        try:
            content = txt_file.read_text(encoding='utf-8')
            if "OCR 识别失败" in content:
                failed.append(txt_file.stem)
        except:
            pass
    return failed


def find_matching_images(search_dirs: list, failed_names: list) -> dict:
    """
    在指定目录查找匹配的原始图片
    
    Args:
        search_dirs: 要搜索的目录列表
        failed_names: 失败文件名列表（不含扩展名）
    
    Returns:
        dict: {失败文件名: 匹配的图片路径}
    """
    matches = {}
    all_images = []
    
    # 收集所有图片
    for search_dir in search_dirs:
        search_path = Path(search_dir)
        if not search_path.exists():
            print(f"⚠️ 目录不存在: {search_dir}")
            continue
        
        for ext in IMAGE_EXTENSIONS:
            all_images.extend(search_path.rglob(f"*{ext}"))
    
    print(f"📷 找到 {len(all_images)} 个图片文件")
    
    # 匹配
    for failed_name in failed_names:
        failed_name_lower = failed_name.lower()
        
        for img_path in all_images:
            img_name = img_path.stem.lower()
            
            # 精确匹配
            if img_name == failed_name_lower:
                matches[failed_name] = img_path
                break
            
            # 模糊匹配（相似度 > 0.8）
            ratio = SequenceMatcher(None, img_name, failed_name_lower).ratio()
            if ratio > 0.8:
                matches[failed_name] = img_path
                break
    
    return matches


def ocr_image(image_path: Path) -> str:
    """对图片进行 OCR"""
    try:
        from paddleocr import PaddleOCR
        
        ocr = PaddleOCR(lang='ch')
        result = ocr.ocr(str(image_path))
        
        if result and result[0]:
            text = '\n'.join([line[1][0] for line in result[0]])
            return text
        else:
            return ""
    except Exception as e:
        return f"OCR 错误: {e}"


def reprocess_files(matches: dict, dry_run: bool = False) -> dict:
    """
    重新处理匹配到的文件
    
    Args:
        matches: {失败文件名: 图片路径}
        dry_run: 是否只预览不执行
    
    Returns:
        dict: 处理结果统计
    """
    results = {"success": 0, "failed": 0, "skipped": 0}
    
    if not matches:
        print("没有找到匹配的文件")
        return results
    
    print(f"\n准备处理 {len(matches)} 个文件...")
    
    if dry_run:
        print("\n[预览模式] 以下文件将被重新处理:")
        for name, img_path in matches.items():
            print(f"  {name} <- {img_path}")
        return results
    
    # 初始化 OCR（只初始化一次）
    print("\n初始化 PaddleOCR...")
    try:
        from paddleocr import PaddleOCR
        ocr = PaddleOCR(lang='ch')
    except Exception as e:
        print(f"❌ 初始化 OCR 失败: {e}")
        return results
    
    print("\n开始处理...")
    for i, (name, img_path) in enumerate(matches.items(), 1):
        print(f"  [{i}/{len(matches)}] {name}...", end=" ", flush=True)
        
        try:
            # OCR
            result = ocr.ocr(str(img_path))
            
            if result and result[0]:
                text = '\n'.join([line[1][0] for line in result[0]])
                
                # 保存
                txt_path = INPUT_DIR / f"{name}.txt"
                txt_path.write_text(text, encoding='utf-8')
                
                print(f"✅ ({len(text)} 字符)")
                results["success"] += 1
            else:
                # 没有识别到文字，创建存档记录
                txt_path = INPUT_DIR / f"{name}.txt"
                txt_path.write_text(f"【存档文件】{name}\n\n文件类型：图片\n原始文件：{img_path.name}\n说明：图片内容为空或无法识别，已作为存档保存。", encoding='utf-8')
                print("📁 (存档)")
                results["skipped"] += 1
                
        except Exception as e:
            print(f"❌ ({e})")
            results["failed"] += 1
    
    return results


def main():
    print("=" * 60)
    print("自动重新解析 OCR 失败的文件")
    print("=" * 60)
    
    # 获取失败文件
    failed = get_failed_files()
    print(f"\n📋 发现 {len(failed)} 个 OCR 失败的文件")
    
    if not failed:
        print("✅ 没有需要重新处理的文件")
        return
    
    # 获取搜索目录
    print("\n请输入原始图片所在目录（可输入多个，用逗号分隔）:")
    print("例如: /Users/tianmac/Downloads, /Users/tianmac/Desktop")
    print("或直接拖拽文件夹到这里")
    
    search_input = input("\n> ").strip()
    
    if not search_input:
        print("未输入目录，退出")
        return
    
    # 解析目录
    search_dirs = [d.strip().strip("'\"") for d in search_input.split(",")]
    
    # 查找匹配
    print("\n🔍 正在查找匹配的原始文件...")
    matches = find_matching_images(search_dirs, failed)
    
    print(f"\n📊 匹配结果:")
    print(f"   - 找到匹配: {len(matches)} 个")
    print(f"   - 未找到: {len(failed) - len(matches)} 个")
    
    if not matches:
        print("\n❌ 没有找到任何匹配的原始文件")
        print("请确认原始图片文件名与知识库中的文件名相似")
        return
    
    # 显示匹配预览
    print("\n匹配预览（前10个）:")
    for i, (name, path) in enumerate(list(matches.items())[:10]):
        print(f"  {name} <- {path.name}")
    if len(matches) > 10:
        print(f"  ... 还有 {len(matches) - 10} 个")
    
    # 确认执行
    print("\n是否开始重新处理？")
    print("  1. 执行处理")
    print("  2. 预览模式（不实际执行）")
    print("  3. 取消")
    
    choice = input("\n请选择 [1/2/3]: ").strip()
    
    if choice == "1":
        results = reprocess_files(matches, dry_run=False)
        print(f"\n✅ 处理完成:")
        print(f"   - 成功: {results['success']}")
        print(f"   - 存档: {results['skipped']}")
        print(f"   - 失败: {results['failed']}")
    elif choice == "2":
        reprocess_files(matches, dry_run=True)
    else:
        print("已取消")


if __name__ == "__main__":
    main()
