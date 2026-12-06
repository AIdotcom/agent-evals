"""Render results JSON as one self-contained HTML report (no JS libraries, works offline, safe to publish)."""

from __future__ import annotations

import html
import json

PALETTE = ["#2f6fdf", "#e07b22", "#2a9d6f", "#b5479a", "#8a6d1f", "#5a5f73"]
CSS = """
:root{--bg:#f6f7f9;--card:#fff;--ink:#1f2328;--muted:#5f6b7a;--line:#e3e6ea;--ok:#1a7f37;--bad:#cf222e;--okbg:#dafbe1;--badbg:#ffebe9}
*{box-sizing:border-box;min-width:0}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:1120px;margin:auto;padding:36px 20px 64px}h1{font-size:30px;margin:0;letter-spacing:-.01em}h2{font-size:18px;margin:34px 0 12px}
.sub{color:var(--muted);margin:6px 0 0}.note{margin:18px 0 0;padding:12px 14px;border:1px solid #f0d58a;background:#fff8e1;border-radius:10px;font-size:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:4px 0;overflow-x:auto}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}th,td{padding:10px 14px;text-align:right;border-bottom:1px solid var(--line);white-space:nowrap}
th{font-size:12px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:.04em}th:first-child,td:first-child{text-align:left}
tr:last-child td{border-bottom:0}.sw{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:8px}
.bar{position:relative;display:inline-block;width:120px;height:8px;background:#eef0f3;border-radius:4px;margin-left:10px;vertical-align:middle}.bar i{position:absolute;inset:0 auto 0 0;border-radius:4px}
.legend{display:flex;flex-wrap:wrap;gap:6px 18px;margin:-4px 0 12px;font-size:13px;color:var(--muted)}.tags{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:12px}.tag{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.tag b{display:block;margin-bottom:8px}.row{display:grid;grid-template-columns:1fr 46px;align-items:center;gap:8px;font-size:13px;margin:4px 0}.row .t{height:10px;background:#eef0f3;border-radius:5px;position:relative}.row .t i{position:absolute;inset:0 auto 0 0;border-radius:5px}.row span{text-align:right;font-variant-numeric:tabular-nums}
.matrix td{text-align:center}.matrix td:first-child{text-align:left;white-space:normal}.pill{display:inline-block;min-width:54px;padding:2px 8px;border-radius:999px;font-size:13px;font-weight:600}
.pass{background:var(--okbg);color:var(--ok)}.fail{background:var(--badbg);color:var(--bad)}.part{background:#fff1c2;color:#7a5b00}
.tid{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:13px}.tg{color:var(--muted);font-size:12px;margin-left:6px}
.matrix tr.t td{border-bottom:0;padding-bottom:2px}.matrix tr.d td{padding-top:0}.tnote{color:var(--muted);font-size:13px;font-style:italic}
details{margin:2px 0 0}summary{cursor:pointer;color:var(--muted);font-size:13px}.det{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:10px;margin:8px 0 4px}
.m{border:1px solid var(--line);border-radius:8px;padding:8px 10px;text-align:left;white-space:normal}.m h4{margin:0 0 4px;font-size:13px}
.m ul{margin:4px 0;padding-left:18px;font-size:13px}.m li.x{color:var(--bad)}.m li.v{color:var(--ok)}.ans{font-size:13px;background:#f6f8fa;border-radius:6px;padding:6px 8px;margin-top:4px}
.seq{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12px;color:var(--muted)}footer{color:var(--muted);font-size:13px;margin-top:30px}
"""


def _pct(x):
    return "—" if x is None else f"{x * 100:.0f}%"


def _num(x, fmt="{:.1f}"):
    return "—" if x is None else fmt.format(x)


def _cost(x):
    return "—" if x is None else f"${x:.4f}"


def _bar(x, color):
    return "" if x is None else f'<span class="bar"><i style="width:{x * 100:.1f}%;background:{color}"></i></span>'


def render(results: dict, note: str = "", compact: bool = False) -> str:
    """`compact=True` lists individual checks only for failing trials (smaller page, faster to scan)."""
    e = html.escape
    models = list(results["models"])
    color = {m: PALETTE[i % len(PALETTE)] for i, m in enumerate(models)}
    k = results["trials"]

    sums = {m: results["models"][m]["summary"] for m in models}
    show_k = k > 1
    show_cost = any(s["avg_cost_usd"] is not None for s in sums.values())
    show_err = any(s["errors"] for s in sums.values())
    cols = [("Model", None), ("Pass rate", None)]
    if show_k:
        cols += [(f"pass@{k}", f"solved in at least one of {k} trials"), (f"pass^{k}", f"solved in all {k} trials")]
    cols += [("Tool precision", "share of called tools that the task needed (tasks that name required tools)"),
             ("Tool recall", "share of needed tools that were called"), ("Tool calls", "average per task"),
             ("Tokens", "average per task"), ("Time", "average per task")]
    if show_cost:
        cols.append(("Cost / task", "from the --prices table"))
    if show_err:
        cols.append(("Errors", "crashes and API errors"))
    rows = []
    for m in models:
        s = sums[m]
        cells = [f'<td><span class="sw" style="background:{color[m]}"></span><b>{e(m)}</b></td>',
                 f'<td>{_pct(s["pass_rate"])}{_bar(s["pass_rate"], color[m])}</td>']
        if show_k:
            cells += [f'<td>{_pct(s["pass_at_k"])}</td>', f'<td>{_pct(s["pass_all_k"])}</td>']
        cells += [f'<td>{_pct(s["tool_precision"])}</td>', f'<td>{_pct(s["tool_recall"])}</td>', f'<td>{_num(s["avg_tool_calls"])}</td>',
                  f'<td>{_num(s["avg_tokens"], "{:,.0f}")}</td>', f'<td>{_num(s["avg_seconds"], "{:.2f} s")}</td>']
        if show_cost:
            cells.append(f'<td>{_cost(s["avg_cost_usd"])}</td>')
        if show_err:
            cells.append(f'<td>{s["errors"]}</td>')
        rows.append("<tr>" + "".join(cells) + "</tr>")
    head = "".join(f'<th title="{e(t)}">{e(c)}</th>' if t else f"<th>{e(c)}</th>" for c, t in cols)
    leaderboard = f'<div class="card"><table><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
    legend = '<div class="legend">' + "".join(f'<span><span class="sw" style="background:{color[m]}"></span>{e(m)}</span>' for m in models) + "</div>"

    tags = sorted({t for m in models for t in results["models"][m]["summary"]["by_tag"]})
    tag_cards = []
    for tag in tags:
        bars = "".join(
            f'<div class="row"><div class="t" title="{e(m)}"><i style="width:{(v or 0) * 100:.1f}%;background:{color[m]}"></i></div><span>{_pct(v)}</span></div>'
            for m in models for v in [results["models"][m]["summary"]["by_tag"].get(tag)])
        tag_cards.append(f'<div class="tag"><b>{e(tag)}</b>{bars}</div>')

    first = results["models"][models[0]]["tasks"]
    mrows, disagreements = [], 0
    for i, t in enumerate(first):
        cells, details, outcomes = [], [], []
        for m in models:
            task = results["models"][m]["tasks"][i]
            n_pass = sum(tr["passed"] for tr in task["trials"])
            outcomes.append(n_pass == len(task["trials"]))
            cls = "pass" if n_pass == len(task["trials"]) else "fail" if n_pass == 0 else "part"
            label = ("✓" if cls == "pass" else "✗" if cls == "fail" else "~") + (f" {n_pass}/{len(task['trials'])}" if k > 1 else "")
            cells.append(f'<td><span class="pill {cls}">{label}</span></td>')
            tr = next((x for x in task["trials"] if not x["passed"]), task["trials"][0])
            shown = tr["checks"] if not (compact and tr["passed"]) else []
            checks = (f'<li class="v">✓ all {len(tr["checks"])} checks passed</li>' if not shown else "") + "".join(f'<li class="{"v" if c["passed"] else "x"}">{"✓" if c["passed"] else "✗"} {e(c["name"])} <span class="tg">{e(c["detail"])}</span></li>' for c in shown)
            seq = " → ".join(tr["run"].get("tool_calls", [])) or "no tools"
            details.append(f'<div class="m"><h4><span class="sw" style="background:{color[m]}"></span>{e(m)}</h4><div class="seq">{e(seq)}</div>'
                           f'<ul>{checks}</ul><div class="ans">{e(tr["run"].get("answer", ""))}</div></div>')
        if len(set(outcomes)) > 1:
            disagreements += 1
        tagtxt = "".join(f'<span class="tg">#{e(g)}</span>' for g in t["tags"])
        tnote = f'<div class="tnote">{e(t["note"])}</div>' if t.get("note") else ""
        mrows.append(f'<tr class="t"><td><span class="tid">{e(t["id"])}</span>{tagtxt}<div>{e(t["prompt"])}</div>{tnote}</td>{"".join(cells)}</tr>'
                     f'<tr class="d"><td colspan="{len(models) + 1}"><details><summary>checks, tools and answers</summary>'
                     f'<div class="det">{"".join(details)}</div></details></td></tr>')
    head = "".join(f'<th><span class="sw" style="background:{color[m]}"></span>{e(m)}</th>' for m in models)
    matrix = f'<div class="card"><table class="matrix"><thead><tr><th>Task</th>{head}</tr></thead><tbody>{"".join(mrows)}</tbody></table></div>'

    note_html = f'<div class="note">{note}</div>' if note else ""
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>agent-evals · {e(results["suite"])}</title><style>{CSS}</style></head><body><main>'
            f'<h1>agent-evals · {e(results["suite"])}</h1><p class="sub">{e(results.get("description", ""))}</p>'
            f'<p class="sub">{len(first)} tasks · {len(models)} models · {k} trial{"s" if k > 1 else ""} each · {e(results["created"])}</p>{note_html}'
            f'<h2>Leaderboard</h2>{leaderboard}<h2>Pass rate by category</h2>{legend}<div class="tags">{"".join(tag_cards)}</div>'
            f'<h2>Every task <span class="tg">{disagreements} where the models disagree</span></h2>{matrix}'
            f'<footer>Generated by agent-evals. Checks are deterministic (string, regex and tool-use rules), so every verdict is reproducible. '
            f'<a href="https://github.com/AIdotcom/agent-evals">github.com/AIdotcom/agent-evals</a></footer></main></body></html>')


def render_file(results_path: str, out_path: str, note: str = "", compact: bool = False) -> None:
    data = json.load(open(results_path, encoding="utf-8"))
    open(out_path, "w", encoding="utf-8").write(render(data, note, compact))
