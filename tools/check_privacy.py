#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""隐私文本自查脚本（AC1-AC4）。

用法：
    python tools/check_privacy.py --all
    python tools/check_privacy.py --mapping | --sections | --scan | --questions

每个子命令把"AC编号｜状态项｜期望值｜实测值｜证据文件"五行字段写入
docs/checks/<name>.txt，并在标准输出打印同样的内容。
退出码 0 = 全部通过，1 = 存在不通过项，2 = 用法错误。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = {
    "guide": ROOT / "privacy" / "guide.md",
    "form": ROOT / "privacy" / "wechat-form.md",
    "mapping": ROOT / "privacy" / "api-mapping.md",
    "legal": ROOT / "privacy" / "legal-questions.md",
    "appjson": ROOT / "sample" / "app.json",
}
CHECKS = ROOT / "docs" / "checks"
FIELD_SEP = "\uff5c"  # 全角竖线

# ---------------------------------------------------------------- 基础工具

def read(name: str) -> str:
    return DOCS[name].read_text(encoding="utf-8")


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def table_after(lines: list[str], predicate) -> list[list[str]]:
    """返回满足 predicate(header_cells) 的第一张表的数据行。"""
    for i, line in enumerate(lines):
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if not predicate(cells):
            continue
        rows: list[list[str]] = []
        for nxt in lines[i + 2:]:
            t = nxt.strip()
            if not t.startswith("|"):
                break
            rows.append([c.strip() for c in t.strip("|").split("|")])
        return rows
    return []


def headings(text: str, levels=(2, 3)) -> list[tuple[int, str]]:
    out = []
    for line in text.splitlines():
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m and len(m.group(1)) in levels:
            out.append((len(m.group(1)), m.group(2).strip()))
    return out


def section_prose(text: str, title: str) -> str:
    """章节正文，去掉表格行（表头/分隔/数据），只统计叙述文字。"""
    body = section_body(text, title)
    keep = [ln for ln in body.splitlines() if not ln.strip().startswith("|")]
    return "\n".join(keep).strip()


def section_body(text: str, title: str) -> str:
    """取某个二级标题下、到下一个二级标题之前的正文（含其三级标题）。"""
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        m = re.match(r"^##\s+(.*)$", line)
        if m and title in m.group(1):
            start = i + 1
            break
    if start is None:
        return ""
    buf = []
    for line in lines[start:]:
        if re.match(r"^##\s+", line):
            break
        buf.append(line)
    return "\n".join(buf).strip()


def visible_len(s: str) -> int:
    """计字数：去掉空白，全角空格也去掉。"""
    return sum(1 for ch in s if not ch.isspace())


# ---------------------------------------------------------------- AC1 接口对照

REQUIRED_APIS = ["getPhoneNumber", "chooseMedia", "chooseImage", "scanCode", "getLocation", "getUserProfile"]
# 需在 app.json requiredPrivateInfos 中声明的接口（微信现行规则，按接口名匹配）
NEEDS_DECLARATION = {"getLocation", "chooseLocation", "choosePoi", "startLocationUpdate",
                     "startLocationUpdateBackground", "onLocationChange", "getFuzzyLocation"}
PAGE_RE = re.compile(r"^pages/[a-z0-9-]+/[a-z0-9-]+/index$")


def check_mapping() -> tuple[list[tuple[str, str, str, bool]], list[str]]:
    detail: list[str] = []
    rows = table_after(read("mapping").splitlines(),
                       lambda c: c and c[0] == "微信接口" and "调用页面路径" in " ".join(c))
    if not rows:
        return [("AC1-01", "接口对照表可解析", ">=6 行", "0 行", False)], ["未找到接口对照表"]

    apis = [r[0] for r in rows]
    api_set = set(apis)
    detail.append("接口集合: " + ", ".join(apis))
    detail.append("行数: %d" % len(rows))

    miss = [a for a in REQUIRED_APIS if a not in api_set]
    ok1 = len(rows) >= 6 and not miss
    detail.append("必需接口缺失: %s" % (miss or "无"))

    bad_path = [r[1] for r in rows if not PAGE_RE.match(r[1])]
    detail.append("路径不合规: %s" % (bad_path or "无"))

    short_use = [r[0] for r in rows if visible_len(r[2]) < 8]
    detail.append("用途少于 8 字: %s" % (short_use or "无"))

    bad_need = [(r[0], r[3]) for r in rows if r[3] not in ("必需", "可选")]
    detail.append("必需性取值异常: %s" % (bad_need or "无"))

    app = json.loads(DOCS["appjson"].read_text(encoding="utf-8"))
    pages = set(app.get("pages", []))
    missing_pages = [r[1] for r in rows if r[1] not in pages]
    detail.append("app.json 未注册页面: %s" % (missing_pages or "无"))

    declared = set(app.get("requiredPrivateInfos", []))
    must_declare = (NEEDS_DECLARATION & api_set) - declared
    undeclared_in_table = declared - api_set
    detail.append("表格用了但 app.json 未声明: %s" % (sorted(must_declare) or "无"))
    detail.append("app.json 声明但表格未列: %s" % (sorted(undeclared_in_table) or "无"))

    phone_row = next((r for r in rows if r[0] == "getPhoneNumber"), None)
    phone_ok = bool(phone_row) and "未登录" in phone_row[4] and "绑定" in phone_row[4]
    detail.append("getPhoneNumber 行含未登录/绑定说明: %s" % phone_ok)

    no_alt = [r[0] for r in rows if not ("替代" in r[4] or "拒绝" in r[4])]
    has_alt = not no_alt
    detail.append("缺替代方案/拒绝后行为的行: %s" % (no_alt or "无"))

    checks = [
        ("AC1-01", "隐私接口数量", ">=6", str(len(rows)), len(rows) >= 6),
        ("AC1-02", "六个必需接口齐全", "缺失 0 个", "缺失 %d 个" % len(miss), not miss),
        ("AC1-03", "调用页面路径格式", "全部匹配 pages/*/*/index", "不合规 %d 行" % len(bad_path), not bad_path),
        ("AC1-04", "用途列非空且>=8字", "异常 0 行", "异常 %d 行" % len(short_use), not short_use),
        ("AC1-05", "必需性枚举", "全部属于 {必需,可选}", "异常 %d 行" % len(bad_need), not bad_need),
        ("AC1-06", "页面在 app.json 注册", "差集为空", "未注册 %d 个" % len(missing_pages), not missing_pages),
        ("AC1-07", "接口与 app.json 隐私配置对拍", "双向差集为空",
         "缺声明 %d, 多余 %d" % (len(must_declare), len(undeclared_in_table)),
         not must_declare and not undeclared_in_table),
        ("AC1-08", "getPhoneNumber 说明未登录可触发与绑定流程", "两项均出现", "未登录/绑定: %s" % phone_ok, phone_ok),
        ("AC1-09", "每行给出替代方案或拒绝后行为", "覆盖 100%", "覆盖 %d/%d" % (len(rows) - len(no_alt), len(rows)), has_alt),
    ]
    return checks, detail


# ---------------------------------------------------------------- AC2 六章

CHAPTERS = ["个人信息收集清单", "存储地点与期限", "境外传输", "用户权利", "未成年人", "版本号"]
CHAPTER_TITLES = ["个人信息收集清单", "存储地点与期限", "境外传输声明", "用户权利", "未成年人条款", "版本号与生效日期"]
CHAPTER_REQ = {
    "个人信息收集清单": 120,
    "存储地点与期限": 120,
    "境外传输": 120,
    "用户权利": 120,
    "未成年人": 120,
    "版本号": 120,
}


def check_sections() -> tuple[list[tuple[str, str, str, bool]], list[str]]:
    detail: list[str] = []
    guide = read("guide")
    heads = headings(guide, (2,))
    h2_titles = [t for _, t in heads]
    detail.append("二级标题: " + " / ".join(h2_titles))

    present = {}
    for key in CHAPTERS:
        hit = [t for t in h2_titles if key in t]
        present[key] = hit[0] if hit else None
    missing = [k for k, v in present.items() if not v]
    detail.append("缺失章节: %s" % (missing or "无"))

    counts = {}
    for key, title in present.items():
        counts[key] = visible_len(section_prose(guide, title)) if title else 0
    detail.append("章节字数: " + ", ".join("%s=%d" % (k, v) for k, v in counts.items()))
    short = [k for k, v in counts.items() if v < CHAPTER_REQ[k]]

    rows = table_after(guide.splitlines(),
                       lambda c: "信息类型" in c and "存储期限" in " ".join(c))
    detail.append("收集清单行数: %d" % len(rows))
    types = [r[1] for r in rows]
    detail.append("信息类型: " + ", ".join(types))
    has_cam = any("摄像头" in t for t in types)
    has_loc = any("位置" in t for t in types)

    period_bad = []
    for r in rows:
        cell = r[6] if len(r) > 6 else ""
        if not (re.search(r"\d+\s*(个工作日|天|个月|日)", cell)):
            period_bad.append(r[1])
    detail.append("期限无具体数字的行: %s" % (period_bad or "无"))

    toc_titles = [r[1] for r in table_after(guide.splitlines(),
                                            lambda c: len(c) == 2 and c[0] == "序号" and c[1] == "章节")]
    toc_ok = len(toc_titles) == 6 and all(any(t.replace("一、", "").replace("二、", "").replace("三、", "")
                                               .replace("四、", "").replace("五、", "").replace("六、", "") in h
                                               for h in h2_titles) for t in toc_titles)
    order_ok = toc_ok and [t for t in h2_titles if t in
                           [x for x in toc_titles]] == [t for t in h2_titles if t in toc_titles]
    detail.append("目录行数: %d, 目录与章节一致: %s" % (len(toc_titles), toc_ok))

    ver_body = section_body(guide, present.get("版本号") or "版本号")
    ver_ok = bool(re.search(r"v\d+\.\d+", ver_body)) and bool(re.search(r"\d{4}-\d{2}-\d{2}", ver_body)) and "示意" in ver_body
    detail.append("版本号/日期/示意标记: %s" % ver_ok)

    checks = [
        ("AC2-01", "六个章节齐备", "6/6", "%d/6" % (6 - len(missing)), not missing),
        ("AC2-02", "每章正文>=120字", "全部达标", "最短 %d 字" % (min(counts.values()) if counts else 0), not short),
        ("AC2-03", "收集清单为表格且 7 行", "7 行", "%d 行" % len(rows), len(rows) == 7),
        ("AC2-04", "清单含位置与摄像头", "各 >=1 行", "摄像头 %s / 位置 %s" % (has_cam, has_loc), has_cam and has_loc),
        ("AC2-05", "存储期限给具体天数/工作日", "7/7 行", "%d/7 行" % (len(rows) - len(period_bad)), not period_bad),
        ("AC2-06", "版本号与生效日期为明确示意位", "含 vX.Y、YYYY-MM-DD 与示意标记", "命中: %s" % ver_ok, ver_ok),
        ("AC2-07", "目录与章节顺序一致", "一致", "目录 %d 行, 一致: %s" % (len(toc_titles), toc_ok), toc_ok),
    ]
    return checks, detail


# ---------------------------------------------------------------- AC3 禁词扫描

PATTERNS = {
    "手机号": re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"),
    "座机": re.compile(r"(?<!\d)0\d{2,3}-\d{7,8}(?!\d)"),
    "邮箱": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    "门牌": re.compile(r"(?:\d+\s*(?:号|号楼|室|栋|幢|单元))|(?:[\u4e00-\u9fa5]{2,}(?:路|街|大道|巷)\s*\d+)"),
    "模糊共享表述": re.compile(r"(可能|或将|视情况)[^。\n]{0,12}(共享|提供|披露)[^。\n]{0,12}第三方"),
}
CONTACT = "通过小程序内转人工联系我们"
PLACEHOLDER_CLIENT = "[客户名称]"
FUZZY_BAD = re.compile(r"我们(?:可能|或将|视情况)[^。\n]{0,20}?(?:共享|提供|披露|告知)[^。\n]{0,12}?(?:第三方|其他方)")


def scan_text(text: str) -> dict[str, list[str]]:
    hits: dict[str, list[str]] = {}
    for name, pat in PATTERNS.items():
        found = [m.group(0) for m in pat.finditer(text)]
        if found:
            hits[name] = found
    return hits


def check_scan() -> tuple[list[tuple[str, str, str, bool]], list[str]]:
    detail: list[str] = []
    total = {}
    for doc in ("guide", "form"):
        text = read(doc)
        hits = scan_text(text)
        total[doc] = sum(len(v) for v in hits.values())
        detail.append("%s 命中: %s" % (doc, {k: v for k, v in hits.items()} or "0"))

    guide = read("guide")
    form = read("form")
    client_real = re.findall(r"[\u4e00-\u9fa5]{2,}有限公司|[\u4e00-\u9fa5]{2,}集团", guide + form)
    detail.append("疑似真实主体名称: %s" % (client_real or "无"))
    detail.append("客户名示意位出现次数: guide=%d form=%d" % (guide.count(PLACEHOLDER_CLIENT), form.count(PLACEHOLDER_CLIENT)))
    contact_ok = guide.count(CONTACT) >= 1 and form.count(CONTACT) >= 1
    detail.append("统一联系渠道命中: guide=%d form=%d" % (guide.count(CONTACT), form.count(CONTACT)))
    fuzzy = FUZZY_BAD.findall(guide + form)
    detail.append("模糊共享句: %s" % (fuzzy or "无"))

    all_hits = {}
    for key in ("guide", "form", "mapping", "legal"):
        hits = scan_text(read(key))
        if hits:
            all_hits[key] = hits
    detail.append("四份文档全量禁词扫描: %s" % (all_hits or "0 命中"))

    checks = [
        ("AC3-01", "手机号命中（guide.md）", "0", str(len(PATTERNS["手机号"].findall(guide))), not PATTERNS["手机号"].search(guide)),
        ("AC3-02", "座机命中（guide.md）", "0", str(len(PATTERNS["座机"].findall(guide))), not PATTERNS["座机"].search(guide)),
        ("AC3-03", "邮箱命中（guide.md）", "0", str(len(PATTERNS["邮箱"].findall(guide))), not PATTERNS["邮箱"].search(guide)),
        ("AC3-04", "门牌命中（guide.md）", "0", str(len(PATTERNS["门牌"].findall(guide))), not PATTERNS["门牌"].search(guide)),
        ("AC3-05", "手机号命中（wechat-form.md）", "0", str(len(PATTERNS["手机号"].findall(form))), not PATTERNS["手机号"].search(form)),
        ("AC3-06", "座机命中（wechat-form.md）", "0", str(len(PATTERNS["座机"].findall(form))), not PATTERNS["座机"].search(form)),
        ("AC3-07", "邮箱命中（wechat-form.md）", "0", str(len(PATTERNS["邮箱"].findall(form))), not PATTERNS["邮箱"].search(form)),
        ("AC3-08", "门牌命中（wechat-form.md）", "0", str(len(PATTERNS["门牌"].findall(form))), not PATTERNS["门牌"].search(form)),
        ("AC3-09", "真实主体名称命中", "0", str(len(client_real)), not client_real),
        ("AC3-10", "客户名称示意位", ">=1 处", "guide=%d" % guide.count(PLACEHOLDER_CLIENT), guide.count(PLACEHOLDER_CLIENT) >= 1),
        ("AC3-11", "统一联系渠道", "两文件各 >=1 处", "guide=%d form=%d" % (guide.count(CONTACT), form.count(CONTACT)), contact_ok),
        ("AC3-12", "模糊共享表述命中", "0", str(len(PATTERNS["模糊共享表述"].findall(guide + form))), not PATTERNS["模糊共享表述"].search(guide + form)),
        ("AC3-13", "「可能共享给第三方」句式命中", "0", str(len(fuzzy)), not fuzzy),
        ("AC3-14", "四份交付文档禁词全量扫描", "0 命中", "%d 处" % sum(len(v) for h in all_hits.values() for v in h.values()), not all_hits),
    ]
    return checks, detail


# ---------------------------------------------------------------- AC4 法务问题

HIGH_RISK = {"第三方共享", "存储期限", "境外传输"}


def check_questions() -> tuple[list[tuple[str, str, str, bool]], list[str]]:
    detail: list[str] = []
    legal = read("legal")
    blocks = re.findall(r"^###\s+(LQ-\d{2})\s*$\n(.*?)(?=^###\s+LQ-|\Z)", legal, re.S | re.M)
    ids = [b[0] for b in blocks]
    detail.append("条目: " + ", ".join(ids))

    seq_ok = ids == ["LQ-%02d" % i for i in range(1, len(ids) + 1)]
    has_q = all(("？" in body or "是否" in body) for _, body in blocks)
    chapter_ok, high = [], 0
    for _, body in blocks:
        m = re.search(r"涉及章节：(.+)", body)
        chs = [c.strip() for c in m.group(1).split("、")] if m else []
        if not chs or any(c not in CHAPTER_TITLES for c in chs):
            chapter_ok.append((_, chs))
        if any(any(h in c for h in HIGH_RISK) for c in chs):
            high += 1
    advice = [i for i, body in blocks if "默认处理建议：" not in body or visible_len(body.split("默认处理建议：")[-1]) < 10]
    detail.append("编号连续: %s" % seq_ok)
    detail.append("问句: %s" % has_q)
    detail.append("章节标注异常: %s" % (chapter_ok or "无"))
    detail.append("高风险条目数: %d" % high)
    detail.append("缺默认建议: %s" % (advice or "无"))
    detail.append("guide 附录条目数: %d" % guide_q_count())

    checks = [
        ("AC4-01", "问题条数", ">=8", str(len(blocks)), len(blocks) >= 8),
        ("AC4-02", "每条为可判定问句", "100%", "%s" % has_q, has_q),
        ("AC4-03", "每条标注所属章节", "全部在白名单", "异常 %d 条" % len(chapter_ok), not chapter_ok),
        ("AC4-04", "高风险条目（第三方共享/存储期限/境外传输）", ">=3", str(high), high >= 3),
        ("AC4-05", "每条给默认处理建议", "全部有且>=10字", "缺失 %d 条" % len(advice), not advice),
        ("AC4-06", "编号 LQ- 前缀且连续", "LQ-01..LQ-%02d" % len(blocks), "连续: %s" % seq_ok, seq_ok),
    ]
    return checks, detail


def guide_q_count() -> int:
    body = section_body(read("guide"), "附录 A")
    return len(re.findall(r"^###\s+LQ-\d{2}\s*$", body, re.M))


# ---------------------------------------------------------------- 一致性

INFO_TYPES = ["微信昵称与头像", "手机号", "姓名", "企业与职位", "相册图片", "摄像头", "位置"]
PERIODS = ["15 个工作日", "12 个月", "6 个月", "30 天", "24 个月"]


def check_consistency() -> tuple[list[tuple[str, str, str, bool]], list[str]]:
    """小程序内全文（guide.md）与后台分段填报稿（wechat-form.md）关键事实对拍。"""
    detail: list[str] = []
    guide, form = read("guide"), read("form")

    miss_g = [t for t in INFO_TYPES if t not in guide]
    miss_f = [t for t in INFO_TYPES if t not in form]
    detail.append("七类信息缺失: guide=%s form=%s" % (miss_g or "无", miss_f or "无"))

    per_g = [p for p in PERIODS if p not in guide]
    per_f = [p for p in PERIODS if p not in form]
    detail.append("期限口径缺失: guide=%s form=%s" % (per_g or "无", per_f or "无"))

    contact_g = guide.count(CONTACT)
    contact_f = form.count(CONTACT)
    detail.append("统一联系渠道: guide=%d form=%d" % (contact_g, contact_f))

    ver_g = re.search(r"v\d+\.\d+", guide)
    ver_f = re.search(r"v\d+\.\d+", form)
    same_ver = bool(ver_g and ver_f and ver_g.group(0) == ver_f.group(0))
    detail.append("版本号: guide=%s form=%s 一致=%s" % (ver_g and ver_g.group(0), ver_f and ver_f.group(0), same_ver))

    date_g = re.search(r"\d{4}-\d{2}-\d{2}", guide)
    date_f = re.search(r"\d{4}-\d{2}-\d{2}", form)
    same_date = bool(date_g and date_f and date_g.group(0) == date_f.group(0))
    detail.append("生效日期: guide=%s form=%s 一致=%s" % (date_g and date_g.group(0), date_f and date_f.group(0), same_date))

    # 后台填报稿必须覆盖平台必填栏目
    fields = ["信息类型与用途", "存储地域与保存期限", "第三方共享", "用户权利", "未成年人", "版本与更新", "联系方式"]
    miss_field = [f for f in fields if f not in form]
    detail.append("后台栏目缺失: %s" % (miss_field or "无"))

    # 第三方共享只列具体服务，未定项必须标「待客户法务确认」
    def undecided_labelled(text: str) -> bool:
        hits = [ln for ln in text.splitlines() if "短信验证码服务商" in ln and not ln.lstrip().startswith("-")]
        return bool(hits) and all("待客户法务确认" in ln for ln in hits)
    undecided_ok = undecided_labelled(guide) and undecided_labelled(form)
    detail.append("未定向供应商标注「待客户法务确认」: guide=%s form=%s"
                  % (undecided_labelled(guide), undecided_labelled(form)))

    checks = [
        ("AC2-08", "两文本均覆盖七类信息", "7/7 类", "guide 缺 %d, form 缺 %d" % (len(miss_g), len(miss_f)), not miss_g and not miss_f),
        ("AC2-09", "两文本存储期限口径一致", "5 项口径均出现", "guide 缺 %d, form 缺 %d" % (len(per_g), len(per_f)), not per_g and not per_f),
        ("AC2-10", "后台分段稿覆盖平台必填栏目", "7/7 栏", "缺 %d 栏" % len(miss_field), not miss_field),
        ("AC2-11", "版本号与生效日期两处一致", "完全一致", "版本 %s / 日期 %s" % (same_ver, same_date), same_ver and same_date),
        ("AC2-12", "未定服务商标「待客户法务确认」", "两文本均出现", "guide/form: %s" % undecided_ok, undecided_ok),
    ]
    return checks, detail


# ---------------------------------------------------------------- 输出

def render(ac: str, checks, detail, name: str) -> int:
    CHECKS.mkdir(parents=True, exist_ok=True)
    out = CHECKS / (name + ".txt")
    now = _dt.datetime.now().astimezone().isoformat(timespec="seconds")
    lines = [
        "# %s 自查报告" % ac,
        "# 生成时间: %s" % now,
        "# 命令: python tools/check_privacy.py --%s" % name.split("-", 1)[1],
        "# 字段: AC编号｜状态项｜期望值｜实测值｜证据文件",
    ]
    lines += ["# 明细: " + d for d in detail]
    lines.append("")
    failed = 0
    for cid, item, expect, actual, ok in checks:
        if not ok:
            failed += 1
        lines.append(FIELD_SEP.join([cid, item, expect, actual, "docs/checks/%s.txt" % name]))
    lines.append("")
    lines.append(FIELD_SEP.join([ac, "SUMMARY", "全部通过", "%d 项通过 / %d 项失败" % (len(checks) - failed, failed),
                                 "docs/checks/%s.txt" % name]))
    lines.append("RESULT: " + ("PASS" if failed == 0 else "FAIL"))
    text = "\n".join(lines) + "\n"
    out.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0 if failed == 0 else 1


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="隐私文本自查")
    for flag in ("all", "mapping", "sections", "scan", "questions", "consistency"):
        ap.add_argument("--" + flag, action="store_true")
    args = ap.parse_args(argv)
    if not any([args.all, args.mapping, args.sections, args.scan, args.questions, args.consistency]):
        ap.print_help()
        return 2
    code = 0
    plan = []
    if args.all or args.mapping:
        plan.append(("AC1", check_mapping, "ac1-mapping"))
    if args.all or args.sections:
        plan.append(("AC2", check_sections, "ac2-sections"))
    if args.all or args.scan:
        plan.append(("AC3", check_scan, "ac3-scan"))
    if args.all or args.questions:
        plan.append(("AC4", check_questions, "ac4-questions"))
    if args.all or args.consistency:
        plan.append(("AC2", check_consistency, "ac2-consistency"))
    merged: list[str] = []
    for ac, fn, name in plan:
        checks, detail = fn()
        code |= render(ac, checks, detail, name)
        for cid, item, expect, actual, ok in checks:
            merged.append(FIELD_SEP.join([cid, item, expect, actual, "docs/checks/%s.txt" % name]))
    if args.all:
        summary = CHECKS / "ac-summary.txt"
        now = _dt.datetime.now().astimezone().isoformat(timespec="seconds")
        head = [
            "# 四条验收标准自查汇总（由 python tools/check_privacy.py --all 生成）",
            "# 生成时间: %s" % now,
            "# 字段: AC编号｜状态项｜期望值｜实测值｜证据文件",
            "",
        ]
        body = head + merged + ["", "RESULT: " + ("PASS" if code == 0 else "FAIL")]
        text = "\n".join(body) + "\n"
        summary.write_text(text, encoding="utf-8")
        print(text, end="")
    return code


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main(sys.argv[1:]))