"""代码可读性审计脚本（开发辅助，不参与运行时）。

用途：
- 扫描 backend 下的 Python 与 frontend 下的 JavaScript 源码；
- 发现模板化占位注释（如“功能说明：”“函数处理结果”“入参 xx”）；
- 找出缺少 docstring 的函数与超过 100 行的超长函数；
- 提示仍有行内注释空间的较长函数（仅作建议，不计入“问题”，也不触发 --strict）。

运行：
    python backend/scripts/readability_audit.py
    python backend/scripts/readability_audit.py --strict   # 存在问题时返回非零退出码
"""
from __future__ import annotations

import argparse
import ast
import re
import sys
from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = PROJECT_ROOT / "backend"
FRONTEND_ROOT = PROJECT_ROOT / "frontend"

# 视为“模板占位”的短语：出现即说明注释没有提供真实信息
PY_PLACEHOLDERS = (
    "功能说明：",
    "函数处理结果",
    "返回处理结果",
    "入参 ",
    "初始化实例属性",
    "出现该错误时抛出，具体条件见函数内 raise 语句",
    "处理结果（详见函数实现）",
    "处理后的字符串",
    "封装后的结果对象",
    "判断结果（true / false）",
    "异步处理结果",
    "接口返回的数据",
    "异步请求结果（成功时 resolve 返回数据",
    "待处理的值",
)
JS_PLACEHOLDERS = (
    "函数处理结果",
    "返回处理结果",
    "传入的 ",
    "处理后的字符串",
    "封装后的结果对象",
    "判断结果（true / false）",
    "异步处理结果",
    "接口返回的数据",
    "异步请求结果（成功时 resolve 返回数据",
    "待处理的值",
    "数值reduceb",
)

# 超过该行数视为长函数，需要拆分或至少补充分段注释
LONG_FUNCTION_LINES = 100
COMMENTED_FUNCTION_LINES = 25

# 仅作建议的规则：函数已有规范 docstring 时，行内注释按需补充即可，不视为缺陷
ADVISORY_CODES = frozenset({"PY-NO-INLINE"})


@dataclass
class Issue:
    """一条审计问题。"""

    path: Path
    line: int
    code: str
    message: str


def _iter_python_files() -> list[Path]:
    """返回需要审计的 Python 源文件列表。"""
    files: list[Path] = []
    for base in (BACKEND_ROOT / "app", BACKEND_ROOT / "scripts"):
        if base.exists():
            files.extend(
                path
                for path in base.rglob("*.py")
                if "__pycache__" not in path.parts and path.name != "readability_audit.py"
            )
    for single in (BACKEND_ROOT / "run.py",):
        if single.exists():
            files.append(single)
    return sorted(files)


def _iter_javascript_files() -> list[Path]:
    """返回需要审计的小程序 JavaScript 源文件列表。"""
    files: list[Path] = []
    if not FRONTEND_ROOT.exists():
        return files
    for path in FRONTEND_ROOT.rglob("*.js"):
        if "node_modules" in path.parts or "miniprogram_npm" in path.parts:
            continue
        files.append(path)
    return sorted(files)


def _audit_python_file(path: Path) -> list[Issue]:
    """审计单个 Python 文件并返回问题列表。"""
    issues: list[Issue] = []
    source = path.read_text(encoding="utf-8")
    lines = source.splitlines()

    for number, line in enumerate(lines, start=1):
        if any(token in line for token in PY_PLACEHOLDERS):
            issues.append(Issue(path, number, "PY-PLACEHOLDER", line.strip()[:80]))

    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        issues.append(Issue(path, exc.lineno or 1, "PY-SYNTAX", str(exc)))
        return issues

    if not ast.get_docstring(tree):
        issues.append(Issue(path, 1, "PY-MODULE-DOC", "模块缺少模块级 docstring"))

    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        docstring = ast.get_docstring(node)
        if not docstring:
            issues.append(Issue(path, node.lineno, "PY-MISSING-DOC", f"函数 {node.name} 缺少 docstring"))
        length = (node.end_lineno or node.lineno) - node.lineno + 1
        if length > LONG_FUNCTION_LINES:
            issues.append(
                Issue(path, node.lineno, "PY-LONG", f"函数 {node.name} 共 {length} 行，建议拆分")
            )
        if length >= COMMENTED_FUNCTION_LINES:
            body_start = (node.body[0].end_lineno or node.body[0].lineno) + 1 if docstring else node.lineno + 1
            body_lines = lines[body_start - 1 : (node.end_lineno or node.lineno)]
            has_comment = any(line.strip().startswith("#") for line in body_lines)
            if not has_comment:
                issues.append(
                    Issue(path, node.lineno, "PY-NO-INLINE", f"函数 {node.name} 较长但没有行内注释")
                )
    return issues


def _audit_javascript_file(path: Path) -> list[Issue]:
    """审计单个 JavaScript 文件：占位注释与文件头注释。"""
    issues: list[Issue] = []
    source = path.read_text(encoding="utf-8")
    lines = source.splitlines()
    for number, line in enumerate(lines, start=1):
        if any(token in line for token in JS_PLACEHOLDERS):
            issues.append(Issue(path, number, "JS-PLACEHOLDER", line.strip()[:80]))
    stripped = source.lstrip()
    if not (stripped.startswith("/**") or stripped.startswith("//")):
        issues.append(Issue(path, 1, "JS-HEADER", "文件缺少头部说明注释"))
    return issues


def run_audit() -> list[Issue]:
    """运行全部审计规则并返回问题列表。"""
    issues: list[Issue] = []
    for path in _iter_python_files():
        issues.extend(_audit_python_file(path))
    for path in _iter_javascript_files():
        issues.extend(_audit_javascript_file(path))
    return issues


def main() -> int:
    """命令行入口：输出审计报告，--strict 时存在缺陷项返回 1（建议项不影响退出码）。"""
    parser = argparse.ArgumentParser(description="可读性审计")
    parser.add_argument("--strict", action="store_true", help="存在缺陷项时以非零退出码结束")
    parser.add_argument("--summary", action="store_true", help="只输出按类别汇总的数量")
    args = parser.parse_args()

    issues = run_audit()
    # 把建议项单独归类，避免“还能补行内注释”被误读为未整改的缺陷
    problems = [item for item in issues if item.code not in ADVISORY_CODES]
    advisories = [item for item in issues if item.code in ADVISORY_CODES]

    by_code: dict[str, int] = {}
    for issue in issues:
        by_code[issue.code] = by_code.get(issue.code, 0) + 1

    if args.summary:
        for code, count in sorted(by_code.items()):
            print(f"{code}: {count}")
    else:
        for issue in sorted(issues, key=lambda item: (str(item.path), item.line)):
            relative = issue.path.relative_to(PROJECT_ROOT)
            print(f"{relative}:{issue.line}: [{issue.code}] {issue.message}")
        print("\n汇总：")
        for code, count in sorted(by_code.items()):
            print(f"  {code}: {count}")
    print(f"问题总数：{len(problems)}，提示：{len(advisories)}")
    if args.strict and problems:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
