-- HTTP 入口：固定动作白名单，不接受任意 SQL，不使用 SECURITY DEFINER。
CREATE OR REPLACE FUNCTION public.ai_fridge_batch_json(p_id uuid)
RETURNS jsonb LANGUAGE sql STABLE SECURITY INVOKER
SET search_path = pg_catalog, public
AS $fn$
  SELECT to_jsonb(b) || jsonb_build_object('lots', COALESCE((
    SELECT jsonb_agg(to_jsonb(l) || jsonb_build_object('storage_type',s.storage_type,'storage_name',s.name) ORDER BY l.created_at,l.id)
    FROM public.inventory_lots l LEFT JOIN public.storage_locations s ON s.id=l.storage_location_id
    WHERE l.batch_id=b.id
  ),'[]'::jsonb)) FROM public.ingredient_batches b WHERE b.id=p_id;
$fn$;

CREATE OR REPLACE FUNCTION public.ai_fridge_event_immutable()
RETURNS trigger LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog, public
AS $fn$ BEGIN RAISE EXCEPTION USING ERRCODE='PT409', MESSAGE='EVENT_IMMUTABLE'; END $fn$;
DO $trigger$ BEGIN
  IF NOT EXISTS(SELECT 1 FROM pg_trigger WHERE tgname='ai_fridge_events_append_only' AND tgrelid='public.inventory_events'::regclass) THEN
    CREATE TRIGGER ai_fridge_events_append_only BEFORE UPDATE OR DELETE ON public.inventory_events
    FOR EACH ROW EXECUTE FUNCTION public.ai_fridge_event_immutable();
  END IF;
END $trigger$;

CREATE OR REPLACE FUNCTION public.ai_fridge_v1(
  p_action text, p_payload jsonb DEFAULT '{}'::jsonb, p_idempotency_key text DEFAULT NULL
) RETURNS jsonb LANGUAGE plpgsql VOLATILE SECURITY INVOKER
SET search_path = pg_catalog, public SET lock_timeout = '3s'
AS $fn$
DECLARE
  v_house uuid; v_location uuid;
  v_count numeric; v_weight numeric; v_new_count numeric; v_new_weight numeric;
  v_unit text; v_name text; v_q text; v_type public.eventtype;
  v_result jsonb; v_request jsonb; v_saved public.ai_fridge_http_requests%ROWTYPE;
  v_h public.households%ROWTYPE; v_i public.ingredients%ROWTYPE;
  v_s public.storage_locations%ROWTYPE; v_b public.ingredient_batches%ROWTYPE;
  v_l public.inventory_lots%ROWTYPE; v_e public.inventory_events%ROWTYPE;
  v_original public.inventory_events%ROWTYPE;
BEGIN
  IF p_action IS NULL OR p_payload IS NULL OR jsonb_typeof(p_payload)<>'object' OR octet_length(p_payload::text)>20000 THEN
    RAISE EXCEPTION USING ERRCODE='PT422', MESSAGE='INVALID_INPUT';
  END IF;
  IF p_idempotency_key IS NOT NULL AND (length(p_idempotency_key)<1 OR length(p_idempotency_key)>100) THEN
    RAISE EXCEPTION USING ERRCODE='PT422', MESSAGE='INVALID_INPUT';
  END IF;
  IF p_action='probe' THEN
    RETURN jsonb_build_object('status','ok','database','postgresql','backend','cloudbase_http',
      'schema_version','cloudbase_http_v1','mode','single_user_test','ingredient_count',(SELECT count(*) FROM public.ingredients));
  ELSIF p_action='default_household' THEN
    PERFORM pg_advisory_xact_lock(hashtextextended('ai-fridge:default-household',0));
    SELECT h.* INTO v_h FROM public.ai_fridge_http_settings s JOIN public.households h ON h.id=s.household_id WHERE s.key='default';
    IF NOT FOUND THEN
      INSERT INTO public.households(name) VALUES('我的厨房') RETURNING * INTO v_h;
      INSERT INTO public.ai_fridge_http_settings(key,household_id) VALUES('default',v_h.id);
    END IF;
    RETURN to_jsonb(v_h);
  ELSIF p_action='create_household' THEN
    v_name=btrim(p_payload->>'name');
    IF v_name IS NULL OR length(v_name) NOT BETWEEN 1 AND 120 THEN RAISE EXCEPTION USING ERRCODE='PT422', MESSAGE='INVALID_INPUT'; END IF;
    INSERT INTO public.households(name) VALUES(v_name) RETURNING * INTO v_h;
    RETURN to_jsonb(v_h);
  ELSIF p_action='list_households' THEN
    SELECT COALESCE(jsonb_agg(to_jsonb(h) ORDER BY h.created_at DESC,h.id),'[]'::jsonb) INTO v_result FROM public.households h;
    RETURN v_result;
  ELSIF p_action='list_ingredients' THEN
    v_q=lower(COALESCE(p_payload->>'q',''));
    SELECT COALESCE(jsonb_agg(to_jsonb(i) ORDER BY i.canonical_name),'[]'::jsonb) INTO v_result FROM (
      SELECT i.* FROM public.ingredients i WHERE v_q='' OR strpos(lower(i.canonical_name),v_q)>0
      OR EXISTS(SELECT 1 FROM public.ingredient_aliases a WHERE a.ingredient_id=i.id AND strpos(lower(a.alias),v_q)>0)
      ORDER BY i.canonical_name LIMIT 100
    ) i;
    RETURN v_result;
  ELSIF p_action='create_ingredient' THEN
    v_name=btrim(p_payload->>'canonical_name');
    IF v_name IS NULL OR length(v_name) NOT BETWEEN 1 AND 120 OR (p_payload->>'density_g_per_unit')::numeric<=0
       OR (p_payload->>'density_g_per_unit')::numeric='NaN'::numeric THEN
      RAISE EXCEPTION USING ERRCODE='PT422', MESSAGE='INVALID_INPUT';
    END IF;
    INSERT INTO public.ingredients(canonical_name,category,default_unit,countable,density_g_per_unit)
      VALUES(v_name,COALESCE(p_payload->>'category','other'),COALESCE(p_payload->>'default_unit','g'),
             COALESCE((p_payload->>'countable')::boolean,false),(p_payload->>'density_g_per_unit')::numeric)
      ON CONFLICT(canonical_name) DO NOTHING RETURNING * INTO v_i;
    IF NOT FOUND THEN RAISE EXCEPTION USING ERRCODE='PT409', MESSAGE='INGREDIENT_EXISTS'; END IF;
    RETURN to_jsonb(v_i);
  END IF;

  -- 确定幂等键作用域。权限由后端测试令牌保护；正式多用户授权后置。
  IF p_action IN ('create_batch','list_batches','create_location','list_locations','list_events') THEN
    v_house=(p_payload->>'household_id')::uuid;
  ELSIF p_action='change_inventory' THEN
    SELECT b.household_id INTO v_house FROM public.inventory_lots l JOIN public.ingredient_batches b ON b.id=l.batch_id
      WHERE l.id=(p_payload->>'lot_id')::uuid;
  ELSIF p_action='reverse_event' THEN
    SELECT e.household_id INTO v_house FROM public.inventory_events e WHERE e.id=(p_payload->>'event_id')::uuid;
  ELSE
    RAISE EXCEPTION USING ERRCODE='PT422', MESSAGE='INVALID_INPUT';
  END IF;
  IF v_house IS NULL OR NOT EXISTS(SELECT 1 FROM public.households WHERE id=v_house) THEN
    RAISE EXCEPTION USING ERRCODE='PT404', MESSAGE='NOT_FOUND';
  END IF;

  IF p_action IN ('create_batch','change_inventory','reverse_event') AND p_idempotency_key IS NOT NULL THEN
    -- 先锁幂等键，再锁库存；并发重复请求返回同一已提交结果。
    PERFORM pg_advisory_xact_lock(hashtextextended(v_house::text || ':' || p_idempotency_key,0));
    v_request=jsonb_build_object('action',p_action,'payload',p_payload);
    SELECT * INTO v_saved FROM public.ai_fridge_http_requests WHERE household_id=v_house AND idempotency_key=p_idempotency_key;
    IF FOUND THEN
      IF v_saved.request<>v_request THEN RAISE EXCEPTION USING ERRCODE='PT409', MESSAGE='IDEMPOTENCY_CONFLICT'; END IF;
      RETURN v_saved.response;
    END IF;
  END IF;

  IF p_action='list_locations' THEN
    SELECT COALESCE(jsonb_agg(to_jsonb(s) ORDER BY s.name,s.id),'[]'::jsonb) INTO v_result FROM public.storage_locations s WHERE s.household_id=v_house;
    RETURN v_result;
  ELSIF p_action='create_location' THEN
    v_name=btrim(p_payload->>'name');
    IF v_name IS NULL OR length(v_name) NOT BETWEEN 1 AND 120 THEN RAISE EXCEPTION USING ERRCODE='PT422', MESSAGE='INVALID_INPUT'; END IF;
    IF p_payload->>'parent_id' IS NOT NULL AND NOT EXISTS(SELECT 1 FROM public.storage_locations WHERE id=(p_payload->>'parent_id')::uuid AND household_id=v_house) THEN
      RAISE EXCEPTION USING ERRCODE='PT409', MESSAGE='LOCATION_MISMATCH';
    END IF;
    INSERT INTO public.storage_locations(household_id,parent_id,name,storage_type)
      VALUES(v_house,(p_payload->>'parent_id')::uuid,v_name,COALESCE(p_payload->>'storage_type','fridge')::public.storagetype) RETURNING * INTO v_s;
    RETURN to_jsonb(v_s);
  ELSIF p_action='list_batches' THEN
    SELECT COALESCE(jsonb_agg(public.ai_fridge_batch_json(b.id) ORDER BY b.purchased_at,b.id),'[]'::jsonb) INTO v_result
      FROM public.ingredient_batches b WHERE b.household_id=v_house
      AND ((p_payload->>'ingredient_id') IS NULL OR b.ingredient_id=(p_payload->>'ingredient_id')::uuid);
    RETURN v_result;
  ELSIF p_action='list_events' THEN
    SELECT COALESCE(jsonb_agg(to_jsonb(e) ORDER BY e.created_at DESC,e.id),'[]'::jsonb) INTO v_result FROM (
      SELECT * FROM public.inventory_events WHERE household_id=v_house ORDER BY created_at DESC,id
      LIMIT LEAST(500,GREATEST(1,COALESCE((p_payload->>'limit')::int,100)))
    ) e;
    RETURN v_result;
  ELSIF p_action='create_batch' THEN
    v_weight=(p_payload->>'initial_weight_g')::numeric; v_count=(p_payload->>'initial_count')::numeric;
    v_unit=NULLIF(btrim(p_payload->>'quantity_unit'),'');
    IF COALESCE(v_weight,0)<0 OR COALESCE(v_count,0)<0 OR (COALESCE(v_weight,0)=0 AND COALESCE(v_count,0)=0)
       OR COALESCE(v_weight,0)<>round(COALESCE(v_weight,0),3) OR COALESCE(v_count,0)<>round(COALESCE(v_count,0),3)
       OR v_weight='NaN'::numeric OR v_count='NaN'::numeric
       OR (v_count IS NOT NULL AND v_unit IS NULL) OR (p_payload->>'purchased_at') IS NULL THEN
      RAISE EXCEPTION USING ERRCODE='PT422', MESSAGE='INVALID_INPUT';
    END IF;
    IF NOT EXISTS(SELECT 1 FROM public.ingredients WHERE id=(p_payload->>'ingredient_id')::uuid) THEN
      RAISE EXCEPTION USING ERRCODE='PT404', MESSAGE='NOT_FOUND';
    END IF;
    v_location=(p_payload->>'storage_location_id')::uuid;
    IF v_location IS NOT NULL AND NOT EXISTS(SELECT 1 FROM public.storage_locations WHERE id=v_location AND household_id=v_house) THEN
      RAISE EXCEPTION USING ERRCODE='PT409', MESSAGE='LOCATION_MISMATCH';
    END IF;
    INSERT INTO public.ingredient_batches(household_id,ingredient_id,purchased_at,source_type,initial_weight_g,initial_count,quantity_unit,weight_confidence,count_confidence)
      VALUES(v_house,(p_payload->>'ingredient_id')::uuid,(p_payload->>'purchased_at')::timestamptz,
        COALESCE(p_payload->>'source_type','manual'),v_weight,v_count,v_unit,
        CASE WHEN v_weight IS NULL THEN NULL ELSE COALESCE(p_payload->>'weight_confidence','estimated')::public.confidence END,
        CASE WHEN v_count IS NULL THEN NULL ELSE COALESCE(p_payload->>'count_confidence','estimated')::public.confidence END)
      RETURNING * INTO v_b;
    INSERT INTO public.inventory_lots(batch_id,storage_location_id,current_weight_g,current_count,quantity_unit)
      VALUES(v_b.id,v_location,v_weight,v_count,v_unit) RETURNING * INTO v_l;
    INSERT INTO public.inventory_events(household_id,batch_id,inventory_lot_id,event_type,weight_delta_g,count_delta,quantity_unit,source_type,confidence,note)
      VALUES(v_house,v_b.id,v_l.id,'purchase',v_weight,v_count,v_unit,v_b.source_type,'user_confirmed','本批次初始入库');
    v_result=public.ai_fridge_batch_json(v_b.id);
  ELSIF p_action='change_inventory' THEN
    v_weight=(p_payload->>'weight_delta_g')::numeric; v_count=(p_payload->>'count_delta')::numeric;
    v_type=COALESCE(p_payload->>'event_type','adjust')::public.eventtype;
    IF v_type NOT IN ('consume','discard','adjust') OR (COALESCE(v_weight,0)=0 AND COALESCE(v_count,0)=0)
      OR v_weight='NaN'::numeric OR v_count='NaN'::numeric
      OR COALESCE(v_weight,0)<>round(COALESCE(v_weight,0),3) OR COALESCE(v_count,0)<>round(COALESCE(v_count,0),3)
      OR (v_type IN ('consume','discard') AND (v_weight>0 OR v_count>0)) THEN
      RAISE EXCEPTION USING ERRCODE='PT422', MESSAGE='INVALID_INPUT';
    END IF;
    SELECT * INTO v_l FROM public.inventory_lots WHERE id=(p_payload->>'lot_id')::uuid FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION USING ERRCODE='PT404', MESSAGE='NOT_FOUND'; END IF;
    IF (v_weight IS NOT NULL AND v_l.current_weight_g IS NULL) OR (v_count IS NOT NULL AND v_l.current_count IS NULL) THEN
      RAISE EXCEPTION USING ERRCODE='PT409', MESSAGE='UNTRACKED_MEASUREMENT';
    END IF;
    IF p_payload->>'quantity_unit' IS NOT NULL AND (p_payload->>'quantity_unit') IS DISTINCT FROM v_l.quantity_unit THEN
      RAISE EXCEPTION USING ERRCODE='PT409', MESSAGE='UNIT_MISMATCH';
    END IF;
    v_new_weight=v_l.current_weight_g+COALESCE(v_weight,0); v_new_count=v_l.current_count+COALESCE(v_count,0);
    IF v_new_weight<0 OR v_new_count<0 THEN RAISE EXCEPTION USING ERRCODE='PT409', MESSAGE='INSUFFICIENT_STOCK'; END IF;
    UPDATE public.inventory_lots SET current_weight_g=v_new_weight,current_count=v_new_count,version=version+1,updated_at=now() WHERE id=v_l.id;
    INSERT INTO public.inventory_events(household_id,batch_id,inventory_lot_id,event_type,weight_delta_g,count_delta,quantity_unit,source_type,confidence,idempotency_key,note)
      VALUES(v_house,v_l.batch_id,v_l.id,v_type,v_weight,v_count,v_l.quantity_unit,
        COALESCE(p_payload->>'source_type','manual'),COALESCE(p_payload->>'confidence','user_confirmed')::public.confidence,
        p_idempotency_key,p_payload->>'note') RETURNING * INTO v_e;
    v_result=to_jsonb(v_e);
  ELSIF p_action='reverse_event' THEN
    -- 事件表不可修改，不申请 UPDATE 权限；事务锁串行化同一事件的冲正。
    PERFORM pg_advisory_xact_lock(hashtextextended('ai-fridge:reverse:' || (p_payload->>'event_id'),0));
    SELECT * INTO v_original FROM public.inventory_events WHERE id=(p_payload->>'event_id')::uuid;
    IF NOT FOUND THEN RAISE EXCEPTION USING ERRCODE='PT404', MESSAGE='NOT_FOUND'; END IF;
    IF v_original.event_type NOT IN ('consume','discard','adjust') THEN RAISE EXCEPTION USING ERRCODE='PT409', MESSAGE='REVERSAL_NOT_ALLOWED'; END IF;
    IF EXISTS(SELECT 1 FROM public.inventory_events WHERE reversed_event_id=v_original.id) THEN
      RAISE EXCEPTION USING ERRCODE='PT409', MESSAGE='ALREADY_REVERSED';
    END IF;
    SELECT * INTO v_l FROM public.inventory_lots WHERE id=v_original.inventory_lot_id FOR UPDATE;
    v_weight=-v_original.weight_delta_g; v_count=-v_original.count_delta;
    v_new_weight=v_l.current_weight_g+COALESCE(v_weight,0); v_new_count=v_l.current_count+COALESCE(v_count,0);
    IF v_new_weight<0 OR v_new_count<0 THEN RAISE EXCEPTION USING ERRCODE='PT409', MESSAGE='INSUFFICIENT_STOCK'; END IF;
    UPDATE public.inventory_lots SET current_weight_g=v_new_weight,current_count=v_new_count,version=version+1,updated_at=now() WHERE id=v_l.id;
    INSERT INTO public.inventory_events(household_id,batch_id,inventory_lot_id,event_type,weight_delta_g,count_delta,quantity_unit,source_type,confidence,reversed_event_id,note)
      VALUES(v_house,v_original.batch_id,v_l.id,'reverse',v_weight,v_count,v_l.quantity_unit,'reversal','user_confirmed',v_original.id,'冲正原始库存事件') RETURNING * INTO v_e;
    v_result=to_jsonb(v_e);
  END IF;
  IF p_idempotency_key IS NOT NULL THEN
    INSERT INTO public.ai_fridge_http_requests(household_id,idempotency_key,request,response) VALUES(v_house,p_idempotency_key,v_request,v_result);
  END IF;
  RETURN v_result;
EXCEPTION
  WHEN invalid_text_representation OR numeric_value_out_of_range OR datetime_field_overflow
       OR invalid_datetime_format OR string_data_right_truncation OR not_null_violation THEN
    RAISE EXCEPTION USING ERRCODE='PT422', MESSAGE='INVALID_INPUT';
END
$fn$;
