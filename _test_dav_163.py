# -*- coding: utf-8 -*-
"""卷帙 1.6.0 · WebDAV 客户端端到端自测（对着 tools/davtest_server.py 跑）。

    python _test_dav_163.py

覆盖：列目录 / 递归 / 中文与空格 / 扩展名过滤 / 下载完整性 /
缓存镜像结构 / Basic 认证（对与错）/ PUT 上传 / 404 与越界防护。
"""

import os
import shutil
import sys
import tempfile
import traceback

for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy",
          "ALL_PROXY", "all_proxy"):
    os.environ.pop(k, None)
os.environ["no_proxy"] = "*"
os.environ["NO_PROXY"] = "*"

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "tools"))

import jzcore                                        # noqa: E402
import davtest_server                                # noqa: E402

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
    tmp = tempfile.mkdtemp(prefix="davtest_")
    remote = os.path.join(tmp, "remote")
    os.makedirs(os.path.join(remote, "武侠", "金庸"), exist_ok=True)
    os.makedirs(os.path.join(remote, "空目录"), exist_ok=True)
    files = {
        "root.txt": "根目录的书\n第一章\n",
        "武侠/射雕.txt": "射雕英雄传\n第一回\n",
        "武侠/金庸/倚天屠龙记.text": "倚天屠龙记\n第一回\n",
        "武侠/有 空格.txt": "文件名带空格\n",
        "封面.epub": "NOT A TXT",
        "说明.md": "# 不是文本",
        "武侠/广告.dat": "x",
    }
    for rel, body in files.items():
        p = os.path.join(remote, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        # newline="" 才是原样字节；否则 Windows 会把 \n 改写成 \r\n，
        # 后面比字节数就永远差 2
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write(body)

    httpd, base = davtest_server.serve(remote, 0)
    httpd2, base_auth = davtest_server.serve(remote, 0, "lan", "pw123")
    try:
        print("--- 递归列目录（无认证）---")
        items = jzcore.dav_walk(base)
        rels = sorted(r for _u, r, _s in items)
        t("只收 .txt/.text", len(items) == 4, "got %r" % (rels,))
        t("根目录文件", "root.txt" in rels)
        t("一级子目录", "武侠/射雕.txt" in rels)
        t("二级子目录", "武侠/金庸/倚天屠龙记.text" in rels)
        t("中文与空格", "武侠/有 空格.txt" in rels)
        t("排除 epub", not any(r.endswith(".epub") for r in rels))
        t("排除 md", not any(r.endswith(".md") for r in rels))
        t("排除 dat", not any(r.endswith(".dat") for r in rels))
        t("空目录不报错", True)

        print("--- 下载完整性 ---")
        cache = jzcore.dav_cache(base)
        t("缓存目录已建", os.path.isdir(cache))
        bad = []
        for url, rel, _sz in items:
            dest = os.path.join(cache, *rel.split("/"))
            n = jzcore.dav_fetch(url, dest)
            want = files[rel]
            got = open(dest, "r", encoding="utf-8").read()
            if got != want or n != len(want.encode("utf-8")):
                bad.append(rel)
        t("4 个文件字节一致", not bad, "diff=%r" % bad)
        t("缓存镜像子目录", os.path.isdir(os.path.join(cache, "武侠", "金庸")))
        t("无残留 .part", not any(f.endswith(".part")
                                  for _d, _n, fs in os.walk(cache) for f in fs))

        print("--- depth=0 只返回自身 ---")
        one = jzcore.dav_list(base, depth=0)
        t("depth=0 一条", len(one) == 1, "got %d" % len(one))
        t("depth=0 是目录", one and one[0][1] is True)
        one1 = jzcore.dav_list(base, depth=1)
        t("depth=1 含子项", len(one1) > 1, "got %d" % len(one1))

        print("--- Basic 认证 ---")
        t("错密码抛错", _raises(lambda: jzcore.dav_list(base_auth, "lan", "wrong")))
        t("错密码 walk 也抛", _raises(lambda: jzcore.dav_walk(base_auth, "lan", "wrong")))
        items2 = jzcore.dav_walk(base_auth, "lan", "pw123")
        t("对密码能列", len(items2) == 4, "got %d" % len(items2))
        t("无认证被拒", _raises(lambda: jzcore.dav_list(base_auth)))

        print("--- PUT 上传 ---")
        up = os.path.join(tmp, "up.txt")
        with open(up, "w", encoding="utf-8", newline="") as f:
            f.write("上传测试\n")
        n = jzcore.dav_put(up, base + "上传/新书.txt")
        t("返回字节数", n == len("上传测试\n".encode("utf-8")), "got %d" % n)
        p = os.path.join(remote, "上传", "新书.txt")
        t("远程文件落地", os.path.isfile(p))
        t("内容一致", open(p, encoding="utf-8").read() == "上传测试\n")

        print("--- 异常路径 ---")
        # 根目录列不出来要报错（否则界面只会说「没找到 txt」，把密码错误说成空目录）
        t("不存在的目录报错", _raises(lambda: jzcore.dav_walk(base + "没有这个目录/")))
        t("404 有可读提示", "404" in jzcore.dav_err_text(
            _grab(lambda: jzcore.dav_walk(base + "nope/"))))
        t("401 有可读提示", "账号" in jzcore.dav_err_text(
            _grab(lambda: jzcore.dav_list(base_auth))))
        t("越界 ../ 被挡", _raises(lambda: jzcore.dav_fetch(
            base + "../../etc/passwd", os.path.join(tmp, "x"))))

        print("--- 地址归一 ---")
        t("dav_norm webdav://", jzcore.dav_norm("webdav://h/a") == "http://h/a/")
        t("src_kind 认 https", jzcore.src_kind("https://h/a") == "webdav")
        t("parse_smb 带凭据", jzcore.parse_smb("smb://u:p@nas/b")[1:] == ("u", "p"))
        t("UNC 判定", jzcore.src_kind(r"\\nas\b") == "unc")

        print("--- 缓存复用 ---")
        t("同址缓存稳定", jzcore.dav_cache(base) == cache)
        t("异址缓存分开", jzcore.dav_cache(base_auth) != cache)
    finally:
        httpd.shutdown()
        httpd2.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(jzcore.dav_cache(base), ignore_errors=True)
        shutil.rmtree(jzcore.dav_cache(base_auth), ignore_errors=True)

    print()
    print("PASS %d / FAIL %d" % (OK, BAD))
    return 0 if BAD == 0 else 1


def _raises(fn):
    try:
        fn()
        return False
    except Exception:
        return True


def _grab(fn):
    try:
        fn()
    except Exception as e:
        return e
    return None


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        sys.exit(2)
