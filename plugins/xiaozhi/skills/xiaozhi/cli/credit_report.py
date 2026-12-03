"""Render one page of the signed-in account's points report."""
from html import escape
from pathlib import Path
from tempfile import NamedTemporaryFile


def cell(value):
    return escape(str(value)) if value is not None and value != "" else "—"


def render(data):
    total = data["total_consume"]
    compact = f"{total / 10000:,.1f}万" if total >= 10000 else f"{total:,}"
    quota = data["quota"]
    limit = "未配置" if quota is None else "不限制" if quota == -1 else f"{quota:,}"
    summary = [("项目总消耗", compact, f"{total:,} 积分"),
               ("任务数", f'{data["task_count"]:,}', "数量"), ("积分限制", limit, "积分")]
    cards = "".join(f"<section><h2>{label}</h2><strong>{value}</strong><small>{unit}</small></section>"
                    for label, value, unit in summary)
    columns = ["消费时间", "创建人", f'积分-{data["count_model_cost"]:,}', "状态", "模型", "模型类型", "任务key"]
    headers = "".join(f'<th scope="col">{title}</th>' for title in columns)
    rows = []
    for row in data["list"]:
        kind = row["model_type"]
        values = [row["created_at"], row["creator"], f'{row["model_cost"]:,}',
                  {0: "预扣", 1: "成功"}.get(row["state"], row["state"]), row["model_alias"],
                  {1: "图片模型", 2: "视频模型"}.get(kind, f"类型 {kind}"), row["ai_batch_key"]]
        rows.append("<tr>" + "".join(f"<td>{cell(value)}</td>" for value in values) + "</tr>")
    body = "".join(rows) or '<tr><td colspan="7">本页没有消费记录</td></tr>'
    pages = max(1, (data["count"] + data["page_size"] - 1) // data["page_size"])
    return f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>账号积分消耗</title><style>
*{{box-sizing:border-box}}body{{background:white;color:#111;font:15px/1.5 system-ui,sans-serif;margin:clamp(16px,3vw,48px)}}
h1{{font-size:24px}}.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:12px}}
section,article{{border:1px solid #bbb;border-radius:8px}}section{{padding:18px}}h2,small{{font-size:14px;font-weight:400;margin:0}}
strong{{font-size:28px;display:block;font-variant-numeric:tabular-nums}}article{{overflow:auto}}
table{{border-collapse:collapse;width:100%;white-space:nowrap}}td,th{{text-align:left;padding:12px;border-bottom:1px solid #ddd}}
th{{border-bottom:1px solid #777}}td:nth-child(3),th:nth-child(3){{text-align:right;font-variant-numeric:tabular-nums}}
footer{{text-align:right;padding:12px}}
</style><main><h1>账号积分消耗</h1><div class="cards">{cards}</div>
<p>消费日期　{cell(data["start_date"])} 至 {cell(data["end_date"])}</p>
<article><table><thead><tr>{headers}</tr></thead><tbody>{body}</tbody></table></article>
<footer>共 {data["count"]:,} 条记录　·　第 {data["page"]} 页 / 共 {pages} 页</footer></main></html>"""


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
