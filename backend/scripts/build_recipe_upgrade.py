"""复制受版本控制的增量 SQL，绝不连接用户数据库。"""
import argparse
from pathlib import Path
SOURCE=Path(__file__).resolve().parents[1]/'cloudbase/sql/003_recipes_cooking.sql'
def build_upgrade() -> str:
    return SOURCE.read_text(encoding='utf-8')
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True,type=Path)
    dest=parser.parse_args().output
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_text(build_upgrade(),encoding='utf-8')
    print('已生成增量迁移：'+str(dest))
