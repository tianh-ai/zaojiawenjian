"""
投标文件生成控制器
解决问题：
1. 单次输出长度限制
2. 章节字数不足时自动补充
3. 断点续写保障
"""

import json
import os
from datetime import datetime

# 配置
OUTPUT_DIR = "/Users/tianmac/vscode/造价投标文件生成/生成输出"
PROGRESS_FILE = "/Users/tianmac/vscode/造价投标文件生成/生成配置/生成进度.json"

# 目录结构与字数配额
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
    "第三章 工作思路、方法、内容与综合管理方案": {
        "target": 150000,
        "sections": [
            {"id": "3.1", "title": "工作思路与方法论", "target": 25000, "subsections": [
                {"id": "3.1.1", "title": "全过程动态控制思路", "target": 8500},
                {"id": "3.1.2", "title": "价值工程与精细化评审结合法", "target": 8500},
                {"id": "3.1.3", "title": "BIM软件协同与管理专项方案", "target": 8000},
            ]},
            {"id": "3.2", "title": "各阶段详细工作内容与措施", "target": 60000, "subsections": [
                {"id": "3.2.1", "title": "招标阶段工作内容与措施", "target": 15000},
                {"id": "3.2.2", "title": "施工阶段工作内容与措施", "target": 20000},
                {"id": "3.2.3", "title": "竣工阶段工作内容与措施", "target": 15000},
                {"id": "3.2.4", "title": "针对分散及突发事件的现场专项管理措施", "target": 10000},
            ]},
            {"id": "3.3", "title": "资料与档案管理方案", "target": 15000, "subsections": []},
            {"id": "3.4", "title": "全面风险管理方案", "target": 15000, "subsections": []},
            {"id": "3.5", "title": "内外部沟通协作机制", "target": 12000, "subsections": []},
            {"id": "3.6", "title": "项目团队组织与绩效考核", "target": 13000, "subsections": []},
            {"id": "3.7", "title": "服务监督与持续改进机制", "target": 10000, "subsections": []},
        ]
    },
    "第四章 明确有效的质量控制措施": {
        "target": 80000,
        "sections": [
            {"id": "4.1", "title": "质量保证组织体系", "target": 20000, "subsections": [
                {"id": "4.1.1", "title": "三级质量责任体系", "target": 10000},
                {"id": "4.1.2", "title": "独立质量监督", "target": 10000},
            ]},
            {"id": "4.2", "title": "全过程质量控制流程", "target": 25000, "subsections": [
                {"id": "4.2.1", "title": "三级复核制度", "target": 12500},
                {"id": "4.2.2", "title": "各阶段质量检查要点", "target": 12500},
            ]},
            {"id": "4.3", "title": "质量标准与承诺", "target": 20000, "subsections": []},
            {"id": "4.4", "title": "质量检查与改进循环", "target": 15000, "subsections": []},
        ]
    },
    "第五章 全面的保密管理方案": {
        "target": 70000,
        "sections": [
            {"id": "5.1", "title": "保密制度与责任体系", "target": 18000, "subsections": [
                {"id": "5.1.1", "title": "保密管理专项规定与全员承诺书", "target": 9000},
                {"id": "5.1.2", "title": "保密责任分工与违规追责条款", "target": 9000},
            ]},
            {"id": "5.2", "title": "覆盖全过程的保密实施方案", "target": 20000, "subsections": [
                {"id": "5.2.1", "title": "涉密信息分级标识与管理流程", "target": 10000},
                {"id": "5.2.2", "title": "载体加密存储、传递与销毁规范", "target": 10000},
            ]},
            {"id": "5.3", "title": "深入的保密教育与常态化检查", "target": 17000, "subsections": [
                {"id": "5.3.1", "title": "项目启动专项保密培训", "target": 8500},
                {"id": "5.3.2", "title": "定期警示教育与保密检查制度", "target": 8500},
            ]},
            {"id": "5.4", "title": "项目档案的专项保密管理", "target": 15000, "subsections": [
                {"id": "5.4.1", "title": "涉密档案独立归档与借阅审批", "target": 7500},
                {"id": "5.4.2", "title": "服务期满涉密载体清理与交接", "target": 7500},
            ]},
        ]
    },
    "第六章 突发事件应急响应与处置措施": {
        "target": 70000,
        "sections": [
            {"id": "6.1", "title": "应急组织架构与清晰职责", "target": 18000, "subsections": [
                {"id": "6.1.1", "title": "应急领导小组与现场处置小组", "target": 9000},
                {"id": "6.1.2", "title": "应急指挥、报告与决策流程", "target": 9000},
            ]},
            {"id": "6.2", "title": "主要突发事件类型及专项预案", "target": 30000, "subsections": [
                {"id": "6.2.1", "title": "重大造价争议或审计分歧应急协调预案", "target": 7500},
                {"id": "6.2.2", "title": "核心项目人员突发变动应急顶替与交接预案", "target": 7500},
                {"id": "6.2.3", "title": "信息系统故障或数据安全事件应急恢复预案", "target": 7500},
                {"id": "6.2.4", "title": "针对现场突发事件的快速响应与支援预案", "target": 7500},
            ]},
            {"id": "6.3", "title": "应急资源保障与事后恢复机制", "target": 22000, "subsections": [
                {"id": "6.3.1", "title": "备用资源常态准备与调配机制", "target": 11000},
                {"id": "6.3.2", "title": "事后分析、责任追溯与体系完善流程", "target": 11000},
            ]},
        ]
    },
}


class GenerationController:
    """生成控制器"""
    
    def __init__(self):
        self.progress = self._load_progress()
        os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    def _load_progress(self):
        """加载生成进度"""
        if os.path.exists(PROGRESS_FILE):
            with open(PROGRESS_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {
            "current_chapter": "第一章 综合服务方案",
            "current_section": "1.1",
            "current_subsection": "1.1.1",
            "completed_sections": [],
            "section_word_counts": {},
            "total_word_count": 0,
            "last_update": None,
            "last_content_tail": "",  # 上次输出的最后500字，用于续写衔接
        }
    
    def _save_progress(self):
        """保存生成进度"""
        self.progress["last_update"] = datetime.now().isoformat()
        os.makedirs(os.path.dirname(PROGRESS_FILE), exist_ok=True)
        with open(PROGRESS_FILE, 'w', encoding='utf-8') as f:
            json.dump(self.progress, f, ensure_ascii=False, indent=2)
    
    def get_current_task(self):
        """获取当前待生成的任务"""
        chapter = self.progress["current_chapter"]
        section_id = self.progress["current_section"]
        subsection_id = self.progress.get("current_subsection")
        
        chapter_info = DOCUMENT_STRUCTURE.get(chapter, {})
        section_info = None
        subsection_info = None
        
        for sec in chapter_info.get("sections", []):
            if sec["id"] == section_id:
                section_info = sec
                if subsection_id:
                    for subsec in sec.get("subsections", []):
                        if subsec["id"] == subsection_id:
                            subsection_info = subsec
                            break
                break
        
        # 计算已生成字数和目标字数
        current_key = subsection_id or section_id
        current_count = self.progress["section_word_counts"].get(current_key, 0)
        target_count = (subsection_info or section_info or {}).get("target", 10000)
        
        return {
            "chapter": chapter,
            "section_id": section_id,
            "section_title": section_info["title"] if section_info else "",
            "subsection_id": subsection_id,
            "subsection_title": subsection_info["title"] if subsection_info else "",
            "current_word_count": current_count,
            "target_word_count": target_count,
            "remaining": target_count - current_count,
            "last_content_tail": self.progress.get("last_content_tail", ""),
        }
    
    def update_progress(self, section_key, word_count, content_tail=""):
        """更新生成进度"""
        self.progress["section_word_counts"][section_key] = \
            self.progress["section_word_counts"].get(section_key, 0) + word_count
        self.progress["total_word_count"] += word_count
        if content_tail:
            self.progress["last_content_tail"] = content_tail[-500:]  # 保留最后500字
        self._save_progress()
    
    def mark_section_complete(self, section_key):
        """标记章节完成，移动到下一个"""
        if section_key not in self.progress["completed_sections"]:
            self.progress["completed_sections"].append(section_key)
        
        # 自动移动到下一个章节/小节
        self._move_to_next()
        self._save_progress()
    
    def _move_to_next(self):
        """移动到下一个待生成的章节"""
        current_chapter = self.progress["current_chapter"]
        current_section = self.progress["current_section"]
        current_subsection = self.progress.get("current_subsection")
        
        chapter_info = DOCUMENT_STRUCTURE.get(current_chapter, {})
        sections = chapter_info.get("sections", [])
        
        # 查找当前section
        for i, sec in enumerate(sections):
            if sec["id"] == current_section:
                subsections = sec.get("subsections", [])
                
                # 如果有子节，先处理子节
                if subsections and current_subsection:
                    for j, subsec in enumerate(subsections):
                        if subsec["id"] == current_subsection:
                            # 移动到下一个子节
                            if j + 1 < len(subsections):
                                self.progress["current_subsection"] = subsections[j + 1]["id"]
                                return
                            else:
                                # 子节完成，移动到下一个节
                                self.progress["current_subsection"] = None
                                break
                
                # 移动到下一个节
                if i + 1 < len(sections):
                    next_sec = sections[i + 1]
                    self.progress["current_section"] = next_sec["id"]
                    if next_sec.get("subsections"):
                        self.progress["current_subsection"] = next_sec["subsections"][0]["id"]
                    else:
                        self.progress["current_subsection"] = None
                    return
                else:
                    # 本章完成，移动到下一章
                    chapter_keys = list(DOCUMENT_STRUCTURE.keys())
                    current_idx = chapter_keys.index(current_chapter)
                    if current_idx + 1 < len(chapter_keys):
                        next_chapter = chapter_keys[current_idx + 1]
                        self.progress["current_chapter"] = next_chapter
                        next_sections = DOCUMENT_STRUCTURE[next_chapter]["sections"]
                        if next_sections:
                            self.progress["current_section"] = next_sections[0]["id"]
                            if next_sections[0].get("subsections"):
                                self.progress["current_subsection"] = next_sections[0]["subsections"][0]["id"]
                            else:
                                self.progress["current_subsection"] = None
                    return
                break
    
    def get_generation_status(self):
        """获取整体生成状态"""
        total_target = sum(ch["target"] for ch in DOCUMENT_STRUCTURE.values())
        total_current = self.progress["total_word_count"]
        
        status = {
            "total_target": total_target,
            "total_current": total_current,
            "progress_percent": round(total_current / total_target * 100, 1),
            "completed_sections": len(self.progress["completed_sections"]),
            "current_task": self.get_current_task(),
        }
        
        # 各章进度
        chapter_status = {}
        for chapter, info in DOCUMENT_STRUCTURE.items():
            chapter_count = 0
            for sec in info["sections"]:
                chapter_count += self.progress["section_word_counts"].get(sec["id"], 0)
                for subsec in sec.get("subsections", []):
                    chapter_count += self.progress["section_word_counts"].get(subsec["id"], 0)
            chapter_status[chapter] = {
                "target": info["target"],
                "current": chapter_count,
                "percent": round(chapter_count / info["target"] * 100, 1) if info["target"] > 0 else 0
            }
        status["chapter_status"] = chapter_status
        
        return status
    
    def generate_continuation_prompt(self):
        """生成续写提示"""
        task = self.get_current_task()
        
        prompt = f"""【续写任务】

当前位置：{task['chapter']} > {task['section_id']} {task['section_title']}"""
        
        if task['subsection_id']:
            prompt += f" > {task['subsection_id']} {task['subsection_title']}"
        
        prompt += f"""

字数状态：
- 当前已生成：{task['current_word_count']:,} 字
- 目标字数：{task['target_word_count']:,} 字
- 还需生成：{task['remaining']:,} 字

"""
        
        if task['last_content_tail']:
            prompt += f"""上次输出结尾（用于衔接）：
...{task['last_content_tail'][-300:]}

请从上述内容之后继续生成，确保内容连贯。
"""
        else:
            prompt += "请开始生成该章节内容。\n"
        
        prompt += """
【生成要求】
1. 直接输出正文，无需开场白
2. 最大化使用知识库原文
3. 字数不足时使用扩写策略（制度流程细化、阶段分解、专业维度展开）
4. 输出结束时标记 [SECTION_END] 或 [CONTINUE] 
   - [SECTION_END]：本节内容已完成
   - [CONTINUE]：本节内容未完成，等待下次续写
"""
        return prompt


def main():
    """主函数：显示当前状态和下一步任务"""
    controller = GenerationController()
    
    print("=" * 60)
    print("【投标文件生成控制器】")
    print("=" * 60)
    
    status = controller.get_generation_status()
    
    print(f"\n总体进度：{status['total_current']:,} / {status['total_target']:,} 字 ({status['progress_percent']}%)")
    print(f"已完成章节：{status['completed_sections']} 个")
    
    print("\n各章进度：")
    for chapter, info in status['chapter_status'].items():
        bar_len = int(info['percent'] / 5)
        bar = "█" * bar_len + "░" * (20 - bar_len)
        print(f"  {chapter[:10]:10} [{bar}] {info['percent']:5.1f}% ({info['current']:,}/{info['target']:,})")
    
    print("\n" + "=" * 60)
    print("【当前任务】")
    print("=" * 60)
    
    task = status['current_task']
    print(f"\n章节：{task['chapter']}")
    print(f"小节：{task['section_id']} {task['section_title']}")
    if task['subsection_id']:
        print(f"子节：{task['subsection_id']} {task['subsection_title']}")
    print(f"\n字数：{task['current_word_count']:,} / {task['target_word_count']:,} (还需 {task['remaining']:,} 字)")
    
    print("\n" + "=" * 60)
    print("【续写提示词】")
    print("=" * 60)
    print(controller.generate_continuation_prompt())


if __name__ == "__main__":
    main()
