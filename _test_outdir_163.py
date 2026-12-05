# -*- coding: utf-8 -*-
"""桌面版导出：输出目录「能建 ≠ 能写」的写前试探（v1.6.0 补）

不建 Tk 窗口，直接把 App.run_worker 当普通函数调，用假的 self 提供
q / cancel / S / custom_rules / _re_for / uniq —— 这是它用到的全部东西。

两种情形：
  A. 目录写不进去（用同名子目录占住探针文件名，Windows 上 open() 必失败）
     → 只出一条「写不进去」，不能逐本刷 OSError
  B. 目录能写 → 探针文件不能留在用户目录里，书照常导出
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from Juanzhi_Desktop import App, TEXTS, ZH, EN  # noqa: E402
import jzcore  # noqa: E402

FAILS = []


def ck(name, ok, detail=''):
    print(('  ok   ' if ok else '  FAIL ') + name + ('' if ok else '   -> %r' % (detail,)))
    if not ok:
        FAILS.append(name)


class Q(object):
    def __init__(self):
        self.items = []

    def put(self, x):
        self.items.append(x)


class Fake(object):
    """只提供 run_worker 用到的那几样东西。"""

    def __init__(self, lang=ZH):
        self.q = Q()
        self.cancel = False
        self.custom_rules = []
        self.S = TEXTS[lang]

    def _re_for(self, b, custom):
        return None

    def uniq(self, outdir, filename):
        p = os.path.join(outdir, filename)
        if not os.path.exists(p):
            return p
        stem, ext = os.path.splitext(filename)
        n = 1
        while True:
            p2 = os.path.join(outdir, "%s (%d)%s" % (stem, n, ext))
            if not os.path.exists(p2):
                return p2
            n += 1


print('[1] 中英词典键一致')
zk, ek = set(TEXTS[ZH]), set(TEXTS[EN])
ck('中英键集合一致', zk == ek, (sorted(zk - ek), sorted(ek - zk)))
ck('新键两边都有', 'log_outdir_nowrite' in zk and 'log_outdir_nowrite' in ek)
ck('键总数 282', len(zk) == 282, len(zk))

root = tempfile.mkdtemp(prefix='jz_outdir_')
try:
    src = os.path.join(root, 'src')
    os.makedirs(src)
    book = os.path.join(src, '雾川纪事.txt')
    with open(book, 'w', encoding='utf-8', newline='') as f:
        f.write('书名：雾川纪事\n作者：林渡\n\n第一章 起\n他推开门。\n\n第二章 承\n雾散了。\n')
    b = {'path': book, 'name': '雾川纪事.txt', 'title': '雾川纪事', 'author': '林渡'}

    print('\n[2] 目录写不进去 → 一条日志说清，不逐本刷错')
    bad = os.path.join(root, 'bad')
    os.makedirs(bad)
    # 用同名子目录占住探针文件名：open(..., "w") 在 Windows 上必然失败
    os.makedirs(os.path.join(bad, '.deshelf_write_test'))
    app = Fake()
    App.run_worker(app, [b], ['merge'], 'new', bad, [], None,
                   'classic', 'auto', '')
    logs = [x[1] for x in app.q.items if x[0] == 'log']
    done = [x[1] for x in app.q.items if x[0] == 'done']
    per_book = [l for l in logs if '失败：' in l]
    ck('只出一条「写不进去」', sum(1 for l in logs if '写不进去' in l) == 1, logs)
    ck('没有逐本失败日志', not per_book, per_book)
    ck('日志点名输出目录', any(bad in l for l in logs), logs)
    ck('直接收工（0 成功 / 1 失败）', done and done[0][1] == 0 and done[0][2] == 1, done)
    ck('一个文件都没写出来', not [n for n in os.listdir(bad) if n != '.deshelf_write_test'],
       os.listdir(bad))

    print('\n[3] 目录能写 → 探针不残留，书照常导出')
    good = os.path.join(root, 'good')
    app2 = Fake()
    App.run_worker(app2, [b], ['merge'], 'new', good, [], None,
                   'classic', 'auto', '')
    logs2 = [x[1] for x in app2.q.items if x[0] == 'log']
    done2 = [x[1] for x in app2.q.items if x[0] == 'done']
    names = sorted(os.listdir(good)) if os.path.isdir(good) else []
    ck('目录已建', os.path.isdir(good), names)
    ck('探针文件没留下', '.deshelf_write_test' not in names, names)
    ck('书导出来了', any(n.endswith('.txt') for n in names), names)
    ck('0 失败', done2 and done2[0][2] == 0, done2)
    ck('没有「写不进去」的误报', not any('写不进去' in l for l in logs2), logs2)

    print('\n[4] 英文界面同样措辞')
    app3 = Fake(EN)
    bad2 = os.path.join(root, 'bad2')
    os.makedirs(bad2)
    os.makedirs(os.path.join(bad2, '.deshelf_write_test'))
    App.run_worker(app3, [b], ['merge'], 'new', bad2, [], None,
                   'classic', 'auto', '')
    logs3 = [x[1] for x in app3.q.items if x[0] == 'log']
    ck('英文日志说清写不进去', any('Cannot write into the output folder' in l for l in logs3), logs3)
finally:
    shutil.rmtree(root, ignore_errors=True)

print()
print('全部通过' if not FAILS else ('失败 %d 项：%s' % (len(FAILS), '、'.join(FAILS))))
sys.exit(1 if FAILS else 0)
