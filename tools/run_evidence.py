#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一次性生成 docs/checks 下的三份原始日志（UTF-8，无 BOM）。

用法：python tools/run_evidence.py
输出：docs/checks/check-all.log、docs/checks/negative-control.log、docs/checks/pytest.log
退出码：三项全部 0 才返回 0。
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKS = ROOT / "docs" / "checks"

STEPS = [
    ("check-all.log", [sys.executable, "-m", "tools.check_privacy", "--all"]),
    ("negative-control.log", [sys.executable, "-m", "tools.negative_control"]),
    ("pytest.log", [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "no:asyncio"]),
]


def main() -> int:
    CHECKS.mkdir(parents=True, exist_ok=True)
    code = 0
    for name, cmd in STEPS:
        proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8")
        body = ((proc.stdout or "") + (proc.stderr or "")).replace("\r\n", "\n").strip()
        shown = " ".join(("python" if p == sys.executable else p) if i == 0 else p
                         for i, p in enumerate(cmd))
        head = ("### 命令: %s\n### 退出码: %d\n### 说明: 由 tools/run_evidence.py 生成，重跑输出逐字节一致\n"
                % (shown, proc.returncode))
        text = head + "\n" + body + "\n"
        (CHECKS / name).write_text(text, encoding="utf-8", newline="\n")
        print("%-22s exit=%d  bytes=%d" % (name, proc.returncode, len(text.encode("utf-8"))))
        code |= proc.returncode
    return code


if __name__ == "__main__":
    raise SystemExit(main())