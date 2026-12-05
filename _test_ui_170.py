# -*- coding: utf-8 -*-
"""卷帙 1.6.0 界面自检：已清洗内容窗口、正则命中计数、从预览建章

造一本带乱码、逐位章号、序章、作者的话的样本，走真实界面路径。
"""
import os
import sys
import tempfile
import time
import tkinter as tk
from tkinter import ttk

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import Juanzhi_Desktop as J

FAILS = []
SHOTS = []


def walk(w):
    """递归列出控件树（含 ttk 的容器），给按钮/输入框断言用。"""
    out = []
    for c in w.winfo_children():
        out.append(c)
        out.extend(walk(c))
    return out


def ck(name, ok, detail=''):
    print(('  ok   ' if ok else '  FAIL ') + name + ('' if ok else '   -> %r' % (detail,)))
    if not ok:
        FAILS.append(name)


def shot(win, name):
    try:
        from PIL import ImageGrab
        if isinstance(win, tk.Toplevel):
            win.geometry('+320+150')      # 子窗口默认贴着父窗口居中，先挪开再截
            win.lift()
        win.update()
        time.sleep(0.25)
        x, y = win.winfo_rootx(), win.winfo_rooty()
        w, h = win.winfo_width(), win.winfo_height()
        p = os.path.join(tempfile.gettempdir(), name)
        ImageGrab.grab(bbox=(x, y, x + w, y + h)).save(p)
        SHOTS.append(p)
        print('   截图 %s' % p)
    except Exception as e:
        print('   截图失败 %r' % (e,))


SAMPLE = (
    '书名：雾川纪事\n作者：林渡\n\n'
    '序章\n'
    '那年冬天雾很重。\n\n'
    '第一章 起\n'
    '他推开门，\ufffd\ufffd外面白得看不见路。\n'
    '\ufffd\ufffd\ufffd\ufffd\n'
    '风从袖口灌进来。\n\n'
    '作者的话\n'
    '这一章写得慢，见谅。\n\n'
    '第二章 承\n'
    '雾散了一半。\n\n'
    '第四八二章 归\n'
    '逐位读法的章号，应当算 482。\n\n'
    '番外一\n'
    '很多年后的事。\n\n'
    '番外二\n'
    '再往后的事。\n'
)

tmp = os.path.join(tempfile.gettempdir(), 'jz170_sample.txt')
with open(tmp, 'w', encoding='utf-8') as f:
    f.write(SAMPLE)

root = tk.Tk()
root.geometry('1280x860+60+40')
app = J.App(root)
_info = J.jzcore.scan_file(tmp)
_info['title'] = '雾川纪事'
_info['sel'] = True
app.books = [_info]
app.refresh_info()
root.update()

print('[1] 清洗预览 + 已清洗内容窗口')
app.nb.select(app.tab_clean)
app.rule_vars['moji'].set(True)
root.update()
app.preview_clean()
root.update()
time.sleep(0.3)
ck('明细收集到了', len(app._clean_log) > 0, len(app._clean_log))
acts = set(x[1] for x in app._clean_log)
ck('既有 fix 也有 drop', 'fix' in acts and 'drop' in acts, acts)
ck('按钮上显示条数', str(len(app._clean_log)) in str(app.btn_clean_log.cget('text')),
   app.btn_clean_log.cget('text'))
shot(root, 'jz170_1_clean.png')
app.show_clean_log()
root.update()
tops = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)]
ck('窗口打开了', len(tops) == 1, len(tops))
if tops:
    w = tops[0]
    w.update()
    tv = None
    for c in w.winfo_children():
        for d in c.winfo_children():
            if d.winfo_class() == 'Treeview':
                tv = d
    if tv is None:
        for c in w.winfo_children():
            if c.winfo_class() == 'Treeview':
                tv = c
    ck('列表有行', tv is not None and len(tv.get_children()) > 0,
       len(tv.get_children()) if tv else None)
    shot(w, 'jz170_2_log.png')
    w.destroy()
root.update()

print('[2] 分章 + 正则命中计数')
app.nb.select(app.tab_chap)
root.update()
app.custom_re.set(r'第[0-9一二三四五六七八九十百]+章')
root.update()
time.sleep(0.9)
root.update()
hits = app.re_hits.get()
ck('命中计数出来了', '命中' in hits, hits)
ck('命中 3 个第N章标题', '3' in hits, hits)
app.custom_re.set('第[')
root.update()
time.sleep(0.9)
root.update()
ck('写错正则当场提示', '无效' in app.re_hits.get(), app.re_hits.get())
app.custom_re.set(r'第[0-9一二三四五六七八九十百]+章')
root.update()
time.sleep(0.9)
root.update()

app.preview_chap()
root.update()
time.sleep(0.3)
titles = [app.tv_chap.item(i, 'values')[1] for i in app.tv_chap.get_children()]
ck('序章没和第一章拼一起', not any('序章' in t for t in titles), titles)
ck('第四八二章在（自定义正则只认第N章）', any('第四八二章' in t for t in titles), titles)
# 换回内置规则：番外、作者的话都该按内置逻辑处理
app.custom_re.set('')
root.update()
time.sleep(0.5)
app.preview_chap()
root.update()
titles = [app.tv_chap.item(i, 'values')[1] for i in app.tv_chap.get_children()]
ck('番外一、番外二各成章', '番外一' in titles and '番外二' in titles, titles)
ck('序章独立成章、没拼成「序章 第一章」',
   '序章' in titles and not any('序章 第' in t for t in titles), titles)
body1 = [app._chap_rows[i][1] for i in range(len(app._chap_rows))
         if '第一章' in app._chap_rows[i][0]]
ck('作者的话留在第一章正文里', body1 and '作者的话' in body1[0], body1)
shot(root, 'jz170_3_chap.png')

print('[3] 从预览建章')
# 选第一章（有正文的那一章）
target = None
for i in app.tv_chap.get_children():
    if '第一章' in app.tv_chap.item(i, 'values')[1]:
        target = i
        break
ck('找到第一章', target is not None, titles)
if target:
    app.tv_chap.selection_set(target)
    n_before = len(app.tv_chap.get_children())
    app.open_chap_lines()
    root.update()
    tops = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)]
    ck('行预览窗口打开了', len(tops) == 1, len(tops))
    if tops:
        w = tops[0]
        w.update()
        txt = None
        for c in w.winfo_children():
            for d in c.winfo_children():
                if d.winfo_class() == 'Text':
                    txt = d
            if c.winfo_class() == 'Text':
                txt = c
        ck('正文行渲染出来了', txt is not None and int(txt.index('end-1c').split('.')[0]) > 1,
           txt.index('end-1c') if txt else None)
        shot(w, 'jz170_4_lines.png')
        if txt:
            # 光标放到第 3 行（正文第 2 行），按「从这一行起另起一章」
            txt.mark_set('insert', '3.0')
            w._btn_force.invoke()
            root.update()
            app.preview_chap()
            root.update()
            n_after = len(app.tv_chap.get_children())
            ck('章数增加了', n_after == n_before + 1, (n_before, n_after))
            forced_titles = [app.tv_chap.item(i, 'values')[1]
                             for i in app.tv_chap.get_children()
                             if 'forced' in app.tv_chap.item(i, 'tags')]
            ck('手动切点的章标了橙色', len(forced_titles) >= 1, forced_titles)
            shot(root, 'jz170_5_forced.png')

print()
print('[4] 导出文件名模板 + 改书名/作者')
# 切到导出页拍一张，确认新增的模板输入框没把版面挤坏
app.nb.select(app.tab_out)
root.update()
time.sleep(0.3)
root.update()
shot(root, 'jz163_7_out.png')
# 导出页应有一个模板输入框，绑定到 name_var
ents = [e for e in walk(app.tab_out) if isinstance(e, ttk.Entry)]
ck('导出页有文件名输入框', any(str(e.cget('textvariable')) == str(app.name_var)
                              for e in ents), [str(e.cget('textvariable')) for e in ents])
app.name_var.set('{序号}_{书名}')
ck('模板写进了 name_var', app.name_var.get() == '{序号}_{书名}', app.name_var.get())
ck('模板展开正确', J.apply_name_pattern(app.name_var.get(), '雾川志', '', 3) == '03_雾川志',
   J.apply_name_pattern(app.name_var.get(), '雾川志', '', 3))
app.name_var.set('')

# 改书名：走 edit_meta 的真实对话框
first = app.books[0]
old_title, old_author = first.get('title'), first.get('author')
app.edit_meta(first)
root.update()
tops = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)]
ck('改名窗口打开了', len(tops) == 1, len(tops))
if tops:
    w = tops[0]
    w.update()
    btns = [b for b in walk(w) if isinstance(b, ttk.Button)]
    ents2 = [e for e in walk(w) if isinstance(e, ttk.Entry)]
    ck('两个输入框（书名+作者）', len(ents2) >= 2, len(ents2))
    ck('书名预填了原书名', ents2 and ents2[0].get() == (old_title or ''), ents2 and ents2[0].get())
    shot(w, 'jz163_6_meta.png')
    ents2[0].delete(0, 'end')
    ents2[0].insert(0, '雾川夜话')
    ents2[1].delete(0, 'end')
    ents2[1].insert(0, '兰兰')
    okbtn = [b for b in btns if str(b.cget('text')) in ('保存', 'Save')][0]
    okbtn.invoke()
    root.update()
    ck('书名已改', first.get('title') == '雾川夜话', first.get('title'))
    ck('作者已改', first.get('author') == '兰兰', first.get('author'))
    ck('改名窗口已关闭', not [x for x in root.winfo_children() if isinstance(x, tk.Toplevel)])
    ck('列表显示新书名', any('雾川夜话' in str(app.tv.item(i, 'values'))
                            for i in app.tv.get_children()), '')
    # 空书名不许保存
    app.edit_meta(first)
    root.update()
    w2 = [x for x in root.winfo_children() if isinstance(x, tk.Toplevel)][0]
    w2.update()
    ents3 = [e for e in walk(w2) if isinstance(e, ttk.Entry)]
    ents3[0].delete(0, 'end')
    [b for b in walk(w2) if isinstance(b, ttk.Button)
     and str(b.cget('text')) in ('保存', 'Save')][0].invoke()
    root.update()
    ck('空书名被挡下', first.get('title') == '雾川夜话', first.get('title'))
    [b for b in walk(w2) if isinstance(b, ttk.Button)
     and str(b.cget('text')) in ('取消', 'Cancel')][0].invoke()
    root.update()
    # 恢复原值，别影响后面的截图
    first['title'], first['author'] = old_title, old_author
    app.reload_rows()

print()
print('全部通过' if not FAILS else ('失败 %d 项：%s' % (len(FAILS), '、'.join(FAILS))))
print('截图：')
for p in SHOTS:
    print('  ' + p)
root.destroy()
sys.exit(1 if FAILS else 0)
