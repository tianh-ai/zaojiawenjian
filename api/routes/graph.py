"""
知识图谱 API
提供图谱数据查询、可视化等功能
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional
from pathlib import Path

router = APIRouter()

# ========== 数据模型 ==========

class Entity(BaseModel):
    id: str
    type: str
    name: str
    description: Optional[str] = None

class Relationship(BaseModel):
    source: str
    target: str
    type: str
    description: Optional[str] = None

class Community(BaseModel):
    id: str
    title: str
    summary: Optional[str] = None
    level: int

class GraphData(BaseModel):
    entities: List[Entity]
    relationships: List[Relationship]
    communities: Optional[List[Community]] = None

# ========== 图谱接口 ==========

@router.get("/data", response_model=GraphData)
async def get_graph_data(
    limit: int = 100,
    include_communities: bool = False
):
    """
    获取知识图谱数据

    参数：
    - limit: 限制返回的实体数量
    - include_communities: 是否包含社区信息
    """
    try:
        import pandas as pd

        output_dir = Path("/Volumes/SSD/知识库/output")

        entities = []
        relationships = []
        communities = []

        # 读取实体
        entities_file = output_dir / "entities.parquet"
        if entities_file.exists():
            try:
                df = pd.read_parquet(entities_file)
                for _, row in df.head(limit).iterrows():
                    entities.append(Entity(
                        id=str(row.get('id', row.get('name', ''))),
                        type=str(row.get('type', 'unknown')),
                        name=str(row.get('name', 'unknown')),
                        description=str(row.get('description', '')) if pd.notna(row.get('description')) else None
                    ))
            except Exception as e:
                print(f"读取实体失败: {e}")

        # 读取关系
        relationships_file = output_dir / "relationships.parquet"
        if relationships_file.exists():
            try:
                df = pd.read_parquet(relationships_file)
                for _, row in df.head(limit * 2).iterrows():
                    relationships.append(Relationship(
                        source=str(row.get('source', '')),
                        target=str(row.get('target', '')),
                        type=str(row.get('type', 'related')),
                        description=str(row.get('description', '')) if pd.notna(row.get('description')) else None
                    ))
            except Exception as e:
                print(f"读取关系失败: {e}")

        # 读取社区
        if include_communities:
            communities_file = output_dir / "communities.parquet"
            if communities_file.exists():
                try:
                    df = pd.read_parquet(communities_file)
                    for _, row in df.head(limit // 2).iterrows():
                        communities.append(Community(
                            id=str(row.get('id', row.get('title', ''))),
                            title=str(row.get('title', 'unknown')),
                            summary=str(row.get('summary', '')) if pd.notna(row.get('summary')) else None,
                            level=int(row.get('level', 0))
                        ))
                except Exception as e:
                    print(f"读取社区失败: {e}")

        return GraphData(
            entities=entities,
            relationships=relationships,
            communities=communities if include_communities else None
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取图谱数据失败: {str(e)}")

@router.get("/search")
async def search_graph(
    query: str,
    limit: int = 20
):
    """
    在知识图谱中搜索实体

    参数：
    - query: 搜索关键词
    - limit: 返回结果数量
    """
    try:
        import pandas as pd

        output_dir = Path("/Volumes/SSD/知识库/output")
        entities_file = output_dir / "entities.parquet"

        if not entities_file.exists():
            raise HTTPException(status_code=404, detail="图谱数据不存在")

        df = pd.read_parquet(entities_file)

        # 搜索实体名称和描述
        mask = df['name'].str.contains(query, case=False, na=False)
        if 'description' in df.columns:
            mask |= df['description'].str.contains(query, case=False, na=False)

        results = df[mask].head(limit)

        entities = []
        for _, row in results.iterrows():
            entities.append({
                "id": str(row.get('id', row.get('name', ''))),
                "name": str(row.get('name', '')),
                "type": str(row.get('type', 'unknown')),
                "description": str(row.get('description', '')) if pd.notna(row.get('description')) else None
            })

        return {
            "query": query,
            "total": len(entities),
            "entities": entities
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"搜索失败: {str(e)}")

@router.get("/entity/{entity_id}")
async def get_entity_details(entity_id: str):
    """获取实体详细信息"""
    try:
        import pandas as pd

        output_dir = Path("/Volumes/SSD/知识库/output")

        # 查找实体
        entities_file = output_dir / "entities.parquet"
        if not entities_file.exists():
            raise HTTPException(status_code=404, detail="图谱数据不存在")

        df_entities = pd.read_parquet(entities_file)
        entity = df_entities[df_entities['id'] == entity_id]

        if entity.empty:
            entity = df_entities[df_entities['name'] == entity_id]

        if entity.empty:
            raise HTTPException(status_code=404, detail="实体不存在")

        entity_data = entity.iloc[0].to_dict()

        # 查找相关关系
        relationships_file = output_dir / "relationships.parquet"
        related = []

        if relationships_file.exists():
            df_rel = pd.read_parquet(relationships_file)

            # 作为 source 的关系
            outgoing = df_rel[df_rel['source'] == entity_id]
            if outgoing.empty:
                outgoing = df_rel[df_rel['source'] == entity_data.get('name', '')]

            for _, row in outgoing.iterrows():
                related.append({
                    "direction": "outgoing",
                    "type": str(row.get('type', 'related')),
                    "target": str(row.get('target', '')),
                    "description": str(row.get('description', '')) if pd.notna(row.get('description')) else None
                })

            # 作为 target 的关系
            incoming = df_rel[df_rel['target'] == entity_id]
            if incoming.empty:
                incoming = df_rel[df_rel['target'] == entity_data.get('name', '')]

            for _, row in incoming.iterrows():
                related.append({
                    "direction": "incoming",
                    "type": str(row.get('type', 'related')),
                    "source": str(row.get('source', '')),
                    "description": str(row.get('description', '')) if pd.notna(row.get('description')) else None
                })

        return {
            "entity": entity_data,
            "relationships": related
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取实体详情失败: {str(e)}")

@router.get("/stats")
async def get_graph_stats():
    """获取图谱统计信息"""
    try:
        output_dir = Path("/Volumes/SSD/知识库/output")

        stats = {
            "entities_count": 0,
            "relationships_count": 0,
            "communities_count": 0,
            "has_reports": False
        }

        # 统计实体
        entities_file = output_dir / "entities.parquet"
        if entities_file.exists():
            import pandas as pd
            df = pd.read_parquet(entities_file)
            stats["entities_count"] = len(df)

        # 统计关系
        relationships_file = output_dir / "relationships.parquet"
        if relationships_file.exists():
            import pandas as pd
            df = pd.read_parquet(relationships_file)
            stats["relationships_count"] = len(df)

        # 统计社区
        communities_file = output_dir / "communities.parquet"
        if communities_file.exists():
            import pandas as pd
            df = pd.read_parquet(communities_file)
            stats["communities_count"] = len(df)

        # 检查报告
        reports_file = output_dir / "community_reports.parquet"
        stats["has_reports"] = reports_file.exists()

        return stats
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取统计信息失败: {str(e)}")
