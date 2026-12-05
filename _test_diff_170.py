# -*- coding: utf-8 -*-
"""卷帙 1.6.0 新旧对比：同一批真实样本，1.5.9 与 1.6.0 各跑一遍

要回答的是「改动有没有把原来好的书改坏」，所以逐本比章数、字数、删行数，
差异列出来人工看一遍。

样本与旧版核心都不进仓库（真实书稿有版权，旧版核心体积大也没必要）。
要跑对比时用两个环境变量指过去：

    set JZ_OLD_CORE=D:\\path\\to\\jzcore_159.py
    set JZ_SAMPLES=D:\\path\\to\\samples

不设就只做新版单跑校验（打印每本的章数与字数，不做对比）。
"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OLD = os.environ.get("JZ_OLD_CORE", "")
SAMPLE_DIR = os.environ.get("JZ_SAMPLES") or os.path.join(HERE, "_sample")
sys.path.insert(0, HERE)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


old = load(OLD, "jz_old") if OLD and os.path.isfile(OLD) else None
import jzcore as new                                    # noqa: E402

SAMPLES = [
    "凡人修仙传.txt",
    "斗破苍穹-天蚕土豆.txt",
    "斗破苍穹(副本).txt",
    "诡秘之主.txt",
    "合并本.txt",
]

if old is None:
    print("未提供旧版核心（环境变量 JZ_OLD_CORE），只做新版单跑校验。")
    print("%-24s %10s %8s" % ("样本", "字数", "章数"))
    print("-" * 46)
    for rel in SAMPLES:
        p = os.path.join(SAMPLE_DIR, rel)
        if not os.path.exists(p):
            print("%-24s 缺文件" % rel)
            continue
        text = new.load_text(p)
        cn, _rn = new.clean_text(text, new.DEFAULT_ON, {})
        chn = new.split_chapters(cn)
        print("%-24s %10d %8d" % (rel, len(cn), len(chn)))
    sys.exit(0)

print("%-22s %10s %10s %10s %8s %8s"
      % ("样本", "旧删行", "新删行", "字数差", "旧章", "新章"))
print("-" * 76)
rows = []
for rel in SAMPLES:
    p = os.path.join(SAMPLE_DIR, rel)
    if not os.path.exists(p):
        print("%-22s 缺文件" % rel)
        continue
    text = new.load_text(p)
    so, sn = {}, {}
    co, ro = old.clean_text(text, old.DEFAULT_ON, so)
    cn, rn = new.clean_text(text, new.DEFAULT_ON, sn)
    cho = old.split_chapters(co)
    chn = new.split_chapters(cn)
    rows.append((rel, ro, rn, len(cn) - len(co), len(cho), len(chn), cho, chn))
    print("%-22s %10d %10d %10d %8d %8d"
          % (rel, ro, rn, len(cn) - len(co), len(cho), len(chn)))

print()
for name, ro, rn, dch, no, nn, cho, chn in rows:
    if ro == rn and dch == 0 and no == nn:
        print("= %s 完全一致" % name)
        continue
    print("~ %s" % name)
    if ro != rn:
        print("    删行 %d → %d（%+d）" % (ro, rn, rn - ro))
    if no != nn:
        print("    章数 %d → %d（%+d）" % (no, nn, nn - no))
        to = [t for t, _ in cho]
        tn = [t for t, _ in chn]
        only_o = [t for t in to if t not in tn][:4]
        only_n = [t for t in tn if t not in to][:4]
        if only_o:
            print("    旧有新无：%s" % only_o)
        if only_n:
            print("    新有旧无：%s" % only_n)
    # 正文总量（防止「章数没变但字丢了」）
    so_chars = sum(len(b) for _, b in cho)
    sn_chars = sum(len(b) for _, b in chn)
    if so_chars != sn_chars:
        print("    正文字数 %d → %d（%+d）" % (so_chars, sn_chars, sn_chars - so_chars))
