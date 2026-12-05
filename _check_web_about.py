# -*- coding: utf-8 -*-
"""卷帙网页版关于页检查：内联脚本语法 + 版本比较 + 关键实现 + 口径残留。

用 new Function 而不是 node --check —— 后者对某些语法误报通过。
"""

import io
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
HTML = os.path.join(HERE, 'web', 'DeShelf.html')
s = io.open(HTML, encoding='utf-8').read()
FAILS = []


def ck(name, ok, detail=''):
    print(('  ok   ' if ok else '  FAIL ') + name + ('' if ok else '   -> %r' % (detail,)))
    if not ok:
        FAILS.append(name)


print('\n[1] 内联脚本语法')
blocks = [m.group(2) for m in re.finditer(r'<script([^>]*)>(.*?)</script>', s, re.S)
          if m.group(2).strip()]
ck('只有一个内联脚本', len(blocks) == 1, len(blocks))
src = blocks[0]
tmp = os.path.join(tempfile.gettempdir(), 'deshelf_inline.js')
io.open(tmp, 'w', encoding='utf-8', newline='').write(src)

jt = os.path.join(tempfile.gettempdir(), 'chk_syntax.js')
io.open(jt, 'w', encoding='utf-8', newline='').write(
    "const fs=require('fs');const src=fs.readFileSync(process.argv[2],'utf8');\n"
    "try{new Function(src);console.log('SYNTAX_OK');}\n"
    "catch(e){console.log('SYNTAX_FAIL '+e.message);}\n")
r = subprocess.run(['node', jt, tmp], capture_output=True, text=True)
out = (r.stdout or '') + (r.stderr or '')
ck('语法通过（new Function）', 'SYNTAX_OK' in out, out.strip()[:400])

print('\n[2] 版本比较（真跑 node）')
js2 = ("const fs=require('fs');const src=fs.readFileSync(process.argv[2],'utf8');\n"
       "const seg=src.slice(src.indexOf('function dsVerNums'),src.indexOf('function dsCurVer'));\n"
       "eval(seg);\n"
       "const cases=[['0.8.0','v0.8.1',-1],['v1.2.3','1.2.3',0],['0.10.0','0.9.9',1],"
       "['','0.8.0',-1],['1.6.0M','1.5.9',1],['v1.5.9','v1.5.10',-1]];\n"
       "for(const c of cases){const g=dsCmp(c[0],c[1]);"
       "console.log((g===c[2]?'ok':'FAIL')+' '+c[0]+' vs '+c[1]+' want '+c[2]+' got '+g);}\n")
jt2 = os.path.join(tempfile.gettempdir(), 'chk_cmp.js')
io.open(jt2, 'w', encoding='utf-8', newline='').write(js2)
r = subprocess.run(['node', jt2, tmp], capture_output=True, text=True)
lines = [x for x in ((r.stdout or '') + (r.stderr or '')).splitlines() if x.strip()]
bad = [x for x in lines if x.startswith('FAIL')]
ck('六组版本比较全对', not bad and len(lines) >= 6, lines)
for x in lines:
    print('   ', x)

print('\n[3] 关键实现都在')
for key in ['dsOpenRepo', 'dsCheckUpd', 'btnRepoPage', 'btnUpdChk', 'btnUpdDl',
            'Z.bOpenRepo', 'E.bOpenRepo', 'AbortController']:
    ck('含 %s' % key, key in s, key)
ck('白名单含官方 Pages 域', r'podcatcher962\.github\.io' in s, '缺')

print('\n[4] 白名单只认官方')
ck('白名单正则存在', 'DS_SAFE' in s)
ck('github.com/podcatcher962/ 在正则里',
   re.search(r'DS_SAFE=/\^https:.*podcatcher962', s) is not None)

print('\n[5] 口径残留')
ck('中文不再写「不联网、不上传」', '不联网、不上传' not in s, '仍残留')
ck('英文不再写 "no network"', 'no network' not in s, '仍残留')
ck('正文写了「唯一的联网动作」', '唯一的联网动作' in s)
ck('英文写了 only network call', 'only network call' in s)

print('\n%s（失败 %d 项）' % ('全部通过' if not FAILS else '有失败：' + '、'.join(FAILS),
                          len(FAILS)))
sys.exit(1 if FAILS else 0)
