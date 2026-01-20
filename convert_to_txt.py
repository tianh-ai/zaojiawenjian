#!/usr/bin/env python3
"""将 Word 和 PDF 文件转换为文本文件，供 GraphRAG 使用"""

import os
from pathlib import Path

# 转换 Word 文档
def convert_docx(docx_path, output_path):
    from docx import Document
    doc = Document(docx_path)
    text_parts = []
    for para in doc.paragraphs:
        if para.text.strip():
            text_parts.append(para.text)
    
    # 也提取表格中的文本
    for table in doc.tables:
        for row in table.rows:
            row_text = []
            for cell in row.cells:
                if cell.text.strip():
                    row_text.append(cell.text.strip())
            if row_text:
                text_parts.append(" | ".join(row_text))
    
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n\n'.join(text_parts))
    print(f"✓ 已转换: {docx_path} -> {output_path}")

# 转换 PDF 文档
def convert_pdf(pdf_path, output_path):
    import fitz  # PyMuPDF
    doc = fitz.open(pdf_path)
    text_parts = []
    for page_num, page in enumerate(doc):
        text = page.get_text()
        if text.strip():
            text_parts.append(f"--- 第 {page_num + 1} 页 ---\n{text}")
    doc.close()
    
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n\n'.join(text_parts))
    print(f"✓ 已转换: {pdf_path} -> {output_path}")

# 主程序
if __name__ == "__main__":
    base_dir = Path("/Users/tianmac/vscode/造价投标文件生成")
    output_dir = base_dir / "ragtest" / "input"
    
    # 转换 Word 文件
    docx_file = base_dir / "工作方案.docx"
    if docx_file.exists():
        convert_docx(docx_file, output_dir / "工作方案.txt")
    
    # 转换 PDF 文件
    pdf_file = base_dir / "全过程工程造价咨询投标方案978_20260112124457.pdf"
    if pdf_file.exists():
        convert_pdf(pdf_file, output_dir / "全过程工程造价咨询投标方案.txt")
    
    print(f"\n转换完成！文件已保存到: {output_dir}")
    print("可以查看目录内容:")
    for f in output_dir.iterdir():
        print(f"  - {f.name}")
