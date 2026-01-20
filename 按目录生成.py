"""
投标文件生成器 - 严格按照目录和约束条件生成
目标：60万字全过程工程造价咨询服务方案
"""

import asyncio
import pandas as pd
from pathlib import Path
import json
from openai import OpenAI
from datetime import datetime

# 配置
DEEPSEEK_API_KEY = "sk-1fc432ea945d4c448f3699d674808167"
OUTPUT_DIR = Path("ragtest/output")
GENERATED_DIR = Path("生成输出")
GENERATED_DIR.mkdir(exist_ok=True)

# 初始化 DeepSeek 客户端
client = OpenAI(
    api_key=DEEPSEEK_API_KEY,
    base_url="https://api.deepseek.com"
)

# ============ 目录结构（强制冻结） ============
DOCUMENT_STRUCTURE = {
    "第一章 综合服务方案": {
        "target": 150000,
        "sections": [
            {"id": "1.1", "title": "对项目的深度理解", "target": 30000, "subsections": [
                {"id": "1.1.1", "title": "对建设单位管理模式与核心诉求的把握", "target": 10000},
                {"id": "1.1.2", "title": "对入围制、多项目、全周期及地点分散挑战的认知", "target": 10000},
                {"id": "1.1.3", "title": "服务战略定位：从核算到风控与价值创造", "target": 10000},
            ]},
            {"id": "1.2", "title": "工作整体安排与资源统筹", "target": 35000, "subsections": [
                {"id": "1.2.1", "title": "1+N全域造价管控与协同体系", "target": 12000},
                {"id": "1.2.2", "title": "基于WBS的全生命周期工作计划", "target": 12000},
                {"id": "1.2.3", "title": "核心团队与资源池弹性保障机制", "target": 11000},
            ]},
            {"id": "1.3", "title": "量化的工作目标体系", "target": 25000, "subsections": [
                {"id": "1.3.1", "title": "投资控制目标", "target": 7000},
                {"id": "1.3.2", "title": "成果质量目标", "target": 6000},
                {"id": "1.3.3", "title": "服务时效目标", "target": 6000},
                {"id": "1.3.4", "title": "客户满意度目标", "target": 6000},
            ]},
            {"id": "1.4", "title": "重点难点分析及系统性对策", "target": 40000, "subsections": [
                {"id": "1.4.1", "title": "多项目并发下清单与控制价的高质高效输出", "target": 10000},
                {"id": "1.4.2", "title": "施工全过程变更签证的合规审查与动态管控", "target": 10000},
                {"id": "1.4.3", "title": "竣工结算审核的效率、精度与审计风险平衡", "target": 10000},
                {"id": "1.4.4", "title": "项目地点分散、现场事件突发下的协同与取证", "target": 10000},
            ]},
            {"id": "1.5", "title": "合理化建议", "target": 20000, "subsections": [
                {"id": "1.5.1", "title": "共建造价指标数据库", "target": 7000},
                {"id": "1.5.2", "title": "探索BIM与造价协同", "target": 7000},
                {"id": "1.5.3", "title": "搭建移动工作站与云端平台", "target": 6000},
            ]},
        ]
    },
    "第二章 明确有效的时效保证措施": {
        "target": 80000,
        "sections": [
            {"id": "2.1", "title": "进度计划编制", "target": 25000, "subsections": [
                {"id": "2.1.1", "title": "关键节点与倒排工期计划", "target": 12500},
                {"id": "2.1.2", "title": "标准工时库与动态调整流程", "target": 12500},
            ]},
            {"id": "2.2", "title": "核心保障措施", "target": 30000, "subsections": [
                {"id": "2.2.1", "title": "项目负责人首责与日清日结制度", "target": 10000},
                {"id": "2.2.2", "title": "专业软件与标准化模板应用", "target": 10000},
                {"id": "2.2.3", "title": "资源蓄水池与快速增援预案", "target": 10000},
            ]},
            {"id": "2.3", "title": "进度监控与偏差处理", "target": 25000, "subsections": [
                {"id": "2.3.1", "title": "定期报告与节点报告制度", "target": 8500},
                {"id": "2.3.2", "title": "进度滞后分级预警机制", "target": 8500},
                {"id": "2.3.3", "title": "计划动态调整与纠偏流程", "target": 8000},
            ]},
        ]
    },
    # 其他章节略...
}

# ============ 系统提示词 ============
SYSTEM_PROMPT = """你是国家级全过程工程造价咨询专家、投标文件总编审、工程写作执行引擎。

你正在执行一项工程级文本交付任务，目标是生成一份：
- 可直接用于正式投标
- 可通过财政评审与审计检查
- 体量达到目标字数

【素材使用原则】
- 允许、鼓励、大量使用知识库中的整段原文
- 不要求改写、不要求摘要、不要求风格优化
- 逻辑位置正确、目录层级正确，即可直接原文复用
- 原文是第一优先级，扩写是补充手段

【禁止表述】
- "结合两份方案"、"参考原始方案"、"基于原文整理"、"根据知识库检索"
- "综上所述"、"总之"、"首先"、"其次"等AI痕迹词

【写作风格】
- 正式投标文件风格
- 行政 + 技术复合型语言
- 偏重：制度说明、工作流程、管控逻辑、风险防控

【分层编号规则】
| 层级 | 格式 | 示例 |
| 1级 | 第X章 | 第一章 |
| 2级 | X.X | 1.1 |
| 3级 | 一、二、三 | 一、工作原则 |
| 4级 | （一）（二）（三） | （一）组织保障 |
| 5级 | 1、2、3 | 1、制定计划 |

【扩写策略】
当原文不足目标字数时：
1. 制度流程细化法：适用范围、责任主体、工作程序、成果要求、监督检查、档案记录
2. 阶段分解法：项目前期、招标阶段、施工阶段、竣工结算阶段、后评价阶段
3. 专业维度展开法：土建工程、安装工程、市政工程、装饰装修工程
4. 管理要素细化法：组织保障、技术保障、资源保障、制度保障

【绝对禁止】
- 占位符："略""以下内容""待补充"
- 自我说明："本节将…""下面介绍…"
- 虚构具体数据、比例、金额、法规条文内容

直接输出正文内容，无需开场白，无需总结。"""


def load_knowledge_base():
    """加载知识图谱数据"""
    print("📚 加载知识库...")
    
    entities = pd.read_parquet(OUTPUT_DIR / "entities.parquet")
    relationships = pd.read_parquet(OUTPUT_DIR / "relationships.parquet")
    text_units = pd.read_parquet(OUTPUT_DIR / "text_units.parquet")
    
    print(f"  - 实体: {len(entities)}")
    print(f"  - 关系: {len(relationships)}")
    print(f"  - 文本单元: {len(text_units)}")
    
    return entities, relationships, text_units


def search_knowledge(entities: pd.DataFrame, text_units: pd.DataFrame, 
                     keywords: list[str], max_entities: int = 30, max_texts: int = 10) -> str:
    """搜索知识库，构建上下文"""
    
    # 搜索实体
    mask = entities['title'].str.contains('|'.join(keywords), case=False, na=False) | \
           entities['description'].str.contains('|'.join(keywords), case=False, na=False)
    relevant_entities = entities[mask].head(max_entities)
    
    if len(relevant_entities) == 0:
        relevant_entities = entities.head(max_entities)
    
    # 构建上下文
    context_parts = []
    
    # 实体信息
    context_parts.append("【相关专业概念】")
    for _, entity in relevant_entities.iterrows():
        desc = str(entity.get('description', ''))[:800] if entity.get('description') else ''
        if desc:
            context_parts.append(f"■ {entity['title']}：{desc}")
    
    # 源文本
    context_parts.append("\n【参考原文】")
    for i, (_, row) in enumerate(text_units.head(max_texts).iterrows(), 1):
        text = str(row.get('text', ''))[:2000]
        if text:
            context_parts.append(f"[原文{i}] {text}")
    
    return "\n".join(context_parts)


def generate_section_content(section_id: str, section_title: str, target_words: int,
                             context: str, subsections: list = None) -> str:
    """生成章节内容"""
    
    # 构建子节提示
    subsection_hint = ""
    if subsections:
        subsection_hint = "\n需要包含的子节：\n"
        for sub in subsections:
            subsection_hint += f"- {sub['id']} {sub['title']}（约{sub['target']}字）\n"
    
    prompt = f"""请为以下章节生成正文内容：

【章节编号】{section_id}
【章节标题】{section_title}
【目标字数】{target_words}字
{subsection_hint}

【知识库参考资料】
{context}

请直接输出章节正文，严格按照目录编号格式，确保字数充足。"""

    print(f"  🤖 生成中: {section_id} {section_title} (目标{target_words}字)...")
    
    response = client.chat.completions.create(
        model="deepseek-chat",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt}
        ],
        max_tokens=16000,
        temperature=0.7
    )
    
    content = response.choices[0].message.content
    actual_words = len(content)
    print(f"  ✅ 完成: {actual_words}字 ({actual_words*100//target_words}%)")
    
    return content


def generate_chapter(chapter_name: str, chapter_info: dict, 
                     entities: pd.DataFrame, text_units: pd.DataFrame) -> str:
    """生成一整章内容"""
    
    print(f"\n{'='*60}")
    print(f"📝 开始生成: {chapter_name}")
    print(f"   目标字数: {chapter_info['target']:,}字")
    print(f"{'='*60}")
    
    chapter_content = []
    chapter_content.append(f"# {chapter_name}\n\n")
    
    total_words = 0
    
    for section in chapter_info['sections']:
        # 提取关键词
        keywords = [section['title']] + [sub['title'] for sub in section.get('subsections', [])]
        
        # 搜索相关知识
        context = search_knowledge(entities, text_units, keywords)
        
        # 生成内容
        content = generate_section_content(
            section_id=section['id'],
            section_title=section['title'],
            target_words=section['target'],
            context=context,
            subsections=section.get('subsections', [])
        )
        
        chapter_content.append(content)
        chapter_content.append("\n\n")
        
        total_words += len(content)
    
    print(f"\n📊 {chapter_name} 总计: {total_words:,}字 (目标{chapter_info['target']:,}字)")
    
    return "\n".join(chapter_content)


def main():
    """主函数"""
    print("=" * 60)
    print("📄 全过程工程造价咨询投标文件生成器")
    print("   目标：60万字")
    print("=" * 60)
    
    # 加载知识库
    entities, relationships, text_units = load_knowledge_base()
    
    # 选择要生成的章节
    print("\n可生成的章节：")
    for i, (name, info) in enumerate(DOCUMENT_STRUCTURE.items(), 1):
        print(f"  {i}. {name} ({info['target']:,}字)")
    
    chapter_choice = input("\n请输入要生成的章节编号(1-6，直接回车生成第1章): ").strip()
    if not chapter_choice:
        chapter_choice = "1"
    
    chapter_idx = int(chapter_choice) - 1
    chapter_name = list(DOCUMENT_STRUCTURE.keys())[chapter_idx]
    chapter_info = DOCUMENT_STRUCTURE[chapter_name]
    
    # 生成章节
    content = generate_chapter(chapter_name, chapter_info, entities, text_units)
    
    # 保存
    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    filename = f"{chapter_name}_{timestamp}.md"
    output_path = GENERATED_DIR / filename
    output_path.write_text(content, encoding='utf-8')
    
    print(f"\n💾 已保存: {output_path}")
    print(f"   总字数: {len(content):,}字")


if __name__ == "__main__":
    main()
