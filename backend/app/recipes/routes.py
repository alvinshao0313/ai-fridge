"""菜谱只读接口：读取持久化新鲜度与完整库存快照，不信任客户端伪造余量。"""
from copy import deepcopy
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.core.cloudbase_http import CloudBaseClient, get_cloudbase_client, require_test_access
from .engine import catalogue, recommend

router=APIRouter(tags=['菜谱 / Recipes'],dependencies=[Depends(require_test_access)])
Client=Annotated[CloudBaseClient,Depends(get_cloudbase_client)]

class RecommendationRequest(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    household_id: UUID
    mode: Literal['auto','selected']='auto'
    selected_lot_ids: list[UUID]=Field(default_factory=list,max_length=100)
    selected_ingredient_ids: list[UUID]=Field(default_factory=list,max_length=100)
    selection_match: Literal['all','any']='all'
    only_selected: bool=False
    servings: int=Field(2,ge=1,le=12)
    limit: int=Field(12,ge=1,le=50)
    only_available: bool=False
    max_minutes: int | None=Field(None,ge=1,le=480)
    exclude_names: list[str]=Field(default_factory=list,max_length=100)

    @model_validator(mode='after')
    def check_selection(self):
        if self.mode=='auto' and (self.selected_lot_ids or self.selected_ingredient_ids or self.only_selected):
            raise ValueError('自动模式不接受勾选条件')
        if self.mode=='selected' and not (self.selected_lot_ids or self.selected_ingredient_ids):
            raise ValueError('请在「吃什么」页选择至少一种在库食材')
        if any(not n or len(n)>120 for n in self.exclude_names):
            raise ValueError('排除食材名称无效')
        for ids in (self.selected_lot_ids,self.selected_ingredient_ids):
            if len(set(ids))!=len(ids):
                raise ValueError('选择的 ID 不应重复')
        return self


def compute(payload: RecommendationRequest,client: CloudBaseClient) -> dict:
    snapshot=client.rpc_v2('snapshot',{'household_id':str(payload.household_id)})
    if not isinstance(snapshot,dict) or str(snapshot.get('household_id'))!=str(payload.household_id):
        raise HTTPException(502,'上游库存范围不一致，已停止推荐')
    if snapshot.get('schema_version')!='recipes_cooking_v2':
        raise HTTPException(503,'请先执行菜谱与新鲜度增量迁移，不要重建业务库')
    lots=snapshot.get('lots',[])
    if any(str(l.get('household_id'))!=str(payload.household_id) for l in lots):
        raise HTTPException(502,'上游库存范围不一致，已停止推荐')
    try:
        now=datetime.fromisoformat(snapshot['as_of'].replace('Z','+00:00'))
        if now.tzinfo is None:
            raise ValueError('快照时间缺少时区')
        output=recommend(lots,ingredients=snapshot['ingredients'],now=now,
                         **payload.model_dump(exclude={'household_id'}))
    except (ValueError,KeyError) as exc:
        # 不回显上游原始异常、SQL或认证信息。
        raise HTTPException(422,'推荐条件与库存快照不匹配，请刷新后核对所选食材') from None
    output.update(household_id=str(payload.household_id),freshness_persisted=True,
                  freshness_source='server_snapshot',as_of=snapshot['as_of'])
    return output

@router.get('/recipes/recommendations')
def automatic(household_id: UUID,client: Client,servings: int=Query(2,ge=1,le=12),
              limit: int=Query(12,ge=1,le=50),only_available: bool=False,max_minutes: int | None=Query(None,ge=1,le=480)):
    return compute(RecommendationRequest(household_id=household_id,servings=servings,limit=limit,
                                        only_available=only_available,max_minutes=max_minutes),client)

@router.post('/recipes/recommendations')
def filtered(payload: RecommendationRequest,client: Client):
    """POST 是只读计算，不修改新鲜度或库存；无结果不会退回自动模式。"""
    return compute(payload,client)

@router.get('/recipes/{recipe_id}')
def detail(recipe_id: str):
    book=catalogue();recipe=next((r for r in book['recipes'] if r['id']==recipe_id),None)
    if recipe is None:
        raise HTTPException(404,'内置菜谱库暂未收录这道菜')
    return {**deepcopy(recipe),'catalogue_version':book.get('version',book['schema'])}
