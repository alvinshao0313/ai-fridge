// SVG 源码保留可审查；打包 PNG 保证微信/支付宝不依赖远程 SVG。
import fs from 'node:fs'; import {spawnSync} from 'node:child_process';
import {ICONS,foodSvg} from './food-icons.mjs'; import {ui,uiSvg} from './ui-icons.mjs';
fs.mkdirSync('src/assets',{recursive:true});
const seed=JSON.parse(fs.readFileSync('../../data/ingredients/common_ingredients.json','utf8'));const names=new Set(seed.map(f=>f.canonical_name));for(const [name,item] of Object.entries(ICONS))if(!names.has(name))seed.push({canonical_name:name,category:item.category,default_unit:'g',countable:false,aliases:[]});fs.writeFileSync('src/assets/demo-ingredients.json',JSON.stringify(seed));fs.copyFileSync('../../backend/app/recipes/catalogue.json','src/assets/recipes.json');
const root='src/static/icons';fs.mkdirSync(root,{recursive:true});
const manifest={foods:{},ui:{},labels:{}};
Object.entries(ICONS).forEach(([name,item],i)=>{const file=`food-${String(i+1).padStart(3,'0')}`;fs.writeFileSync(`${root}/${file}.svg`,foodSvg(name));manifest.foods[name]=`/static/icons/${file}.png`;manifest.labels[name]=item.detail;});
Object.keys(ui).forEach(name=>{fs.writeFileSync(`${root}/ui-${name}.svg`,uiSvg(name));manifest.ui[name]=`/static/icons/ui-${name}.png`;});
fs.writeFileSync('src/assets/icon-manifest.json',JSON.stringify(manifest));
const py=spawnSync('python3',['-c',`from pathlib import Path
import cairosvg
for p in Path('${root}').glob('*.svg'):
 cairosvg.svg2png(url=str(p),write_to=str(p.with_suffix('.png')),output_width=144 if p.name.startswith('food') else 64,output_height=144 if p.name.startswith('food') else 64)
`],{stdio:'inherit'});if(py.status!==0)throw Error('图标构建失败：请安装 cairosvg');
console.log(`已生成 ${Object.keys(ICONS).length} 个食材图标和 ${Object.keys(ui).length} 个操作图标`);
