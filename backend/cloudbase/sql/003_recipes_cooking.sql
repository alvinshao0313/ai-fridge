-- 增量迁移：只适用于已安装 cloudbase_http_v1 的 AI Fridge 数据库。
-- 不重建、不清空业务表；整段在事务中执行。无需新增任何云资源。
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '60s';
SELECT pg_advisory_xact_lock(hashtextextended('ai-fridge:http-installer',0));
DO $guard$ BEGIN
  IF to_regclass('public.ai_fridge_http_versions') IS NULL THEN
    RAISE EXCEPTION '请先安装 cloudbase_http_v1；已有业务库不得重新初始化';
  END IF;
  IF NOT EXISTS(SELECT 1 FROM public.ai_fridge_http_versions WHERE version='cloudbase_http_v1') THEN
    RAISE EXCEPTION 'cloudbase_http_v1 版本标记缺失，迁移已取消';
  END IF;
  IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='service_role') THEN
    RAISE EXCEPTION '缺少 CloudBase 服务端角色，不扩大 PUBLIC 权限';
  END IF;
END $guard$;

CREATE TABLE IF NOT EXISTS public.ai_fridge_lot_freshness (
  lot_id uuid PRIMARY KEY REFERENCES public.inventory_lots(id),
  state text NOT NULL CHECK(state IN ('unknown','normal','use_soon','do_not_use')),
  reference_until timestamptz,
  source text NOT NULL CHECK(source IN ('user','package_label')),
  condition text NOT NULL DEFAULT 'unknown' CHECK(condition IN ('unknown','intact','opened','cut','thawed','cooked')),
  note varchar(500) NOT NULL DEFAULT '',
  storage_location_id_at_review uuid,
  version integer NOT NULL CHECK(version>0),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CHECK(reference_until IS NULL OR isfinite(reference_until))
);
CREATE TABLE IF NOT EXISTS public.ai_fridge_freshness_history (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  lot_id uuid NOT NULL REFERENCES public.inventory_lots(id),
  version integer NOT NULL,
  record jsonb NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(lot_id,version)
);
CREATE TABLE IF NOT EXISTS public.ai_fridge_cooking_sessions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  household_id uuid NOT NULL REFERENCES public.households(id),
  recipe_id varchar(120), catalogue_version varchar(80),
  note varchar(500) NOT NULL DEFAULT '',
  status text NOT NULL DEFAULT 'confirmed' CHECK(status IN ('confirmed','reversing','reversed')),
  created_at timestamptz NOT NULL DEFAULT now(), reversed_at timestamptz
);
CREATE INDEX IF NOT EXISTS ix_fridge_cooking_household ON public.ai_fridge_cooking_sessions(household_id,created_at);
CREATE TABLE IF NOT EXISTS public.ai_fridge_cooking_items (
  session_id uuid NOT NULL REFERENCES public.ai_fridge_cooking_sessions(id),
  lot_id uuid NOT NULL REFERENCES public.inventory_lots(id),
  event_id uuid UNIQUE NOT NULL REFERENCES public.inventory_events(id),
  PRIMARY KEY(session_id,lot_id)
);

-- 统一一次读取库存、食材、别名与新鲜度，避免原先词典 LIMIT 100 丢食材。
CREATE OR REPLACE FUNCTION public.ai_fridge_kitchen_snapshot(p_house uuid)
RETURNS jsonb LANGUAGE sql STABLE SECURITY INVOKER
SET search_path=pg_catalog,public AS $fn$
WITH RECURSIVE paths AS (
  SELECT s.id,s.name::text AS path,ARRAY[s.id] AS visited
  FROM public.storage_locations s WHERE s.household_id=p_house AND s.parent_id IS NULL
  UNION ALL
  SELECT s.id,p.path || ' / ' || s.name,p.visited || s.id
  FROM public.storage_locations s JOIN paths p ON s.parent_id=p.id
  WHERE s.household_id=p_house AND NOT s.id=ANY(p.visited) AND cardinality(p.visited)<32
)
SELECT jsonb_build_object(
  'household_id',p_house,'schema_version','recipes_cooking_v2','as_of',statement_timestamp(),
  'ingredients',COALESCE((SELECT jsonb_agg(to_jsonb(i) || jsonb_build_object('aliases',
    COALESCE((SELECT jsonb_agg(a.alias ORDER BY a.alias) FROM public.ingredient_aliases a WHERE a.ingredient_id=i.id),'[]'::jsonb)) ORDER BY i.canonical_name)
    FROM public.ingredients i),'[]'::jsonb),
  'lots',COALESCE((SELECT jsonb_agg(to_jsonb(l) || jsonb_build_object(
    'household_id',b.household_id,'ingredient_id',b.ingredient_id,'ingredient_name',i.canonical_name,
    'purchased_at',b.purchased_at,'initial_weight_g',b.initial_weight_g,'initial_count',b.initial_count,
    'storage_path',COALESCE(p.path,s.name,'暂未分配'),'storage_type',s.storage_type,
    'freshness',CASE WHEN f.lot_id IS NULL THEN jsonb_build_object('state','unknown','version',0,'source','unknown')
      ELSE to_jsonb(f) || jsonb_build_object('storage_changed',f.storage_location_id_at_review IS DISTINCT FROM l.storage_location_id) END)
    ORDER BY b.purchased_at,l.id)
    FROM public.inventory_lots l JOIN public.ingredient_batches b ON b.id=l.batch_id
    JOIN public.ingredients i ON i.id=b.ingredient_id
    LEFT JOIN public.ai_fridge_lot_freshness f ON f.lot_id=l.id
    LEFT JOIN public.storage_locations s ON s.id=l.storage_location_id
    LEFT JOIN paths p ON p.id=l.storage_location_id WHERE b.household_id=p_house),'[]'::jsonb)
);
$fn$;

CREATE OR REPLACE FUNCTION public.ai_fridge_cooking_json(p_id uuid)
RETURNS jsonb LANGUAGE sql STABLE SECURITY INVOKER SET search_path=pg_catalog,public AS $fn$
SELECT to_jsonb(s) || jsonb_build_object('items',COALESCE((
  SELECT jsonb_agg(jsonb_build_object('lot_id',ci.lot_id,'event',to_jsonb(e),
    'reversal_event_id',r.id,'current_count',l.current_count,'current_weight_g',l.current_weight_g,'version',l.version)
    ORDER BY ci.lot_id)
  FROM public.ai_fridge_cooking_items ci JOIN public.inventory_events e ON e.id=ci.event_id
  JOIN public.inventory_lots l ON l.id=ci.lot_id
  LEFT JOIN public.inventory_events r ON r.reversed_event_id=ci.event_id WHERE ci.session_id=s.id
),'[]'::jsonb)) FROM public.ai_fridge_cooking_sessions s WHERE s.id=p_id;
$fn$;

-- 旧单事件冲正接口不能拆开撤销一餐；触发器异常会同时回滚旧接口的库存更新。
CREATE OR REPLACE FUNCTION public.ai_fridge_guard_meal_reverse()
RETURNS trigger LANGUAGE plpgsql SECURITY INVOKER SET search_path=pg_catalog,public AS $fn$
BEGIN
  IF NEW.reversed_event_id IS NOT NULL AND EXISTS(
    SELECT 1 FROM public.ai_fridge_cooking_items i JOIN public.ai_fridge_cooking_sessions s ON s.id=i.session_id
    WHERE i.event_id=NEW.reversed_event_id AND s.status<>'reversing'
  ) THEN RAISE EXCEPTION USING ERRCODE='PT409',MESSAGE='COOKING_SESSION_REQUIRED'; END IF;
  RETURN NEW;
END $fn$;
DO $trigger$ BEGIN
  IF NOT EXISTS(SELECT 1 FROM pg_trigger WHERE tgrelid='public.inventory_events'::regclass AND tgname='ai_fridge_guard_meal_reverse') THEN
    CREATE TRIGGER ai_fridge_guard_meal_reverse BEFORE INSERT ON public.inventory_events
    FOR EACH ROW EXECUTE FUNCTION public.ai_fridge_guard_meal_reverse();
  END IF;
END $trigger$;

CREATE OR REPLACE FUNCTION public.ai_fridge_v2(p_action text,p_payload jsonb DEFAULT '{}'::jsonb,p_idempotency_key text DEFAULT NULL)
RETURNS jsonb LANGUAGE plpgsql VOLATILE SECURITY INVOKER
SET search_path=pg_catalog,public SET lock_timeout='3s' AS $fn$
DECLARE
  h uuid; sid uuid; lid uuid; row_count integer; n integer;
  l public.inventory_lots%ROWTYPE; f public.ai_fridge_lot_freshness%ROWTYPE;
  s public.ai_fridge_cooking_sessions%ROWTYPE; e public.inventory_events%ROWTYPE;
  saved public.ai_fridge_http_requests%ROWTYPE;
  line jsonb; req jsonb; result jsonb; w numeric; c numeric;
BEGIN
  IF p_action IS NULL OR p_payload IS NULL OR jsonb_typeof(p_payload)<>'object'
     OR octet_length(p_payload::text)>30000 THEN RAISE EXCEPTION USING ERRCODE='PT422',MESSAGE='INVALID_INPUT'; END IF;
  h=(p_payload->>'household_id')::uuid;
  IF h IS NULL OR NOT EXISTS(SELECT 1 FROM public.households WHERE id=h) THEN
    RAISE EXCEPTION USING ERRCODE='PT404',MESSAGE='NOT_FOUND';
  END IF;
  IF p_action='snapshot' THEN
    SELECT count(*) INTO n FROM public.inventory_lots il JOIN public.ingredient_batches b ON b.id=il.batch_id WHERE b.household_id=h;
    IF n>10000 THEN RAISE EXCEPTION USING ERRCODE='PT422',MESSAGE='SNAPSHOT_TOO_LARGE'; END IF;
    RETURN public.ai_fridge_kitchen_snapshot(h);
  ELSIF p_action='list_cooking' THEN
    SELECT COALESCE(jsonb_agg(public.ai_fridge_cooking_json(x.id) ORDER BY x.created_at DESC,x.id),'[]'::jsonb) INTO result
      FROM (SELECT id,created_at FROM public.ai_fridge_cooking_sessions WHERE household_id=h ORDER BY created_at DESC,id LIMIT 100) x;
    RETURN result;
  END IF;
  IF p_action NOT IN ('set_freshness','confirm_cooking','reverse_cooking') THEN
    RAISE EXCEPTION USING ERRCODE='PT422',MESSAGE='INVALID_INPUT';
  END IF;
  IF p_idempotency_key IS NULL OR length(btrim(p_idempotency_key)) NOT BETWEEN 1 AND 100 THEN
    RAISE EXCEPTION USING ERRCODE='PT422',MESSAGE='IDEMPOTENCY_REQUIRED';
  END IF;
  -- 与 v1 同作用域锁：不同接口复用同一键也必须报冲突。
  PERFORM pg_advisory_xact_lock(hashtextextended(h::text || ':' || p_idempotency_key,0));
  req=jsonb_build_object('action','v2:' || p_action,'payload',p_payload);
  SELECT * INTO saved FROM public.ai_fridge_http_requests WHERE household_id=h AND idempotency_key=p_idempotency_key;
  IF FOUND THEN
    IF saved.request<>req THEN RAISE EXCEPTION USING ERRCODE='PT409',MESSAGE='IDEMPOTENCY_CONFLICT'; END IF;
    RETURN saved.response;
  END IF;

  IF p_action='set_freshness' THEN
    lid=(p_payload->>'lot_id')::uuid;
    SELECT il.* INTO l FROM public.inventory_lots il JOIN public.ingredient_batches b ON b.id=il.batch_id
      WHERE il.id=lid AND b.household_id=h FOR UPDATE OF il;
    IF NOT FOUND THEN RAISE EXCEPTION USING ERRCODE='PT404',MESSAGE='NOT_FOUND'; END IF;
    SELECT * INTO f FROM public.ai_fridge_lot_freshness WHERE lot_id=lid;
    IF p_payload->>'expected_version' IS NULL OR (p_payload->>'expected_version')::int<>COALESCE(f.version,0) THEN
      RAISE EXCEPTION USING ERRCODE='PT409',MESSAGE='STALE_FRESHNESS';
    END IF;
    IF p_payload->>'state' IS NULL OR p_payload->>'state' NOT IN ('unknown','normal','use_soon','do_not_use')
      OR p_payload->>'source' IS NULL OR p_payload->>'source' NOT IN ('user','package_label')
      OR COALESCE(p_payload->>'condition','unknown') NOT IN ('unknown','intact','opened','cut','thawed','cooked') THEN
      RAISE EXCEPTION USING ERRCODE='PT422',MESSAGE='INVALID_INPUT';
    END IF;
    INSERT INTO public.ai_fridge_lot_freshness(lot_id,state,reference_until,source,condition,note,storage_location_id_at_review,version)
      VALUES(lid,p_payload->>'state',(p_payload->>'reference_until')::timestamptz,p_payload->>'source',
        COALESCE(p_payload->>'condition','unknown'),COALESCE(p_payload->>'note',''),l.storage_location_id,COALESCE(f.version,0)+1)
      ON CONFLICT(lot_id) DO UPDATE SET state=excluded.state,reference_until=excluded.reference_until,source=excluded.source,
        condition=excluded.condition,note=excluded.note,storage_location_id_at_review=excluded.storage_location_id_at_review,
        version=excluded.version,updated_at=now() RETURNING * INTO f;
    result=to_jsonb(f);
    INSERT INTO public.ai_fridge_freshness_history(lot_id,version,record) VALUES(lid,f.version,result);

  ELSIF p_action='confirm_cooking' THEN
    IF jsonb_typeof(p_payload->'items') IS DISTINCT FROM 'array' OR jsonb_array_length(p_payload->'items') NOT BETWEEN 1 AND 50 THEN
      RAISE EXCEPTION USING ERRCODE='PT422',MESSAGE='INVALID_INPUT';
    END IF;
    IF EXISTS(SELECT 1 FROM jsonb_array_elements(p_payload->'items') x WHERE jsonb_typeof(x)<>'object' OR x->>'lot_id' IS NULL)
       OR (SELECT count(DISTINCT (x->>'lot_id')::uuid) FROM jsonb_array_elements(p_payload->'items') x)<>jsonb_array_length(p_payload->'items') THEN
      RAISE EXCEPTION USING ERRCODE='PT422',MESSAGE='DUPLICATE_LOT';
    END IF;
    -- 所有事务按同一 UUID 顺序锁库存；锁住后再统一验证，避免超扣和交叉锁死。
    PERFORM il.id FROM public.inventory_lots il JOIN public.ingredient_batches b ON b.id=il.batch_id
      WHERE b.household_id=h AND il.id IN (SELECT (x->>'lot_id')::uuid FROM jsonb_array_elements(p_payload->'items') x)
      ORDER BY il.id FOR UPDATE OF il;
    GET DIAGNOSTICS row_count=ROW_COUNT;
    IF row_count<>jsonb_array_length(p_payload->'items') THEN RAISE EXCEPTION USING ERRCODE='PT404',MESSAGE='NOT_FOUND'; END IF;
    FOR line IN SELECT x FROM jsonb_array_elements(p_payload->'items') x LOOP
      SELECT * INTO l FROM public.inventory_lots WHERE id=(line->>'lot_id')::uuid;
      SELECT * INTO f FROM public.ai_fridge_lot_freshness WHERE lot_id=l.id;
      IF line->>'expected_version' IS NULL OR (line->>'expected_version')::int<>l.version THEN
        RAISE EXCEPTION USING ERRCODE='PT409',MESSAGE='STALE_INVENTORY';
      END IF;
      IF line->>'expected_freshness_version' IS NULL OR (line->>'expected_freshness_version')::int<>COALESCE(f.version,0) THEN
        RAISE EXCEPTION USING ERRCODE='PT409',MESSAGE='STALE_FRESHNESS';
      END IF;
      IF f.state='do_not_use' OR f.reference_until<=now() THEN
        RAISE EXCEPTION USING ERRCODE='PT409',MESSAGE='LOT_NOT_USABLE';
      END IF;
      IF f.lot_id IS NOT NULL AND f.storage_location_id_at_review IS DISTINCT FROM l.storage_location_id THEN
        RAISE EXCEPTION USING ERRCODE='PT409',MESSAGE='FRESHNESS_REVIEW_REQUIRED';
      END IF;
      w=(line->>'weight_used_g')::numeric; c=(line->>'count_used')::numeric;
      IF COALESCE(w,0)<0 OR COALESCE(c,0)<0 OR (COALESCE(w,0)=0 AND COALESCE(c,0)=0)
         OR w IN ('NaN'::numeric,'Infinity'::numeric,'-Infinity'::numeric) OR c IN ('NaN'::numeric,'Infinity'::numeric,'-Infinity'::numeric)
         OR w<>round(w,3) OR c<>round(c,3) OR w>999999999.999 OR c>999999999.999 THEN
        RAISE EXCEPTION USING ERRCODE='PT422',MESSAGE='INVALID_INPUT';
      END IF;
      IF (w IS NOT NULL AND l.current_weight_g IS NULL) OR (c IS NOT NULL AND l.current_count IS NULL) THEN
        RAISE EXCEPTION USING ERRCODE='PT409',MESSAGE='UNTRACKED_MEASUREMENT';
      END IF;
      IF c IS NOT NULL AND (line->>'quantity_unit') IS DISTINCT FROM l.quantity_unit THEN
        RAISE EXCEPTION USING ERRCODE='PT409',MESSAGE='UNIT_MISMATCH';
      END IF;
      IF w>l.current_weight_g OR c>l.current_count THEN RAISE EXCEPTION USING ERRCODE='PT409',MESSAGE='INSUFFICIENT_STOCK'; END IF;
    END LOOP;
    INSERT INTO public.ai_fridge_cooking_sessions(household_id,recipe_id,catalogue_version,note)
      VALUES(h,NULLIF(p_payload->>'recipe_id',''),p_payload->>'catalogue_version',COALESCE(p_payload->>'note','')) RETURNING id INTO sid;
    FOR line IN SELECT x FROM jsonb_array_elements(p_payload->'items') x ORDER BY x->>'lot_id' LOOP
      SELECT * INTO l FROM public.inventory_lots WHERE id=(line->>'lot_id')::uuid;
      w=(line->>'weight_used_g')::numeric; c=(line->>'count_used')::numeric;
      UPDATE public.inventory_lots SET current_weight_g=current_weight_g-COALESCE(w,0),
        current_count=current_count-COALESCE(c,0),version=version+1,updated_at=now() WHERE id=l.id;
      INSERT INTO public.inventory_events(household_id,batch_id,inventory_lot_id,event_type,weight_delta_g,count_delta,
        quantity_unit,source_type,confidence,idempotency_key,note)
        VALUES(h,l.batch_id,l.id,'consume',-w,-c,l.quantity_unit,'cooking',
          COALESCE(line->>'confidence','user_confirmed')::public.confidence,NULL,COALESCE(p_payload->>'note','整餐实际用量')) RETURNING * INTO e;
      INSERT INTO public.ai_fridge_cooking_items(session_id,lot_id,event_id) VALUES(sid,l.id,e.id);
    END LOOP;
    result=public.ai_fridge_cooking_json(sid);

  ELSIF p_action='reverse_cooking' THEN
    sid=(p_payload->>'session_id')::uuid;
    SELECT * INTO s FROM public.ai_fridge_cooking_sessions WHERE id=sid AND household_id=h FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION USING ERRCODE='PT404',MESSAGE='NOT_FOUND'; END IF;
    IF s.status<>'confirmed' THEN RAISE EXCEPTION USING ERRCODE='PT409',MESSAGE='ALREADY_REVERSED'; END IF;
    PERFORM il.id FROM public.inventory_lots il JOIN public.ai_fridge_cooking_items ci ON ci.lot_id=il.id
      WHERE ci.session_id=sid ORDER BY il.id FOR UPDATE OF il;
    IF EXISTS(SELECT 1 FROM public.ai_fridge_cooking_items ci JOIN public.inventory_events r ON r.reversed_event_id=ci.event_id WHERE ci.session_id=sid) THEN
      RAISE EXCEPTION USING ERRCODE='PT409',MESSAGE='ALREADY_REVERSED';
    END IF;
    UPDATE public.ai_fridge_cooking_sessions SET status='reversing' WHERE id=sid;
    FOR e IN SELECT ev.* FROM public.inventory_events ev JOIN public.ai_fridge_cooking_items ci ON ci.event_id=ev.id
      WHERE ci.session_id=sid ORDER BY ci.lot_id LOOP
      UPDATE public.inventory_lots SET current_weight_g=current_weight_g-COALESCE(e.weight_delta_g,0),
        current_count=current_count-COALESCE(e.count_delta,0),version=version+1,updated_at=now() WHERE id=e.inventory_lot_id;
      INSERT INTO public.inventory_events(household_id,batch_id,inventory_lot_id,event_type,weight_delta_g,count_delta,
        quantity_unit,source_type,confidence,reversed_event_id,note)
        VALUES(h,e.batch_id,e.inventory_lot_id,'reverse',-e.weight_delta_g,-e.count_delta,e.quantity_unit,
          'cooking_reversal','user_confirmed',e.id,'整餐冲正；保留原始流水');
    END LOOP;
    UPDATE public.ai_fridge_cooking_sessions SET status='reversed',reversed_at=now() WHERE id=sid;
    result=public.ai_fridge_cooking_json(sid);
  END IF;
  INSERT INTO public.ai_fridge_http_requests(household_id,idempotency_key,request,response) VALUES(h,p_idempotency_key,req,result);
  RETURN result;
EXCEPTION WHEN invalid_text_representation OR numeric_value_out_of_range OR datetime_field_overflow
  OR invalid_datetime_format OR string_data_right_truncation OR not_null_violation OR check_violation THEN
  RAISE EXCEPTION USING ERRCODE='PT422',MESSAGE='INVALID_INPUT';
END $fn$;

DO $security$
DECLARE obj text; r text; perms text;
BEGIN
  FOREACH obj IN ARRAY ARRAY['ai_fridge_lot_freshness','ai_fridge_freshness_history','ai_fridge_cooking_sessions','ai_fridge_cooking_items'] LOOP
    EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY',obj);
    EXECUTE format('REVOKE ALL ON public.%I FROM PUBLIC',obj);
    FOREACH r IN ARRAY ARRAY['anon','authenticated'] LOOP
      IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname=r) THEN EXECUTE format('REVOKE ALL ON public.%I FROM %I',obj,r); END IF;
    END LOOP;
    perms=CASE WHEN obj IN ('ai_fridge_freshness_history','ai_fridge_cooking_items') THEN 'SELECT, INSERT' ELSE 'SELECT, INSERT, UPDATE' END;
    EXECUTE format('GRANT %s ON public.%I TO service_role',perms,obj);
  END LOOP;
  FOREACH obj IN ARRAY ARRAY['ai_fridge_v2(text,jsonb,text)','ai_fridge_kitchen_snapshot(uuid)','ai_fridge_cooking_json(uuid)','ai_fridge_guard_meal_reverse()'] LOOP
    EXECUTE 'REVOKE ALL ON FUNCTION public.' || obj || ' FROM PUBLIC';
    FOREACH r IN ARRAY ARRAY['anon','authenticated'] LOOP
      IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname=r) THEN EXECUTE 'REVOKE ALL ON FUNCTION public.' || obj || ' FROM ' || quote_ident(r); END IF;
    END LOOP;
    EXECUTE 'GRANT EXECUTE ON FUNCTION public.' || obj || ' TO service_role';
  END LOOP;
END $security$;
INSERT INTO public.ai_fridge_http_versions(version) VALUES('recipes_cooking_v2') ON CONFLICT DO NOTHING;
NOTIFY pgrst,'reload schema';
COMMIT;
SELECT version AS schema_version FROM public.ai_fridge_http_versions WHERE version='recipes_cooking_v2';
