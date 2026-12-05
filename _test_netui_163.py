# -*- coding: utf-8 -*-
"""卷帙 1.6.0 · 网络书库界面自检（SMB / WebDAV 入口）。

不真的连网：net_connect 被替换成记录器，只验证界面链路——
按钮在不在、文案对不对、类型切换、地址预填、参数有没有传对。

    python _test_netui_163.py
"""

import os
import sys
import tempfile
import time
import tkinter as tk

os.environ.setdefault("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "--no-sandbox")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import Juanzhi_Desktop as J                       # noqa: E402

# 配置隔离：真跑一次会把 net_kind/net_addr 写进用户的 ~/.deshelf_config.json，
# 下一次自检就从「默认 SMB」变成「上次用的类型」，测试自己把自己搞挂。
_CFG = os.path.join(tempfile.gettempdir(), "jz163_test_config.json")
if os.path.exists(_CFG):
    os.remove(_CFG)
J.jzcore.CONFIG_PATH = _CFG

# 模态框会让自动化卡死（showwarning 一直等用户点确定）。全部换成本地记录器，
# 顺便还能断言「该提示的时候确实提示了」。
BOXES = []


def _fake_box(kind):
    def f(*a, **kw):
        BOXES.append((kind, a))
        return "ok"
    return f


for _k in ("showwarning", "showinfo", "showerror"):
    setattr(J.messagebox, _k, _fake_box(_k))

FAILS = []
SHOTS = []


def ck(name, ok, detail=""):
    print(("  ok   " if ok else "  FAIL ") + name +
          ("" if ok else "   -> %r" % (detail,)))
    if not ok:
        FAILS.append(name)


def shot(win, name):
    try:
        from PIL import ImageGrab
        if isinstance(win, tk.Toplevel):
            win.geometry("+340+160")
            win.lift()
        win.update()
        time.sleep(0.2)
        x, y = win.winfo_rootx(), win.winfo_rooty()
        w, h = win.winfo_width(), win.winfo_height()
        p = os.path.join(tempfile.gettempdir(), name)
        ImageGrab.grab(bbox=(x, y, x + w, y + h)).save(p)
        SHOTS.append(p)
        print("   截图 %s" % p)
    except Exception as e:
        print("   截图失败 %r" % (e,))


def find_btn(win, text_part):
    for c in win.winfo_children():
        if c.winfo_class() == "TButton":
            try:
                if text_part in str(c.cget("text")):
                    return c
            except tk.TclError:
                pass
        r = find_btn(c, text_part)
        if r is not None:
            return r
    return None


def tops(root):
    return [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)]


root = tk.Tk()
root.geometry("1280x860+60+40")
app = J.App(root)
root.update()

print("[1] 入口")
S = app.S
btn = find_btn(root, S["b_net"])
ck("顶栏有「网络…」按钮", btn is not None, S["b_net"])
ck("按钮可见且有宽度", btn is not None and btn.winfo_width() > 30,
   btn.winfo_width() if btn else None)
shot(root, "jz163_1_top.png")

print("[2] 对话框默认态")
calls = []
app.net_connect = lambda *a, **kw: calls.append((a, kw))
app.pick_net()
root.update()
ws = tops(root)
ck("对话框打开了", len(ws) == 1, len(ws))
w = ws[0]
w.update()
ck("默认 SMB", w._var_kind.get() == "smb", w._var_kind.get())
ck("SMB 时证书勾选被禁用", str(w._chk_insecure.cget("state")) == "disabled",
   w._chk_insecure.cget("state"))
ck("地址框可输入", w._ent_addr.winfo_width() > 80, w._ent_addr.winfo_width())
shot(w, "jz163_2_dialog_smb.png")

print("[3] 切到 WebDAV")
w._var_kind.set("dav")
root.update()
w.update()
ck("类型切到 dav", w._var_kind.get() == "dav")
ck("证书勾选恢复可用", str(w._chk_insecure.cget("state")) == "normal",
   w._chk_insecure.cget("state"))
tips = []
for c in w.winfo_children():
    pass
# 提示文案随类型变：找含 https 的 Label
def collect_labels(win, out):
    for c in win.winfo_children():
        if c.winfo_class() == "TLabel":
            try:
                out.append(str(c.cget("text")))
            except tk.TclError:
                pass
        collect_labels(c, out)
    return out


labels = collect_labels(w, [])
ck("WebDAV 提示出现", any("https://" in t for t in labels), labels)
ck("SMB 提示已收起", not any("\\\\NAS" in t for t in labels), labels)
shot(w, "jz163_3_dialog_dav.png")

print("[4] 空地址不提交")
BOXES.clear()
w._var_addr.set("")
w._btn_go.invoke()
root.update()
ck("空地址没触发连接", not calls, calls)
ck("空地址有提示框", len(BOXES) == 1, BOXES)
ck("对话框还开着", len(tops(root)) == 1)

print("[5] 填地址后提交")
w._var_addr.set("https://dav.example.com/dav/书库/")
w._var_user.set("lan")
w._var_pwd.set("pw")
w._var_insecure.set(True)
w._btn_go.invoke()
root.update()
ck("连接被调用一次", len(calls) == 1, calls)
if calls:
    a, kw = calls[0]
    ck("类型传 dav", a[0] == "dav", a)
    ck("地址传对", a[1] == "https://dav.example.com/dav/书库/", a)
    ck("账号密码传对", (a[2], a[3]) == ("lan", "pw"), a)
    ck("忽略证书传 True", a[4] is True, a)
ck("提交后对话框关闭", len(tops(root)) == 0, len(tops(root)))
ck("地址被记住", app.cfg.get("net_addr_dav") == "https://dav.example.com/dav/书库/",
   app.cfg.get("net_addr_dav"))
ck("密码没写进配置", "pw" not in str(app.cfg))

print("[6] 再开一次：地址自动填好")
app.pick_net()
root.update()
ws = tops(root)
ck("对话框再次打开", len(ws) == 1)
if ws:
    w2 = ws[0]
    w2.update()
    ck("记住的类型生效", w2._var_kind.get() == "dav", w2._var_kind.get())
    ck("地址自动填好", "dav.example.com" in w2._var_addr.get(), w2._var_addr.get())
    ck("用户名记住", w2._var_user.get() == "lan", w2._var_user.get())
    ck("密码栏是空的", w2._var_pwd.get() == "", w2._var_pwd.get())
    w2.destroy()
root.update()

print("[7] do_scan 对网络地址的分流")
calls.clear()
app.dir_var.set("https://dav.example.com/dav/书库/")
app.do_scan()
root.update()
ws = tops(root)
ck("webdav 地址转去网络对话框", len(ws) == 1, len(ws))
if ws:
    w3 = ws[0]
    w3.update()
    ck("对话框预填了那个地址", "dav.example.com" in w3._var_addr.get(),
       w3._var_addr.get())
    ck("类型自动切成 dav", w3._var_kind.get() == "dav", w3._var_kind.get())
    w3.destroy()
root.update()
ck("没有直接开始扫描", not calls)

app.dir_var.set("smb://localhost/D$/Workuddy")
app.do_scan()
root.update()
ck("smb:// 归一成 UNC", app.dir_var.get() == "\\\\localhost\\D$\\Workuddy",
   app.dir_var.get())

print("[8] 书库列表显示远程路径")
info = {
    "path": os.path.join(tempfile.gettempdir(), "x.txt"),
    "name": "x.txt", "title": "试书", "author": "无名",
    "size": 10, "md5": "0" * 32, "enc": "utf-8", "chars": 5,
    "mtime": 0, "chapters": -1, "sel": True,
    "rel": os.path.join("武侠", "x.txt"),
}
app.dav_map = {info["rel"]: "https://dav.example.com/dav/书库/武侠/x.txt"}
app.books = []
for r in app.tv.get_children():
    app.tv.delete(r)
app.add_book(info)
root.update()
vals = app.tv.item("0", "values")
ck("相对路径列显示远程", "dav.example.com" in str(vals[-1]), vals)
ck("src 写进了书籍字典", info.get("src", "").startswith("https://"), info.get("src"))
shot(root, "jz163_4_lib.png")

print()
print("全部通过" if not FAILS else ("失败 %d 项：%s" % (len(FAILS), "、".join(FAILS))))
print("截图：")
for p in SHOTS:
    print("  " + p)
root.destroy()
sys.exit(1 if FAILS else 0)
