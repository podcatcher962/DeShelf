# -*- coding: utf-8 -*-
"""卷帙关于页自测：两个按钮是不是真按钮、白名单、版本判断、文件指纹、措辞。

用法：python _test_about.py
不出图时只看断言；截图存到临时目录，路径会打印出来。
"""

import os
import sys
import time
import tkinter as tk
from tkinter import ttk

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import Juanzhi_Desktop as J

FAILS = []


def ck(name, ok, detail=''):
    print(('  ok   ' if ok else '  FAIL ') + name + ('' if ok else '   -> %r' % (detail,)))
    if not ok:
        FAILS.append(name)


def walk(w):
    for c in w.winfo_children():
        yield c
        for x in walk(c):
            yield x


def is_tip(lb):
    """提示行是唯一带 wraplength 的 Label，按这个认，别按文字猜。"""
    try:
        return int(lb.cget('wraplength')) > 0
    except Exception:
        return False


def wait_tip(root, w, tries=150):
    """等提示行出现非空、且不是「正在查」的文字。"""
    for _ in range(tries):
        root.update()
        for lb in [c for c in walk(w) if isinstance(c, tk.Label) and is_tip(c)]:
            t = str(lb.cget('text')).strip()
            if t and '正在查' not in t and 'Checking' not in t:
                return t
        time.sleep(0.1)
    return ''


print('\n[1] 版本比较')
for a, b, want in [('0.8.0', 'v0.8.1', -1), ('v1.2.3', '1.2.3', 0),
                   ('0.10.0', '0.9.9', 1), ('', '0.8.0', -1),
                   ('1.6.0M', '1.5.9', 1), ('v1.5.9', 'v1.5.10', -1)]:
    na, nb = J.ver_nums(a), J.ver_nums(b)
    got = (na > nb) - (na < nb)
    ck('%r vs %r = %d' % (a, b, want), got == want, (na, nb, got))

print('\n[2] 打开地址的白名单')
opened = []
J.webbrowser = type('W', (), {'open': staticmethod(lambda u: opened.append(u))})
ck('官方仓库放行', J.open_url(J.REPO_PAGE) is True and opened == [J.REPO_PAGE], opened)
opened.clear()
ck('外部站点不跳', J.open_url('https://evil.example.com/x') is False and not opened, opened)
opened.clear()
ck('前缀伪装不放行',
   J.open_url('https://github.com/podcatcher962.evil.com/x') is False and not opened, opened)
opened.clear()
ck('官方 Pages 放行',
   J.open_url('https://podcatcher962.github.io/deshelf/') is True and len(opened) == 1, opened)
opened.clear()

print('\n[3] 检查更新（真连一次）')
r = J.check_update()
ck('连上了 GitHub', r['ok'], r)
ck('官方最新是 v1.5.9', r.get('latest') == 'v1.5.9', r.get('latest'))
# 发版前本机（1.6.0）本来就比线上（1.5.9）新，这里只验判断与算术一致
_latest = r.get('latest') or ''
ck('版本判断与算术一致',
   r['older'] == (J.ver_nums(J.APP_VER) > J.ver_nums(_latest)) and
   r['has_new'] == (J.ver_nums(J.APP_VER) < J.ver_nums(_latest)),
   (J.APP_VER, r))
ck('带回官方发布时间', bool(r.get('pub')) and len(r['pub']) >= 10, r.get('pub'))
ck('带回资产体积', (r.get('size') or 0) > 1000000, r.get('size'))
ck('不带文件指纹（不解释原因）', 'digest' not in r, list(r))

print('\n[4] 三种版本分支')
old_ver = J.APP_VER
J.APP_VER = 'v1.5.0'
r_old = J.check_update()
ck('旧版判为有新版', r_old['ok'] and r_old['has_new'], r_old)
J.APP_VER = 'v9.9.9'
r_high = J.check_update()
ck('改高版本号被认出来', r_high['ok'] and r_high['older'], r_high)
J.APP_VER = old_ver

print('\n[5] 自身文件指纹')
ck('源码态不冒充官方文件', J.self_sha256() == '', J.self_sha256())

print('\n[6] 关于窗口里的两个按钮')
root = tk.Tk()
root.geometry('1x1+-4000+-4000')      # 主窗挪出屏幕，只留关于窗可见
a = J.App.__new__(J.App)
a.root = root
a.S = J.TEXTS[J.ZH]
a.show_about()
w = [c for c in root.winfo_children() if isinstance(c, tk.Toplevel)][0]
w.deiconify()
w.update_idletasks()
w.update()
time.sleep(0.4)
w.update()

btns = [c for c in walk(w) if isinstance(c, ttk.Button)]
texts = [str(b.cget('text')) for b in btns]
ck('有「打开 GitHub 仓库」', '打开 GitHub 仓库' in texts, texts)
ck('有「检查更新」', '检查更新' in texts, texts)

dl = [b for b in btns if str(b.cget('text')) == '去官方页面下载']
ck('「去官方页面下载」默认不占位', dl and dl[0].winfo_manager() == '',
   [b.winfo_manager() for b in dl])

repo = [b for b in btns if str(b.cget('text')) == '打开 GitHub 仓库'][0]
upd = [b for b in btns if str(b.cget('text')) == '检查更新'][0]
ck('两个按钮同一行', repo.winfo_y() == upd.winfo_y(), (repo.winfo_y(), upd.winfo_y()))
ck('按钮没被挤成一条线', repo.winfo_width() > 90 and upd.winfo_width() > 60,
   (repo.winfo_width(), upd.winfo_width()))

print('\n[7] 点一下「检查更新」')
upd.invoke()
got = wait_tip(root, w)
ck('点完有结果回来', bool(got), got)
ck('结果说清了版本对比',
   ('v1.6.0' in got and 'v1.5.9' in got) or '已是最新' in got, got)
ck('结果里带了官方发布日期', '官方发布' in got and (r.get('pub') or '')[:10] in got, got)
ck('查完按钮恢复可点', str(upd.cget('state')) != 'disabled', upd.cget('state'))

print('\n[8] 版本一样就只说「已是最新」')
w.destroy()
J.APP_VER = _latest                     # 假装本机就是这个版本
a.show_about()
w2 = [c for c in root.winfo_children() if isinstance(c, tk.Toplevel)][0]
w2.deiconify()
w2.update_idletasks()
w2.update()
btns2 = [c for c in walk(w2) if isinstance(c, ttk.Button)]
upd2 = [b for b in btns2 if str(b.cget('text')) == '检查更新'][0]
upd2.invoke()
got2 = wait_tip(root, w2)
ck('版本一样就说已是最新', '已是最新版本' in got2, got2)
ck('不解释为什么版本不对',
   ('sha256' not in got2) and ('不一致' not in got2) and ('不是官方' not in got2), got2)
ck('这一支不给下载按钮',
   not any(str(b.cget('text')) == '去官方页面下载' and b.winfo_manager() for b in btns2), '')
w = w2
J.APP_VER = old_ver

print('\n[9] 措辞：不指责、不点名')
BAN = ('盗版', '山寨', '假冒', '伪造', '侵权', '违法', '骗子', '抄袭',
       '未授权', '非法', '篡改', '恶意')
hits = []
for lang in ('zh', 'en'):
    for k, v in J.TEXTS[lang].items():
        for word in BAN:
            if word in str(v):
                hits.append((lang, k, word))
ck('界面文案里没有指责类词', not hits, hits)
for txt, name in ((J.ABOUT_ZH, '关于页正文'), (J.ABOUT_EN, 'about body')):
    hh = [word for word in BAN if word in txt]
    ck(name + '没有指责类词', not hh, hh)
ck('关于页写明欢迎 fork', 'fork' in J.ABOUT_ZH and 'forking' in J.ABOUT_EN.lower(), '')
ck('关于页写明官方构建在哪', '官方构建只在本仓库' in J.ABOUT_ZH, '')
ck('关于页不点名 fork 者',
   'ChenXu178' not in J.ABOUT_ZH and 'ChenXu178' not in J.ABOUT_EN, '')

print('\n[10] 截图')
try:
    from PIL import ImageGrab
    w.update()
    x, y = w.winfo_rootx(), w.winfo_rooty()
    img = ImageGrab.grab(bbox=(x, y, x + w.winfo_width(), y + w.winfo_height()))
    out = os.path.join(os.environ.get('TEMP', HERE), 'juanzhi_about.png')
    img.save(out)
    print('  截图 ->', out)
except Exception as e:
    print('  截图跳过：', type(e).__name__, e)

w.destroy()
root.destroy()

print('\n%s（失败 %d 项）' % ('全部通过' if not FAILS else '有失败：' + '、'.join(FAILS),
                          len(FAILS)))
sys.exit(1 if FAILS else 0)
