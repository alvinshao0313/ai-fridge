-- 冻结自 fe117dd ORM 的空库基线；仅用于首次 CloudBase HTTP 安装。
-- 已有其他迁移创建的同名业务表时拒绝执行，不覆盖未知结构。
DO $guard$
DECLARE n text;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
    RAISE EXCEPTION '缺少 CloudBase service_role；请核对目标数据库，禁止自行授予 PUBLIC 权限';
  END IF;
  IF to_regclass('public.ai_fridge_http_versions') IS NULL THEN
    FOREACH n IN ARRAY ARRAY['households','ingredients','freshness_profiles','ingredient_aliases','ingredient_batches','shopping_imports','storage_locations','inventory_lots','shopping_import_items','inventory_events'] LOOP
      IF to_regclass('public.' || n) IS NOT NULL THEN
        RAISE EXCEPTION '已有同名业务表 %，需要专门迁移；当前安装已取消，不会覆盖数据', n;
      END IF;
    END LOOP;
  END IF;
END
$guard$;

DO $types$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace WHERE n.nspname='public' AND t.typname='storagetype') THEN CREATE TYPE public.storagetype AS ENUM ('fridge','freezer','pantry','other'); END IF; END $types$;
DO $types$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace WHERE n.nspname='public' AND t.typname='confidence') THEN CREATE TYPE public.confidence AS ENUM ('user_confirmed','measured','estimated','imported'); END IF; END $types$;
DO $types$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace WHERE n.nspname='public' AND t.typname='eventtype') THEN CREATE TYPE public.eventtype AS ENUM ('purchase','consume','adjust','move_in','move_out','discard','reverse'); END IF; END $types$;

CREATE TABLE IF NOT EXISTS public.households (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), name varchar(120) NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.ingredients (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), canonical_name varchar(120) NOT NULL,
 category varchar(60) NOT NULL DEFAULT 'other', default_unit varchar(24) NOT NULL DEFAULT 'g',
 countable boolean NOT NULL DEFAULT false, density_g_per_unit numeric(12,3),
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS ix_ingredients_canonical_name ON public.ingredients(canonical_name);
CREATE TABLE IF NOT EXISTS public.ingredient_aliases (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), ingredient_id uuid NOT NULL REFERENCES public.ingredients(id) ON DELETE CASCADE,
 alias varchar(120) NOT NULL, source varchar(40) NOT NULL DEFAULT 'seed',
 CONSTRAINT uq_ingredient_alias UNIQUE(ingredient_id,alias)
);
CREATE INDEX IF NOT EXISTS ix_ingredient_aliases_alias ON public.ingredient_aliases(alias);
CREATE TABLE IF NOT EXISTS public.storage_locations (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), household_id uuid NOT NULL REFERENCES public.households(id) ON DELETE CASCADE,
 parent_id uuid REFERENCES public.storage_locations(id) ON DELETE SET NULL,
 name varchar(120) NOT NULL, storage_type public.storagetype NOT NULL DEFAULT 'fridge',
 temperature_min_c numeric(5,2), temperature_max_c numeric(5,2)
);
CREATE INDEX IF NOT EXISTS ix_storage_locations_household_id ON public.storage_locations(household_id);
CREATE TABLE IF NOT EXISTS public.ingredient_batches (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), household_id uuid NOT NULL REFERENCES public.households(id) ON DELETE CASCADE,
 ingredient_id uuid NOT NULL REFERENCES public.ingredients(id), purchased_at timestamptz NOT NULL,
 received_at timestamptz NOT NULL DEFAULT now(), source_type varchar(40) NOT NULL DEFAULT 'manual', source_reference varchar(255),
 initial_weight_g numeric(12,3), initial_count numeric(12,3), quantity_unit varchar(24),
 weight_confidence public.confidence, count_confidence public.confidence, created_at timestamptz NOT NULL DEFAULT now(),
 CONSTRAINT ck_http_batch_weight CHECK(initial_weight_g IS NULL OR (initial_weight_g>=0 AND initial_weight_g<>'NaN'::numeric)),
 CONSTRAINT ck_http_batch_count CHECK(initial_count IS NULL OR (initial_count>=0 AND initial_count<>'NaN'::numeric))
);
CREATE INDEX IF NOT EXISTS ix_batch_household_ingredient_purchase ON public.ingredient_batches(household_id,ingredient_id,purchased_at);
CREATE TABLE IF NOT EXISTS public.inventory_lots (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), batch_id uuid NOT NULL REFERENCES public.ingredient_batches(id) ON DELETE CASCADE,
 storage_location_id uuid REFERENCES public.storage_locations(id) ON DELETE SET NULL,
 current_weight_g numeric(12,3), current_count numeric(12,3), quantity_unit varchar(24), version integer NOT NULL DEFAULT 1,
 created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
 CONSTRAINT ck_http_lot_weight CHECK(current_weight_g IS NULL OR (current_weight_g>=0 AND current_weight_g<>'NaN'::numeric)),
 CONSTRAINT ck_http_lot_count CHECK(current_count IS NULL OR (current_count>=0 AND current_count<>'NaN'::numeric))
);
CREATE INDEX IF NOT EXISTS ix_inventory_lots_batch_id ON public.inventory_lots(batch_id);
CREATE TABLE IF NOT EXISTS public.inventory_events (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), household_id uuid NOT NULL REFERENCES public.households(id) ON DELETE CASCADE,
 batch_id uuid NOT NULL REFERENCES public.ingredient_batches(id), inventory_lot_id uuid NOT NULL REFERENCES public.inventory_lots(id),
 event_type public.eventtype NOT NULL, weight_delta_g numeric(12,3), count_delta numeric(12,3), quantity_unit varchar(24),
 source_type varchar(40) NOT NULL DEFAULT 'manual', confidence public.confidence NOT NULL DEFAULT 'user_confirmed',
 idempotency_key varchar(100), reversed_event_id uuid REFERENCES public.inventory_events(id), note text,
 occurred_at timestamptz NOT NULL DEFAULT now(), created_at timestamptz NOT NULL DEFAULT now(),
 CONSTRAINT uq_event_idempotency UNIQUE(household_id,idempotency_key)
);
CREATE INDEX IF NOT EXISTS ix_event_household_created ON public.inventory_events(household_id,created_at);
CREATE UNIQUE INDEX IF NOT EXISTS ux_ai_fridge_reversed_event ON public.inventory_events(reversed_event_id) WHERE reversed_event_id IS NOT NULL;
CREATE TABLE IF NOT EXISTS public.freshness_profiles (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), ingredient_id uuid NOT NULL REFERENCES public.ingredients(id) ON DELETE CASCADE,
 storage_type public.storagetype NOT NULL, condition text NOT NULL DEFAULT '{}', recommended_days_min integer,
 recommended_days_max integer, source_reference text, version varchar(32) NOT NULL DEFAULT '1'
);
CREATE TABLE IF NOT EXISTS public.shopping_imports (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), household_id uuid NOT NULL REFERENCES public.households(id) ON DELETE CASCADE,
 source_type varchar(40) NOT NULL, platform varchar(60), image_reference text, raw_ocr_text text,
 status varchar(24) NOT NULL DEFAULT 'pending', created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.shopping_import_items (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), import_id uuid NOT NULL REFERENCES public.shopping_imports(id) ON DELETE CASCADE,
 raw_name varchar(200) NOT NULL, ingredient_id uuid REFERENCES public.ingredients(id), quantity numeric(12,3), unit varchar(24),
 weight_g numeric(12,3), price numeric(12,2), confirmed boolean NOT NULL DEFAULT false
);
CREATE INDEX IF NOT EXISTS ix_shopping_import_items_import_id ON public.shopping_import_items(import_id);
CREATE TABLE IF NOT EXISTS public.ai_fridge_http_versions (
 version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.ai_fridge_http_settings (
 key text PRIMARY KEY, household_id uuid NOT NULL REFERENCES public.households(id)
);
CREATE TABLE IF NOT EXISTS public.ai_fridge_http_requests (
 household_id uuid NOT NULL REFERENCES public.households(id), idempotency_key varchar(100) NOT NULL,
 request jsonb NOT NULL, response jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(household_id,idempotency_key)
);
