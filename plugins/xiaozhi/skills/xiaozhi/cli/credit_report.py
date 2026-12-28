"""Render one page of the signed-in account's points report."""
from html import escape
from pathlib import Path
from tempfile import NamedTemporaryFile

from card_delivery import card_script, card_css


def cell(value):
    return escape(str(value)) if value is not None and value != "" else "—"


def render(data):
    total = data["total_consume"]
    compact = f"{total / 10000:,.1f}万" if total >= 10000 else f"{total:,}"
    quota = data["quota"]
    limit = "未配置" if quota is None else "不限制" if quota == -1 else f"{quota:,}"
    summary = [("累计消耗", compact, f"{total:,} 积分"),
               ("任务数", f'{data["task_count"]:,}', "个任务"), ("积分限制", limit, "积分")]
    cards = "".join(f"<section class='metric'><h2>{label}</h2><strong>{value}</strong><small>{unit}</small></section>"
                    for label, value, unit in summary)
    columns = ["消费时间", "创建人", f'积分（共 {data["count_model_cost"]:,}）', "状态", "模型", "模型类型", "任务批次"]
    headers = "".join(f'<th scope="col">{title}</th>' for title in columns)
    rows = []
    for row in data["list"]:
        kind = row["model_type"]
        values = [row["created_at"], row["creator"], f'{row["model_cost"]:,}',
                  {0: "预扣", 1: "成功"}.get(row["state"], row["state"]), row["model_alias"],
                  {1: "图片模型", 2: "视频模型"}.get(kind, f"类型 {kind}"), row["ai_batch_key"]]
        cells = [cell(value) for value in values]
        state = {0: "running", 1: "ready"}.get(row["state"], "draft")
        cells[3] = f'<span class="pill {state}">{cells[3]}</span>'
        rows.append("<tr>" + "".join(f"<td>{value}</td>" for value in cells) + "</tr>")
    body = "".join(rows) or '<tr><td colspan="7">本页没有消费记录</td></tr>'
    pages = max(1, (data["count"] + data["page_size"] - 1) // data["page_size"])
    return f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>账号积分消耗</title><style>
{card_css()}
.xz-card .cards {{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}}
.xz-card .metric h2 {{font-size:1em;color:var(--ink-soft)}}
.xz-card .metric strong {{font-size:clamp(1.25em,3.1cqw,2em);letter-spacing:-.02em;display:block;margin-block:5px}}
.xz-card .metric:first-child strong {{color:#ff99ca}}
.xz-card .metric {{box-shadow:none}}
.xz-card .report-table td:nth-child(3) {{font-weight:650}}
.xz-card .report-table table {{table-layout:fixed}}
.xz-card .period-total {{display:none}}
.xz-card .report-table thead th:first-child {{width:18%}}
.xz-card .report-table thead th:nth-child(4) {{width:7em}}
.xz-card .report-table footer {{text-align:right;color:var(--ink-soft);font-size:.9em}}
@container (max-width:730px) {{
  .xz-card .cards {{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}}
  .xz-card .metric {{padding:14px}}
  .xz-card .period-total {{display:flex;justify-content:space-between;gap:12px}}
  .xz-card .report-table tbody tr {{grid-template-columns:minmax(0,1fr) minmax(0,.8fr);gap:8px 12px;align-items:center;padding:16px 12px}}
  .xz-card .report-table tbody tr td:not([colspan])::before {{font-size:13px;color:var(--muted);margin-bottom:0}}
  .xz-card .report-table tbody tr td:is(:nth-child(1),:nth-child(3),:nth-child(4))::before {{display:none}}
  .xz-card .report-table tbody tr td:nth-child(3) {{grid-area:2/2;text-align:right;color:#ff99ca}}
  .xz-card .report-table tbody tr td:nth-child(3)::after {{content:" 积分"}}
  .xz-card .report-table tbody tr td:nth-child(4) {{grid-area:1/2;justify-self:end}}
  .xz-card .report-table tbody tr td:nth-child(6) {{text-align:right}}
  .xz-card .report-table tbody tr td:last-child {{grid-column:1/-1;color:#cacad8;display:flex;align-items:baseline;gap:10px}}
  .xz-card .report-table tbody tr td:last-child::before {{flex:none}}
  .xz-card .metric:first-child {{grid-column:1/-1}}
  .xz-card .metric strong {{font-size:1.55em}}
}}
</style><body class="xz-page"><main class="xz-card"><div class="shell">
<header class="topbar"><h1>账号积分消耗</h1><span class="context">{cell(data["start_date"])} 至 {cell(data["end_date"])}</span></header>
<div class="cards">{cards}</div>
<article class="panel report-table"><div class="period-total">所选时段合计<strong>{data["count_model_cost"]:,} 积分</strong></div><table><thead><tr>{headers}</tr></thead><tbody>{body}</tbody></table>
<footer>共 {data["count"]:,} 条记录　·　第 {data["page"]} 页 / 共 {pages} 页</footer></article></div></main>
<script>{card_script()}</script></body></html>"""


def write_report(data, path=None):
    html = render(data)
    if path is None:
        with NamedTemporaryFile(mode="w", prefix="lbkz-credits-", suffix=".html",
                                encoding="utf-8", delete=False) as out:
            out.write(html)
            return Path(out.name).resolve()
    path = path.expanduser().resolve()
    path.write_text(html, encoding="utf-8")
    return path
