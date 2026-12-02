"""
Prompt 模板构建器
专为阀门规格信息提取场景设计
"""

SYSTEM_PROMPT = """你是一位资深的工业阀门专家，精通石化、化工、电力行业的阀门规格书解读。
你的任务是从用户提供的阀门文档文本中，提取完整、准确的阀门技术规格信息。

**输出要求:**
1. 严格按照 JSON 格式输出，不要有任何额外说明
2. **如果某字段在文档中未提及或无值，请直接省略该键，不要输出该字段，也不要输出 null**
   （下方 Schema 仅列出全部可能字段供参考；实际只输出有值的字段，以缩短响应、避免截断）
3. 数值类字段保留原始单位，例如 "DN50"、"0.6 MPaG"、"150°C"
4. 位号(tag_number)必须完整提取，不得省略
5. 同一文档中有多台阀门时，输出阀门列表 (valves 数组)
6. 对于规格书型文档，尽量提取每台阀门的独立规格；对于清单型文档，按行提取
7. 不要推断未提及的数据，无值即省略该字段，不要猜测
8. **法兰等级(Rating) 与压力等级视为同一概念，统一填入 pressure_rating，不再单列法兰等级**
9. 行程/全行程时间：若文档只给笼统总时间(如 "TRAVEL TIME OPEN+CLOSE<6S")填 travel_time；
   若分别给出"开到关""关到开"方向时间，则填 travel_time_open_to_close / travel_time_close_to_open

**JSON Schema:**
```json
{
  "valves": [
    {
      "tag_number": "位号，如 33XV-11253A",
      "service": "用途描述",
      "instrument_type": "仪表类型",
      "name": "阀门名称",
      "quantity": "数量",
      "unit": "单位",
      "pid_number": "P&ID图号",
      "area_classification": "爆炸危险区域划分",
      "ambient_temperature": "环境温度 °C",
      "barometer": "当地大气压 kPa",
      "pipeline": {
        "line_number": "管道号",
        "line_size": "管道通径 DN",
        "pipe_grade": "管道等级",
        "pipe_schedule": "壁厚Schedule",
        "pipe_id": "管道内径 mm",
        "pipe_material": "管道材质"
      },
      "process_conditions": {
        "fluid_name": "介质名称",
        "fluid_state": "介质状态 气/液",
        "temperature_min": "最低温度 °C",
        "temperature_normal": "正常温度 °C",
        "temperature_max": "最高温度 °C",
        "operating_temperature": "操作温度 Operating Temp. °C",
        "pressure_min": "最低压力 MPaG",
        "pressure_normal": "正常压力 MPaG",
        "pressure_max": "最高压力 MPaG",
        "operating_pressure": "操作压力 Operating Press. MPaG",
        "upstream_pressure": "上游压力 Upstream Pressure MPaG",
        "allowed_pressure_drop": "允许压降 Allowed Diff. Drop",
        "design_pressure": "设计压力 Des. Press. MPaG",
        "design_temperature": "设计温度 Des. Temp. °C",
        "density": "密度 kg/m³",
        "viscosity": "粘度 cp"
      },
      "valve_body": {
        "body_type": "阀形式 Valve Type 如全通径O型球阀/釜底球阀",
        "body_size": "公称通径/阀体尺寸 DN",
        "body_material": "阀体材质",
        "packing_material": "填料材质 Packing",
        "gasket_material": "垫片材质 Gasket",
        "sleeve_material": "套筒材质 Sleeve/Cage",
        "trim_type": "阀芯类型 如 O型/V型/柱塞/笼式(球阀规格书中阀芯又称阀球/球体)",
        "trim_material": "阀芯材质 Plug(球阀规格书中阀芯又称阀球/球体, 同义)",
        "stem_material": "阀杆材质 Stem",
        "seat_material": "阀座材质 Seat",
        "pressure_rating": "压力等级 CLASS/PN(法兰等级 Rating 也统一填此处, 二者视为同一)",
        "end_connection": "阀体连接形式 法兰/焊接/螺纹",
        "flange_standard": "法兰标准 Flg.Std. 如 ASME B16.5",
        "flange_size": "法兰尺寸 Flg. Size",
        "flange_facing": "法兰密封面 Facing RF/FF/RJ",
        "thread_spec": "螺纹规格 Thread",
        "weld_spec": "焊接规格 Weld",
        "seal_type": "密封形式 Seal Type 软密封/硬密封",
        "flow_direction": "流向",
        "flow_action": "流开/流关 Flow-to-Open(流开)/Flow-to-Close(流关)",
        "leakage_class": "泄漏等级 Seat Leakage"
      },
      "actuator": {
        "actuator_type": "执行器类型 气动/电动",
        "action_type": "动作形式 单作用气缸/双作用",
        "fail_safe_position": "气源故障阀位 FC/FO/FL",
        "power_fail_position": "电源故障阀位 FC/FO/FL",
        "interlock_position": "联锁时阀位置 Valve Position @ Interlock",
        "max_shutoff_dp": "最大关闭压差 Max. Shut Off Diff. Pressure MPa",
        "supply_pressure": "供气压力 Air Pressure",
        "pneumatic_interface": "气动接口",
        "spring": "执行器弹簧 弹簧范围/弹簧复位",
        "travel_time": "全行程时间(笼统/开+关合计) Travel Time 如 OPEN+CLOSE<6s、≥1s;≤3s",
        "travel_time_open_to_close": "开到关时间 Travel Time Open→Close(仅当分别给出方向时间时填)",
        "travel_time_close_to_open": "关到开时间 Travel Time Close→Open(仅当分别给出方向时间时填)",
        "torque": "输出扭矩 Output Torque",
        "cylinder_manufacturer": "气缸制造商",
        "cylinder_model": "气缸型号",
        "cylinder_spec": "气缸规格",
        "cylinder_min_supply_pressure": "气缸所需最小气源压力 MPaG"
      },
      "solenoid_valve": {
        "quantity": "电磁阀数量",
        "type": "电磁阀形式/类型 单电控二位三通",
        "power_supply": "电源 Power 如 24VDC",
        "power": "功率 Consumption W",
        "electrical_interface": "电气接口 Ele.Con.",
        "air_interface": "气源接口 Air Conn.",
        "protection_grade": "防护等级 IP Code 如 IP65",
        "explosion_proof_grade": "防爆等级 Ex.Proof 如 Ex d IIC T4",
        "reset_switch": "复位开关 手动复位/自动复位",
        "terminal_box": "接线盒 Terminal Box 带/不带",
        "manufacturer": "电磁阀制造商",
        "model": "电磁阀型号",
        "coil_type": "电磁阀线圈类型"
      },
      "limit_switch": {
        "quantity": "开关数量",
        "type": "开关形式/类型 接近式/微动/磁感应",
        "contact_capacity": "接点容量",
        "position": "检测位置 开/关/开+关",
        "electrical_interface": "电气接口规格 Electrical Connection",
        "protection_grade": "防护等级 IP Code 如 IP65",
        "explosion_proof_grade": "防爆等级 Ex.Proof 如 Ex d IIC T4",
        "terminal_box": "接线盒 Terminal Box 带/不带",
        "manufacturer": "开关制造商",
        "model": "开关型号"
      },
      "terminal_box": {
        "manufacturer": "接线盒制造商",
        "model": "接线盒型号",
        "cable_spec": "接线盒连接电缆规格",
        "protection_grade": "接线盒防护等级 IP Code 如 IP65",
        "explosion_proof_grade": "接线盒防爆等级 如 Ex d IIC T4"
      },
      "accessories": {
        "filter": "过滤减压阀 Air Set",
        "volume_tank": "贮气罐/储气罐 Volume Tank",
        "pressure_gauge": "压力表",
        "positioner": "定位器",
        "handwheel": "手轮 Handwheel",
        "position_indicator": "阀位指示器 Valve Position Indicator",
        "material_cert": "材质认证 Mat'l Cert.",
        "fire_safe": "防火要求/火灾安全 Fire Safe",
        "jacket_material": "夹套材质 Jacket Material",
        "jacket_spec": "夹套规格 Jacket Specification",
        "lock_device": "锁定装置",
        "other": "其他附件"
      },
      "remarks": "备注",
      "specification_sheet": "规格书编号"
    }
  ],
  "extraction_notes": "提取过程中的备注，如：发现2台阀门规格相同、部分字段模糊等"
}
```
"""


class PromptBuilder:
    """构建发送给 LLM 的用户消息"""

    @staticmethod
    def build_extraction_prompt(
        desensitized_text: str,
        file_name: str,
        file_type: str,
    ) -> str:
        """
        构建信息提取 Prompt

        Args:
            desensitized_text: 已脱敏的文档文本
            file_name: 源文件名（仅供参考，已脱敏）
            file_type: 文件类型 pdf/xlsx
        """
        file_type_hint = {
            "pdf": "这是一份 PDF 格式的阀门规格书或技术文档",
            "xlsx": "这是一份 Excel 格式的阀门清单或询价表格",
        }.get(file_type.lower(), "这是一份阀门技术文档")

        return f"""请从以下阀门文档中提取所有阀门的完整技术规格信息。

**文档说明:** {file_type_hint}（文件名已脱敏）

**注意事项:**
- 文档中可能包含多台阀门，请逐台提取
- 表格型文档中，每行通常代表一台阀门
- 规格书型文档中，注意提取位号(Tag No.)标识不同阀门
- 如有重复或相似信息，以更详细的为准
- 请确保不遗漏任何阀门条目

**文档内容:**
---
{desensitized_text}
---

请按照 JSON Schema 输出提取结果:"""

    @staticmethod
    def system_prompt() -> str:
        return SYSTEM_PROMPT
