# -*- coding: utf-8 -*-
"""卷帙 1.6.0 exe 真机冒烟：启动 → 读窗口标题 → 截图 → 关闭。

打包后必须真跑一次：PyInstaller 会把没被静态引用的模块漏掉，
而 SMB/WebDAV 用的 urllib/xml/ssl 都是函数内 import，只有真点一次
「网络…」才会暴露缺模块。

    python _check_exe_163.py
"""

import ctypes
import ctypes.wintypes as wt
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
EXE = os.path.join(HERE, "dist", "卷帙.exe")
SHOT = os.path.join(os.environ.get("TEMP", "."), "jz163_exe.png")

u32 = ctypes.windll.user32


def titles_of(pid=0, must="卷帙"):
    """枚举顶层窗口标题。

    onefile 模式下 PyInstaller 的启动器会再 spawn 一个子进程跑真程序，
    窗口属于子进程、不属于 Popen 拿到的 pid——所以不能按 pid 过滤，
    按标题认人（pid 传了就额外核对一次）。
    """
    found = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(hwnd, _l):
        p = wt.DWORD()
        u32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if not u32.IsWindowVisible(hwnd):
            return True
        if pid and p.value != pid:
            return True
        n = u32.GetWindowTextLengthW(hwnd)
        if not n:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        u32.GetWindowTextW(hwnd, buf, n + 1)
        if must in buf.value:
            found.append(buf.value)
        return True

    u32.EnumWindows(cb, 0)
    return found


def main():
    if not os.path.isfile(EXE):
        print("找不到 %s" % EXE)
        return 2
    print("启动 %s" % EXE)
    p = subprocess.Popen([EXE], cwd=HERE)
    ok = False
    title = ""
    try:
        # 启动画面淡入 + 主窗出现，留够时间
        for _ in range(30):
            time.sleep(0.4)
            ts = titles_of()
            if ts:
                title = ts[0]
                if "卷帙" in title:
                    ok = True
                    break
        print("窗口标题：%r" % (title or "(还没出来)"))
        print("版本号在标题里：%s" % ("是" if "v1.6.0" in title else "否"))
        time.sleep(1.2)
        try:
            from PIL import ImageGrab
            hwnd = u32.FindWindowW(None, title) if title else 0
            if hwnd:
                r = wt.RECT()
                u32.GetWindowRect(hwnd, ctypes.byref(r))
                ImageGrab.grab(bbox=(r.left, r.top, r.right, r.bottom)).save(SHOT)
                print("截图 %s" % SHOT)
        except Exception as e:
            print("截图失败 %r" % (e,))
        good = ok and "v1.6.0" in title
        print("结果：%s" % ("通过" if good else "失败"))
        return 0 if good else 1
    finally:
        try:
            p.terminate()
            p.wait(timeout=5)
        except Exception:
            pass
        # onefile 的子进程不跟着父进程一起死，按映像名兜底清一次
        subprocess.run(["taskkill", "/F", "/IM", "卷帙.exe"],
                       capture_output=True)


if __name__ == "__main__":
    sys.exit(main())
