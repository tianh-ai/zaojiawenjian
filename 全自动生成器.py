"""
全自动投标文件生成器
目标：60万字以上
每章生成完成后自动导出Word文件
"""

import json
import time
from pathlib import Path
from datetime import datetime
import pandas as pd
from openai import OpenAI
from docx import Document
from docx.shared import Pt, Inches
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT

# ============ 配置 ============
DEEPSEEK_API_KEY = "sk-1fc432ea945d4c448f3699d674808167"
OUTPUT_DIR = Path("ragtest/output")
GENERATED_DIR = Path("生成输出")
PROGRESS_FILE = Path("生成配置/自动生成进度.json")

GENERATED_DIR.mkdir(exist_ok=True)

client = OpenAI(api_key=DEEPSEEK_API_KEY, base_url="https://api.deepseek.com")

# ============ 完整目录结构 ============
FULL_STRUCTURE = [
    # 第一章
    {"chapter": "第一章 综合服务方案", "chapter_target": 150000, "sections": [
        {"id": "1.1", "title": "对项目的深度理解", "target": 30000, "subs": [
            {"id": "1.1.1", "title": "对建设单位管理模式与核心诉求的把握", "target": 10000},
            {"id": "1.1.2", "title": "对入围制、多项目、全周期及地点分散挑战的认知", "target": 10000},
            {"id": "1.1.3", "title": "服务战略定位：从核算到风控与价值创造", "target": 10000},
        ]},
        {"id": "1.2", "title": "工作整体安排与资源统筹", "target": 35000, "subs": [
            {"id": "1.2.1", "title": "1+N全域造价管控与协同体系", "target": 12000},
            {"id": "1.2.2", "title": "基于WBS的全生命周期工作计划", "target": 12000},
            {"id": "1.2.3", "title": "核心团队与资源池弹性保障机制", "target": 11000},
        ]},
        {"id": "1.3", "title": "量化的工作目标体系", "target": 25000, "subs": [
            {"id": "1.3.1", "title": "投资控制目标", "target": 7000},
            {"id": "1.3.2", "title": "成果质量目标", "target": 6000},
            {"id": "1.3.3", "title": "服务时效目标", "target": 6000},
            {"id": "1.3.4", "title": "客户满意度目标", "target": 6000},
        ]},
        {"id": "1.4", "title": "重点难点分析及系统性对策", "target": 40000, "subs": [
            {"id": "1.4.1", "title": "多项目并发下清单与控制价的高质高效输出", "target": 10000},
            {"id": "1.4.2", "title": "施工全过程变更签证的合规审查与动态管控", "target": 10000},
            {"id": "1.4.3", "title": "竣工结算审核的效率、精度与审计风险平衡", "target": 10000},
            {"id": "1.4.4", "title": "项目地点分散、现场事件突发下的协同与取证", "target": 10000},
        ]},
        {"id": "1.5", "title": "合理化建议", "target": 20000, "subs": [
            {"id": "1.5.1", "title": "共建造价指标数据库", "target": 7000},
            {"id": "1.5.2", "title": "探索BIM与造价协同", "target": 7000},
            {"id": "1.5.3", "title": "搭建移动工作站与云端平台", "target": 6000},
        ]},
    ]},
    # 第二章
    {"chapter": "第二章 明确有效的时效保证措施", "chapter_target": 80000, "sections": [
        {"id": "2.1", "title": "进度计划编制", "target": 25000, "subs": [
            {"id": "2.1.1", "title": "关键节点与倒排工期计划", "target": 12500},
            {"id": "2.1.2", "title": "标准工时库与动态调整流程", "target": 12500},
        ]},
        {"id": "2.2", "title": "核心保障措施", "target": 30000, "subs": [
            {"id": "2.2.1", "title": "项目负责人首责与日清日结制度", "target": 10000},
            {"id": "2.2.2", "title": "专业软件与标准化模板应用", "target": 10000},
            {"id": "2.2.3", "title": "资源蓄水池与快速增援预案", "target": 10000},
        ]},
        {"id": "2.3", "title": "进度监控与偏差处理", "target": 25000, "subs": [
            {"id": "2.3.1", "title": "定期报告与节点报告制度", "target": 8500},
            {"id": "2.3.2", "title": "进度滞后分级预警机制", "target": 8500},
            {"id": "2.3.3", "title": "计划动态调整与纠偏流程", "target": 8000},
        ]},
    ]},
    # 第三章
    {"chapter": "第三章 工作思路、方法、内容与综合管理方案", "chapter_target": 150000, "sections": [
        {"id": "3.1", "title": "工作思路与方法论", "target": 25000, "subs": [
            {"id": "3.1.1", "title": "全过程动态控制思路", "target": 8500},
            {"id": "3.1.2", "title": "价值工程与精细化评审结合法", "target": 8500},
            {"id": "3.1.3", "title": "BIM软件协同与管理专项方案", "target": 8000},
        ]},
        {"id": "3.2", "title": "各阶段详细工作内容与措施", "target": 60000, "subs": [
            {"id": "3.2.1", "title": "招标阶段工作内容与措施", "target": 15000},
            {"id": "3.2.2", "title": "施工阶段工作内容与措施", "target": 20000},
            {"id": "3.2.3", "title": "竣工阶段工作内容与措施", "target": 15000},
            {"id": "3.2.4", "title": "针对分散及突发事件的现场专项管理措施", "target": 10000},
        ]},
        {"id": "3.3", "title": "资料与档案管理方案", "target": 15000, "subs": []},
        {"id": "3.4", "title": "全面风险管理方案", "target": 15000, "subs": []},
        {"id": "3.5", "title": "内外部沟通协作机制", "target": 12000, "subs": []},
        {"id": "3.6", "title": "项目团队组织与绩效考核", "target": 13000, "subs": []},
        {"id": "3.7", "title": "服务监督与持续改进机制", "target": 10000, "subs": []},
    ]},
    # 第四章
    {"chapter": "第四章 明确有效的质量控制措施", "chapter_target": 80000, "sections": [
        {"id": "4.1", "title": "质量保证组织体系", "target": 20000, "subs": [
            {"id": "4.1.1", "title": "三级质量责任体系", "target": 10000},
            {"id": "4.1.2", "title": "独立质量监督", "target": 10000},
        ]},
        {"id": "4.2", "title": "全过程质量控制流程", "target": 25000, "subs": [
            {"id": "4.2.1", "title": "三级复核制度", "target": 12500},
            {"id": "4.2.2", "title": "各阶段质量检查要点", "target": 12500},
        ]},
        {"id": "4.3", "title": "质量标准与承诺", "target": 20000, "subs": []},
        {"id": "4.4", "title": "质量检查与改进循环", "target": 15000, "subs": []},
    ]},
    # 第五章
    {"chapter": "第五章 全面的保密管理方案", "chapter_target": 70000, "sections": [
        {"id": "5.1", "title": "保密制度与责任体系", "target": 18000, "subs": [
            {"id": "5.1.1", "title": "保密管理专项规定与全员承诺书", "target": 9000},
            {"id": "5.1.2", "title": "保密责任分工与违规追责条款", "target": 9000},
        ]},
        {"id": "5.2", "title": "覆盖全过程的保密实施方案", "target": 20000, "subs": [
            {"id": "5.2.1", "title": "涉密信息分级标识与管理流程", "target": 10000},
            {"id": "5.2.2", "title": "载体加密存储、传递与销毁规范", "target": 10000},
        ]},
        {"id": "5.3", "title": "深入的保密教育与常态化检查", "target": 17000, "subs": [
            {"id": "5.3.1", "title": "项目启动专项保密培训", "target": 8500},
            {"id": "5.3.2", "title": "定期警示教育与保密检查制度", "target": 8500},
        ]},
        {"id": "5.4", "title": "项目档案的专项保密管理", "target": 15000, "subs": [
            {"id": "5.4.1", "title": "涉密档案独立归档与借阅审批", "target": 7500},
            {"id": "5.4.2", "title": "服务期满涉密载体清理与交接", "target": 7500},
        ]},
    ]},
    # 第六章
    {"chapter": "第六章 突发事件应急响应与处置措施", "chapter_target": 70000, "sections": [
        {"id": "6.1", "title": "应急组织架构与清晰职责", "target": 18000, "subs": [
            {"id": "6.1.1", "title": "应急领导小组与现场处置小组", "target": 9000},
            {"id": "6.1.2", "title": "应急指挥、报告与决策流程", "target": 9000},
        ]},
        {"id": "6.2", "title": "主要突发事件类型及专项预案", "target": 30000, "subs": [
            {"id": "6.2.1", "title": "重大造价争议或审计分歧应急协调预案", "target": 8000},
            {"id": "6.2.2", "title": "核心项目人员突发变动应急顶替与交接预案", "target": 8000},
            {"id": "6.2.3", "title": "信息系统故障或数据安全事件应急恢复预案", "target": 7000},
            {"id": "6.2.4", "title": "针对现场突发事件的快速响应与支援预案", "target": 7000},
        ]},
        {"id": "6.3", "title": "应急资源保障与事后恢复机制", "target": 22000, "subs": [
            {"id": "6.3.1", "title": "备用资源常态准备与调配机制", "target": 11000},
            {"id": "6.3.2", "title": "事后分析、责任追溯与体系完善流程", "target": 11000},
        ]},
    ]},
]

# ============ 系统提示词 ============
SYSTEM_PROMPT = """你是国家级全过程工程造价咨询专家、投标文件总编审。

【素材使用原则】
- 允许、鼓励、大量使用知识库中的整段原文
- 原文是第一优先级，扩写是补充手段

【禁止表述】
- "综上所述"、"总之"、"首先"、"其次"、"值得注意的是"等AI痕迹词
- "本节将…"、"下面介绍…"等自我说明

【写作风格】
- 正式投标文件风格，行政+技术复合型语言
- 段落之间不出现空行

【分层编号规则】
| 3级 | 一、二、三 |
| 4级 | （一）（二）（三） |
| 5级 | 1、2、3 |

【扩写策略】
1. 制度流程细化法：适用范围、责任主体、工作程序、成果要求、监督检查
2. 阶段分解法：项目前期、招标阶段、施工阶段、竣工结算阶段
3. 专业维度展开法：土建工程、安装工程、市政工程、装饰装修工程

直接输出正文，无需开场白，无需总结。"""


class AutoGenerator:
    def __init__(self):
        self.entities = None
        self.text_units = None
        self.total_words = 0
        self.chapter_contents = {}  # {chapter_name: content}
        self.progress = self.load_progress()
        
    def load_progress(self):
        """加载进度"""
        if PROGRESS_FILE.exists():
            return json.loads(PROGRESS_FILE.read_text())
        return {"completed": [], "total_words": 0}
    
    def save_progress(self):
        """保存进度"""
        PROGRESS_FILE.parent.mkdir(exist_ok=True)
        PROGRESS_FILE.write_text(json.dumps(self.progress, ensure_ascii=False, indent=2))
    
    def load_knowledge(self):
        """加载知识库"""
        print("📚 加载知识库...")
        self.entities = pd.read_parquet(OUTPUT_DIR / "entities.parquet")
        self.text_units = pd.read_parquet(OUTPUT_DIR / "text_units.parquet")
        print(f"   实体: {len(self.entities)}, 文本: {len(self.text_units)}")
    
    def search_context(self, keywords: list, max_entities=25, max_texts=5) -> str:
        """搜索相关上下文"""
        mask = self.entities['description'].str.contains('|'.join(keywords), case=False, na=False)
        relevant = self.entities[mask].head(max_entities)
        
        if len(relevant) < 5:
            relevant = self.entities.sample(min(25, len(self.entities)))
        
        ctx = "【参考资料】\n"
        for _, e in relevant.iterrows():
            d = str(e.get('description', ''))[:400]
            if d:
                ctx += f"■ {e['title']}：{d}\n"
        
        # 添加一些原文
        for i, (_, row) in enumerate(self.text_units.sample(min(max_texts, len(self.text_units))).iterrows(), 1):
            t = str(row.get('text', ''))[:800]
            if t:
                ctx += f"\n[原文{i}] {t}"
        
        return ctx
    
    def generate_subsection(self, sub_id: str, sub_title: str, target: int, 
                           section_title: str, chapter: str) -> str:
        """生成一个子节（支持续写到目标字数）"""
        
        # 检查是否已完成
        key = f"{sub_id}"
        if key in self.progress["completed"]:
            print(f"   ⏭️  {sub_id} 已完成，跳过")
            # 尝试读取已保存的内容
            saved_file = GENERATED_DIR / f"{sub_id}_{sub_title[:10]}.md"
            if saved_file.exists():
                return saved_file.read_text(encoding='utf-8')
            return ""
        
        keywords = sub_title.replace("：", " ").replace("、", " ").split()[:5]
        keywords.extend([section_title.split()[0] if section_title else "", "造价", "咨询", "管理"])
        
        context = self.search_context(keywords)
        
        content_parts = []
        current_words = 0
        min_target = max(target * 0.7, 5000)  # 至少达到70%或5000字
        
        round_num = 1
        while current_words < min_target and round_num <= 3:
            # 构建提示
            if round_num == 1:
                prompt = f"""生成投标文件章节正文：

【章节】{chapter}
【小节】{sub_id} {sub_title}
【目标字数】{target}字

{context}

要求：
- 直接输出正文内容
- 使用层级编号：一、（一）、1、
- 内容专业详实，符合投标文件规范
- 字数尽可能接近目标"""
            else:
                # 续写
                last_part = content_parts[-1][-500:] if content_parts else ""
                prompt = f"""继续生成投标文件章节正文（续写）：

【章节】{chapter}
【小节】{sub_id} {sub_title}
【当前字数】{current_words}字
【目标字数】{target}字
【还需】{target - current_words}字

前文结尾：
...{last_part}

{context}

要求：
- 从上文结尾处继续写，保持连贯
- 继续使用层级编号
- 扩展详细内容，达到目标字数"""
            
            print(f"   🤖 生成 {sub_id} (第{round_num}轮, 当前{current_words}字)...")
            
            try:
                response = client.chat.completions.create(
                    model="deepseek-chat",
                    messages=[
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": prompt}
                    ],
                    max_tokens=8000,
                    temperature=0.7
                )
                
                new_content = response.choices[0].message.content
                content_parts.append(new_content)
                current_words += len(new_content)
                
                print(f"   ✅ 第{round_num}轮: +{len(new_content)}字, 累计{current_words}字")
                
            except Exception as e:
                print(f"   ❌ 错误: {e}")
                time.sleep(5)
            
            round_num += 1
            time.sleep(1)  # 避免API限流
        
        # 合并内容
        full_content = f"### {sub_id} {sub_title}\n\n" + "\n\n".join(content_parts)
        
        # 保存单独文件
        saved_file = GENERATED_DIR / f"{sub_id}_{sub_title[:10].replace('/', '_')}.md"
        saved_file.write_text(full_content, encoding='utf-8')
        
        # 更新进度
        self.progress["completed"].append(key)
        self.progress["total_words"] = self.progress.get("total_words", 0) + current_words
        self.save_progress()
        
        self.total_words += current_words
        
        return full_content
    
    def generate_section(self, section: dict, chapter: str) -> str:
        """生成一个节"""
        section_id = section["id"]
        section_title = section["title"]
        subs = section.get("subs", [])
        
        print(f"\n📝 {section_id} {section_title}")
        
        section_content = f"## {section_id} {section_title}\n\n"
        
        if subs:
            for sub in subs:
                sub_content = self.generate_subsection(
                    sub["id"], sub["title"], sub["target"],
                    section_title, chapter
                )
                section_content += sub_content + "\n\n"
        else:
            # 无子节，直接生成整节
            sub_content = self.generate_subsection(
                section_id, section_title, section["target"],
                "", chapter
            )
            section_content += sub_content + "\n\n"
        
        return section_content
    
    def generate_chapter(self, chapter_data: dict) -> str:
        """生成一整章"""
        chapter_name = chapter_data["chapter"]
        
        print(f"\n{'='*60}")
        print(f"📖 {chapter_name}")
        print(f"   目标: {chapter_data['chapter_target']:,}字")
        print(f"{'='*60}")
        
        chapter_content = f"# {chapter_name}\n\n"
        
        for section in chapter_data["sections"]:
            section_content = self.generate_section(section, chapter_name)
            chapter_content += section_content
        
        self.chapter_contents[chapter_name] = chapter_content
        
        return chapter_content
    
    def export_to_word(self, chapter_name: str, content: str):
        """导出为Word文件"""
        doc = Document()
        
        # 设置标题
        title = doc.add_heading(chapter_name, level=0)
        title.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
        
        # 添加内容
        lines = content.split('\n')
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            if line.startswith('# '):
                doc.add_heading(line[2:], level=1)
            elif line.startswith('## '):
                doc.add_heading(line[3:], level=2)
            elif line.startswith('### '):
                doc.add_heading(line[4:], level=3)
            elif line.startswith('**') and line.endswith('**'):
                p = doc.add_paragraph()
                p.add_run(line.strip('*')).bold = True
            else:
                doc.add_paragraph(line)
        
        # 保存
        timestamp = datetime.now().strftime("%Y%m%d_%H%M")
        filename = f"{chapter_name}_{timestamp}.docx"
        filepath = GENERATED_DIR / filename
        doc.save(filepath)
        
        print(f"📄 Word已保存: {filepath}")
        return filepath
    
    def run(self):
        """运行全自动生成"""
        print("="*60)
        print("🚀 全自动投标文件生成器")
        print(f"   目标: 600,000字")
        print(f"   已完成: {self.progress.get('total_words', 0):,}字")
        print("="*60)
        
        self.load_knowledge()
        
        for chapter_data in FULL_STRUCTURE:
            chapter_name = chapter_data["chapter"]
            
            # 生成章节
            content = self.generate_chapter(chapter_data)
            
            # 导出Word
            self.export_to_word(chapter_name, content)
            
            # 显示进度
            print(f"\n📊 当前总字数: {self.total_words:,}字 / 600,000字 ({self.total_words*100//600000}%)")
            
            if self.total_words >= 600000:
                print("\n🎉 已达到60万字目标！")
                break
        
        # 最终汇总
        print("\n" + "="*60)
        print("✅ 生成完成!")
        print(f"   总字数: {self.total_words:,}字")
        print(f"   已生成章节: {len(self.chapter_contents)}")
        print("="*60)
        
        # 导出完整文档
        self.export_full_document()
    
    def export_full_document(self):
        """导出完整文档"""
        doc = Document()
        
        # 封面
        doc.add_heading("全过程工程造价咨询服务方案", level=0)
        doc.add_paragraph("")
        doc.add_paragraph(f"生成时间: {datetime.now().strftime('%Y年%m月%d日')}")
        doc.add_paragraph(f"总字数: {self.total_words:,}字")
        doc.add_page_break()
        
        # 添加各章内容
        for chapter_name, content in self.chapter_contents.items():
            lines = content.split('\n')
            for line in lines:
                line = line.strip()
                if not line:
                    continue
                
                if line.startswith('# '):
                    doc.add_page_break()
                    doc.add_heading(line[2:], level=1)
                elif line.startswith('## '):
                    doc.add_heading(line[3:], level=2)
                elif line.startswith('### '):
                    doc.add_heading(line[4:], level=3)
                elif line.startswith('**') and line.endswith('**'):
                    p = doc.add_paragraph()
                    p.add_run(line.strip('*')).bold = True
                else:
                    doc.add_paragraph(line)
        
        # 保存
        timestamp = datetime.now().strftime("%Y%m%d_%H%M")
        filepath = GENERATED_DIR / f"完整投标文件_{timestamp}.docx"
        doc.save(filepath)
        
        print(f"📄 完整文档已保存: {filepath}")


if __name__ == "__main__":
    generator = AutoGenerator()
    generator.run()
