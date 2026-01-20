"""
🏷️ 统一知识库标签管理系统
支持多层级标签、文档分类、高效检索
"""

import json
import hashlib
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Optional, Set
from dataclasses import dataclass, field, asdict
from enum import Enum


# ========== 标签层级定义 ==========

class TagLevel(Enum):
    """标签层级"""
    L1_DOMAIN = "domain"      # 领域：造价咨询、招标采购、审计...
    L2_PROJECT = "project"    # 项目：具体项目名
    L3_DOCTYPE = "doctype"    # 文档类型：招标文件、投标文件、合同...
    L4_CHAPTER = "chapter"    # 章节：技术标、商务标、资格审查...
    L5_TOPIC = "topic"        # 主题：工期、质量、安全、造价...


# 预定义标签树
TAG_TREE = {
    "造价咨询": {
        "项目类型": ["房建", "市政", "水利", "交通", "装饰"],
        "服务阶段": ["可研估算", "初设概算", "施工图预算", "招标控制价", "结算审核", "竣工决算"],
        "文档类型": ["咨询合同", "咨询报告", "工程量清单", "控制价文件", "结算审核报告"],
    },
    "招标采购": {
        "招标方式": ["公开招标", "邀请招标", "竞争性谈判", "询价采购", "单一来源"],
        "项目类型": ["工程", "货物", "服务"],
        "文档类型": ["招标公告", "招标文件", "澄清答疑", "评标报告", "中标通知"],
        "章节": ["投标邀请", "投标人须知", "评标办法", "合同条款", "技术要求", "资格审查"],
    },
    "投标响应": {
        "文档类型": ["投标函", "技术标", "商务标", "资格证明", "业绩证明"],
        "章节": ["综合服务方案", "技术方案", "质量保证", "进度计划", "人员配置", "应急预案"],
    },
    "合同管理": {
        "合同类型": ["施工合同", "咨询合同", "采购合同", "设计合同"],
        "文档类型": ["合同文本", "补充协议", "变更签证", "结算资料"],
    },
}


@dataclass
class DocumentTag:
    """文档标签"""
    tag_id: str
    level: str
    name: str
    parent_id: Optional[str] = None
    children: List[str] = field(default_factory=list)
    description: str = ""
    
    
@dataclass
class DocumentMetadata:
    """文档元数据"""
    doc_id: str                          # 文档唯一ID（基于内容hash）
    filename: str                        # 原始文件名
    title: str = ""                      # 文档标题
    
    # 多层级标签
    domain: str = ""                     # L1: 领域
    project_name: str = ""               # L2: 项目名称
    project_code: str = ""               # L2: 项目编号
    doc_type: str = ""                   # L3: 文档类型
    chapter: str = ""                    # L4: 章节
    topics: List[str] = field(default_factory=list)  # L5: 主题标签
    
    # 时间与版本
    version: str = "1.0"
    created_date: str = ""
    modified_date: str = ""
    source_date: str = ""                # 文档原始日期
    
    # 来源信息
    source: str = ""                     # 来源：内部/外部/历史
    author: str = ""
    
    # 内容统计
    char_count: int = 0
    chunk_count: int = 0
    
    # 自定义标签（灵活扩展）
    custom_tags: Dict[str, str] = field(default_factory=dict)
    
    # 质量标记
    is_verified: bool = False            # 是否已人工验证
    quality_score: float = 0.0           # 质量评分
    
    def to_filter_dict(self) -> Dict[str, Any]:
        """转换为可用于检索过滤的字典"""
        return {
            "domain": self.domain,
            "project_name": self.project_name,
            "project_code": self.project_code,
            "doc_type": self.doc_type,
            "chapter": self.chapter,
            "topics": self.topics,
            "source": self.source,
            "is_verified": self.is_verified,
        }


class TagManager:
    """标签管理器"""
    
    def __init__(self, storage_path: str):
        self.storage_path = Path(storage_path)
        self.storage_path.mkdir(parents=True, exist_ok=True)
        
        self.tags_file = self.storage_path / "tags.json"
        self.metadata_file = self.storage_path / "documents_metadata.json"
        
        self.tags: Dict[str, DocumentTag] = {}
        self.documents: Dict[str, DocumentMetadata] = {}
        
        self._load()
        self._init_default_tags()
    
    def _load(self):
        """加载已有数据"""
        if self.tags_file.exists():
            with open(self.tags_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                for tag_id, tag_data in data.items():
                    self.tags[tag_id] = DocumentTag(**tag_data)
        
        if self.metadata_file.exists():
            with open(self.metadata_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                for doc_id, doc_data in data.items():
                    self.documents[doc_id] = DocumentMetadata(**doc_data)
    
    def _save(self):
        """保存数据"""
        with open(self.tags_file, 'w', encoding='utf-8') as f:
            json.dump({k: asdict(v) for k, v in self.tags.items()}, f, ensure_ascii=False, indent=2)
        
        with open(self.metadata_file, 'w', encoding='utf-8') as f:
            json.dump({k: asdict(v) for k, v in self.documents.items()}, f, ensure_ascii=False, indent=2)
    
    def _init_default_tags(self):
        """初始化默认标签树"""
        for domain, categories in TAG_TREE.items():
            domain_id = f"domain:{domain}"
            if domain_id not in self.tags:
                self.tags[domain_id] = DocumentTag(
                    tag_id=domain_id,
                    level=TagLevel.L1_DOMAIN.value,
                    name=domain
                )
            
            for category, values in categories.items():
                for value in values:
                    tag_id = f"{domain}:{category}:{value}"
                    if tag_id not in self.tags:
                        self.tags[tag_id] = DocumentTag(
                            tag_id=tag_id,
                            level=TagLevel.L3_DOCTYPE.value,
                            name=value,
                            parent_id=domain_id
                        )
        
        self._save()
    
    def generate_doc_id(self, content: str) -> str:
        """基于内容生成文档ID"""
        return hashlib.md5(content.encode('utf-8')).hexdigest()[:16]
    
    def add_document(
        self,
        filename: str,
        content: str,
        domain: str = "",
        project_name: str = "",
        project_code: str = "",
        doc_type: str = "",
        chapter: str = "",
        topics: List[str] = None,
        source: str = "内部",
        **kwargs
    ) -> DocumentMetadata:
        """添加文档并设置标签"""
        
        doc_id = self.generate_doc_id(content)
        
        # 如果已存在，更新
        if doc_id in self.documents:
            existing = self.documents[doc_id]
            # 合并主题标签
            if topics:
                existing.topics = list(set(existing.topics + topics))
            existing.modified_date = datetime.now().isoformat()
            self._save()
            return existing
        
        # 创建新文档元数据
        metadata = DocumentMetadata(
            doc_id=doc_id,
            filename=filename,
            domain=domain,
            project_name=project_name,
            project_code=project_code,
            doc_type=doc_type,
            chapter=chapter,
            topics=topics or [],
            source=source,
            char_count=len(content),
            created_date=datetime.now().isoformat(),
            modified_date=datetime.now().isoformat(),
            **kwargs
        )
        
        self.documents[doc_id] = metadata
        self._save()
        
        return metadata
    
    def add_tag(
        self,
        name: str,
        level: TagLevel,
        parent_id: str = None,
        description: str = ""
    ) -> DocumentTag:
        """添加自定义标签"""
        tag_id = f"{level.value}:{name}"
        
        if tag_id in self.tags:
            return self.tags[tag_id]
        
        tag = DocumentTag(
            tag_id=tag_id,
            level=level.value,
            name=name,
            parent_id=parent_id,
            description=description
        )
        
        self.tags[tag_id] = tag
        
        # 更新父标签的children
        if parent_id and parent_id in self.tags:
            self.tags[parent_id].children.append(tag_id)
        
        self._save()
        return tag
    
    def tag_document(self, doc_id: str, tag_ids: List[str]):
        """为文档添加标签"""
        if doc_id not in self.documents:
            return
        
        doc = self.documents[doc_id]
        for tag_id in tag_ids:
            if tag_id in self.tags:
                tag = self.tags[tag_id]
                if tag.name not in doc.topics:
                    doc.topics.append(tag.name)
        
        self._save()
    
    def search_by_tags(
        self,
        domain: str = None,
        project_name: str = None,
        doc_type: str = None,
        topics: List[str] = None,
        source: str = None
    ) -> List[DocumentMetadata]:
        """按标签搜索文档"""
        results = []
        
        for doc in self.documents.values():
            match = True
            
            if domain and doc.domain != domain:
                match = False
            if project_name and doc.project_name != project_name:
                match = False
            if doc_type and doc.doc_type != doc_type:
                match = False
            if source and doc.source != source:
                match = False
            if topics:
                if not set(topics).intersection(set(doc.topics)):
                    match = False
            
            if match:
                results.append(doc)
        
        return results
    
    def get_all_domains(self) -> List[str]:
        """获取所有领域"""
        return list(set(doc.domain for doc in self.documents.values() if doc.domain))
    
    def get_all_projects(self) -> List[str]:
        """获取所有项目"""
        return list(set(doc.project_name for doc in self.documents.values() if doc.project_name))
    
    def get_all_doc_types(self) -> List[str]:
        """获取所有文档类型"""
        return list(set(doc.doc_type for doc in self.documents.values() if doc.doc_type))
    
    def get_all_topics(self) -> Set[str]:
        """获取所有主题标签"""
        topics = set()
        for doc in self.documents.values():
            topics.update(doc.topics)
        return topics
    
    def get_tag_tree(self) -> Dict[str, Any]:
        """获取标签树结构"""
        tree = {}
        
        # 按层级组织
        for tag in self.tags.values():
            level = tag.level
            if level not in tree:
                tree[level] = {}
            
            if tag.parent_id:
                parent_name = self.tags[tag.parent_id].name if tag.parent_id in self.tags else "其他"
                if parent_name not in tree[level]:
                    tree[level][parent_name] = []
                tree[level][parent_name].append(tag.name)
            else:
                if "root" not in tree[level]:
                    tree[level]["root"] = []
                tree[level]["root"].append(tag.name)
        
        return tree
    
    def get_statistics(self) -> Dict[str, Any]:
        """获取统计信息"""
        return {
            "total_documents": len(self.documents),
            "total_tags": len(self.tags),
            "domains": self.get_all_domains(),
            "projects": self.get_all_projects(),
            "doc_types": self.get_all_doc_types(),
            "topics_count": len(self.get_all_topics()),
            "total_chars": sum(doc.char_count for doc in self.documents.values()),
            "verified_count": sum(1 for doc in self.documents.values() if doc.is_verified),
        }
    
    def export_for_graphrag(self) -> List[Dict[str, Any]]:
        """导出为 GraphRAG 可用的元数据格式"""
        result = []
        for doc in self.documents.values():
            result.append({
                "id": doc.doc_id,
                "filename": doc.filename,
                "metadata": doc.to_filter_dict(),
                "attributes": {
                    "title": doc.title,
                    "domain": doc.domain,
                    "project": doc.project_name,
                    "type": doc.doc_type,
                    "topics": ",".join(doc.topics),
                    "source": doc.source,
                    "date": doc.source_date or doc.created_date,
                }
            })
        return result


class AutoTagger:
    """自动标签器 - 基于内容自动识别标签"""
    
    # 领域关键词
    DOMAIN_KEYWORDS = {
        "造价咨询": ["造价", "概算", "预算", "结算", "决算", "清单", "定额", "审核"],
        "招标采购": ["招标", "投标", "采购", "评标", "中标", "招标文件", "投标文件"],
        "合同管理": ["合同", "协议", "条款", "履约", "违约", "索赔", "变更"],
        "工程管理": ["施工", "监理", "验收", "质量", "安全", "进度", "现场"],
    }
    
    # 文档类型关键词
    DOCTYPE_KEYWORDS = {
        "招标文件": ["招标文件", "招标公告", "投标邀请", "投标人须知"],
        "投标文件": ["投标文件", "投标函", "技术标", "商务标"],
        "合同": ["合同", "协议书", "合同条款"],
        "报告": ["报告", "分析", "总结", "汇报"],
        "方案": ["方案", "计划", "措施", "预案"],
        "清单": ["清单", "工程量", "报价", "价格"],
    }
    
    # 主题关键词
    TOPIC_KEYWORDS = {
        "造价控制": ["造价控制", "投资控制", "成本控制", "费用控制"],
        "质量管理": ["质量", "质量标准", "质量控制", "质量保证"],
        "进度管理": ["进度", "工期", "工程期限", "时间节点"],
        "安全管理": ["安全", "安全生产", "安全措施", "应急"],
        "合规管理": ["合规", "法律", "法规", "规范", "标准"],
        "人员管理": ["人员", "团队", "项目经理", "技术负责人"],
        "风险管理": ["风险", "风险控制", "风险识别", "风险防范"],
    }
    
    @classmethod
    def auto_tag(cls, content: str, filename: str = "") -> Dict[str, Any]:
        """自动识别标签"""
        result = {
            "domain": "",
            "doc_type": "",
            "topics": [],
            "confidence": {}
        }
        
        content_lower = content.lower()
        
        # 识别领域
        domain_scores = {}
        for domain, keywords in cls.DOMAIN_KEYWORDS.items():
            score = sum(1 for kw in keywords if kw in content)
            if score > 0:
                domain_scores[domain] = score
        
        if domain_scores:
            result["domain"] = max(domain_scores, key=domain_scores.get)
            result["confidence"]["domain"] = domain_scores[result["domain"]] / len(cls.DOMAIN_KEYWORDS[result["domain"]])
        
        # 识别文档类型
        doctype_scores = {}
        for doctype, keywords in cls.DOCTYPE_KEYWORDS.items():
            score = sum(1 for kw in keywords if kw in content)
            if score > 0:
                doctype_scores[doctype] = score
        
        if doctype_scores:
            result["doc_type"] = max(doctype_scores, key=doctype_scores.get)
            result["confidence"]["doc_type"] = doctype_scores[result["doc_type"]] / len(cls.DOCTYPE_KEYWORDS[result["doc_type"]])
        
        # 识别主题
        for topic, keywords in cls.TOPIC_KEYWORDS.items():
            if any(kw in content for kw in keywords):
                result["topics"].append(topic)
        
        # 从文件名识别
        if filename:
            if "招标" in filename:
                result["doc_type"] = result["doc_type"] or "招标文件"
            elif "投标" in filename:
                result["doc_type"] = result["doc_type"] or "投标文件"
            elif "合同" in filename:
                result["doc_type"] = result["doc_type"] or "合同"
            elif "方案" in filename:
                result["doc_type"] = result["doc_type"] or "方案"
        
        return result


# ========== 测试 ==========

def test_tag_manager():
    """测试标签管理器"""
    import tempfile
    
    with tempfile.TemporaryDirectory() as tmpdir:
        manager = TagManager(tmpdir)
        
        # 模拟文档内容
        doc1_content = """
        项目名称：某市政道路工程造价咨询
        本项目为全过程工程造价咨询服务，包括投资估算、概算审核、预算审核、
        招标控制价编制、结算审核等阶段的造价咨询工作。
        """
        
        doc2_content = """
        招标文件
        第一章 投标邀请
        本项目采用公开招标方式，现邀请符合资格条件的投标人参加投标。
        工期要求：180天
        质量标准：合格
        """
        
        # 自动标签
        tags1 = AutoTagger.auto_tag(doc1_content, "造价咨询方案.docx")
        tags2 = AutoTagger.auto_tag(doc2_content, "招标文件.pdf")
        
        print("=== 自动标签识别 ===")
        print(f"文档1: {json.dumps(tags1, ensure_ascii=False, indent=2)}")
        print(f"文档2: {json.dumps(tags2, ensure_ascii=False, indent=2)}")
        
        # 添加文档
        meta1 = manager.add_document(
            filename="造价咨询方案.docx",
            content=doc1_content,
            domain=tags1["domain"],
            doc_type=tags1["doc_type"],
            topics=tags1["topics"],
            project_name="某市政道路工程",
            project_code="SP-2026-001"
        )
        
        meta2 = manager.add_document(
            filename="招标文件.pdf",
            content=doc2_content,
            domain=tags2["domain"],
            doc_type=tags2["doc_type"],
            topics=tags2["topics"],
            project_name="某市政道路工程",
            project_code="SP-2026-001"
        )
        
        print("\n=== 文档元数据 ===")
        print(f"文档1 ID: {meta1.doc_id}")
        print(f"文档2 ID: {meta2.doc_id}")
        
        # 搜索
        print("\n=== 按标签搜索 ===")
        results = manager.search_by_tags(project_name="某市政道路工程")
        print(f"项目「某市政道路工程」下有 {len(results)} 个文档")
        
        results = manager.search_by_tags(domain="招标采购")
        print(f"领域「招标采购」下有 {len(results)} 个文档")
        
        # 统计
        print("\n=== 统计信息 ===")
        stats = manager.get_statistics()
        print(json.dumps(stats, ensure_ascii=False, indent=2))
        
        # 导出
        print("\n=== GraphRAG 导出格式 ===")
        export = manager.export_for_graphrag()
        print(json.dumps(export[:1], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    test_tag_manager()
