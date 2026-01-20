"""
📊 招投标知识增强模块
在 GraphRAG 基础上增加：
1. 结构化字段抽取
2. 条款号识别与链接
3. 冲突检测
4. 带引用的结构化输出
"""

import re
import json
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field, asdict

# ========== 招投标领域字段定义 ==========

# 核心字段（必须抽取）
CORE_FIELDS = {
    "项目名称": r"项目名称[：:]\s*(.+?)(?:\n|$)",
    "招标编号": r"招标编号[：:]\s*([A-Za-z0-9\-]+)",
    "招标人": r"招标人[：:]\s*(.+?)(?:\n|$)",
    "代理机构": r"(?:招标)?代理(?:机构)?[：:]\s*(.+?)(?:\n|$)",
    "控制价": r"(?:控制价|预算|概算)[：:约为]?\s*([\d,\.]+)\s*(?:万元|元)",
    "工期": r"(?:工期|工程期限)[：:约为]?\s*(\d+)\s*(?:天|日|个月)",
    "质量标准": r"(?:质量标准|质量要求)[：:]\s*(.+?)(?:\n|$)",
    "开标时间": r"开标时间[：:]\s*(\d{4}[-/年]\d{1,2}[-/月]\d{1,2})",
    "投标截止": r"(?:投标|递交)截止[时日期]*[：:]\s*(\d{4}[-/年]\d{1,2}[-/月]\d{1,2})",
}

# 资格条件字段
QUALIFICATION_FIELDS = {
    "企业资质": r"(?:企业资质|资质等级|资质要求)[：:]\s*(.+?)(?:\n|。|$)",
    "项目经理": r"项目经理.{0,20}(?:要求|资格|条件)[：:]\s*(.+?)(?:\n|。|$)",
    "技术负责人": r"技术负责人.{0,20}(?:要求|资格)[：:]\s*(.+?)(?:\n|。|$)",
    "类似业绩": r"(?:类似业绩|业绩要求)[：:]\s*(.+?)(?:\n|。|$)",
    "联合体": r"(?:联合体|是否允许联合体)[：:]\s*(允许|不允许|可以|不可以)",
    "信用要求": r"(?:信用要求|信用条件|诚信)[：:]\s*(.+?)(?:\n|。|$)",
}

# 否决项/废标条款
REJECTION_FIELDS = {
    "否决投标": r"(?:否决投标|废标)[情形条件]*[：:]\s*(.+?)(?:\n\n|$)",
    "资格审查": r"资格审查.{0,10}(?:不合格|不通过)[情形条件]*[：:]\s*(.+?)(?:\n\n|$)",
}

# 评分项
SCORING_FIELDS = {
    "技术评分": r"技术.{0,5}(?:评分|得分|分值)[：:]\s*(\d+)\s*分",
    "商务评分": r"商务.{0,5}(?:评分|得分|分值)[：:]\s*(\d+)\s*分",
    "价格评分": r"价格.{0,5}(?:评分|得分|分值)[：:]\s*(\d+)\s*分",
    "评标方法": r"评标(?:方法|办法)[：:]\s*(.+?)(?:\n|$)",
}


@dataclass
class ExtractedField:
    """抽取的字段"""
    name: str
    value: str
    source_file: str
    source_chunk: str = ""
    page_num: int = 0
    confidence: float = 1.0
    version_date: Optional[str] = None


@dataclass
class FieldConflict:
    """字段冲突"""
    field_name: str
    values: List[Dict[str, Any]]
    recommendation: str = ""
    

@dataclass
class StructuredResult:
    """结构化抽取结果"""
    project_info: Dict[str, Any] = field(default_factory=dict)
    qualification: Dict[str, Any] = field(default_factory=dict)
    rejection_rules: List[str] = field(default_factory=list)
    scoring: Dict[str, Any] = field(default_factory=dict)
    conflicts: List[FieldConflict] = field(default_factory=list)
    evidence: List[Dict[str, str]] = field(default_factory=list)


class BiddingKnowledgeExtractor:
    """招投标知识抽取器"""
    
    def __init__(self, graphrag_output_dir: str = None):
        self.graphrag_output_dir = Path(graphrag_output_dir) if graphrag_output_dir else None
        self.extracted_fields: Dict[str, List[ExtractedField]] = {}
        
    def extract_fields_from_text(
        self, 
        text: str, 
        source_file: str = "unknown",
        version_date: str = None
    ) -> Dict[str, List[ExtractedField]]:
        """从文本中抽取结构化字段"""
        
        all_fields = {
            **CORE_FIELDS,
            **QUALIFICATION_FIELDS,
            **REJECTION_FIELDS,
            **SCORING_FIELDS
        }
        
        results = {}
        
        for field_name, pattern in all_fields.items():
            matches = re.findall(pattern, text, re.MULTILINE | re.IGNORECASE)
            if matches:
                for match in matches:
                    value = match.strip() if isinstance(match, str) else match[0].strip()
                    if value:
                        if field_name not in results:
                            results[field_name] = []
                        
                        # 获取上下文
                        match_obj = re.search(pattern, text, re.MULTILINE | re.IGNORECASE)
                        if match_obj:
                            start = max(0, match_obj.start() - 100)
                            end = min(len(text), match_obj.end() + 100)
                            context = text[start:end]
                        else:
                            context = ""
                        
                        results[field_name].append(ExtractedField(
                            name=field_name,
                            value=value,
                            source_file=source_file,
                            source_chunk=context,
                            version_date=version_date
                        ))
        
        # 合并到总结果
        for field_name, fields in results.items():
            if field_name not in self.extracted_fields:
                self.extracted_fields[field_name] = []
            self.extracted_fields[field_name].extend(fields)
        
        return results
    
    def extract_clause_numbers(self, text: str) -> List[Dict[str, str]]:
        """抽取条款号"""
        # 匹配各种条款号格式
        patterns = [
            r'第([一二三四五六七八九十百]+)章',  # 第一章
            r'第([一二三四五六七八九十百]+)节',  # 第一节
            r'(\d+\.\d+(?:\.\d+)?)',  # 3.2.1
            r'([A-Z]\d+(?:\.\d+)?)',  # A3.2
        ]
        
        clauses = []
        for pattern in patterns:
            matches = re.finditer(pattern, text)
            for match in matches:
                # 获取条款内容（后续200字符）
                start = match.end()
                end = min(len(text), start + 200)
                content = text[start:end].split('\n')[0]
                
                clauses.append({
                    "clause_id": match.group(0),
                    "content_preview": content.strip(),
                    "position": match.start()
                })
        
        return clauses
    
    def detect_conflicts(self) -> List[FieldConflict]:
        """检测字段冲突"""
        conflicts = []
        
        for field_name, fields in self.extracted_fields.items():
            if len(fields) > 1:
                # 检查值是否不一致
                unique_values = set(f.value for f in fields)
                if len(unique_values) > 1:
                    # 有冲突
                    values = []
                    for f in fields:
                        values.append({
                            "value": f.value,
                            "source": f.source_file,
                            "date": f.version_date,
                            "context": f.source_chunk[:100] if f.source_chunk else ""
                        })
                    
                    # 推荐使用最新版本
                    dated_values = [v for v in values if v.get("date")]
                    if dated_values:
                        latest = max(dated_values, key=lambda x: x["date"])
                        recommendation = f"建议采用最新版本({latest['date']})的值: {latest['value']}"
                    else:
                        recommendation = "请人工核实，以最新招标文件为准"
                    
                    conflicts.append(FieldConflict(
                        field_name=field_name,
                        values=values,
                        recommendation=recommendation
                    ))
        
        return conflicts
    
    def get_structured_result(self) -> StructuredResult:
        """获取结构化结果"""
        result = StructuredResult()
        
        # 项目基本信息
        for field in ["项目名称", "招标编号", "招标人", "代理机构", "控制价", "工期", "质量标准", "开标时间", "投标截止"]:
            if field in self.extracted_fields and self.extracted_fields[field]:
                result.project_info[field] = self.extracted_fields[field][0].value
        
        # 资格条件
        for field in ["企业资质", "项目经理", "技术负责人", "类似业绩", "联合体", "信用要求"]:
            if field in self.extracted_fields and self.extracted_fields[field]:
                result.qualification[field] = self.extracted_fields[field][0].value
        
        # 否决项
        if "否决投标" in self.extracted_fields:
            for f in self.extracted_fields["否决投标"]:
                result.rejection_rules.append(f.value)
        
        # 评分
        for field in ["技术评分", "商务评分", "价格评分", "评标方法"]:
            if field in self.extracted_fields and self.extracted_fields[field]:
                result.scoring[field] = self.extracted_fields[field][0].value
        
        # 冲突
        result.conflicts = self.detect_conflicts()
        
        # 证据（所有抽取的字段及来源）
        for field_name, fields in self.extracted_fields.items():
            for f in fields:
                result.evidence.append({
                    "field": field_name,
                    "value": f.value,
                    "source": f.source_file,
                    "context": f.source_chunk[:150] if f.source_chunk else ""
                })
        
        return result
    
    def format_answer_with_evidence(
        self,
        answer: str,
        query: str,
        sources: List[Dict[str, str]] = None
    ) -> str:
        """格式化带引用的答案"""
        
        output = []
        output.append("## 📝 回答\n")
        output.append(answer)
        output.append("\n")
        
        # 添加结构化字段（如果有）
        result = self.get_structured_result()
        
        if result.project_info:
            output.append("\n## 📋 相关项目信息\n")
            output.append("| 字段 | 值 |")
            output.append("|------|-----|")
            for k, v in result.project_info.items():
                output.append(f"| {k} | {v} |")
        
        if result.qualification:
            output.append("\n## 📜 资格条件\n")
            output.append("| 条件 | 要求 |")
            output.append("|------|-----|")
            for k, v in result.qualification.items():
                output.append(f"| {k} | {v} |")
        
        # 添加冲突警告
        if result.conflicts:
            output.append("\n## ⚠️ 冲突提示\n")
            for conflict in result.conflicts:
                output.append(f"**{conflict.field_name}** 存在多个值：")
                for v in conflict.values:
                    output.append(f"  - `{v['value']}` (来源: {v['source']})")
                output.append(f"  - 💡 {conflict.recommendation}")
                output.append("")
        
        # 添加证据引用
        if sources or result.evidence:
            output.append("\n## 📚 证据来源\n")
            evidence_list = sources if sources else result.evidence[:5]
            for i, e in enumerate(evidence_list, 1):
                if isinstance(e, dict):
                    source = e.get('source', e.get('file', 'unknown'))
                    context = e.get('context', e.get('chunk', ''))[:100]
                    output.append(f"{i}. **{source}**")
                    if context:
                        output.append(f"   > {context}...")
        
        return "\n".join(output)


class GraphRAGEnhancer:
    """GraphRAG 增强器 - 在 GraphRAG 查询结果基础上增加结构化抽取"""
    
    def __init__(self, ragtest_dir: str):
        self.ragtest_dir = Path(ragtest_dir)
        self.input_dir = self.ragtest_dir / "input"
        self.output_dir = self.ragtest_dir / "output"
        self.extractor = BiddingKnowledgeExtractor(str(self.output_dir))
    
    def load_and_extract_all(self):
        """加载所有输入文件并抽取字段"""
        if not self.input_dir.exists():
            return
        
        for txt_file in self.input_dir.glob("*.txt"):
            with open(txt_file, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()
            
            # 尝试从文件名提取日期
            date_match = re.search(r'(\d{8})', txt_file.name)
            version_date = date_match.group(1) if date_match else None
            
            self.extractor.extract_fields_from_text(
                content,
                source_file=txt_file.name,
                version_date=version_date
            )
    
    def enhance_query_result(
        self,
        query: str,
        graphrag_result: str,
        retrieved_chunks: List[str] = None
    ) -> str:
        """增强 GraphRAG 查询结果"""
        
        # 从查询结果中也抽取字段
        self.extractor.extract_fields_from_text(
            graphrag_result,
            source_file="GraphRAG查询结果"
        )
        
        # 如果有检索到的 chunks，也进行抽取
        if retrieved_chunks:
            for i, chunk in enumerate(retrieved_chunks):
                self.extractor.extract_fields_from_text(
                    chunk,
                    source_file=f"检索片段{i+1}"
                )
        
        # 格式化输出
        return self.extractor.format_answer_with_evidence(
            answer=graphrag_result,
            query=query
        )
    
    def get_project_summary(self) -> Dict[str, Any]:
        """获取项目摘要（结构化信息）"""
        self.load_and_extract_all()
        result = self.extractor.get_structured_result()
        return asdict(result)


# ========== 测试 ==========

def test_extractor():
    """测试抽取器"""
    test_text = """
    项目名称：某市政道路改造工程造价咨询服务
    招标编号：ZFCG-2026-001
    招标人：某市住房和城乡建设局
    
    一、项目概况
    控制价：约1500万元
    工期：180天
    质量标准：合格
    
    二、投标人资格要求
    1. 企业资质：具有工程造价咨询甲级资质
    2. 项目经理要求：一级造价工程师，具有5年以上类似项目经验
    3. 类似业绩：近三年承担过2个及以上类似项目
    4. 联合体：不允许
    
    三、否决投标情形
    否决投标条件：
    - 未按要求缴纳投标保证金
    - 投标文件未按规定密封
    - 资质证书不符合要求
    
    四、评分标准
    技术评分：60分
    商务评分：20分
    价格评分：20分
    评标方法：综合评估法
    """
    
    extractor = BiddingKnowledgeExtractor()
    fields = extractor.extract_fields_from_text(test_text, "测试招标文件.pdf", "20260101")
    
    print("=== 抽取的字段 ===")
    for name, field_list in fields.items():
        for f in field_list:
            print(f"  {name}: {f.value}")
    
    print("\n=== 结构化结果 ===")
    result = extractor.get_structured_result()
    print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    
    print("\n=== 格式化输出 ===")
    formatted = extractor.format_answer_with_evidence(
        answer="该项目为市政道路改造工程造价咨询服务，控制价约1500万元，工期180天。",
        query="这个项目的基本情况是什么？"
    )
    print(formatted)


if __name__ == "__main__":
    test_extractor()
