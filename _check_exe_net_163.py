# -*- coding: utf-8 -*-
"""卷帙 1.6.0 · 打包后的 exe 走真实 WebDAV 连接（验 PyInstaller 有没有漏模块）。

起本地 WebDAV 服务器 → 调 `卷帙.exe --netcheck <url>` → 读回诊断文件。
这一步能抓到「界面能开、一点网络就闪退」这类只在打包版出现的问题
（xml.etree / ssl / base64 都是函数内 import，静态分析偶尔会漏）。

    python _check_exe_net_163.py
"""

import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "tools"))

for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
    os.environ.pop(k, None)
os.environ["no_proxy"] = "*"
os.environ["NO_PROXY"] = "*"

import davtest_server                                # noqa: E402

EXE = os.path.join(HERE, "dist", "卷帙.exe")
OUT = os.path.join(os.environ.get("TEMP", "."), "deshelf_netcheck.txt")
OK = BAD = 0


def t(name, cond, extra=""):
    global OK, BAD
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        BAD += 1
        print("  FAIL %s  %s" % (name, extra))


def main():
    tmp = tempfile.mkdtemp(prefix="jznet_")
    os.makedirs(os.path.join(tmp, "武侠"), exist_ok=True)
    with open(os.path.join(tmp, "武侠", "雾川纪事.txt"), "w",
              encoding="utf-8", newline="") as f:
        f.write("雾川纪事\n第一章\n雾很重。\n")
    with open(os.path.join(tmp, "根.txt"), "w", encoding="utf-8", newline="") as f:
        f.write("根目录\n")

    httpd, base = davtest_server.serve(tmp, 0)
    print("测试服务器：%s" % base)
    env = dict(os.environ, DESHELF_NETCHECK_QUIET="1")
    try:
        if os.path.exists(OUT):
            os.remove(OUT)
        print("调 exe --netcheck …")
        r = subprocess.run([EXE, "--netcheck", base], env=env,
                           capture_output=True, timeout=90)
        t("exe 正常退出（0=通过）", r.returncode == 0, r.returncode)
        t("诊断文件已生成", os.path.isfile(OUT))
        if os.path.isfile(OUT):
            txt = open(OUT, encoding="utf-8").read()
            print("  --- 诊断输出 ---")
            for ln in txt.splitlines()[:8]:
                print("  " + ln)
            t("认成 webdav", "webdav" in txt, txt[:80])
            t("找到 2 个文件", "发现文本文件：2 个" in txt, txt[:200])
            t("列出中文文件名", "雾川纪事.txt" in txt, txt[:300])
            t("没有异常堆栈", "Traceback" not in txt)

        # 再验一条错的地址：要给出人话而不是崩
        r2 = subprocess.run([EXE, "--netcheck", base + "没有这个目录/"],
                            env=env, capture_output=True, timeout=90)
        t("错地址返回非 0", r2.returncode != 0, r2.returncode)
        if os.path.isfile(OUT):
            txt2 = open(OUT, encoding="utf-8").read()
            t("错地址有中文提示", "404" in txt2, txt2[:160])
    finally:
        httpd.shutdown()
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)

    print()
    print("PASS %d / FAIL %d" % (OK, BAD))
    return 0 if BAD == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
