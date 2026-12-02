"""导入内置食材词典；重复执行不会重复创建标准食材和别名。"""
import json
from pathlib import Path
import sys

# 同时支持源码目录和云函数 ZIP，避免直接执行脚本时找不到 app。
BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import select

from app.core.database import SessionLocal
from app.models import Ingredient, IngredientAlias


def main():
    """将 JSON 种子数据幂等写入数据库。"""
    candidates = [
        BACKEND_ROOT / "data" / "ingredients" / "common_ingredients.json",
        BACKEND_ROOT.parent / "data" / "ingredients" / "common_ingredients.json",
    ]
    data_path = next((path for path in candidates if path.is_file()), None)
    if data_path is None:
        raise FileNotFoundError("部署包缺少 data/ingredients/common_ingredients.json")
    records = json.loads(data_path.read_text(encoding="utf-8"))
    created = 0
    aliases_created = 0

    with SessionLocal() as db:
        for record in records:
            ingredient = db.scalar(
                select(Ingredient).where(Ingredient.canonical_name == record["canonical_name"])
            )
            if ingredient is None:
                ingredient = Ingredient(
                    canonical_name=record["canonical_name"],
                    category=record["category"],
                    default_unit=record["default_unit"],
                    countable=record["countable"],
                    density_g_per_unit=record["density_g_per_unit"],
                )
                db.add(ingredient)
                db.flush()
                created += 1

            for alias in record.get("aliases", []):
                exists = db.scalar(
                    select(IngredientAlias).where(
                        IngredientAlias.ingredient_id == ingredient.id,
                        IngredientAlias.alias == alias,
                    )
                )
                if exists is None:
                    db.add(IngredientAlias(
                        ingredient_id=ingredient.id,
                        alias=alias,
                        source="builtin_seed",
                    ))
                    aliases_created += 1
        db.commit()

    print(f"食材词典导入完成：新增 {created} 种标准食材，新增 {aliases_created} 个别名。")


if __name__ == "__main__":
    main()
