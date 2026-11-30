# -*- coding: utf-8 -*-
"""正反向用例：基线全绿 + 故意注入违规必须变红。

运行：python -m pytest -q
"""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

import tools.check_privacy as cp
from tools.check_privacy import (
    check_consistency,
    check_mapping,
    check_questions,
    check_scan,
    check_sections,
)

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def sandbox(tmp_path, monkeypatch):
    """把四份文档与 app.json 复制到临时目录，并让检查器只读副本。"""
    docs = {}
    for key, src in cp.DOCS.items():
        dst = tmp_path / src.name
        shutil.copy(src, dst)
        docs[key] = dst
    monkeypatch.setattr(cp, "DOCS", docs)
    return docs


def failed(checks):
    return [c for c in checks if not c[4]]


def failed_ids(checks):
    return [c[0] for c in failed(checks)]


def append(docs, key, text):
    p = docs[key]
    p.write_text(p.read_text(encoding="utf-8") + text, encoding="utf-8")


def replace(docs, key, old, new):
    p = docs[key]
    body = p.read_text(encoding="utf-8")
    assert old in body, "被测文本不存在: %s" % old
    p.write_text(body.replace(old, new), encoding="utf-8")


# ------------------------------------------------------------------ 基线全绿

def test_baseline_ac1(sandbox):
    checks, detail = check_mapping()
    assert not failed(checks), failed(checks)
    assert "行数: 7" in " ".join(detail)


def test_baseline_ac2(sandbox):
    checks, _ = check_sections()
    assert not failed(checks), failed(checks)


def test_baseline_ac3(sandbox):
    checks, _ = check_scan()
    assert not failed(checks), failed(checks)


def test_baseline_ac4(sandbox):
    checks, _ = check_questions()
    assert not failed(checks), failed(checks)


# ------------------------------------------------------------------ AC1 反向

def test_ac1_missing_required_api_turns_red(sandbox):
    replace(sandbox, "mapping", "| scanCode |", "| scanCodeX |")
    checks, _ = check_mapping()
    assert "AC1-02" in failed_ids(checks)


def test_ac1_bad_page_path_turns_red(sandbox):
    replace(sandbox, "mapping", "pages/auth/login/index", "pages/auth/login")
    checks, _ = check_mapping()
    assert "AC1-03" in failed_ids(checks)


def test_ac1_page_not_in_appjson_turns_red(sandbox):
    replace(sandbox, "mapping", "| getPhoneNumber | pages/auth/login/index |",
            "| getPhoneNumber | pages/auth/signup/index |")
    checks, _ = check_mapping()
    assert "AC1-06" in failed_ids(checks)


def test_ac1_undeclared_private_api_turns_red(sandbox):
    # 表格加了 getFuzzyLocation 但 app.json 未声明，差集必须非空
    replace(sandbox, "mapping", "| getUserProfile |",
            "| getFuzzyLocation | pages/map/resource/index | 模糊定位，仅用于资源地图附近空间排序展示 | 可选 | 拒绝后改用替代方案按空间名称搜索 |\n| getUserProfile |")
    checks, _ = check_mapping()
    assert "AC1-07" in failed_ids(checks)


def test_ac1_phone_without_binding_note_turns_red(sandbox):
    replace(sandbox, "mapping", "未登录也可在登录页触发", "登录页触发")
    replace(sandbox, "mapping", "回调后走「手机号 → 绑定会员企业」流程", "回调后直接进入首页")
    checks, _ = check_mapping()
    assert "AC1-08" in failed_ids(checks)


def test_ac1_short_purpose_turns_red(sandbox):
    replace(sandbox, "mapping", "会员注册登录与账号绑定，用微信手机号快捷验证替代手工输入", "登录用")
    checks, _ = check_mapping()
    assert "AC1-04" in failed_ids(checks)


# ------------------------------------------------------------------ AC2 反向

def test_ac2_drop_chapter_turns_red(sandbox):
    replace(sandbox, "guide", "## 五、未成年人条款", "## 五、补充说明")
    checks, _ = check_sections()
    assert "AC2-01" in failed_ids(checks)


def test_ac2_thin_chapter_turns_red(sandbox):
    body_start = "## 四、用户权利"
    text = sandbox["guide"].read_text(encoding="utf-8")
    head, _, tail = text.partition(body_start)
    tail_body, _, rest = tail.partition("\n## ")
    sandbox["guide"].write_text(head + body_start + "\n\n你可以在设置页管理个人信息。\n\n## " + rest, encoding="utf-8")
    checks, _ = check_sections()
    assert "AC2-02" in failed_ids(checks)


def test_ac2_missing_location_row_turns_red(sandbox):
    text = sandbox["guide"].read_text(encoding="utf-8")
    keep = [ln for ln in text.splitlines() if not ln.startswith("| 7 | 位置")]
    sandbox["guide"].write_text("\n".join(keep) + "\n", encoding="utf-8")
    checks, _ = check_sections()
    assert "AC2-03" in failed_ids(checks) or "AC2-04" in failed_ids(checks)


def test_ac2_vague_period_turns_red(sandbox):
    replace(sandbox, "guide", "签到记录保存 12 个月后自动删除",
            "签到记录按法律法规要求的期限保存")
    checks, _ = check_sections()
    assert "AC2-05" in failed_ids(checks)


# ------------------------------------------------------------------ AC3 反向

def test_ac3_phone_number_turns_red(sandbox):
    append(sandbox, "guide", "\n咨询电话：13812345678。\n")
    checks, _ = check_scan()
    assert "AC3-01" in failed_ids(checks)


def test_ac3_landline_turns_red(sandbox):
    append(sandbox, "form", "\n座机：010-88886666。\n")
    checks, _ = check_scan()
    assert "AC3-06" in failed_ids(checks)


def test_ac3_email_turns_red(sandbox):
    append(sandbox, "guide", "\n邮箱：privacy@example.com。\n")
    checks, _ = check_scan()
    assert "AC3-03" in failed_ids(checks)


def test_ac3_street_address_turns_red(sandbox):
    append(sandbox, "form", "\n办公地址：科技路 88 号 3 栋 501 室。\n")
    checks, _ = check_scan()
    assert "AC3-08" in failed_ids(checks)


def test_ac3_fuzzy_sharing_sentence_turns_red(sandbox):
    append(sandbox, "guide", "\n我们可能将你的个人信息共享给第三方。\n")
    checks, _ = check_scan()
    ids = failed_ids(checks)
    assert "AC3-12" in ids and "AC3-13" in ids


def test_ac3_contact_channel_missing_turns_red(sandbox):
    p = sandbox["form"]
    body = p.read_text(encoding="utf-8")
    assert body.count("通过小程序内转人工联系我们") >= 1
    p.write_text(body.replace("通过小程序内转人工联系我们", "联系运营团队"), encoding="utf-8")
    checks, _ = check_scan()
    assert "AC3-11" in failed_ids(checks)


# ------------------------------------------------------------------ AC4 反向

def test_ac4_fewer_than_eight_turns_red(sandbox):
    text = sandbox["legal"].read_text(encoding="utf-8")
    cut = text.split("### LQ-08")[0].rstrip() + "\n"
    sandbox["legal"].write_text(cut, encoding="utf-8")
    checks, _ = check_questions()
    assert "AC4-01" in failed_ids(checks)


def test_ac4_no_default_advice_turns_red(sandbox):
    replace(sandbox, "legal", "- 默认处理建议：按 15 个工作日执行，并在注销页与冷静期提示中写明该时限。",
            "- 处理建议：待定。")
    checks, _ = check_questions()
    assert "AC4-05" in failed_ids(checks)


def test_ac4_bad_chapter_label_turns_red(sandbox):
    replace(sandbox, "legal", "- 涉及章节：未成年人条款", "- 涉及章节：合规条款")
    checks, _ = check_questions()
    assert "AC4-03" in failed_ids(checks)

# ------------------------------------------------------------------ 一致性

def test_baseline_consistency(sandbox):
    checks, _ = check_consistency()
    assert not failed(checks), failed(checks)


def test_consistency_missing_info_type_turns_red(sandbox):
    # 后台填报稿漏掉「位置」，两文本口径必须判红
    p = sandbox["form"]
    body = p.read_text(encoding="utf-8")
    body = body.replace("7. 位置：仅在资源地图启用时用于定位与就近空间推荐，经你授权后获取，可拒绝，拒绝后可手动选点。", "")
    p.write_text(body, encoding="utf-8")
    checks, _ = check_consistency()
    assert "AC2-08" in failed_ids(checks)


def test_consistency_version_mismatch_turns_red(sandbox):
    replace(sandbox, "form", "当前版本 v1.0（示意）", "当前版本 v2.0（示意）")
    checks, _ = check_consistency()
    assert "AC2-11" in failed_ids(checks)


def test_consistency_undecided_vendor_unlabelled_turns_red(sandbox):
    replace(sandbox, "form", "供应商待客户法务确认", "供应商为某某短信平台")
    checks, _ = check_consistency()
    assert "AC2-12" in failed_ids(checks)
