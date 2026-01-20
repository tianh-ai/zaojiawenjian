"""
投标文件导出模块
将生成的内容导出为 Word 或 PDF 文件
"""

from docx import Document
from docx.shared import Pt, Inches, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml.ns import qn
import os
import re
from datetime import datetime

OUTPUT_DIR = "/Users/tianmac/vscode/造价投标文件生成/生成输出"


def create_document_with_styles():
    """创建带有预定义样式的 Word 文档"""
    doc = Document()
    
    # 设置默认字体为宋体
    doc.styles['Normal'].font.name = '宋体'
    doc.styles['Normal']._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
    doc.styles['Normal'].font.size = Pt(12)
    
    # 创建标题样式
    styles = {
        '章标题': {'font_size': 22, 'bold': True, 'space_before': 24, 'space_after': 12},
        '节标题': {'font_size': 16, 'bold': True, 'space_before': 18, 'space_after': 6},
        '小节标题': {'font_size': 14, 'bold': True, 'space_before': 12, 'space_after': 6},
        '一级标题': {'font_size': 14, 'bold': True, 'space_before': 12, 'space_after': 6},
        '二级标题': {'font_size': 12, 'bold': True, 'space_before': 6, 'space_after': 3},
    }
    
    for style_name, props in styles.items():
        try:
            style = doc.styles.add_style(style_name, WD_STYLE_TYPE.PARAGRAPH)
            style.font.name = '黑体'
            style._element.rPr.rFonts.set(qn('w:eastAsia'), '黑体')
            style.font.size = Pt(props['font_size'])
            style.font.bold = props['bold']
            style.paragraph_format.space_before = Pt(props['space_before'])
            style.paragraph_format.space_after = Pt(props['space_after'])
        except:
            pass  # 样式已存在
    
    return doc


def parse_content(text):
    """解析文本内容，识别标题层级"""
    lines = text.split('\n')
    parsed = []
    
    for line in lines:
        line = line.strip()
        if not line:
            continue
        
        # 识别标题层级
        if re.match(r'^第[一二三四五六七八九十]+章', line):
            parsed.append(('章标题', line))
        elif re.match(r'^第[一二三四五六七八九十]+节', line):
            parsed.append(('节标题', line))
        elif re.match(r'^\d+\.\d+\.\d+', line):
            parsed.append(('小节标题', line))
        elif re.match(r'^\d+\.\d+\s', line):
            parsed.append(('节标题', line))
        elif re.match(r'^[一二三四五六七八九十]+、', line):
            parsed.append(('一级标题', line))
        elif re.match(r'^（[一二三四五六七八九十]+）', line):
            parsed.append(('二级标题', line))
        elif re.match(r'^\d+[、.]\s*\S', line):
            parsed.append(('正文', line))
        else:
            parsed.append(('正文', line))
    
    return parsed


def export_to_word(content, filename, title=None):
    """
    将内容导出为 Word 文档
    
    Args:
        content: 文本内容
        filename: 输出文件名（不含路径）
        title: 文档标题（可选）
    
    Returns:
        导出文件的完整路径
    """
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    doc = create_document_with_styles()
    
    # 添加文档标题
    if title:
        title_para = doc.add_paragraph(title)
        title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        title_run = title_para.runs[0]
        title_run.font.size = Pt(26)
        title_run.font.bold = True
        title_run.font.name = '黑体'
        title_run._element.rPr.rFonts.set(qn('w:eastAsia'), '黑体')
    
    # 解析并添加内容
    parsed = parse_content(content)
    
    for para_type, text in parsed:
        if para_type == '正文':
            para = doc.add_paragraph(text)
            para.paragraph_format.first_line_indent = Cm(0.74)  # 首行缩进2字符
            para.paragraph_format.line_spacing = 1.5  # 1.5倍行距
        else:
            try:
                para = doc.add_paragraph(text, style=para_type)
            except:
                para = doc.add_paragraph(text)
                para.runs[0].font.bold = True
    
    # 保存文档
    filepath = os.path.join(OUTPUT_DIR, filename)
    if not filepath.endswith('.docx'):
        filepath += '.docx'
    
    doc.save(filepath)
    print(f"✓ Word 文档已保存: {filepath}")
    
    return filepath


def export_chapter_to_word(chapter_name, content):
    """
    将单个章节导出为 Word 文档
    
    Args:
        chapter_name: 章节名称，如 "第一章 综合服务方案"
        content: 章节内容
    
    Returns:
        导出文件的完整路径
    """
    # 生成文件名
    safe_name = re.sub(r'[\\/:*?"<>|]', '_', chapter_name)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    filename = f"{safe_name}_{timestamp}.docx"
    
    return export_to_word(content, filename, title=chapter_name)


def merge_word_documents(input_files, output_filename):
    """
    合并多个 Word 文档为一个
    
    Args:
        input_files: 输入文件路径列表
        output_filename: 输出文件名
    
    Returns:
        合并后文件的完整路径
    """
    from docx import Document
    
    merged_doc = Document()
    
    for i, filepath in enumerate(input_files):
        if not os.path.exists(filepath):
            print(f"⚠ 文件不存在: {filepath}")
            continue
        
        doc = Document(filepath)
        
        # 添加分页符（除第一个文件外）
        if i > 0:
            merged_doc.add_page_break()
        
        # 复制内容
        for element in doc.element.body:
            merged_doc.element.body.append(element)
    
    output_path = os.path.join(OUTPUT_DIR, output_filename)
    if not output_path.endswith('.docx'):
        output_path += '.docx'
    
    merged_doc.save(output_path)
    print(f"✓ 合并文档已保存: {output_path}")
    
    return output_path


def get_word_count(filepath):
    """获取 Word 文档的字数统计"""
    doc = Document(filepath)
    text = '\n'.join([para.text for para in doc.paragraphs])
    # 统计中文字符和英文单词
    chinese_chars = len(re.findall(r'[\u4e00-\u9fff]', text))
    english_words = len(re.findall(r'[a-zA-Z]+', text))
    return chinese_chars + english_words


def export_to_pdf(content, filename, title=None):
    """
    将内容导出为 PDF 文档
    
    Args:
        content: 文本内容
        filename: 输出文件名（不含路径）
        title: 文档标题（可选）
    
    Returns:
        导出文件的完整路径
    """
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.units import cm
    
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    filepath = os.path.join(OUTPUT_DIR, filename)
    if not filepath.endswith('.pdf'):
        filepath += '.pdf'
    
    # 注册中文字体
    try:
        # macOS 系统字体路径
        pdfmetrics.registerFont(TTFont('Songti', '/System/Library/Fonts/Supplemental/Songti.ttc', subfontIndex=0))
        pdfmetrics.registerFont(TTFont('STHeiti', '/System/Library/Fonts/STHeiti Light.ttc', subfontIndex=0))
        font_name = 'Songti'
        title_font = 'STHeiti'
    except Exception as e:
        # 使用默认字体
        font_name = 'Helvetica'
        title_font = 'Helvetica-Bold'
        print(f"⚠ 未找到中文字体，使用默认字体: {e}")
    
    c = canvas.Canvas(filepath, pagesize=A4)
    width, height = A4
    
    # 设置页面边距
    margin_left = 2.5 * cm
    margin_right = 2 * cm
    margin_top = 2.5 * cm
    margin_bottom = 2.5 * cm
    
    # 可用宽度和起始位置
    usable_width = width - margin_left - margin_right
    y_position = height - margin_top
    
    # 添加标题
    if title:
        c.setFont(title_font, 22)
        title_width = c.stringWidth(title, title_font, 22)
        c.drawString((width - title_width) / 2, y_position, title)
        y_position -= 40
    
    # 解析内容
    parsed = parse_content(content)
    
    for para_type, text in parsed:
        # 根据类型设置字体大小
        if para_type == '章标题':
            c.setFont(title_font, 18)
            y_position -= 20
        elif para_type == '节标题':
            c.setFont(title_font, 14)
            y_position -= 15
        elif para_type == '小节标题':
            c.setFont(title_font, 12)
            y_position -= 10
        elif para_type in ('一级标题', '二级标题'):
            c.setFont(title_font, 12)
            y_position -= 8
        else:
            c.setFont(font_name, 11)
        
        # 检查是否需要换页
        if y_position < margin_bottom + 20:
            c.showPage()
            y_position = height - margin_top
            c.setFont(font_name, 11)
        
        # 简单的文本换行处理
        max_chars = int(usable_width / 11)  # 估算每行字符数
        lines = []
        while len(text) > max_chars:
            lines.append(text[:max_chars])
            text = text[max_chars:]
        lines.append(text)
        
        for line in lines:
            c.drawString(margin_left, y_position, line)
            y_position -= 18
            
            if y_position < margin_bottom:
                c.showPage()
                y_position = height - margin_top
                c.setFont(font_name, 11)
    
    c.save()
    print(f"✓ PDF 文档已保存: {filepath}")
    
    return filepath


def export_chapter_to_pdf(chapter_name, content):
    """
    将单个章节导出为 PDF 文档
    
    Args:
        chapter_name: 章节名称
        content: 章节内容
    
    Returns:
        导出文件的完整路径
    """
    safe_name = re.sub(r'[\\/:*?"<>|]', '_', chapter_name)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    filename = f"{safe_name}_{timestamp}.pdf"
    
    return export_to_pdf(content, filename, title=chapter_name)


# 测试函数
def test_export():
    """测试导出功能"""
    test_content = """第一章 综合服务方案

1.1 对项目的深度理解

一、项目背景分析

（一）建设单位管理模式
建设单位作为项目投资主体，在项目实施过程中承担着重要的管理职责。造价咨询服务需要深入理解建设单位的管理模式和核心诉求。

（二）核心诉求把握
1、投资控制诉求
建设单位对项目投资控制有着明确的目标要求，需要将项目总投资控制在批准的概算范围内。
2、质量管理诉求
造价咨询成果需要满足财政评审和审计监督要求，确保成果文件的准确性和合规性。

二、服务理念与定位

造价咨询服务应当从传统的核算服务向风险控制与价值创造转变，为建设单位提供全方位的造价管理支持。
"""
    
    filepath = export_chapter_to_word("第一章 综合服务方案（测试）", test_content)
    word_count = get_word_count(filepath)
    print(f"文档字数: {word_count}")
    return filepath


if __name__ == "__main__":
    print("=" * 50)
    print("投标文件导出模块测试")
    print("=" * 50)
    test_export()
