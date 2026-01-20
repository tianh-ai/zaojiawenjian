"""
投标文件生成器 - 基于已有知识图谱数据
使用 Local Search 模式，不依赖社区报告
"""

import asyncio
import pandas as pd
from pathlib import Path
import json
from openai import OpenAI

# 配置
DEEPSEEK_API_KEY = "sk-1fc432ea945d4c448f3699d674808167"
DASHSCOPE_API_KEY = "sk-17745e25a6b74f4994de3b8b42341b57"
OUTPUT_DIR = Path("ragtest/output")

# 初始化 DeepSeek 客户端
client = OpenAI(
    api_key=DEEPSEEK_API_KEY,
    base_url="https://api.deepseek.com"
)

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


def search_entities(entities: pd.DataFrame, keywords: list[str], top_k: int = 20) -> pd.DataFrame:
    """根据关键词搜索相关实体"""
    # 简单的关键词匹配搜索
    mask = entities['title'].str.contains('|'.join(keywords), case=False, na=False) | \
           entities['description'].str.contains('|'.join(keywords), case=False, na=False)
    
    results = entities[mask].head(top_k)
    return results


def get_related_entities(entities: pd.DataFrame, relationships: pd.DataFrame, 
                         entity_ids: list, depth: int = 1) -> pd.DataFrame:
    """获取相关联的实体"""
    related_ids = set(entity_ids)
    
    for _ in range(depth):
        # 查找与当前实体相关的关系
        mask = relationships['source'].isin(related_ids) | relationships['target'].isin(related_ids)
        rel_subset = relationships[mask]
        
        # 添加新的相关实体ID
        new_ids = set(rel_subset['source'].tolist() + rel_subset['target'].tolist())
        related_ids.update(new_ids)
    
    return entities[entities['id'].isin(related_ids)]


def get_source_texts(text_units: pd.DataFrame, entity_ids: list, max_texts: int = 10) -> list[str]:
    """获取实体相关的原始文本"""
    texts = []
    
    for _, row in text_units.iterrows():
        if len(texts) >= max_texts:
            break
        
        # 检查文本单元是否包含相关实体
        if 'entity_ids' in row.index:
            entity_list = row['entity_ids']
            if entity_list is not None:
                if isinstance(entity_list, (list, pd.Series)):
                    entity_list = list(entity_list) if hasattr(entity_list, '__iter__') else []
                    if any(str(eid) in [str(e) for e in entity_list] for eid in entity_ids):
                        texts.append(row['text'])
    
    # 如果找不到直接关联的，就返回一些文本
    if not texts:
        texts = text_units['text'].head(max_texts).tolist()
    
    return texts


def build_context(entities: pd.DataFrame, relationships: pd.DataFrame, 
                  text_units: pd.DataFrame, section_keywords: list[str]) -> str:
    """构建生成上下文"""
    
    # 1. 搜索相关实体
    relevant_entities = search_entities(entities, section_keywords)
    
    if len(relevant_entities) == 0:
        # 如果没找到，放宽搜索
        relevant_entities = entities.head(30)
    
    # 2. 获取扩展的相关实体
    entity_ids = relevant_entities['id'].tolist()
    extended_entities = get_related_entities(entities, relationships, entity_ids)
    
    # 3. 获取相关关系
    rel_mask = relationships['source'].isin(entity_ids) | relationships['target'].isin(entity_ids)
    relevant_rels = relationships[rel_mask].head(50)
    
    # 4. 获取源文本
    source_texts = get_source_texts(text_units, entity_ids)
    
    # 5. 构建上下文字符串
    context_parts = []
    
    # 实体信息
    context_parts.append("## 相关概念和实体\n")
    for _, entity in relevant_entities.iterrows():
        desc = entity.get('description', '')[:500] if entity.get('description') else ''
        context_parts.append(f"- **{entity['title']}** ({entity.get('type', '未知类型')}): {desc}")
    
    # 关系信息
    context_parts.append("\n## 概念之间的关系\n")
    for _, rel in relevant_rels.head(30).iterrows():
        desc = rel.get('description', '')[:200] if rel.get('description') else ''
        context_parts.append(f"- {rel['source']} → {rel['target']}: {desc}")
    
    # 源文本
    context_parts.append("\n## 参考原文\n")
    for i, text in enumerate(source_texts[:5], 1):
        context_parts.append(f"[参考{i}] {text[:1000]}...")
    
    return "\n".join(context_parts)


def generate_section(section_title: str, requirements: str, constraints: str,
                     context: str, word_count: int = 5000) -> str:
    """使用 LLM 生成章节内容"""
    
    prompt = f"""你是一位专业的投标文件编制专家。请根据以下要求生成投标文件的章节内容。

## 章节标题
{section_title}

## 编制要求
{requirements}

## 约束条件
{constraints}

## 参考资料（来自知识库）
{context}

## 生成要求
1. 内容要专业、详实、符合投标文件规范
2. 目标字数：约 {word_count} 字
3. 要结构清晰，使用适当的标题和段落
4. 结合参考资料中的专业知识
5. 使用正式的书面语言

请直接输出章节内容："""

    print(f"  🤖 正在生成: {section_title}...")
    
    response = client.chat.completions.create(
        model="deepseek-chat",
        messages=[
            {"role": "system", "content": "你是专业的工程造价投标文件编制专家。"},
            {"role": "user", "content": prompt}
        ],
        max_tokens=8000,
        temperature=0.7
    )
    
    return response.choices[0].message.content


class DocumentGenerator:
    """投标文件生成器"""
    
    def __init__(self):
        self.entities, self.relationships, self.text_units = load_knowledge_base()
        self.generated_sections = []
    
    def generate_from_outline(self, outline: list[dict]) -> str:
        """
        根据目录大纲生成文档
        
        outline 格式:
        [
            {
                "title": "章节标题",
                "keywords": ["关键词1", "关键词2"],  # 用于检索知识库
                "requirements": "编制要求说明",
                "constraints": "约束条件",
                "word_count": 5000  # 目标字数
            },
            ...
        ]
        """
        full_document = []
        total_words = 0
        
        for i, section in enumerate(outline, 1):
            print(f"\n📝 处理章节 {i}/{len(outline)}: {section['title']}")
            
            # 构建上下文
            context = build_context(
                self.entities, 
                self.relationships,
                self.text_units,
                section.get('keywords', [section['title']])
            )
            
            # 生成章节
            content = generate_section(
                section_title=section['title'],
                requirements=section.get('requirements', ''),
                constraints=section.get('constraints', ''),
                context=context,
                word_count=section.get('word_count', 5000)
            )
            
            full_document.append(f"# {section['title']}\n\n{content}\n\n")
            
            word_count = len(content)
            total_words += word_count
            print(f"  ✅ 完成，字数: {word_count}")
            
            self.generated_sections.append({
                'title': section['title'],
                'content': content,
                'word_count': word_count
            })
        
        print(f"\n📊 总字数: {total_words}")
        return "\n".join(full_document)
    
    def save_document(self, content: str, filename: str):
        """保存文档"""
        output_path = Path("生成文档") / filename
        output_path.parent.mkdir(exist_ok=True)
        
        output_path.write_text(content, encoding='utf-8')
        print(f"💾 文档已保存: {output_path}")
        
        return output_path


# ============ 使用示例 ============

def demo_generate():
    """演示：生成一个工作方案章节"""
    
    # 定义目录结构
    outline = [
        {
            "title": "一、项目概况与理解",
            "keywords": ["项目概况", "工程造价", "咨询服务", "招标"],
            "requirements": "详细阐述对本项目的理解，包括项目背景、服务范围、工作目标",
            "constraints": "必须体现对造价咨询服务的专业理解，符合招标文件要求",
            "word_count": 3000
        },
        {
            "title": "二、服务团队配置",
            "keywords": ["团队配置", "项目经理", "造价工程师", "人员资质"],
            "requirements": "详细说明项目团队组成、人员分工、资质要求",
            "constraints": "团队配置需满足招标文件的最低人员要求",
            "word_count": 2500
        },
        {
            "title": "三、技术方案与工作流程",
            "keywords": ["技术方案", "工作流程", "审核流程", "三级复核"],
            "requirements": "详细描述造价咨询的技术方法、工作流程、质量控制措施",
            "constraints": "必须包含三级复核制度，符合行业规范",
            "word_count": 5000
        },
        {
            "title": "四、质量保证措施",
            "keywords": ["质量保证", "质量管理", "质量控制", "复核制度"],
            "requirements": "阐述质量管理体系、质量保证措施、风险防控",
            "constraints": "需体现企业质量管理体系认证",
            "word_count": 3000
        }
    ]
    
    # 创建生成器
    generator = DocumentGenerator()
    
    # 生成文档
    document = generator.generate_from_outline(outline)
    
    # 保存
    generator.save_document(document, "工作方案_示例.md")
    
    return document


if __name__ == "__main__":
    print("=" * 60)
    print("📄 投标文件生成器 - 基于知识图谱")
    print("=" * 60)
    
    # 运行演示
    demo_generate()
