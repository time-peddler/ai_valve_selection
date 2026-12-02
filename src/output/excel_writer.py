"""
Excel 格式输出
将提取结果写入标准格式的 Excel 文件，每台阀门一行，字段对应列
"""
import logging
from pathlib import Path
from datetime import datetime

from ..models import ExtractionResult, ValveSpec

logger = logging.getLogger(__name__)

# 输出列定义: (列头显示名, ValveSpec 字段路径)
# 字段路径支持嵌套: "pipeline.line_size" → valve.pipeline.line_size
COLUMNS: list[tuple[str, str]] = [
    ("序号", "_index"),
    ("来源文件", "_source_file"),
    ("位号 Tag No.", "tag_number"),
    ("用途/服务", "service"),
    ("阀门名称", "name"),
    ("仪表类型", "instrument_type"),
    ("数量", "quantity"),
    ("单位", "unit"),
    # 管道
    ("管道号", "pipeline.line_number"),
    ("管道通径 DN", "pipeline.line_size"),
    ("管道等级", "pipeline.pipe_grade"),
    ("壁厚/Schedule", "pipeline.pipe_schedule"),
    ("管道材质", "pipeline.pipe_material"),
    # 工艺条件
    ("介质", "process_conditions.fluid_name"),
    ("介质状态", "process_conditions.fluid_state"),
    ("最低温度 °C", "process_conditions.temperature_min"),
    ("正常温度 °C", "process_conditions.temperature_normal"),
    ("最高温度 °C", "process_conditions.temperature_max"),
    ("操作温度 °C", "process_conditions.operating_temperature"),
    ("最低压力 MPaG", "process_conditions.pressure_min"),
    ("正常压力 MPaG", "process_conditions.pressure_normal"),
    ("最高压力 MPaG", "process_conditions.pressure_max"),
    ("操作压力 MPaG", "process_conditions.operating_pressure"),
    ("上游压力 MPaG", "process_conditions.upstream_pressure"),
    ("允许压降", "process_conditions.allowed_pressure_drop"),
    ("设计压力 MPaG", "process_conditions.design_pressure"),
    ("设计温度 °C", "process_conditions.design_temperature"),
    ("密度 kg/m³", "process_conditions.density"),
    ("粘度 cp", "process_conditions.viscosity"),
    # 阀体
    ("阀形式/类型", "valve_body.body_type"),
    ("公称通径/尺寸", "valve_body.body_size"),
    ("本体材质", "valve_body.body_material"),
    ("填料材质", "valve_body.packing_material"),
    ("垫片材质", "valve_body.gasket_material"),
    ("套筒材质", "valve_body.sleeve_material"),
    ("阀芯类型", "valve_body.trim_type"),
    ("阀芯材质", "valve_body.trim_material"),
    ("阀杆材质", "valve_body.stem_material"),
    ("阀座材质", "valve_body.seat_material"),
    ("压力等级", "valve_body.pressure_rating"),
    ("阀体连接形式", "valve_body.end_connection"),
    ("法兰标准", "valve_body.flange_standard"),
    ("法兰尺寸", "valve_body.flange_size"),
    ("法兰密封面", "valve_body.flange_facing"),
    ("螺纹规格", "valve_body.thread_spec"),
    ("焊接规格", "valve_body.weld_spec"),
    ("密封形式", "valve_body.seal_type"),
    ("流开/流关", "valve_body.flow_action"),
    ("泄漏等级", "valve_body.leakage_class"),
    # 执行器
    ("执行器类型", "actuator.actuator_type"),
    ("动作形式", "actuator.action_type"),
    ("气源故障阀位 FC/FO", "actuator.fail_safe_position"),
    ("电源故障阀位 FC/FO", "actuator.power_fail_position"),
    ("联锁时阀位置", "actuator.interlock_position"),
    ("最大关闭压差 MPa", "actuator.max_shutoff_dp"),
    ("供气压力 MPaG", "actuator.supply_pressure"),
    ("气动接口", "actuator.pneumatic_interface"),
    ("执行器弹簧", "actuator.spring"),
    ("全行程时间", "actuator.travel_time"),
    ("开到关时间", "actuator.travel_time_open_to_close"),
    ("关到开时间", "actuator.travel_time_close_to_open"),
    ("输出扭矩", "actuator.torque"),
    ("气缸制造商", "actuator.cylinder_manufacturer"),
    ("气缸型号", "actuator.cylinder_model"),
    ("气缸规格", "actuator.cylinder_spec"),
    ("气缸最小气源压力 MPaG", "actuator.cylinder_min_supply_pressure"),
    # 电磁阀
    ("电磁阀数量", "solenoid_valve.quantity"),
    ("电磁阀形式", "solenoid_valve.type"),
    ("电磁阀电源", "solenoid_valve.power_supply"),
    ("电磁阀功率", "solenoid_valve.power"),
    ("电磁阀电气接口", "solenoid_valve.electrical_interface"),
    ("电磁阀气源接口", "solenoid_valve.air_interface"),
    ("电磁阀防护等级", "solenoid_valve.protection_grade"),
    ("电磁阀防爆等级", "solenoid_valve.explosion_proof_grade"),
    ("电磁阀复位开关", "solenoid_valve.reset_switch"),
    ("电磁阀接线盒", "solenoid_valve.terminal_box"),
    ("电磁阀制造商", "solenoid_valve.manufacturer"),
    ("电磁阀型号", "solenoid_valve.model"),
    ("电磁阀线圈类型", "solenoid_valve.coil_type"),
    # 行程开关
    ("开关数量", "limit_switch.quantity"),
    ("开关形式", "limit_switch.type"),
    ("接点容量", "limit_switch.contact_capacity"),
    ("检测位置", "limit_switch.position"),
    ("开关电气接口规格", "limit_switch.electrical_interface"),
    ("开关防护等级", "limit_switch.protection_grade"),
    ("开关防爆等级", "limit_switch.explosion_proof_grade"),
    ("开关接线盒", "limit_switch.terminal_box"),
    ("开关制造商", "limit_switch.manufacturer"),
    ("开关型号", "limit_switch.model"),
    # 接线盒
    ("接线盒制造商", "terminal_box.manufacturer"),
    ("接线盒型号", "terminal_box.model"),
    ("接线盒电缆规格", "terminal_box.cable_spec"),
    ("接线盒防护等级", "terminal_box.protection_grade"),
    ("接线盒防爆等级", "terminal_box.explosion_proof_grade"),
    # 附件
    ("过滤减压阀", "accessories.filter"),
    ("贮气罐", "accessories.volume_tank"),
    ("压力表", "accessories.pressure_gauge"),
    ("手轮", "accessories.handwheel"),
    ("定位器", "accessories.positioner"),
    ("阀位指示器", "accessories.position_indicator"),
    ("材质认证", "accessories.material_cert"),
    ("防火要求", "accessories.fire_safe"),
    ("夹套材质", "accessories.jacket_material"),
    ("夹套规格", "accessories.jacket_spec"),
    # 其他
    ("P&ID图号", "pid_number"),
    ("区域防爆等级", "area_classification"),
    ("环境温度 °C", "ambient_temperature"),
    ("备注", "remarks"),
]


class ExcelWriter:
    def __init__(self, output_dir: str | Path = "output"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def write(
        self,
        results: list[ExtractionResult],
        filename: str | None = None,
    ) -> Path:
        """
        将多个 ExtractionResult 写入一个 Excel 文件
        所有阀门汇总到 "阀门清单" Sheet，每个来源文件单独一个 Sheet
        """
        try:
            import openpyxl
            from openpyxl.styles import Font, PatternFill, Alignment
        except ImportError:
            raise ImportError("请安装 openpyxl: pip install openpyxl")

        if filename is None:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"阀门信息提取结果_{ts}.xlsx"

        wb = openpyxl.Workbook()
        wb.remove(wb.active)  # 移除默认 Sheet

        # 汇总 Sheet
        all_valves: list[tuple[str, ValveSpec]] = []
        for r in results:
            for v in r.valves:
                all_valves.append((r.source_file, v))

        self._write_sheet(wb, "阀门清单(汇总)", all_valves)

        # 每个文件单独一个 Sheet
        for r in results:
            if r.valves:
                sheet_name = Path(r.source_file).stem[:30]  # Sheet名限31字符
                self._write_sheet(
                    wb,
                    sheet_name,
                    [(r.source_file, v) for v in r.valves],
                )

        out_path = self.output_dir / filename
        wb.save(out_path)
        logger.info(f"Excel 已输出: {out_path}, 共 {len(all_valves)} 台阀门")
        return out_path

    # 始终保留的列(即使无值), 其余数据列仅在该 Sheet 内至少一行有值时才输出
    _ALWAYS_KEEP = {"_index", "_source_file", "tag_number"}

    def _active_columns(self, rows: list[tuple[str, ValveSpec]]) -> list[tuple[str, str]]:
        """动态列: 仅保留在本 Sheet 内存在非空值的列(_ALWAYS_KEEP 始终保留)。"""
        active = []
        for name, field_path in COLUMNS:
            if field_path in self._ALWAYS_KEEP:
                active.append((name, field_path))
                continue
            has_value = any(
                self._get_nested(valve, field_path).strip()
                for _, valve in rows
            )
            if has_value:
                active.append((name, field_path))
        return active

    def _write_sheet(self, wb, sheet_name: str, rows: list[tuple[str, ValveSpec]]):
        """写入单个 Sheet"""
        from openpyxl.styles import Font, PatternFill, Alignment

        ws = wb.create_sheet(title=sheet_name)

        columns = self._active_columns(rows)

        # 表头
        header_fill = PatternFill("solid", fgColor="1F4E79")
        header_font = Font(color="FFFFFF", bold=True)
        headers = [col[0] for col in columns]
        ws.append(headers)

        for col_idx, cell in enumerate(ws[1], start=1):
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", wrap_text=True)
            ws.column_dimensions[cell.column_letter].width = 18

        # 数据行
        for row_idx, (source_file, valve) in enumerate(rows, start=1):
            row_data = []
            for _, field_path in columns:
                if field_path == "_index":
                    row_data.append(row_idx)
                elif field_path == "_source_file":
                    row_data.append(source_file)
                else:
                    row_data.append(self._get_nested(valve, field_path))
            ws.append(row_data)

        # 冻结首行
        ws.freeze_panes = "A2"

    @staticmethod
    def _get_nested(valve: ValveSpec, path: str) -> str:
        """从 ValveSpec 中获取嵌套字段值，如 'pipeline.line_size'"""
        parts = path.split(".")
        obj = valve
        for part in parts:
            if obj is None:
                return ""
            obj = getattr(obj, part, None)
        return str(obj) if obj is not None else ""
