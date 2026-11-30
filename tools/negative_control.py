#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""反向对照：向副本注入真实违规，证明自查脚本会变红（不是只会全绿）。

用法：python tools/negative_control.py
输出：docs/checks/reverse-control.txt（字段 AC编号｜状态项｜期望值｜实测值｜证据文件）

每条用例把四份文档复制到临时目录，注入一处违规，重跑对应检查，
要求"该用例预期的检查项由 PASS 变为 FAIL"，同时基线（未注入）必须 PASS。
"""
from __future__ import annotations

import datetime as _dt
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import tools.check_privacy as cp  # noqa: E402

OUT = ROOT / "docs" / "checks" / "reverse-control.txt"
SEP = "\uff5c"

INJECTIONS = [
    ("AC1-02", "删除必需接口 scanCode", "mapping", "| scanCode |", "| scanCodeOld |"),
    ("AC1-03", "页面路径缺 /index", "mapping", "pages/auth/login/index", "pages/auth/login"),
    ("AC1-07", "表格加接口但 app.json 未声明", "mapping", "| getPhoneNumber |",
     "| getFuzzyLocation | pages/map/resource/index | 模糊定位，用于资源地图附近空间排序与展示 | 可选 | 拒绝后改用替代方案按空间名称搜索 |\n| getPhoneNumber |"),
    ("AC2-01", "删掉未成年人章节标题", "guide", "## 五、未成年人条款", "## 五、补充说明"),
    ("AC2-05", "存储期限改成模糊表述", "guide", "签到记录保存 12 个月后自动删除", "签到记录按法律法规要求的期限保存"),
    ("AC3-01", "注入 11 位手机号", "guide", None, "\n咨询电话：13812345678。\n"),
    ("AC3-03", "注入邮箱地址", "guide", None, "\n邮箱：privacy@example.com。\n"),
    ("AC3-04", "注入门牌地址", "guide", None, "\n办公地址：科技路 88 号 3 栋 501 室。\n"),
    ("AC3-12", "注入模糊共享句", "guide", None, "\n我们可能将你的个人信息共享给第三方。\n"),
    ("AC4-01", "砍到 6 条问题", "legal", "### LQ-07", "__CUT__"),
    ("AC4-03", "章节标注越界", "legal", "- 涉及章节：未成年人条款", "- 涉及章节：合规条款"),
    ("AC4-05", "删掉默认处理建议", "legal",
     "- 默认处理建议：按 15 个工作日执行，并在注销页与冷静期提示中写明该时限。", "- 处理建议：待定。"),
]

CHECKS = {"AC1": cp.check_mapping, "AC2": cp.check_sections, "AC3": cp.check_scan, "AC4": cp.check_questions}


def failed_ids(checks):
    return [c[0] for c in checks if not c[4]]


def run_all():
    out = {}
    for ac, fn in CHECKS.items():
        out[ac] = fn()[0]
    return out


def make_sandbox(tmp: Path):
    docs = {}
    for key, src in cp.DOCS.items():
        dst = tmp / src.name
        shutil.copy(src, dst)
        docs[key] = dst
    return docs


def main() -> int:
    baseline = run_all()
    base_fail = sorted({c[0] for checks in baseline.values() for c in checks if not c[4]})

    rows = []
    all_ok = not base_fail
    with tempfile.TemporaryDirectory(prefix="privacy-neg-") as td:
        for cid, title, doc, old, new in INJECTIONS:
            ac = cid.split("-")[0]
            tmp = Path(td) / ac
            tmp.mkdir(parents=True, exist_ok=True)
            docs = make_sandbox(tmp)
            target = docs[doc]
            text = target.read_text(encoding="utf-8")
            if old is None:
                text = text + new
            elif new == "__CUT__":
                text = text.split(old)[0]
            else:
                assert old in text, "注入锚点不存在: %s" % old
                text = text.replace(old, new, 1)
            target.write_text(text, encoding="utf-8")

            saved = cp.DOCS
            cp.DOCS = docs
            try:
                checks = CHECKS[ac]()[0]
            finally:
                cp.DOCS = saved
            ids = failed_ids(checks)
            caught = cid in ids
            all_ok = all_ok and caught
            rows.append((cid, title, "注入后 %s 必须为 FAIL" % cid,
                         "FAIL" if caught else "仍 PASS（漏检）",
                         "docs/checks/reverse-control.txt",
                         caught))

    now = _dt.datetime.now().astimezone().isoformat(timespec="seconds")
    lines = [
        "# 反向对照报告（故意注入违规，验证自查会变红）",
        "# 生成时间: %s" % now,
        "# 命令: python tools/negative_control.py",
        "# 字段: AC编号｜状态项｜期望值｜实测值｜证据文件",
        "# 基线未注入时失败项: %s" % (base_fail or "无"),
        "",
    ]
    for ac, title, expect, actual, ev, ok in rows:
        lines.append(SEP.join([ac, "反向对照：" + title, expect, actual, ev]))
    lines.append("")
    lines.append(SEP.join(["ALL", "SUMMARY", "全部注入均被检出",
                           "%d 项检出 / %d 项漏检" % (sum(1 for r in rows if r[5]), sum(1 for r in rows if not r[5])),
                           "docs/checks/reverse-control.txt"]))
    lines.append("RESULT: " + ("PASS" if all_ok else "FAIL"))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join(lines) + "\n"
    OUT.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
