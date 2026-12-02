"""
阀门规格数据模型
基于 raw_specification 中的实际文档结构定义
"""
from typing import Optional
from pydantic import BaseModel, Field, field_validator


class _ValveBase(BaseModel):
    """阀门模型基类。

    LLM 常把数值字段(数量/功率/温度/口径等)返回为 JSON 数字, 而本项目所有字段
    均为字符串型。此处在校验前统一把 int/float 转成 str, 避免 quantity=1 这类
    整数触发 Pydantic 的 string_type 校验错误导致整台阀门被丢弃。
    """
    @field_validator("*", mode="before")
    @classmethod
    def _coerce_number_to_str(cls, v):
        if isinstance(v, bool):
            return v          # bool 是 int 子类, 但不应转成 "True"/"False"
        if isinstance(v, (int, float)):
            return str(v)
        return v


class PipelineInfo(_ValveBase):
    """管道信息"""
    line_number: Optional[str] = Field(None, description="管道号 P&ID Line No.")
    line_size: Optional[str] = Field(None, description="管道通径 DN/NPS")
    pipe_grade: Optional[str] = Field(None, description="管道等级")
    pipe_schedule: Optional[str] = Field(None, description="壁厚/Schedule")
    pipe_id: Optional[str] = Field(None, description="管道内径 mm")
    pipe_material: Optional[str] = Field(None, description="管道材质")


class ProcessConditions(_ValveBase):
    """工艺条件"""
    fluid_name: Optional[str] = Field(None, description="介质名称")
    fluid_state: Optional[str] = Field(None, description="介质状态 气/液/气液")
    temperature_min: Optional[str] = Field(None, description="最低温度 °C")
    temperature_normal: Optional[str] = Field(None, description="正常温度 °C")
    temperature_max: Optional[str] = Field(None, description="最高温度 °C")
    operating_temperature: Optional[str] = Field(None, description="操作温度 °C")
    pressure_min: Optional[str] = Field(None, description="最低压力 MPaG")
    pressure_normal: Optional[str] = Field(None, description="正常压力 MPaG")
    pressure_max: Optional[str] = Field(None, description="最高压力 MPaG")
    operating_pressure: Optional[str] = Field(None, description="操作压力 MPaG")
    upstream_pressure: Optional[str] = Field(None, description="上游压力 MPaG")
    allowed_pressure_drop: Optional[str] = Field(None, description="允许压降")
    design_pressure: Optional[str] = Field(None, description="设计压力 MPaG")
    design_temperature: Optional[str] = Field(None, description="设计温度 °C")
    density: Optional[str] = Field(None, description="密度/重度 kg/m³")
    viscosity: Optional[str] = Field(None, description="粘度 cp")


class ValveBody(_ValveBase):
    """阀体信息"""
    body_type: Optional[str] = Field(None, description="阀门/阀形式 如: 全通径O型球阀/釜底球阀/闸阀")
    body_size: Optional[str] = Field(None, description="阀体尺寸/公称通径 DN")
    body_material: Optional[str] = Field(None, description="本体材质")
    packing_material: Optional[str] = Field(None, description="填料材质 Packing")
    gasket_material: Optional[str] = Field(None, description="垫片材质 Gasket")
    sleeve_material: Optional[str] = Field(None, description="套筒材质 Sleeve/Cage")
    trim_type: Optional[str] = Field(None, description="阀芯类型(球阀中又称阀球/球体) 如 O型/V型/柱塞/笼式")
    trim_material: Optional[str] = Field(None, description="阀芯/球芯材质(球阀中又称阀球/球体材质)")
    stem_material: Optional[str] = Field(None, description="阀杆材质")
    seat_material: Optional[str] = Field(None, description="阀座材质")
    pressure_rating: Optional[str] = Field(None, description="压力等级 CLASS/PN(法兰等级统一并入此字段)")
    end_connection: Optional[str] = Field(None, description="阀体连接形式 法兰/焊接/螺纹")
    flange_standard: Optional[str] = Field(None, description="法兰标准 如 ASME B16.5/HG/T20592")
    flange_size: Optional[str] = Field(None, description="法兰尺寸 DN")
    flange_facing: Optional[str] = Field(None, description="法兰密封面 RF/FF/RJ")
    thread_spec: Optional[str] = Field(None, description="螺纹规格")
    weld_spec: Optional[str] = Field(None, description="焊接规格")
    seal_type: Optional[str] = Field(None, description="密封形式 软密封/硬密封")
    flow_direction: Optional[str] = Field(None, description="流向")
    flow_action: Optional[str] = Field(None, description="流开/流关 Flow-to-Open/Flow-to-Close")
    leakage_class: Optional[str] = Field(None, description="泄漏等级")


class Actuator(_ValveBase):
    """执行器信息"""
    actuator_type: Optional[str] = Field(None, description="执行器类型 气动/电动/液动")
    action_type: Optional[str] = Field(None, description="动作方式/形式 单作用气缸/双作用")
    fail_safe_position: Optional[str] = Field(None, description="气源故障阀位 FC/FO/FL")
    power_fail_position: Optional[str] = Field(None, description="电源故障阀位 FC/FO/FL")
    interlock_position: Optional[str] = Field(None, description="联锁时阀位置")
    max_shutoff_dp: Optional[str] = Field(None, description="最大关闭压差 MPa")
    supply_pressure: Optional[str] = Field(None, description="供气压力 MPaG")
    pneumatic_interface: Optional[str] = Field(None, description="气动接口")
    spring: Optional[str] = Field(None, description="执行器弹簧 弹簧范围/弹簧复位")
    travel_time: Optional[str] = Field(None, description="全行程时间(笼统/开+关, 如 OPEN+CLOSE<6s、≥1s;≤3s)")
    travel_time_open_to_close: Optional[str] = Field(None, description="开到关时间 Open→Close")
    travel_time_close_to_open: Optional[str] = Field(None, description="关到开时间 Close→Open")
    torque: Optional[str] = Field(None, description="输出扭矩/力矩/推力")
    cylinder_manufacturer: Optional[str] = Field(None, description="气缸制造商")
    cylinder_model: Optional[str] = Field(None, description="气缸型号")
    cylinder_spec: Optional[str] = Field(None, description="气缸规格")
    cylinder_min_supply_pressure: Optional[str] = Field(None, description="气缸所需最小气源压力 MPaG")


class SolenoidValve(_ValveBase):
    """电磁阀信息"""
    quantity: Optional[str] = Field(None, description="电磁阀数量")
    type: Optional[str] = Field(None, description="电磁阀类型/形式 单电控二位三通/二位五通")
    power_supply: Optional[str] = Field(None, description="电源 AC220V/DC24V")
    power: Optional[str] = Field(None, description="功率 W")
    electrical_interface: Optional[str] = Field(None, description="电气接口 如 1/2\"NPT(F)")
    air_interface: Optional[str] = Field(None, description="气源接口 Air Conn.")
    protection_grade: Optional[str] = Field(None, description="防护等级 IP Code 如 IP65")
    explosion_proof_grade: Optional[str] = Field(None, description="防爆等级 如 Ex d IIC T4")
    reset_switch: Optional[str] = Field(None, description="复位开关 手动复位/自动复位")
    terminal_box: Optional[str] = Field(None, description="接线盒 带/不带")
    manufacturer: Optional[str] = Field(None, description="电磁阀制造商")
    model: Optional[str] = Field(None, description="电磁阀型号")
    coil_type: Optional[str] = Field(None, description="电磁阀线圈类型")


class LimitSwitch(_ValveBase):
    """行程开关/位置反馈"""
    quantity: Optional[str] = Field(None, description="开关数量")
    type: Optional[str] = Field(None, description="开关类型/形式 接近式/微动/磁感应/NAMUR")
    contact_capacity: Optional[str] = Field(None, description="接点容量")
    position: Optional[str] = Field(None, description="检测位置 开/关/开+关")
    electrical_interface: Optional[str] = Field(None, description="电气接口规格 如 1/2\"NPT(F)")
    protection_grade: Optional[str] = Field(None, description="防护等级 IP Code 如 IP65")
    explosion_proof_grade: Optional[str] = Field(None, description="防爆等级 如 Ex d IIC T4")
    terminal_box: Optional[str] = Field(None, description="接线盒 带/不带")
    manufacturer: Optional[str] = Field(None, description="开关制造商")
    model: Optional[str] = Field(None, description="开关型号")


class TerminalBox(_ValveBase):
    """接线盒"""
    manufacturer: Optional[str] = Field(None, description="接线盒制造商")
    model: Optional[str] = Field(None, description="接线盒型号")
    cable_spec: Optional[str] = Field(None, description="接线盒连接电缆规格")
    protection_grade: Optional[str] = Field(None, description="接线盒防护等级 IP Code 如 IP65")
    explosion_proof_grade: Optional[str] = Field(None, description="接线盒防爆等级 如 Ex d IIC T4")


class Accessories(_ValveBase):
    """附件"""
    filter: Optional[str] = Field(None, description="过滤减压阀 Air Set")
    volume_tank: Optional[str] = Field(None, description="贮气罐/储气罐 Volume Tank")
    pressure_gauge: Optional[str] = Field(None, description="压力表")
    positioner: Optional[str] = Field(None, description="定位器")
    handwheel: Optional[str] = Field(None, description="手轮/手动机构")
    position_indicator: Optional[str] = Field(None, description="阀位指示器 Valve Position Indicator")
    material_cert: Optional[str] = Field(None, description="材质认证 Mat'l Cert.")
    fire_safe: Optional[str] = Field(None, description="防火要求/火灾安全 Fire Safe")
    jacket_material: Optional[str] = Field(None, description="夹套材质 Jacket Material")
    jacket_spec: Optional[str] = Field(None, description="夹套规格 Jacket Specification")
    lock_device: Optional[str] = Field(None, description="锁定装置")
    other: Optional[str] = Field(None, description="其他附件")


class ValveSpec(_ValveBase):
    """
    阀门完整规格书 - 核心数据模型
    字段覆盖 raw_specification 中所有文档类型
    """
    # 基本标识
    tag_number: Optional[str] = Field(None, description="位号 Tag No.")
    service: Optional[str] = Field(None, description="用途/服务描述")
    instrument_type: Optional[str] = Field(None, description="仪表类型")
    name: Optional[str] = Field(None, description="阀门名称")
    quantity: Optional[str] = Field(None, description="数量")
    unit: Optional[str] = Field(None, description="单位")

    # 工程信息 (脱敏后)
    pid_number: Optional[str] = Field(None, description="P&ID 图号")
    area_classification: Optional[str] = Field(None, description="爆炸危险区域划分")
    ambient_temperature: Optional[str] = Field(None, description="环境温度 °C")
    barometer: Optional[str] = Field(None, description="当地大气压 kPa")

    # 管道信息
    pipeline: Optional[PipelineInfo] = Field(None, description="管道信息")

    # 工艺条件
    process_conditions: Optional[ProcessConditions] = Field(None, description="工艺条件")

    # 阀体
    valve_body: Optional[ValveBody] = Field(None, description="阀体信息")

    # 执行器
    actuator: Optional[Actuator] = Field(None, description="执行器信息")

    # 电磁阀
    solenoid_valve: Optional[SolenoidValve] = Field(None, description="电磁阀信息")

    # 行程开关
    limit_switch: Optional[LimitSwitch] = Field(None, description="行程开关/位置反馈")

    # 接线盒
    terminal_box: Optional[TerminalBox] = Field(None, description="接线盒信息")

    # 附件
    accessories: Optional[Accessories] = Field(None, description="附件")

    # 其他
    remarks: Optional[str] = Field(None, description="备注")
    specification_sheet: Optional[str] = Field(None, description="规格书编号")

    class Config:
        json_schema_extra = {
            "example": {
                "tag_number": "33XV-11253A",
                "service": "溶铁板框-2侧吹侧吸切断阀",
                "name": "气动O型球阀",
                "quantity": "1",
                "unit": "台",
                "pipeline": {
                    "line_number": "3-N2-11253-A1A",
                    "line_size": "DN50",
                    "pipe_grade": "A1A",
                    "pipe_material": "碳钢"
                },
                "process_conditions": {
                    "fluid_name": "氮气",
                    "fluid_state": "气",
                    "temperature_normal": "20",
                    "pressure_normal": "0.6"
                },
                "valve_body": {
                    "body_type": "O型球阀",
                    "body_size": "DN50",
                    "body_material": "WCB",
                    "pressure_rating": "CLASS150"
                },
                "actuator": {
                    "actuator_type": "气动",
                    "fail_safe_position": "FC",
                    "supply_pressure": "0.4~0.7"
                }
            }
        }


class ExtractionResult(_ValveBase):
    """文档提取结果"""
    source_file: str = Field(description="源文件名")
    file_type: str = Field(description="文件类型 pdf/xlsx")
    valves: list[ValveSpec] = Field(default_factory=list, description="提取的阀门规格列表")
    raw_text: Optional[str] = Field(None, description="提取的原始文本(脱敏前,仅内部使用)")
    desensitized_text: Optional[str] = Field(None, description="脱敏后的文本")
    extraction_notes: Optional[str] = Field(None, description="提取备注/警告")
    llm_model: Optional[str] = Field(None, description="使用的LLM模型")
