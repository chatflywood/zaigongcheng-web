from fastapi import APIRouter, UploadFile, File, Query
from fastapi.responses import JSONResponse
import pandas as pd
from io import BytesIO
import math
import json
import logging
from datetime import datetime
from services.analysis import analyze, build_transfer_priority
from services.validation import build_zaigong_validation, format_validation_message
from models import ZaigongRecord, AppConfig, get_db
from services.periods import new_period, period_of, ordered_records, select_source
from routers.compliance import router as compliance_router

router = APIRouter()
router.include_router(compliance_router)

logger = logging.getLogger(__name__)

# 全年资本性支出目标（单位：万元）
YEARLY_TARGET = 503.0

_SPREADSHEET_FORMULA_PREFIXES = ("=", "+", "-", "@")


def neutralize_spreadsheet_formula(value):
    """Prevent user-controlled text from becoming an active spreadsheet formula."""
    if not isinstance(value, str) or not value:
        return value

    candidate = value.lstrip(" \t\r\n")
    if candidate.startswith(_SPREADSHEET_FORMULA_PREFIXES) or value[0] in "\t\r\n":
        return "'" + value
    return value


def clean_nan(obj):
    """清理数据中的 NaN 和 Infinity 值"""
    if isinstance(obj, dict):
        return {k: clean_nan(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [clean_nan(item) for item in obj]
    elif isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    return obj


def build_dashboard_snapshot(record: ZaigongRecord) -> dict:
    """将数据库记录恢复为前端可直接使用的快照结构。"""
    raw_summary = json.loads(record.summary_data) if record.summary_data else []
    raw_metrics = json.loads(record.metrics_data) if record.metrics_data else {}
    detail_data = json.loads(record.detail_data) if record.detail_data else []
    four_class = json.loads(record.four_class_warnings) if record.four_class_warnings else {}

    detail_rows = [
        row for row in raw_summary
        if (row.get("工程管理员") or row.get("manager")) != "合计"
    ]
    pending_pressure = sum(1 for row in detail_rows if float(row.get("已下单待收货", 0) or row.get("pending", 0) or 0) > 30)
    total_rate = float(raw_metrics.get("total_rate", 0) or 0)
    deficit = float(raw_metrics.get("deficit", 0) or 0)

    return {
        "id": record.id,
        "uploaded_at": record.uploaded_at.isoformat(),
        "source_filename": record.source_filename,
        "file_date": record.file_date,
        "period": period_of(record),
        "target_value": record.target_value,
        "dashboard": {
            "period": period_of(record),
            "record_id": record.id,
            "metrics": {
                "capital": raw_metrics.get("total_current", 0),
                "pending": raw_metrics.get("total_pending", 0),
                "monthSpend": raw_metrics.get("total_today_month", 0),
                "transfer": raw_metrics.get("total_transfer", 0),
                "rate": total_rate,
                "progress": raw_metrics.get("progress_ratio", 0),
                "deficit": deficit,
                "yearTarget": raw_metrics.get("year_target", record.target_value),
            },
            "summary": detail_rows,
            "detail": detail_data,
            "alerts": [
                {
                    "title": "待收货压力",
                    "value": f"{pending_pressure} 位管理员超过30万元",
                },
                {
                    "title": "转固率状态",
                    "value": "偏低" if total_rate < 0.6 else "正常",
                },
                {
                    "title": "目标差额",
                    "value": f"{deficit:.2f} 万元" if deficit > 0 else "已达成目标",
                },
            ],
        },
        "summary": raw_summary,
        "metrics": raw_metrics,
        "four_class_warnings": four_class,
    }


def previous_daily_record(current, older_records):
    """选择同年度上一业务日的最新版本，兼容没有业务日期的旧记录。"""
    current_date = period_of(current).get("business_date")
    if not current_date:
        return older_records[0] if older_records else None

    for record in older_records:
        day = period_of(record).get("business_date")
        if day and day[:4] == current_date[:4] and day < current_date:
            return record
    return None


@router.post("/upload")
async def upload_excel(file: UploadFile = File(...), target: float = Query(503.0), business_date: str | None = None):
    """
    上传 Excel 文件，返回分析结果，并保存到数据库
    """
    # 文件类型校验
    if not (file.filename or "").lower().endswith((".xlsx", ".xls")):
        return JSONResponse(status_code=400, content={"success": False, "message": "仅支持 Excel 文件（.xlsx / .xls）"})

    # 目标值校验
    if not math.isfinite(target) or target <= 0:
        return JSONResponse(status_code=400, content={"success": False, "message": "目标值必须大于 0"})

    try:
        contents = await file.read()

        # 文件大小校验（20MB）
        if len(contents) > 20 * 1024 * 1024:
            return JSONResponse(status_code=400, content={"success": False, "message": "文件大小不能超过 20MB"})

        df = pd.read_excel(BytesIO(contents))

        # 保留原始数据全部字段（NaN 替换为 None，方便 JSON 序列化）
        raw_data_json = json.dumps(
            df.where(df.notna(), None).to_dict(orient="records"),
            ensure_ascii=False,
            default=str,
        )

        # 执行分析
        period = new_period(file.filename, business_date)
        result = analyze(df, year_target=target, analysis_date=period["business_date"])

        # 清理 NaN 值
        cleaned_data = clean_nan(result["data"])
        cleaned_data["metrics"]["period"] = period
        cleaned_data["dashboard"]["period"] = period

        # 从文件名提取日期（如 "在建工程明细总表(实时)(20260320).xlsx" -> "20260320"）
        import re
        # 匹配括号内的日期，如 (20260320) 或 (0320)
        date_match = re.search(r'\((\d{4,8})\)', file.filename)
        file_date = date_match.group(1) if date_match else None

        # 保存到数据库
        db = get_db()
        try:
            record = ZaigongRecord(
                uploaded_at=datetime.now(),
                source_filename=file.filename,
                file_date=period["business_date"].replace("-", "") if period["business_date"] else file_date,
                summary_data=json.dumps(cleaned_data.get("summary", []), ensure_ascii=False),
                metrics_data=json.dumps(cleaned_data.get("metrics", {}), ensure_ascii=False),
                detail_data=json.dumps(cleaned_data.get("dashboard", {}).get("detail", []), ensure_ascii=False),
                four_class_warnings=json.dumps(cleaned_data.get("four_class_warnings", {}), ensure_ascii=False),
                raw_data=raw_data_json,
                target_value=target
            )
            db.add(record)
            db.commit()
            record_id = record.id
        finally:
            db.close()

        # 自动推送（支持企业微信、飞书和量子密信；失败不影响上传）
        try:
            db2 = get_db()
            notify_keys = {
                "wework_webhook_url", "wework_auto_push",
            }
            notify_config = {
                row.key: row.value
                for row in db2.query(AppConfig).filter(AppConfig.key.in_(notify_keys)).all()
            }
            db2.close()
            webhook_url = notify_config.get("wework_webhook_url") or ""
            if webhook_url and notify_config.get("wework_auto_push") == "true":
                import asyncio
                from services.notify import push_record
                from models import BudgetRecord
                db3 = get_db()
                new_record = db3.query(ZaigongRecord).filter(ZaigongRecord.id == record_id).first()
                budget_record = select_source(db3, BudgetRecord, period["business_date"])
                db3.close()
                if new_record:
                    snapshot = build_dashboard_snapshot(new_record)
                    budget_data = json.loads(budget_record.budget_data) if budget_record and budget_record.budget_data else None
                    asyncio.create_task(push_record(webhook_url, snapshot, budget_data))
        except Exception:
            pass  # 推送失败不影响上传结果

        metrics = cleaned_data.get("metrics") or {}
        validation = build_zaigong_validation(df, metrics)
        if not period["business_date"]:
            validation["warnings"].append("数据日期未确认；请指定数据日期后重新上传")
            validation["summary_text"] += "；数据日期未确认"
        cleaned_data["dashboard"]["record_id"] = record_id
        return {
            "success": True,
            "message": format_validation_message(validation, "分析完成"),
            "record_id": record_id,
            "period": period,
            "filename": file.filename,
            "rows": len(df),
            "validation": validation,
            "data": cleaned_data
        }
    except ValueError as e:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": str(e)}
        )
    except Exception as e:
        logger.exception("在建工程上传处理失败")
        return JSONResponse(
            status_code=500,
            content={"success": False, "message": f"上传处理失败：{type(e).__name__}"}
        )


@router.get("/history")
async def get_history(limit: int = Query(10, ge=1, le=100)):
    """
    获取历史记录列表（业务日期优先，同日按上传时间及 ID 降序）
    """
    db = get_db()
    try:
        records = ordered_records(db, ZaigongRecord)[:limit]

        return {
            "success": True,
            "data": [
                {
                    "id": r.id,
                    "uploaded_at": r.uploaded_at.isoformat(),
                    "source_filename": r.source_filename,
                    "file_date": r.file_date,
                    "period": period_of(r),
                    "target_value": r.target_value,
                    "metrics": json.loads(r.metrics_data) if r.metrics_data else {}
                }
                for r in records
            ]
        }
    finally:
        db.close()


@router.post("/history/{record_id}/target")
async def update_target_value(record_id: int, target: float = Query(..., gt=0, allow_inf_nan=False)):
    """基于指定记录生成目标调整版本，保留原始快照。"""
    db = get_db()
    try:
        record = db.query(ZaigongRecord).filter(ZaigongRecord.id == record_id).first()
        if not record:
            return JSONResponse(status_code=404, content={"success": False, "error": "记录不存在"})
        # Target edits create a new version; the original snapshot remains intact.
        parent_id = record.id
        parent_period = period_of(record)
        record = ZaigongRecord(**{column.name: getattr(record, column.name)
            for column in ZaigongRecord.__table__.columns
            if column.name not in {"id", "uploaded_at"}})
        db.add(record)
        record.target_value = target
        # 同步更新 metrics_data 中的 year_target 和 deficit
        if record.metrics_data:
            metrics = json.loads(record.metrics_data)
            metrics["period"] = {**parent_period, "parent_record_id": parent_id, "revision_reason": "target_change"}
            metrics["year_target"] = target
            capital = metrics.get("capital", metrics.get("total_current", 0))
            metrics["deficit"] = round(target - capital, 2)
            metrics["progress_ratio"] = capital / target
            metrics["progress_pct"] = capital / target * 100
            record.metrics_data = json.dumps(metrics, ensure_ascii=False)
        db.commit()
        return {"success": True, "target_value": target, "record_id": record.id}
    except Exception as e:
        db.rollback()
        logger.exception("更新目标金额失败")
        return JSONResponse(status_code=500, content={"success": False, "error": f"更新目标值失败：{type(e).__name__}"})
    finally:
        db.close()


@router.get("/history/{record_id}")
async def get_history_snapshot(record_id: int):
    """
    获取指定历史记录的完整快照，并附带上一业务日的快照用于对比。
    """
    db = get_db()
    try:
        all_records = ordered_records(db, ZaigongRecord)

        if not all_records:
            return JSONResponse(
                status_code=404,
                content={"success": False, "message": "暂无历史记录"}
            )

        current_index = next((index for index, item in enumerate(all_records) if item.id == record_id), None)
        if current_index is None:
            return JSONResponse(
                status_code=404,
                content={"success": False, "message": "记录不存在"}
            )

        current_record = all_records[current_index]
        previous_record = previous_daily_record(current_record, all_records[current_index + 1:])

        return {
            "success": True,
            "data": {
                "current": build_dashboard_snapshot(current_record),
                "previous": build_dashboard_snapshot(previous_record) if previous_record else None
            }
        }
    finally:
        db.close()


@router.get("/compare")
async def compare_with_previous():
    """
    获取最近一次数据，用于对比
    - latest: 数据库中最新业务日期的记录
    - previous: 同年度上一业务日的最新版本
    """
    db = get_db()
    try:
        # 按业务日期、上传时间及 ID 排序
        all_records = ordered_records(db, ZaigongRecord)

        if not all_records:
            return {"success": True, "data": None}

        # 获取当前业务期间的最新版本
        latest = all_records[0]

        previous = previous_daily_record(latest, all_records[1:])

        result = {
            "latest": {
                "id": latest.id,
                "uploaded_at": latest.uploaded_at.isoformat(),
                "source_filename": latest.source_filename,
                "file_date": latest.file_date,
                "summary": json.loads(latest.summary_data) if latest.summary_data else [],
                "metrics": json.loads(latest.metrics_data) if latest.metrics_data else {},
                "four_class_warnings": json.loads(latest.four_class_warnings) if latest.four_class_warnings else {},
                "target_value": latest.target_value
            },
            "previous": None
        }

        if previous:
            result["previous"] = {
                "id": previous.id,
                "uploaded_at": previous.uploaded_at.isoformat(),
                "source_filename": previous.source_filename,
                "file_date": previous.file_date,
                "summary": json.loads(previous.summary_data) if previous.summary_data else [],
                "metrics": json.loads(previous.metrics_data) if previous.metrics_data else {},
                "four_class_warnings": json.loads(previous.four_class_warnings) if previous.four_class_warnings else {},
                "target_value": previous.target_value
            }

        return {"success": True, "data": result}
    finally:
        db.close()


@router.get("/manager-details")
async def get_manager_details(record_id: int = Query(...), manager: str = Query(...)):
    """
    获取指定记录中某工程管理员的明细数据
    """
    db = get_db()
    try:
        record = db.query(ZaigongRecord).filter(ZaigongRecord.id == record_id).first()
        if not record:
            return JSONResponse(
                status_code=404,
                content={"success": False, "message": "记录不存在"}
            )

        detail_data = json.loads(record.detail_data) if record.detail_data else []
        # 筛选指定管理员的明细
        filtered = [d for d in detail_data if d.get("工程管理员") == manager]

        return {
            "success": True,
            "data": {
                "manager": manager,
                "details": filtered
            }
        }
    finally:
        db.close()


def _num(row, *keys):
    """从字典中按优先级读取第一个有效数值。"""
    for k in keys:
        if k in row and row[k] not in (None, ""):
            try:
                return float(row[k])
            except (TypeError, ValueError):
                return 0.0
    return 0.0


# 单位规整：detail_data（明细）中"本年累计资本性支出""本月资本性支出"
# 以【元】存储，其余金额字段为【万元】。统一折算到万元。
YUAN_FIELDS = {"本年累计资本性支出", "本月资本性支出"}


def _detail_num(d, *keys):
    """读取明细行金额并统一换算为万元。"""
    v = _num(d, *keys)
    hit = next((k for k in keys if k in d and d[k] not in (None, "")), None)
    if hit in YUAN_FIELDS:
        return v / 10000.0
    return v


def _build_manager_sheet(
    wb,
    manager,
    details,
    mgr_row,
    file_date,
    *,
    create_sheet=True,
    include_manager=False,
    include_construction_unit=False,
    sheet_title=None,
    report_title=None,
    detail_title=None,
):
    """
    在工作簿中为指定管理员生成一个完整的明细 sheet。
    create_sheet=True 时新建 sheet（用于多管理员导出），False 时使用 active sheet（单管理员导出）。
    """
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    ws = wb.active if not create_sheet else wb.create_sheet()
    ws.title = (sheet_title or f"{manager}工程明细")[:31]

    # 财务摘要（汇总值优先取 summary 行【万元】，缺失时回退到明细合计）
    s_balance = _num(mgr_row, "在建工程期末余额", "balance") or sum(_detail_num(d, "在建工程期末余额", "balance") for d in details)
    s_capital = _num(mgr_row, "本年累计资本性支出", "capital")
    if not s_capital:
        s_capital = sum(_detail_num(d, "本年累计资本性支出", "capital") for d in details)
    s_month = _num(mgr_row, "本月资本性支出", "monthSpend") or sum(_detail_num(d, "本月资本性支出", "monthSpend") for d in details)
    s_transfer = _num(mgr_row, "结转额", "transfer") or sum(_detail_num(d, "结转额", "transfer") for d in details)
    s_pending = _num(mgr_row, "已下单待收货", "pending") or sum(_detail_num(d, "已下单待收货", "pending") for d in details)
    s_rate = _num(mgr_row, "转固率", "rate")

    # ── 颜色常量 ──
    C_NAVY    = "1B2A4A"
    C_BLUE    = "2E5F9E"
    C_WHITE   = "FFFFFF"
    C_STAT_BG = "EEF3FB"
    C_STAT_FG = "1F3864"
    C_TOTAL_BG = "DCE6F1"
    C_BAD     = "C00000"

    thin = Side(style="thin", color="CCCCCC")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    def cell_style(ws, row, col, value, *, bold=False, size=10, color="000000",
                   bg=None, align="center", wrap=False, num_fmt=None):
        c = ws.cell(row=row, column=col, value=neutralize_spreadsheet_formula(value))
        c.font = Font(name="微软雅黑", size=size, bold=bold, color=color)
        if bg:
            c.fill = PatternFill("solid", fgColor=bg)
        c.alignment = Alignment(horizontal=align, vertical="center", wrap_text=wrap)
        c.border = border
        if num_fmt:
            c.number_format = num_fmt
        return c

    headers = ["编号", "工程名称"]
    if include_manager:
        headers.append("工程管理员")
    if include_construction_unit:
        headers.append("施工单位")
    headers.extend(["结转额", "本年累计资本性支出", "已下单待收货", "本月资本性支出", "在建工程期末余额", "转固率"])
    total_cols = len(headers)
    last_col_letter = get_column_letter(total_cols)

    # ── 第1行：总标题 ──
    ws.merge_cells(f"A1:{last_col_letter}1")
    ws["A1"].value = report_title or f"中国电信股份有限公司仙桃分公司  工程管理员「{manager}」在建工程明细"
    ws["A1"].font = Font(name="微软雅黑", size=15, bold=True, color=C_WHITE)
    ws["A1"].fill = PatternFill("solid", fgColor=C_NAVY)
    ws["A1"].alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 38

    # ── 第2行：副标题 ──
    ws.merge_cells(f"A2:{last_col_letter}2")
    ws["A2"].value = f"数据日期：{file_date}  |  共 {len(details)} 项工程  |  单位：万元"
    ws["A2"].font = Font(name="微软雅黑", size=9, color="D9E8F5")
    ws["A2"].fill = PatternFill("solid", fgColor=C_BLUE)
    ws["A2"].alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[2].height = 20

    # ── 第3行：财务摘要标题 ──
    ws.merge_cells(f"A3:{last_col_letter}3")
    ws["A3"].value = "▌ 财务摘要"
    ws["A3"].font = Font(name="微软雅黑", size=11, bold=True, color=C_NAVY)
    ws["A3"].fill = PatternFill("solid", fgColor="F2F6FC")
    ws["A3"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[3].height = 24

    # ── 财务摘要卡片块 ──
    summary_cards = [
        ("在建工程期末余额", s_balance, "#,##0.00"),
        ("本年累计资本性支出", s_capital, "#,##0.00"),
        ("本月资本性支出", s_month, "#,##0.00"),
        ("结转额 · 期初", s_transfer, "#,##0.00"),
        ("已下单待收货", s_pending, "#,##0.00"),
        ("转固率", s_rate, "0.00%"),
    ]
    col_spans = [("A", "B"), ("C", "D"), ("E", "F"), ("G", "H")]

    def style_card(c0, c1, row, value, *, size, bold, color, bg, num_fmt):
        from openpyxl.utils.cell import coordinate_from_string, column_index_from_string
        col_start = column_index_from_string(coordinate_from_string(f"{c0}1")[0])
        col_end = column_index_from_string(coordinate_from_string(f"{c1}1")[0])
        ws.merge_cells(f"{c0}{row}:{c1}{row}")
        for cc in range(col_start, col_end + 1):
            blank = ws.cell(row=row, column=cc)
            blank.border = border
            blank.fill = PatternFill("solid", fgColor=bg)
        top = ws[f"{c0}{row}"]
        top.value = value
        top.font = Font(name="微软雅黑", size=size, bold=bold, color=color)
        top.alignment = Alignment(horizontal="center", vertical="center")
        if num_fmt:
            top.number_format = num_fmt

    for i, (label, val, fmt) in enumerate(summary_cards[:4]):
        c0, c1 = col_spans[i]
        style_card(c0, c1, 4, label, size=9, bold=False, color=C_STAT_FG, bg=C_STAT_BG, num_fmt=None)
        style_card(c0, c1, 5, val, size=12, bold=True,
                   color=(C_BAD if val < 0 else "000000"), bg=C_WHITE, num_fmt=fmt)
    for i, (label, val, fmt) in enumerate(summary_cards[4:]):
        c0, c1 = col_spans[i]
        style_card(c0, c1, 6, label, size=9, bold=False, color=C_STAT_FG, bg=C_STAT_BG, num_fmt=None)
        style_card(c0, c1, 7, val, size=12, bold=True,
                   color=(C_BAD if val < 0 else "000000"), bg=C_WHITE, num_fmt=fmt)
    ws.row_dimensions[4].height = 20
    ws.row_dimensions[5].height = 26
    ws.row_dimensions[6].height = 20
    ws.row_dimensions[7].height = 26

    # ── 明细表标题 ──
    table_title_row = 9
    ws.merge_cells(f"A{table_title_row}:{last_col_letter}{table_title_row}")
    ws[f"A{table_title_row}"].value = detail_title or "▌ 所属工程明细"
    ws[f"A{table_title_row}"].font = Font(name="微软雅黑", size=11, bold=True, color=C_NAVY)
    ws[f"A{table_title_row}"].fill = PatternFill("solid", fgColor="F2F6FC")
    ws[f"A{table_title_row}"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[table_title_row].height = 24

    # ── 表头 ──
    header_row = table_title_row + 1
    for col, header in enumerate(headers, 1):
        cell_style(ws, header_row, col, header, bold=True, size=10, color=C_WHITE, bg=C_NAVY)
    ws.row_dimensions[header_row].height = 28

    # ── 数据行 ──
    details_sorted = sorted(details, key=lambda d: _detail_num(d, "在建工程期末余额", "balance"), reverse=True)
    data_start = header_row + 1
    cur = data_start
    for idx, item in enumerate(details_sorted, 1):
        row_vals = [
            (idx, "center", None),
            (item.get("工程名称") or item.get("name") or "", "left", None),
        ]
        if include_manager:
            row_vals.append((item.get("工程管理员") or item.get("manager") or "未分配", "left", None))
        if include_construction_unit:
            row_vals.append((item.get("施工单位") or item.get("constructionUnit") or "", "left", None))
        row_vals.extend([
            (_detail_num(item, "结转额", "transfer"), "right", "#,##0.00"),
            (_detail_num(item, "本年累计资本性支出", "capital"), "right", "#,##0.00"),
            (_detail_num(item, "已下单待收货", "pending"), "right", "#,##0.00"),
            (_detail_num(item, "本月资本性支出", "monthSpend"), "right", "#,##0.00"),
            (_detail_num(item, "在建工程期末余额", "balance"), "right", "#,##0.00"),
            (_num(item, "转固率", "rate"), "right", "0.00%"),
        ])
        extra_cols = int(include_manager) + int(include_construction_unit)
        negative_cols = (4 + extra_cols, 6 + extra_cols)
        for col, (val, align, fmt) in enumerate(row_vals, 1):
            color = C_BAD if (col in negative_cols and isinstance(val, (int, float)) and val < 0) else "000000"
            cell_style(ws, cur, col, val, size=10, align=align, color=color,
                       bg=("FAFAFA" if idx % 2 == 0 else None), num_fmt=fmt)
        ws.row_dimensions[cur].height = 20
        cur += 1

    # ── 合计行 ──
    total_vals = [
        ("", "center", None),
        ("合计", "center", None),
    ]
    if include_manager:
        total_vals.append(("", "center", None))
    if include_construction_unit:
        total_vals.append(("", "center", None))
    total_vals.extend([
        (sum(_detail_num(d, "结转额", "transfer") for d in details_sorted), "right", "#,##0.00"),
        (sum(_detail_num(d, "本年累计资本性支出", "capital") for d in details_sorted), "right", "#,##0.00"),
        (sum(_detail_num(d, "已下单待收货", "pending") for d in details_sorted), "right", "#,##0.00"),
        (sum(_detail_num(d, "本月资本性支出", "monthSpend") for d in details_sorted), "right", "#,##0.00"),
        (sum(_detail_num(d, "在建工程期末余额", "balance") for d in details_sorted), "right", "#,##0.00"),
        (s_rate, "right", "0.00%"),
    ])
    for col, (val, align, fmt) in enumerate(total_vals, 1):
        cell_style(ws, cur, col, val, bold=True, size=10, color=C_NAVY, bg=C_TOTAL_BG, align=align, num_fmt=fmt)
    ws.row_dimensions[cur].height = 24

    # ── 列宽 ──
    col_widths = [6, 44]
    if include_manager:
        col_widths.append(14)
    if include_construction_unit:
        col_widths.append(24)
    col_widths.extend([14, 18, 16, 14, 18, 10])
    for col, width in enumerate(col_widths, 1):
        ws.column_dimensions[get_column_letter(col)].width = width

    # ── 冻结表头 ──
    ws.freeze_panes = f"A{header_row + 1}"
    if include_manager and details_sorted:
        ws.auto_filter.ref = f"A{header_row}:{last_col_letter}{cur - 1}"


@router.get("/manager-details/{record_id}/export")
async def export_manager_details(record_id: int, manager: str = Query(...)):
    """
    导出指定管理员的在建工程明细 Excel（单管理员，单 sheet）。
    """
    from openpyxl import Workbook
    from fastapi.responses import StreamingResponse
    from urllib.parse import quote
    import io

    db = get_db()
    try:
        record = db.query(ZaigongRecord).filter(ZaigongRecord.id == record_id).first()
        if not record:
            return JSONResponse(status_code=404, content={"success": False, "message": "记录不存在"})

        detail_data = json.loads(record.detail_data) if record.detail_data else []
        details = [d for d in detail_data if (d.get("工程管理员") or d.get("manager")) == manager]
        if not details:
            return JSONResponse(status_code=404, content={"success": False, "message": "该管理员无明细数据"})

        summary_data = json.loads(record.summary_data) if record.summary_data else []
        mgr_row = next((r for r in summary_data
                        if (r.get("工程管理员") or r.get("manager")) == manager), {})

        file_date = record.file_date or ""

        wb = Workbook()
        _build_manager_sheet(
            wb,
            manager,
            details,
            mgr_row,
            file_date,
            create_sheet=False,
            include_construction_unit=True,
        )

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        filename = f"{manager}工程明细_{file_date}.xlsx"
        return StreamingResponse(
            io.BytesIO(output.getvalue()),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"}
        )
    finally:
        db.close()


@router.get("/manager-details/{record_id}/export-all")
async def export_all_manager_details(record_id: int):
    """
    导出全部管理员的在建工程明细 Excel。
    首个 sheet 汇总全部工程，其后每个管理员一个 sheet。
    """
    from openpyxl import Workbook
    from fastapi.responses import StreamingResponse
    from urllib.parse import quote
    import io

    db = get_db()
    try:
        record = db.query(ZaigongRecord).filter(ZaigongRecord.id == record_id).first()
        if not record:
            return JSONResponse(status_code=404, content={"success": False, "message": "记录不存在"})

        detail_data = json.loads(record.detail_data) if record.detail_data else []
        summary_data = json.loads(record.summary_data) if record.summary_data else []
        metrics_data = json.loads(record.metrics_data) if record.metrics_data else {}

        if not detail_data:
            return JSONResponse(status_code=404, content={"success": False, "message": "无明细数据"})

        # 按管理员分组，保持 summary_data 中的顺序
        mgr_order = []
        seen = set()
        for r in summary_data:
            m = r.get("工程管理员") or r.get("manager")
            if m and m not in seen:
                mgr_order.append(m)
                seen.add(m)
        # 补充 detail_data 中存在但 summary_data 中缺失的管理员
        for d in detail_data:
            m = d.get("工程管理员") or d.get("manager")
            if m and m not in seen:
                mgr_order.append(m)
                seen.add(m)

        file_date = record.file_date or ""

        # 汇总页必须沿用系统核心指标的综合转固率口径，不能用结转额/期末余额替代。
        overview_row = next(
            (r for r in summary_data if (r.get("工程管理员") or r.get("manager")) == "合计"),
            {},
        ).copy()
        if not any(k in overview_row and overview_row[k] not in (None, "") for k in ("转固率", "rate")):
            overview_row["转固率"] = _num(metrics_data, "total_rate", "rate")

        wb = Workbook()
        # 删除默认 sheet，后续由 _build_manager_sheet 创建
        wb.remove(wb.active)

        _build_manager_sheet(
            wb,
            "全部管理员",
            detail_data,
            overview_row,
            file_date,
            create_sheet=True,
            include_manager=True,
            include_construction_unit=True,
            sheet_title="全部工程汇总",
            report_title="中国电信股份有限公司仙桃分公司  全部在建工程汇总",
            detail_title="▌ 全部在建工程明细",
        )

        for manager in mgr_order:
            details = [d for d in detail_data if (d.get("工程管理员") or d.get("manager")) == manager]
            if not details:
                continue
            mgr_row = next((r for r in summary_data
                            if (r.get("工程管理员") or r.get("manager")) == manager), {})
            _build_manager_sheet(
                wb,
                manager,
                details,
                mgr_row,
                file_date,
                create_sheet=True,
                include_construction_unit=True,
            )

        if not wb.sheetnames:
            return JSONResponse(status_code=404, content={"success": False, "message": "无管理员明细数据"})

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        filename = f"全部管理员工程明细_{file_date}.xlsx"
        return StreamingResponse(
            io.BytesIO(output.getvalue()),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"}
        )
    finally:
        db.close()


@router.get("/metrics")
async def get_metrics():
    """
    获取核心指标
    """
    return {
        "success": True,
        "data": {
            "year_target": YEARLY_TARGET,
        }
    }


@router.get("/transfer-priority/{record_id}")
async def get_transfer_priority(record_id: int):
    """
    计算指定记录的转固推进优先级清单。
    基于已存储的 summary_data / detail_data / four_class_warnings 实时计算，
    返回各管理员按优先级排序的待转固项目清单及转固率提升模拟。
    """
    db = get_db()
    try:
        record = db.query(ZaigongRecord).filter(ZaigongRecord.id == record_id).first()
        if not record:
            return JSONResponse(status_code=404, content={"success": False, "message": "记录不存在"})

        summary_data   = json.loads(record.summary_data)   if record.summary_data   else []
        detail_data    = json.loads(record.detail_data)    if record.detail_data    else []
        four_class_data = json.loads(record.four_class_warnings) if record.four_class_warnings else {}

        priority_list = build_transfer_priority(summary_data, detail_data, four_class_data)
        return {"success": True, "data": priority_list}
    finally:
        db.close()


@router.get("/transfer-priority/{record_id}/export")
async def export_transfer_priority(record_id: int, target_rate: float = Query(None, ge=0.01, le=1.0)):
    """
    导出转固推进清单 Excel。
    target_rate: 可选，0~1 之间的小数，传入时在表格中标注"需完成"项目。
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    import io

    db = get_db()
    try:
        record = db.query(ZaigongRecord).filter(ZaigongRecord.id == record_id).first()
        if not record:
            return JSONResponse(status_code=404, content={"success": False, "message": "记录不存在"})

        summary_data    = json.loads(record.summary_data)    if record.summary_data    else []
        detail_data     = json.loads(record.detail_data)     if record.detail_data     else []
        four_class_data = json.loads(record.four_class_warnings) if record.four_class_warnings else {}

        priority_list = build_transfer_priority(summary_data, detail_data, four_class_data)
        if not priority_list:
            return JSONResponse(status_code=404, content={"success": False, "message": "无待转固项目数据"})

        # ── 若传入目标转固率，计算各项目"是否需完成" ──
        def compute_needed(manager_group):
            if target_rate is None:
                return [None] * len(manager_group["projects"])
            if manager_group["current_rate"] >= target_rate:
                return [False] * len(manager_group["projects"])
            projects = manager_group["projects"]
            cutoff = next((i for i, p in enumerate(projects) if p["累计后转固率"] >= target_rate), -1)
            return [True if cutoff == -1 else i <= cutoff for i in range(len(projects))]

        # ── 全局统计 ──
        total_projects = sum(len(m["projects"]) for m in priority_list)
        file_date = record.file_date or ""

        # ── 颜色常量 ──
        C_NAVY    = "1B2A4A"
        C_BLUE    = "2E5F9E"
        C_WHITE   = "FFFFFF"
        C_MGR_BG  = "EEF3FB"   # 管理员组头背景（淡蓝）
        C_MGR_FG  = "1F3864"   # 管理员组头文字
        C_HEAD_BG = "F2F2F2"   # 列标题背景
        C_NEED_BG = "FFFDE7"   # 需完成行背景（淡黄）
        C_OPT_BG  = "FAFAFA"   # 可选行背景
        C_OVER    = "C00000"   # 已逾期红
        C_WARN    = "ED7D31"   # 即将到期橙
        C_GREEN   = "375623"   # 完成后转固率绿

        thin = Side(style="thin", color="CCCCCC")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)

        def cell_style(ws, row, col, value, *, bold=False, size=9, color="000000",
                       bg=None, align="left", wrap=False, num_fmt=None):
            c = ws.cell(row=row, column=col, value=neutralize_spreadsheet_formula(value))
            c.font = Font(name="微软雅黑", size=size, bold=bold, color=color)
            if bg:
                c.fill = PatternFill("solid", fgColor=bg)
            c.alignment = Alignment(horizontal=align, vertical="center", wrap_text=wrap)
            c.border = border
            if num_fmt:
                c.number_format = num_fmt
            return c

        wb = Workbook()
        ws = wb.active
        ws.title = "转固推进清单"

        # ── 第1行：总标题 ──
        COLS = 11
        ws.merge_cells(f"A1:{get_column_letter(COLS)}1")
        ws["A1"].value = "中国电信股份有限公司仙桃分公司  在建工程转固推进清单"
        ws["A1"].font = Font(name="微软雅黑", size=15, bold=True, color=C_WHITE)
        ws["A1"].fill = PatternFill("solid", fgColor=C_NAVY)
        ws["A1"].alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[1].height = 38

        # ── 第2行：副标题 ──
        ws.merge_cells(f"A2:{get_column_letter(COLS)}2")
        sub = f"数据日期：{file_date}  |  共 {len(priority_list)} 位管理员  |  {total_projects} 个项目待转固"
        if target_rate:
            sub += f"  |  测算目标转固率：{target_rate * 100:.1f}%"
        ws["A2"].value = sub
        ws["A2"].font = Font(name="微软雅黑", size=9, color="D9E8F5")
        ws["A2"].fill = PatternFill("solid", fgColor=C_BLUE)
        ws["A2"].alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[2].height = 20

        # ── 第3行：图例 ──
        legend_row = 3
        ws.merge_cells(f"A{legend_row}:C{legend_row}")
        ws[f"A{legend_row}"].value = "已逾期：转固相关四类工程已触发"
        ws[f"A{legend_row}"].font = Font(name="微软雅黑", size=9, bold=True, color="7B0000")
        ws[f"A{legend_row}"].fill = PatternFill("solid", fgColor="FFD7D7")
        ws[f"A{legend_row}"].alignment = Alignment(horizontal="center", vertical="center")

        ws.merge_cells(f"D{legend_row}:F{legend_row}")
        ws[f"D{legend_row}"].value = "即将到期：距截止日期不足90天"
        ws[f"D{legend_row}"].font = Font(name="微软雅黑", size=9, bold=True, color="7B3F00")
        ws[f"D{legend_row}"].fill = PatternFill("solid", fgColor="FFF3C8")
        ws[f"D{legend_row}"].alignment = Alignment(horizontal="center", vertical="center")

        if target_rate:
            ws.merge_cells(f"G{legend_row}:{get_column_letter(COLS)}{legend_row}")
            ws[f"G{legend_row}"].value = f"★ 需完成：完成该项目后累计转固率可达目标 {target_rate * 100:.1f}%"
            ws[f"G{legend_row}"].font = Font(name="微软雅黑", size=9, bold=True, color="7B5200")
            ws[f"G{legend_row}"].fill = PatternFill("solid", fgColor="FFFDE7")
            ws[f"G{legend_row}"].alignment = Alignment(horizontal="center", vertical="center")
        else:
            ws.merge_cells(f"G{legend_row}:{get_column_letter(COLS)}{legend_row}")
            ws[f"G{legend_row}"].value = "项目按转固贡献率从高到低排序"
            ws[f"G{legend_row}"].font = Font(name="微软雅黑", size=9, italic=True, color="595959")
            ws[f"G{legend_row}"].fill = PatternFill("solid", fgColor="F0F0F0")
            ws[f"G{legend_row}"].alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[legend_row].height = 20

        # ── 列宽 ──
        col_widths = [5, 10, 46, 16, 14, 12, 10, 14, 16, 14, 36]
        for i, w in enumerate(col_widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w

        # ── 列标题（单一表头）──
        COL_HEADERS = ["序", "工程管理员", "工程名称", "施工单位", "在建余额(万)", "转固贡献率", "紧迫度",
                       "完成后转固率", "累计提升(pct)", "任务标记" if target_rate else "完成建议", "紧迫说明"]

        current_row = 4
        for col, hdr in enumerate(COL_HEADERS, 1):
            c = ws.cell(row=current_row, column=col, value=hdr)
            c.font = Font(name="微软雅黑", size=9, bold=True, color="595959")
            c.fill = PatternFill("solid", fgColor=C_HEAD_BG)
            c.alignment = Alignment(horizontal="center", vertical="center")
            c.border = border
        ws.row_dimensions[current_row].height = 20
        current_row += 1

        # ── 项目明细行（扁平化，所有管理员连续排列）──
        global_idx = 0
        for mgr in priority_list:
            needed_flags = compute_needed(mgr)
            current_rate = mgr["current_rate"]
            projects     = mgr["projects"]

            for proj, needed in zip(projects, needed_flags):
                global_idx += 1
                urgency    = proj.get("紧迫度", "正常")
                after_rate = proj.get("累计后转固率", current_rate)
                delta_pct  = (after_rate - current_rate) * 100

                # 行背景
                if needed is True:
                    row_bg = C_NEED_BG
                elif urgency == "已逾期":
                    row_bg = "FFEDED"
                elif urgency == "即将到期":
                    row_bg = "FFF9E6"
                else:
                    row_bg = C_OPT_BG

                # 任务标记列
                if needed is True:
                    task_mark = "★ 需完成"
                elif needed is False:
                    task_mark = "可选缓冲"
                else:
                    task_mark = {"已逾期": "立即推进", "即将到期": "尽快推进", "正常": "按序推进"}.get(urgency, "")

                # 紧迫说明（取第一条）
                hint = ""
                for u in proj.get("urgency_detail", []):
                    hint = f"{u['type']}·{u['daysLabel']}"
                    if u.get("deadline"):
                        hint += f"·截止{u['deadline']}"
                    break

                row_data = [
                    global_idx,
                    mgr["manager"],
                    proj.get("工程名称", ""),
                    proj.get("施工单位", ""),
                    proj.get("在建余额", 0),
                    proj.get("转固贡献率", 0),
                    urgency,
                    after_rate,
                    round(delta_pct, 1),
                    task_mark,
                    hint,
                ]

                for col, val in enumerate(row_data, 1):
                    c = ws.cell(
                        row=current_row,
                        column=col,
                        value=neutralize_spreadsheet_formula(val),
                    )
                    c.fill = PatternFill("solid", fgColor=row_bg)
                    c.alignment = Alignment(
                        horizontal="center" if col not in (2, 3, 4, 11) else "left",
                        vertical="center", wrap_text=(col == 11)
                    )
                    c.border = border

                    # 字体与特殊着色
                    fg = "000000"
                    bold = False
                    num_fmt = None

                    if col == 5:   # 在建余额
                        num_fmt = '#,##0.00'
                    elif col == 6: # 转固贡献率
                        c.value = val * 100 / 100
                        num_fmt = '0.0%'
                    elif col == 7: # 紧迫度
                        if urgency == "已逾期":   fg = C_OVER
                        elif urgency == "即将到期": fg = C_WARN
                        else:                    fg = "595959"
                        bold = True
                    elif col == 8: # 完成后转固率
                        c.value = val
                        num_fmt = '0.0%'
                        fg = C_GREEN
                        bold = True
                    elif col == 9: # 累计提升
                        num_fmt = '+0.0;-0.0;0.0'
                        fg = "1A56A4"
                    elif col == 10: # 任务标记
                        if needed is True: fg, bold = "7B5200", True
                        elif needed is False: fg = "AAAAAA"

                    c.font = Font(name="微软雅黑", size=9, bold=bold, color=fg)
                    if num_fmt:
                        c.number_format = num_fmt

                ws.row_dimensions[current_row].height = 36
                current_row += 1

        ws.freeze_panes = "A5"

        # ── Sheet 2: 说明 ──
        ws2 = wb.create_sheet("说明")
        ws2.column_dimensions["A"].width = 18
        ws2.column_dimensions["B"].width = 68
        ws2.merge_cells("A1:B1")
        ws2["A1"].value = "转固推进清单说明"
        ws2["A1"].font = Font(name="微软雅黑", size=13, bold=True, color=C_WHITE)
        ws2["A1"].fill = PatternFill("solid", fgColor=C_NAVY)
        ws2["A1"].alignment = Alignment(horizontal="center", vertical="center")
        ws2.row_dimensions[1].height = 28

        notes = [
            ("转固率公式",    "转固率 = 1 - (在建工程期末余额 + 工程物资) / (本年累计资本性支出 + 在建工程年初数 + 工程物资年初数)"),
            ("在建余额",     "在建工程期末余额（万元），减至 0 即代表该项目完成转固。"),
            ("转固贡献率",   "该项目完成转固后，管理员转固率的直接提升幅度（%）。"),
            ("完成后转固率", "按优先级依次完成本项目及之前所有项目后，管理员转固率的模拟值。"),
            ("项目排序规则", "① 四类预警已逾期 → ② 四类预警即将到期 → ③ 在建余额从大到小（余额越大，贡献越高）。"),
            ("任务标记",     "★需完成：达到目标转固率的最少必做项目。可选缓冲：完成需完成项后额外可推进的项目。"),
            ("数据来源",     "基于最近一次上传的在建工程明细总表快照，每次上传新数据后自动更新。"),
        ]
        for i, (k, v) in enumerate(notes, 2):
            bg = "EBF3FB" if i % 2 == 0 else "FFFFFF"
            for col, text in ((1, k), (2, v)):
                c = ws2.cell(row=i, column=col, value=text)
                c.font = Font(name="微软雅黑", size=10, bold=(col == 1))
                c.fill = PatternFill("solid", fgColor=bg)
                c.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
            ws2.row_dimensions[i].height = 32

        # ── 输出 ──
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        from fastapi.responses import StreamingResponse
        from urllib.parse import quote
        suffix = f"_{int(target_rate * 100)}pct目标" if target_rate else ""
        filename = f"转固推进清单_{file_date}_{datetime.now().strftime('%Y%m%d')}{suffix}.xlsx"
        return StreamingResponse(
            io.BytesIO(output.getvalue()),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"}
        )
    finally:
        db.close()


@router.get("/four-class-warnings/{record_id}")
async def get_four_class_warnings(record_id: int):
    """
    获取指定记录的的四类工程预警数据
    """
    db = get_db()
    try:
        record = db.query(ZaigongRecord).filter(ZaigongRecord.id == record_id).first()
        if not record:
            return JSONResponse(
                status_code=404,
                content={"success": False, "message": "记录不存在"}
            )

        four_class = json.loads(record.four_class_warnings) if record.four_class_warnings else None
        return {
            "success": True,
            "data": four_class
        }
    finally:
        db.close()


@router.get("/four-class-warnings/{record_id}/export")
async def export_four_class_excel(record_id: int):
    """
    导出四类工程预警Excel文件（按Agent规范格式）
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    import io

    db = get_db()
    try:
        record = db.query(ZaigongRecord).filter(ZaigongRecord.id == record_id).first()
        if not record:
            return JSONResponse(
                status_code=404,
                content={"success": False, "message": "记录不存在"}
            )

        four_class = json.loads(record.four_class_warnings) if record.four_class_warnings else None
        if not four_class or not four_class.get("items"):
            return JSONResponse(
                status_code=404,
                content={"success": False, "message": "无预警数据"}
            )

        wb = Workbook()

        # ===== Sheet1: 四类工程预警清单 =====
        ws1 = wb.active
        ws1.title = "四类工程预警清单"

        C_NAVY = "1B2A4A"
        C_BLUE = "2E5F9E"
        C_WHITE = "FFFFFF"

        # 类型颜色（分组标题背景/字色）
        TYPE_COLORS = {
            "列账不及时": ("DCE6F1", "1F497D"),
            "预转固不及时": ("FEF3E8", "7B3F00"),
            "关闭不及时": ("FFF0E5", "843C0C"),
            "长期挂账": ("DDE8F0", "244062"),
        }

        # 第1行：标题
        ws1.merge_cells("A1:O1")
        ws1["A1"].value = '中国电信股份有限公司仙桃分公司  "四类工程"预警清单'
        ws1["A1"].font = Font(name="微软雅黑", size=15, bold=True, color=C_WHITE)
        ws1["A1"].fill = PatternFill("solid", fgColor=C_NAVY)
        ws1["A1"].alignment = Alignment(horizontal="center", vertical="center")
        ws1.row_dimensions[1].height = 38

        # 第2行：副标题
        today_str = four_class.get("analysis_date", "")
        total = four_class.get("total", 0)
        hit = four_class.get("hit_count", 0)
        warn = four_class.get("warn_count", 0)
        ws1.merge_cells("A2:O2")
        ws1["A2"].value = f"数据截止：{today_str}  |  排除局房类  |  预警窗口90天  |  共{total}项（已触发{hit}项/预警{warn}项）"
        ws1["A2"].font = Font(name="微软雅黑", size=9, color="D9E8F5")
        ws1["A2"].fill = PatternFill("solid", fgColor=C_BLUE)
        ws1["A2"].alignment = Alignment(horizontal="center", vertical="center")
        ws1.row_dimensions[2].height = 20

        # 第3行：图例三段
        ws1.merge_cells("A3:D3")
        ws1["A3"].value = "🔴 已触发：指标已超红线，须立即处置"
        ws1["A3"].font = Font(name="微软雅黑", size=9, bold=True, color="7B0000")
        ws1["A3"].fill = PatternFill("solid", fgColor="FFD7D7")
        ws1["A3"].alignment = Alignment(horizontal="center", vertical="center")

        ws1.merge_cells("E3:H3")
        ws1["E3"].value = "🟡 预警：距红线不足90天，需重点跟进"
        ws1["E3"].font = Font(name="微软雅黑", size=9, bold=True, color="7B5200")
        ws1["E3"].fill = PatternFill("solid", fgColor="FFF3C8")
        ws1["E3"].alignment = Alignment(horizontal="center", vertical="center")

        ws1.merge_cells("I3:O3")
        ws1["I3"].value = "局房及基础设施、保密项目不纳入四类工程考核范围"
        ws1["I3"].font = Font(name="微软雅黑", size=9, italic=True, color="595959")
        ws1["I3"].fill = PatternFill("solid", fgColor="F0F0F0")
        ws1["I3"].alignment = Alignment(horizontal="center", vertical="center")
        ws1.row_dimensions[3].height = 20

        # 第4行：表头
        headers = ["编号", "状态", "四类工程类型", "工程编码", "工程名称", "一级专业", "验收类型", "工程管理员", "关键日期", "关键日期说明", "截止日期", "工程状态", "施工单位", "逾期/剩余天数", "处置建议"]
        for col, header in enumerate(headers, 1):
            cell = ws1.cell(row=4, column=col)
            cell.value = header
            cell.font = Font(name="微软雅黑", size=10, bold=True, color=C_WHITE)
            cell.fill = PatternFill("solid", fgColor=C_NAVY)
            cell.alignment = Alignment(horizontal="center", vertical="center")
        ws1.row_dimensions[4].height = 28

        # 列宽
        col_widths = [5, 12, 13, 18, 44, 10, 8, 9, 11, 12, 11, 12, 16, 13, 40]
        for col, width in enumerate(col_widths, 1):
            ws1.column_dimensions[get_column_letter(col)].width = width

        # 数据行
        items = four_class.get("items", [])

        # 旧记录的预警 JSON 无 constructionUnit 字段，从 raw_data 按工程编码回查兜底
        unit_by_code = {}
        if record.raw_data:
            try:
                for raw in json.loads(record.raw_data):
                    code = raw.get("工程编码")
                    unit = raw.get("施工单位")
                    if code and unit and str(code) not in unit_by_code:
                        unit_by_code[str(code)] = str(unit).strip()
            except (json.JSONDecodeError, TypeError, AttributeError):
                pass

        current_row = 5

        # 按类型分组
        types_order = ["列账不及时", "预转固不及时", "关闭不及时", "长期挂账"]
        TYPE_STANDARDS = {
            "列账不及时": "初验批复后累计收货占比 < 85%",
            "预转固不及时": "初验批复后60天内未完成预转固",
            "关闭不及时": "一次验收终验后150天/两次验收终验后90天内未正式转固",
            "长期挂账": "实际工期超建议工期2倍",
        }

        for wtype in types_order:
            type_items = [it for it in items if it.get("type") == it.get("type") == wtype]
            if not type_items:
                continue

            triggered_count = sum(1 for it in type_items if it.get("status", "").startswith("已触发"))
            warning_count = sum(1 for it in type_items if it.get("status") == "预警")

            # 分组标题行
            bg_color, text_color = TYPE_COLORS.get(wtype, ("F0F0F0", "595959"))
            ws1.merge_cells(f"A{current_row}:O{current_row}")
            cell = ws1[f"A{current_row}"]
            cell.value = f"▌ {wtype}　{TYPE_STANDARDS.get(wtype, '')}　已触发：{triggered_count}项　预警：{warning_count}项"
            cell.font = Font(name="微软雅黑", size=10, bold=True, color=text_color)
            cell.fill = PatternFill("solid", fgColor=bg_color)
            cell.alignment = Alignment(horizontal="left", vertical="center")
            ws1.row_dimensions[current_row].height = 22
            current_row += 1

            # 数据行
            for item in type_items:
                status = item.get("status", "")
                is_triggered = status.startswith("已触发")

                # 行背景色
                if is_triggered:
                    row_bg = "FFEDED"
                    status_color = "C00000"
                else:
                    row_bg = "FFF9E6"
                    status_color = "7B5200"

                row_data = [
                    item.get("id", ""),
                    status,
                    item.get("type", ""),
                    item.get("code", ""),
                    item.get("name", ""),
                    item.get("major", ""),
                    item.get("acceptType", ""),
                    item.get("manager", ""),
                    item.get("keyDate", ""),
                    item.get("keyDateLabel", ""),
                    item.get("deadline", ""),
                    item.get("projectStatus", ""),
                    item.get("constructionUnit") or unit_by_code.get(str(item.get("code", "")), ""),
                    item.get("daysLabel", ""),
                    item.get("suggestion", ""),
                ]

                for col, value in enumerate(row_data, 1):
                    cell = ws1.cell(row=current_row, column=col)
                    cell.value = neutralize_spreadsheet_formula(value)
                    cell.font = Font(name="微软雅黑", size=9, color=text_color if col == 3 else "000000")
                    cell.fill = PatternFill("solid", fgColor=row_bg)
                    cell.alignment = Alignment(horizontal="left" if col in [5, 13, 15] else "center", vertical="center", wrap_text=True)
                    cell.border = Border(
                        left=Side(style="thin", color="BFBFBF"),
                        right=Side(style="thin", color="BFBFBF"),
                        top=Side(style="thin", color="BFBFBF"),
                        bottom=Side(style="thin", color="BFBFBF"),
                    )

                    # B列状态颜色
                    if col == 2:
                        cell.font = Font(name="微软雅黑", size=9, bold=True, color=status_color)

                    # N列天数颜色
                    if col == 14:
                        days_text = str(value)
                        if "逾期" in days_text or "超期" in days_text:
                            cell.font = Font(name="微软雅黑", size=9, bold=True, color="C00000")
                        elif "剩余" in days_text:
                            import re
                            match = re.search(r'(\d+)', days_text)
                            if match:
                                num = int(match.group(1))
                                if num <= 15:
                                    cell.font = Font(name="微软雅黑", size=9, bold=True, color="C00000")
                                elif num <= 30:
                                    cell.font = Font(name="微软雅黑", size=9, bold=True, color="ED7D31")
                                else:
                                    cell.font = Font(name="微软雅黑", size=9, color="375623")

                ws1.row_dimensions[current_row].height = 40
                current_row += 1

        # 冻结窗格
        ws1.freeze_panes = "A5"

        # ===== Sheet2: 四类工程定义说明 =====
        ws2 = wb.create_sheet(title="四类工程定义说明")
        ws2.column_dimensions["A"].width = 16
        ws2.column_dimensions["B"].width = 72

        ws2.merge_cells("A1:B1")
        ws2["A1"].value = "四类工程定义说明"
        ws2["A1"].font = Font(name="微软雅黑", size=14, bold=True, color=C_WHITE)
        ws2["A1"].fill = PatternFill("solid", fgColor=C_NAVY)
        ws2["A1"].alignment = Alignment(horizontal="center", vertical="center")
        ws2.row_dimensions[1].height = 30

        def_content = [
            ("① 列账不及时", "初验批复后，累计收货金额÷累计订单金额<85%则触发；85%~90%预警。"),
            ("② 预转固不及时", "初验批复起60天内须完成预转固（取预转固日期，无则取决算转固日期）；截止前90天内未完成则预警。"),
            ("③ 关闭不及时", "一次验收终验批复后150天、两次验收90天内须完成正式转固（工程关闭）；截止前90天内预警。优先取系统字段「应关闭日期」。"),
            ("④ 长期挂账", "实际工期超建议工期2倍（有线接入9月/无线1年/省内1.5年/一干2年）；系统字段「长期挂账建议关闭日期」直接使用，距此日期90天内预警。"),
            ("排除范围", "局房及基础设施类工程、保密项目不纳入四类工程考核范围，在过滤阶段排除。"),
            ("预警窗口", "本清单预警窗口设定为90天，即距截止日期不足90天纳入预警提示。"),
            ("数据说明", "数据来源：在建工程明细总表（实时）。分析对象：排除局房类和已关闭工程后的全部在建工程。"),
        ]

        for i, (col_a, col_b) in enumerate(def_content, 2):
            bg = "EBF3FB" if i % 2 == 0 else "FFFFFF"
            ws2.cell(row=i, column=1).value = col_a
            ws2.cell(row=i, column=1).font = Font(name="微软雅黑", size=10, bold=True)
            ws2.cell(row=i, column=1).fill = PatternFill("solid", fgColor=bg)
            ws2.cell(row=i, column=1).alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)

            ws2.cell(row=i, column=2).value = col_b
            ws2.cell(row=i, column=2).font = Font(name="微软雅黑", size=10)
            ws2.cell(row=i, column=2).fill = PatternFill("solid", fgColor=bg)
            ws2.cell(row=i, column=2).alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
            ws2.row_dimensions[i].height = 35

        # 保存
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        from fastapi.responses import StreamingResponse
        from urllib.parse import quote
        filename = f"四类工程预警清单_{record.file_date or 'export'}_{datetime.now().strftime('%Y%m%d')}.xlsx"
        encoded_filename = quote(filename)
        return StreamingResponse(
            io.BytesIO(output.getvalue()),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}"}
        )
    finally:
        db.close()
