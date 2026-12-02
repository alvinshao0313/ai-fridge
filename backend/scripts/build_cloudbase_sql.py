"""生成可一次粘贴到 CloudBase SQL 编辑器的初始化文件，不连接任何数据库。"""
import argparse
import json
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


def build_sql() -> str:
    folder = BACKEND / 'cloudbase' / 'sql'
    seeds = BACKEND.parent / 'data' / 'ingredients' / 'common_ingredients.json'
    if not seeds.exists():
        seeds = BACKEND / 'data' / 'ingredients' / 'common_ingredients.json'
    records = json.loads(seeds.read_text(encoding='utf-8'))
    seed_json = json.dumps(records, ensure_ascii=False)
    assert '$seed$' not in seed_json
    sql = '''-- AI Fridge CloudBase HTTP v1。仅用于空业务库或本脚本已初始化的数据库。
-- 在 CloudBase PostgreSQL SQL 编辑器以管理员身份执行全部内容。
-- 不含密码、不创建云资源、不改套餐；出错时事务回滚，不清空已有库存。
BEGIN;
SET LOCAL search_path = public, pg_catalog;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '60s';
SELECT pg_advisory_xact_lock(hashtextextended('ai-fridge:http-installer',0));
'''
    sql += (folder/'001_schema.sql').read_text(encoding='utf-8')
    sql += '\n' + (folder/'002_rpc.sql').read_text(encoding='utf-8')
    sql += '''
-- 幂等种子导入：已有标准食材及用户修改不被覆盖。
DO $seed_block$
DECLARE rec jsonb; v_seed_id uuid; alias_name text;
BEGIN
  FOR rec IN SELECT * FROM jsonb_array_elements($seed$''' + seed_json + '''$seed$::jsonb) LOOP
    INSERT INTO public.ingredients(canonical_name,category,default_unit,countable,density_g_per_unit)
      VALUES(rec->>'canonical_name',rec->>'category',rec->>'default_unit',
             (rec->>'countable')::boolean,(rec->>'density_g_per_unit')::numeric)
      ON CONFLICT(canonical_name) DO NOTHING;
    SELECT id INTO v_seed_id FROM public.ingredients WHERE canonical_name=rec->>'canonical_name';
    FOR alias_name IN SELECT jsonb_array_elements_text(rec->'aliases') LOOP
      INSERT INTO public.ingredient_aliases(ingredient_id,alias,source)
        VALUES(v_seed_id,alias_name,'builtin_seed') ON CONFLICT(ingredient_id,alias) DO NOTHING;
    END LOOP;
  END LOOP;
END
$seed_block$;
'''
    tables = ['households','ingredients','ingredient_aliases','storage_locations','ingredient_batches',
              'inventory_lots','inventory_events','freshness_profiles','shopping_imports','shopping_import_items',
              'ai_fridge_http_versions','ai_fridge_http_settings','ai_fridge_http_requests']
    for table in tables:
        sql += f'ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY;\n'
        sql += f'REVOKE ALL ON public.{table} FROM PUBLIC;\n'
        # 仅收回本项目对象的前端权限，不改环境全局默认授权。
        for role in ['anon','authenticated']:
            sql += f"DO $roles$ BEGIN IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname='{role}') THEN REVOKE ALL ON public.{table} FROM {role}; END IF; END $roles$;\n"
        perms = 'SELECT, INSERT' if table == 'inventory_events' else 'SELECT, INSERT, UPDATE'
        sql += f'GRANT {perms} ON public.{table} TO service_role;\n'
    sql += 'GRANT USAGE ON SCHEMA public TO service_role;\n'
    for fn in ['ai_fridge_v1(text,jsonb,text)','ai_fridge_batch_json(uuid)','ai_fridge_event_immutable()']:
        sql += f'REVOKE ALL ON FUNCTION public.{fn} FROM PUBLIC;\n'
        for role in ['anon','authenticated']:
            sql += f"DO $roles$ BEGIN IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname='{role}') THEN REVOKE ALL ON FUNCTION public.{fn} FROM {role}; END IF; END $roles$;\n"
        sql += f'GRANT EXECUTE ON FUNCTION public.{fn} TO service_role;\n'
    sql += '''
INSERT INTO public.ai_fridge_http_versions(version) VALUES('cloudbase_http_v1') ON CONFLICT DO NOTHING;
NOTIFY pgrst, 'reload schema';
COMMIT;
SELECT 'cloudbase_http_v1' AS schema_version, count(*) AS ingredient_count FROM public.ingredients;
'''
    return sql


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(build_sql(), encoding='utf-8')
    print(f'已生成初始化 SQL：{args.output}')
