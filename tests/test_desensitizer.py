from src.desensitizer import Desensitizer


def test_new_labeled_fields_are_desensitized():
    source = """装置及（或）单元名称：常减压装置
Unit Name: Hydrocracking Unit
项目名称：炼化一体化项目
Project Name: Refinery Expansion
业主文件号：OWNER-2026-001
专业文件号：INS-1002
项目文件号：PRJ-DOC-003
阀门位号：33XV-11253A"""

    result, report = Desensitizer().desensitize(source)

    assert "常减压装置" not in result
    assert "Hydrocracking Unit" not in result
    assert "炼化一体化项目" not in result
    assert "Refinery Expansion" not in result
    assert "OWNER-2026-001" not in result
    assert "INS-1002" not in result
    assert "PRJ-DOC-003" not in result
    assert "33XV-11253A" in result
    assert len(report.replacements) == 7


def test_person_names_are_not_desensitized():
    source = "联系人：欧阳娜\n校核：钱学森\n参会人员 王小明 李雷\n设计压力：1.6MPa"

    result, report = Desensitizer().desensitize(source)

    assert "欧阳娜" in result
    assert "钱学森" in result
    assert "王小明" in result
    assert "李雷" in result
    assert "设计压力" in result
    assert not any(item[0] == "人员姓名" for item in report.replacements)


def test_long_numbers_and_business_terms_are_not_false_positives():
    source = (
        "编号 170102001231\n编号 17010200112\n单位 单价 常温 艾瑞斯 "
        "全通径 计算 安全\n真实手机 13812345678"
    )

    result, report = Desensitizer().desensitize(source)

    assert "170102001231" in result
    # 独立且符合手机号格式的 11 位数字仍应脱敏。
    assert "17010200112" not in result
    assert "13812345678" not in result
    for term in ("单位", "单价", "常温", "艾瑞斯", "全通径", "计算", "安全"):
        assert term in result
    assert sum(item[0] == "手机号" for item in report.replacements) == 2
