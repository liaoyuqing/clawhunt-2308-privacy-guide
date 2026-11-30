# 会员空间平台 · 小程序用户隐私保护指引与个人信息收集清单

本仓库交付一份可直接粘贴到微信公众平台后台的「用户隐私保护指引」分段填报稿、小程序内展示全文、微信隐私接口与页面对照表、需客户法务确认的问题清单，以及一套能自我证伪的文本自查脚本与测试。

全部文本使用虚构示意数据：客户名称统一写作 `[客户名称]`，版本号与生效日期为示意位，不出现任何真实电话、邮箱、门牌地址与客户名称。

## 一、交付物

| 文件 | 说明 |
| --- | --- |
| `privacy/guide.md` | 小程序内展示的《隐私保护指引》全文，六章 + 附录 A 法务问题清单 |
| `privacy/wechat-form.md` | 微信公众平台后台分段填报稿，按平台字段分段，可直接粘贴 |
| `privacy/api-mapping.md` | 微信隐私接口与调用页面、用途、授权时机、替代方案对照表（7 个接口） |
| `privacy/legal-questions.md` | 需客户法务确认的问题清单（LQ-01 至 LQ-10，含 3 条高风险汇总） |
| `sample/app.json` | 与对照表对拍的示例 `app.json` 隐私配置（`pages` / `requiredPrivateInfos` / `permission`） |
| `tools/check_privacy.py` | 文本自查脚本，各 AC 独立子命令，输出机器可读证据 |
| `tools/negative_control.py` | 反向对照：向副本注入真实违规，证明自查会变红 |
| `tools/run_evidence.py` | 一次性重跑三项检查并把原始输出写成 UTF-8 证据日志（不含本机路径） |
| `tests/test_privacy_checks.py` | pytest：基线用例 + 每条规则的反向用例，共 27 条 |
| `docs/checks/` | 全部机读证据日志（字段：AC编号｜状态项｜期望值｜实测值｜证据文件） |

## 二、环境与运行

- Python 3.11+（开发与实测使用 3.11.9），运行时**无第三方依赖**，只用标准库。
- 测试需要 pytest 8.x（实测 8.3.4）。

```bash
# 1) 全量自查，五份证据写入 docs/checks/
python tools/check_privacy.py --all

# 2) 单独跑某一项
python tools/check_privacy.py --mapping      # AC1 接口对照表
python tools/check_privacy.py --sections     # AC2 六章与收集清单
python tools/check_privacy.py --scan         # AC3 电话/邮箱/门牌禁词
python tools/check_privacy.py --questions    # AC4 法务问题清单
python tools/check_privacy.py --consistency  # 小程序全文与后台填报稿一致性

# 3) 反向对照（注入违规，必须全部检出）
python tools/negative_control.py

# 4) 单元测试
python -m pytest -q

# 5) 一次性重生成 docs/checks 下三份原始日志（UTF-8，无本机路径）
python tools/run_evidence.py
```

预期输出与实测一致：`--all` 输出 5 份报告、全部 `RESULT: PASS`，退出码 0；`negative_control.py` 12 条注入全部检出，退出码 0；`pytest -q` 输出 `27 passed`，退出码 0。原始日志见 `docs/checks/check-all.log`、`docs/checks/negative-control.log`、`docs/checks/pytest.log`。

## 三、验收标准对照

| AC | 要求 | 实现位置 | 证据 |
| --- | --- | --- | --- |
| AC1 | 对照表 ≥6 个微信隐私接口，每个标出调用页面路径与用途 | `privacy/api-mapping.md`（7 行） | `docs/checks/ac1-mapping.txt` |
| AC2 | 目录含收集清单、存储地点与期限、境外传输声明、用户权利、未成年人条款、版本号 6 章 | `privacy/guide.md` 六章 + 目录表 | `docs/checks/ac2-sections.txt`、`docs/checks/ac2-consistency.txt` |
| AC3 | 全文检索不到电话号码、邮箱地址、门牌地址 | 两份主文本零命中 | `docs/checks/ac3-scan.txt`、`docs/checks/reverse-control.txt` |
| AC4 | 文末「需客户法务确认」问题清单 ≥8 条 | `privacy/legal-questions.md` LQ-01..LQ-10 | `docs/checks/ac4-questions.txt` |

## 四、设计取舍

1. **两份文本同源对拍**：`wechat-form.md` 与 `guide.md` 的七类信息、五档期限口径、版本号与生效日期完全一致，`--consistency` 逐项比对，避免后台文本与小程序内文本打架（这是本单最常见的审核打回原因）。
2. **接口表与 app.json 双向对拍**：脚本读 `sample/app.json` 的 `requiredPrivateInfos` 与 `pages`，既检查「表里用了但配置没声明」，也检查「配置声明了但表里没写」。
3. **期限必须落到数字**：收集清单 7 行每格都带具体天数/工作日/月数，不接受「法律法规要求的期限」这类等于没承诺的写法。
4. **第三方共享只写具体境内服务**：只列微信内容安全接口、短信验证码服务商（标为待法务确认）、客户自有云存储；模糊句式由正则拦截。
5. **自查可证伪**：除正向全绿用例，另有 12 条注入用例与逐条反向断言，证明规则失效时会变红，不是只会全绿的摆设。

## 五、边界与已知缺口

- 本仓库是文本与自查工具交付，**不替代法务出具法律意见**；未定项一律留在 `privacy/legal-questions.md` 待法务确认。
- `sample/app.json` 是用于对拍的示例配置，不含真实 AppID；正式接入时以客户实际 `app.json` 为准重跑 `--mapping`。
- 版本号 `v1.0` 与生效日期 `2026-12-01` 为示意位，须由法务定稿后替换并同步后台。
- 微信后台的实际提交与审核结果不属于本仓库范围，本仓库只保证文本与配置自洽、可逐段粘贴。
