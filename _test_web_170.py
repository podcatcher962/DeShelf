# -*- coding: utf-8 -*-
"""卷帙网页版自检：内联脚本语法（new Function，不用 node --check）+ 行为一致性

node --check 对含 HTML 片段的脚本会误报通过；new Function 才是真编译。
行为一致性：同一段样本分别喂给 Python 与网页版，比对清洗与分章结果。
"""
import io
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import jzcore as J

HTML = os.path.join(HERE, 'web', 'DeShelf.html')
s = io.open(HTML, encoding='utf-8').read()
blocks = re.findall(r'<script([^>]*)>(.*?)</script>', s, re.S)
src = None
for attr, body in blocks:
    if 'core-js' in attr:
        src = body
if src is None:
    print('没找到 core-js 脚本块')
    sys.exit(1)

FAIL = []


def ck(name, ok, detail=''):
    print(('  ok   ' if ok else '  FAIL ') + name + ('' if ok else '   -> %r' % (detail,)))
    if not ok:
        FAIL.append(name)


print('[1] 内联脚本语法')
tmp = os.path.join(tempfile.gettempdir(), 'deshelf_core.js')
io.open(tmp, 'w', encoding='utf-8').write(src)
chk = os.path.join(tempfile.gettempdir(), 'deshelf_syntax.js')
io.open(chk, 'w', encoding='utf-8').write(
    'const fs=require("fs");\n'
    'const s=fs.readFileSync(process.argv[2],"utf8");\n'
    'try{ new Function(s); console.log("SYNTAX OK"); }\n'
    'catch(e){ console.log("SYNTAX ERR: "+e.message); process.exit(1); }\n')
r = subprocess.run(['node', chk, tmp], capture_output=True, text=True,
                   encoding='utf-8', errors='replace')
print('   ' + (r.stdout or '').strip() + (r.stderr or '').strip())
ck('new Function 编译通过', 'SYNTAX OK' in (r.stdout or ''), (r.stdout, r.stderr))

print('[2] 行为一致性（Python vs 网页版）')
CASES = [
    ('乱码只抹不删',
     '他说：\ufffd\ufffd你来了。\n\ufffd\ufffd\ufffd\ufffd\n下一句。\n',
     ['moji']),
    ('中文数字章号',
     '第四八二章 归\n正文。\n第一百十章 二\n正文二。\n',
     []),
    ('序章不拼第一章',
     '序章\n第一章 起\n正文一\n',
     []),
    ('番外各成章',
     '番外一\n正文一\n番外二\n正文二。\n',
     []),
    ('行内重复标题',
     '第1章 第1章:走向他的被窝\n正文。\n',
     []),
    ('手动切点',
     '第一行正文\n第二行正文\n第三行正文\n',
     [], [1]),
]
driver = os.path.join(tempfile.gettempdir(), 'deshelf_parity.js')
DRIVER = r"""
const fs=require("fs");
const src=fs.readFileSync(process.argv[2],"utf8");
const cases=JSON.parse(fs.readFileSync(process.argv[3],"utf8"));
const noop=function(){};
let el;
el=new Proxy(function(){},{
  get:function(t,k){
    if(typeof k==="symbol") return undefined;
    if(k==="style") return {};
    if(k==="classList") return {add:noop,remove:noop,toggle:noop,contains:function(){return false;}};
    if(k==="value"||k==="textContent"||k==="innerHTML"||k==="className") return "";
    if(k==="children"||k==="childNodes") return [];
    if(k==="length") return 0;
    if(k==="checked") return false;
    if(k==="dataset") return {};
    if(k==="parentNode") return null;
    if(k==="getContext") return function(){return null;};
    if(k==="getBoundingClientRect") return function(){return {left:0,top:0,width:0,height:0};};
    if(k==="querySelector") return function(){return el;};
    if(k==="querySelectorAll") return function(){return [];};
    if(k==="closest") return function(){return null;};
    return el;
  },
  set:function(){return true;},
  apply:function(){return el;}
});
const doc={
  getElementById:function(){return el;}, querySelector:function(){return el;},
  querySelectorAll:function(){return [];}, createElement:function(){return el;},
  addEventListener:noop, removeEventListener:noop,
  body:el, documentElement:el, head:el, cookie:""
};
globalThis.localStorage={getItem:function(){return null;},setItem:noop,removeItem:noop,clear:noop};
globalThis.navigator={clipboard:{writeText:function(){return Promise.resolve();}}};
globalThis.requestAnimationFrame=function(f){return 0;};
const box={};
const M=new Function("module","exports","window","document","self","localStorage","navigator",
  src+"\n;return Core;")(box,box,el,doc,el,globalThis.localStorage,globalThis.navigator);
const out=cases.map(function(c){
  const r=M.cleanText(c[0],new Set(c[1]),false,undefined);
  let chs;
  const fo=(c[2]&&c[2].length)?new Set(c[2]):undefined;
  try{chs=M.splitChapters(r.text,undefined,fo);}catch(e){chs=[{t:"ERR",b:String(e)}];}
  return {text:r.text,removed:r.removed,mojiFix:r.mojiFix,
          chs:chs.map(function(x){return [x.t,x.b];})};
});
process.stdout.write(JSON.stringify(out));
"""
io.open(driver, 'w', encoding='utf-8').write(DRIVER)
cases_file = os.path.join(tempfile.gettempdir(), 'deshelf_cases.json')
io.open(cases_file, 'w', encoding='utf-8').write(
    json.dumps([[c[1], c[2], c[3] if len(c) > 3 else None] for c in CASES],
               ensure_ascii=False))
r2 = subprocess.run(['node', driver, tmp, cases_file], capture_output=True,
                    text=True, encoding='utf-8', errors='replace')
if r2.returncode != 0:
    print('   node 跑失败：' + (r2.stderr or '')[:400])
    FAIL.append('node 跑通')
else:
    got = json.loads(r2.stdout)
    for i, case in enumerate(CASES):
        name, text, rules = case[0], case[1], case[2]
        st = {}
        py_text, py_rm = J.clean_text(text, rules, st)
        fo = set(case[3]) if len(case) > 3 and case[3] else None
        py_chs = J.split_chapters(py_text, None, fo)
        g = got[i]
        ck(name + ' · 清洗结果一致', g['text'] == py_text,
           {'py': py_text, 'js': g['text']})
        ck(name + ' · 分章一致',
           [list(x) for x in g['chs']] == [[t, b] for t, b in py_chs],
           {'py': py_chs, 'js': g['chs']})

print()
print('全部通过' if not FAIL else ('失败 %d 项：%s' % (len(FAIL), '、'.join(FAIL))))
sys.exit(1 if FAIL else 0)
