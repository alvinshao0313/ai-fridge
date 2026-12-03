"""推荐 v2：指定批次、选择范围、真实日期边界和计量不足。"""
from copy import deepcopy
from datetime import datetime, timezone, timedelta
import pytest
from app.recipes.engine import recommend, freshness
from app.recipes.routes import RecommendationRequest
from test_recipe_recommendations import lot, rec, pick, A, B, EGG, HOME


def test_pinned_batch_insufficient_cannot_borrow_other_batch():
    out=rec([lot('西红柿',100,id=A),lot('西红柿',900,id=B),lot('鸡蛋',None,2,id=EGG)],mode='selected',selected_lot_ids=[A])
    r=pick(out,'tomato-eggs');need=r['requirements'][0]
    assert r['fit']=='missing' and need['shortage_amount']==200
    assert [a['lot_id'] for a in need['allocations']]==[A]


def test_select_ingredient_allows_automatic_batch_allocation():
    a=lot('西红柿',100,id=A,ingredient_id='tomato',freshness={'state':'use_soon'})
    b=lot('西红柿',900,id=B,ingredient_id='tomato')
    e=lot('鸡蛋',None,2,id=EGG,ingredient_id='eggs')
    r=pick(rec([a,b,e],mode='selected',selected_ingredient_ids=['tomato','eggs']),'tomato-eggs')
    assert [a['amount'] for a in r['requirements'][0]['allocations']]==[100,200]


def test_only_selected_no_unselected_main_ingredients():
    out=rec([lot('西红柿'),lot('鸡蛋',None,2,id=EGG)],mode='selected',selected_lot_ids=[A],only_selected=True)
    assert out['items']==[]


def test_ambiguous_selection_not_silently_relaxed():
    out=rec([lot('西红柿'),lot('菠菜',id=B)],mode='selected',selected_lot_ids=[A,B])
    assert out['items']==[] and any('不会' in w for w in out['warnings'])


def test_time_and_pantry_exclusion_are_hard_constraints():
    lots=[lot('西红柿'),lot('鸡蛋',None,2,id=EGG)]
    assert not rec(lots,max_minutes=5)['items']
    assert not rec(lots,exclude_names=['食盐'])['items']


def test_alias_exclusion_resolves_to_standard_ingredient_id():
    foods=[{'id':'t','canonical_name':'西红柿','aliases':['番茄']},{'id':'e','canonical_name':'鸡蛋'}]
    out=rec([lot('西红柿',ingredient_id='t'),lot('鸡蛋',None,2,id=EGG,ingredient_id='e')],ingredients=foods,exclude_names=['番茄'])
    assert not any('西红柿' in [n['name'] for n in r['requirements']] for r in out['items'])


def test_timestamp_boundary_is_exact_and_timezone_aware():
    now=datetime(2026,12,3,12,tzinfo=timezone.utc)
    l=lot('西红柿',freshness={'source':'package_label','reference_until':'2026-12-03T20:00:00+08:00','state':'normal'})
    assert freshness(l,now.date(),now)['status']=='excluded'
    assert freshness(l,now.date(),now-timedelta(seconds=1))['status']=='use_soon'


def test_storage_change_requires_review_not_fake_refresh():
    l=lot('西红柿',freshness={'state':'normal','version':2,'storage_changed':True,'reference_until':'2027-01-01T00:00:00Z'})
    f=freshness(l,datetime(2026,12,3).date())
    assert f['status']=='unknown' and f['needs_review']


def test_recommendation_contains_stock_and_freshness_versions():
    l=lot('西红柿',version=4,freshness={'state':'use_soon','version':2})
    original=deepcopy(l)
    r=pick(rec([l,lot('鸡蛋',None,2,id=EGG)]),'tomato-eggs')
    a=r['requirements'][0]['allocations'][0]
    assert a['expected_version']==4 and a['expected_freshness_version']==2
    assert l==original


def test_http_empty_selection_fails_validation():
    with pytest.raises(ValueError): RecommendationRequest(household_id=HOME,mode='selected')


def test_invalid_selected_food_rejected():
    with pytest.raises(ValueError): rec([lot('西红柿')],mode='selected',selected_ingredient_ids=['foreign'])


def test_same_names_different_ids_do_not_cross_allocate():
    foods=[{'id':'standard','canonical_name':'西红柿'}]
    out=rec([lot('西红柿',ingredient_id='not-standard')],ingredients=foods)
    assert not out['items']


def test_minor_accent_does_not_dominate_full_stock_use():
    recipes=[{'id':'garnish','title':'点缀','servings':2,'minutes':5,'primary_ingredients':[{'name':'香菜','amount':2,'unit':'g','role':'accent'}],'pantry':[]},
             {'id':'full','title':'主料','servings':2,'minutes':10,'primary_ingredients':[{'name':'菠菜','amount':200,'unit':'g'}],'pantry':[]}]
    out=rec([lot('香菜',100,freshness={'state':'use_soon'}),lot('菠菜',200,id=B,freshness={'state':'use_soon'})],recipes=recipes)
    assert out['items'][0]['id']=='full'
