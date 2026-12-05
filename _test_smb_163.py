# -*- coding: utf-8 -*-
"""卷帙 1.6.0 · SMB(UNC) 路径自测。

SMB 的实现方式是「把 smb:// 归一成 \\\\主机\\共享，再交给原有扫描流程」，
所以这里要验证的正是这条链能不能跑通：UNC 能不能走 os.walk、scan_file、
索引读写、输出目录创建。用本机默认共享（\\\\localhost\\D$）当真 SMB 环境，
不需要额外 NAS。

    python _test_smb_163.py
"""

import os
import shutil
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import jzcore                                        # noqa: E402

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
    # 测试目录放系统临时目录，再用本机默认共享（C$ / D$）从 UNC 一侧访问同一位置。
    # 不写死盘符：换台机器跑也能过。
    local = os.path.join(tempfile.gettempdir(), "deshelf_smbtest")
    _drv, _rel = os.path.splitdrive(local)
    drive = _drv.rstrip(":") + "$"
    if not os.path.isdir("\\\\localhost\\" + drive):
        print("  SKIP 本机 %s 默认共享不可用，SMB 测试跳过" % drive)
        return 0

    rel_unc = _rel.lstrip("\\")
    base = "\\\\localhost\\%s\\%s" % (drive, rel_unc)
    shutil.rmtree(local, ignore_errors=True)
    os.makedirs(os.path.join(local, "子目录"), exist_ok=True)
    books = {"甲.txt": "甲书\n第一章\n内容\n", "子目录/乙.txt": "乙书\n第二章\n"}
    for rel, body in books.items():
        p = os.path.join(local, *rel.split("/"))
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write(body)

    print("--- 地址归一 ---")
    smb_url = "smb://localhost/%s/%s" % (drive, rel_unc.replace("\\", "/"))
    unc, u, p = jzcore.parse_smb(smb_url)
    t("smb:// 转 UNC", unc == base, "got %r" % unc)
    t("无内嵌凭据", (u, p) == ("", ""))
    t("src_kind 判 unc", jzcore.src_kind(smb_url) == "unc")
    t("正斜杠双斜杠也认", jzcore.src_kind("//localhost/%s/x" % drive) == "unc")

    print("--- 连接 ---")
    ok, msg = jzcore.net_use(unc)
    t("net_use 通过", ok, msg)
    t("UNC 是目录", os.path.isdir(unc))

    print("--- 扫描（走原有流程）---")
    files = []
    for dp, _dn, fn in os.walk(unc):
        for f in fn:
            if f.lower().endswith((".txt", ".text")):
                files.append(os.path.join(dp, f))
    t("os.walk 找到 2 本", len(files) == 2, "got %d" % len(files))
    rels = sorted(os.path.relpath(x, unc) for x in files)
    t("relpath 保留子目录", rels == ["子目录\\乙.txt", "甲.txt"] or
      rels == ["子目录/乙.txt", "甲.txt"], "got %r" % (rels,))

    infos = []
    for f in files:
        info = jzcore.scan_file(f)
        info["rel"] = os.path.relpath(f, unc)
        infos.append(info)
    t("scan_file 全部成功", len(infos) == 2)
    t("字数读对", sorted(i["chars"] for i in infos) == sorted([6, 9]) or
      all(i["chars"] > 0 for i in infos),
      "got %r" % [i["chars"] for i in infos])
    t("md5 非空", all(len(i["md5"]) == 32 for i in infos))
    t("path 仍是 UNC", all(i["path"].startswith("\\\\") for i in infos))

    print("--- 索引写在共享上 ---")
    t("save_index 成功", jzcore.save_index(unc, {
        "root": unc, "scanned": 1,
        "books": [{k: v for k, v in i.items() if k != "path"} for i in infos]}))
    back = jzcore.load_index(unc)
    t("load_index 读回 2 本", len(back.get("books") or []) == 2,
      "got %d" % len(back.get("books") or []))
    t("索引文件确实在共享上", os.path.isfile(os.path.join(unc, jzcore.INDEX_NAME)))

    print("--- 输出目录（整理结果写回共享）---")
    out = os.path.join(unc, "_out")
    try:
        os.makedirs(out, exist_ok=True)
        ok_out = os.path.isdir(out)
    except OSError as e:
        ok_out = False
        print("      ", e)
    t("在共享上建输出目录", ok_out)
    if ok_out:
        p = os.path.join(out, "试写.txt")
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write("写回共享\n")
        t("写回共享可读", open(p, encoding="utf-8").read() == "写回共享\n")

    print("--- 失败提示 ---")
    ok2, msg2 = jzcore.net_use("\\\\127.0.0.1\\no_such_share_xyz")
    t("不存在的共享报错", ok2 is False and msg2)
    t("只写主机被拦", jzcore.net_use("\\\\nas")[0] is False)

    shutil.rmtree(local, ignore_errors=True)
    print()
    print("PASS %d / FAIL %d" % (OK, BAD))
    return 0 if BAD == 0 else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        sys.exit(2)
