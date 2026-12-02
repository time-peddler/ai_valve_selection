"""
数据脱敏模块
脱敏范围: 项目信息、用户信息、项目编号、设计院名称及信息
"""
import re
import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class DesensitizationReport:
    """脱敏报告"""
    replacements: list[tuple[str, str, str]] = field(default_factory=list)  # (类型, 原值, 替换值)

    def add(self, category: str, original: str, replacement: str):
        self.replacements.append((category, original, replacement))

    def summary(self) -> str:
        if not self.replacements:
            return "无需脱敏"
        lines = [f"共脱敏 {len(self.replacements)} 处:"]
        for cat, orig, repl in self.replacements:
            lines.append(f"  [{cat}] '{orig[:30]}...' → '{repl}'")
        return "\n".join(lines)


class Desensitizer:
    """
    文本脱敏器
    按优先级依次处理:
    1. 项目编号 (如 EX2099-0000-P-001-001)
    2. 设计院/公司名称
    3. 联系方式（手机号、座机、邮箱）
    4. 项目名称关键词
    5. 地址信息
    """

    # ------------------------------------------------------------------ #
    # 正则规则 (pattern, 类型标签, 替换模板)
    # ------------------------------------------------------------------ #
    PATTERNS: list[tuple[str, str, str]] = [
        # 项目编号: 字母+数字+连字符 典型格式如 EX2099-0000-P-001-001
        (r'\b[A-Z]{2,6}[-_]?\d{4}[-_]\d{4}[-_][A-Z][-_]\d{3}[-_]\d{3}\b',
         "项目编号", "***项目编号***"),

        # 图号/文件编号 如 EX20990001
        (r'\b[A-Z]{2,4}\d{2,4}[-_]?\d{4}\b',
         "文件编号", "***文件编号***"),

        # 中国大陆手机号
        # 前后必须不是数字，禁止从 12 位及更长的编号中截取 11 位手机号
        (r'(?<!\d)1[3-9]\d{9}(?!\d)', "手机号", "***手机号***"),

        # 座机号
        (r'(?<!\d)0\d{2,3}[-\s]?\d{7,8}(?!\d)', "座机", "***座机***"),

        # 电子邮件
        (r'[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}',
         "邮箱", "***邮箱***"),

        # 统一社会信用代码 (18位)
        (r'[0-9A-HJ-NP-RT-Y]{18}', "社会信用代码", "***社会信用代码***"),
    ]

    # 公司/设计院关键词 → 替换为通用占位符
    COMPANY_KEYWORDS: list[tuple[str, str]] = [
        # 设计院类型关键词
        (r'[\u4e00-\u9fa5]{2,10}(?:设计院|设计所|设计公司|工程公司|工程院|研究院|勘察院)',
         "[设计院]"),
        # 建设单位
        (r'[\u4e00-\u9fa5]{2,10}(?:建设|开发|投资|集团|股份|有限公司|责任公司)',
         "[建设单位]"),
        # 采购单位
        (r'[\u4e00-\u9fa5]{2,8}(?:采购部|物资部|供应部|招标办)',
         "[采购部门]"),
    ]

    # 标题栏中的敏感字段。文件号采用标签驱动匹配，避免把阀门位号、管道号误删。
    LABELED_FIELD_PATTERNS: list[tuple[re.Pattern, str, str]] = [
        (re.compile(
            r'(装置及(?:（或）|\(或\)|/)?单元名称|装置名称|单元名称|unit\s*name)'
            r'([：:\s]*)' r'([^\n，,。\r]{1,80})', re.IGNORECASE),
         "装置/单元名称", "[装置/单元名称]"),
        (re.compile(
            r'(项目名称|工程名称|工程项目|project\s*name)'
            r'([：:\s]*)' r'([^\n，,。\r]{1,80})', re.IGNORECASE),
         "项目名称", "[项目名称]"),
        (re.compile(
            r'(业主文件号|owner(?:\s+document)?\s*(?:no\.?|number))'
            r'([：:\s]*)' r'([^\n，,。；;\r]{1,80})', re.IGNORECASE),
         "业主文件号", "[业主文件号]"),
        (re.compile(
            r'(专业文件号|discipline(?:\s+document)?\s*(?:no\.?|number))'
            r'([：:\s]*)' r'([^\n，,。；;\r]{1,80})', re.IGNORECASE),
         "专业文件号", "[专业文件号]"),
        (re.compile(
            r'(项目文件号|project(?:\s+document)\s*(?:no\.?|number))'
            r'([：:\s]*)' r'([^\n，,。；;\r]{1,80})', re.IGNORECASE),
         "项目文件号", "[项目文件号]"),
    ]

    def __init__(self, extra_company_names: list[str] | None = None):
        """
        Args:
            extra_company_names: 额外指定需要脱敏的公司/院所名称列表
        """
        self._extra_names = extra_company_names or []

    def desensitize(self, text: str) -> tuple[str, DesensitizationReport]:
        """
        对文本执行脱敏处理
        Returns:
            (脱敏后的文本, 脱敏报告)
        """
        report = DesensitizationReport()
        result = text

        # 1. 正则规则脱敏
        for pattern, category, replacement in self.PATTERNS:
            matches = re.findall(pattern, result)
            for m in matches:
                report.add(category, m, replacement)
            result = re.sub(pattern, replacement, result)

        # 2. 公司/设计院名称脱敏
        for pattern, placeholder in self.COMPANY_KEYWORDS:
            matches = re.findall(pattern, result)
            for m in matches:
                report.add("公司/机构", m, placeholder)
            result = re.sub(pattern, placeholder, result)

        # 3. 用户指定的额外公司名
        for name in self._extra_names:
            if name in result:
                report.add("指定机构", name, "[指定机构]")
                result = result.replace(name, "[指定机构]")

        # 4. 标题栏敏感字段脱敏
        for pattern, category, placeholder in self.LABELED_FIELD_PATTERNS:
            def replace_field(m: re.Match, cat=category, repl=placeholder) -> str:
                value = m.group(3).strip()
                report.add(cat, value, repl)
                separator = m.group(2) or "："
                return f"{m.group(1)}{separator}{repl}"
            result = pattern.sub(replace_field, result)

        # 人名脱敏已停用：技术文档中大量品牌、工况及字段名符合“姓 + 名”的
        # 字面结构，误伤风险过高。联系方式等确定性敏感信息仍由上方规则处理。

        logger.info(report.summary())
        return result, report
