"""대시보드 스타일과 접근 가능한 요약 표."""
from html import escape
from calendar import monthrange
from datetime import date, timedelta

ICONS = {
    "store": '<path d="m3 9 2-6h14l2 6M4 13v8h16v-8M9 21v-6h5v6M3 9h18v1a3 3 0 0 1-4.5 2.6A3 3 0 0 1 12 12a3 3 0 0 1-4.5.6A3 3 0 0 1 3 10z"/>',
    "trend": '<path d="m3 17 6-6 4 3 8-9m-6 0h6v6"/>',
    "plus": '<circle cx="12" cy="12" r="9"/><path d="M12 8v8m-4-4h8"/>',
    "alert": '<path d="m12 3 10 17H2zM12 9v5m0 2v.4"/>',
}


def icon(key):
    return ('<svg aria-hidden="true" width="27" height="27" viewBox="0 0 24 24" fill="none" '
            'stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round">'
            +ICONS[key]+'</svg>')


def num(value, suffix=""):
    return "—" if value is None else f"{value:,}{suffix}"


def percent(value):
    return "—" if value is None else f"{value:.1f}%"


def calendar_period(end, months):
    serial=end.year*12+end.month-1-months
    year, month=serial//12,serial%12+1
    return date(year,month,min(end.day,monthrange(year,month)[1]))+timedelta(days=1),end


def cards(quality, new_count):
    whole="선택 지역 · 전체 업종 · 전 기간"
    items=[
        ("store","분석 대상 음식점",num(quality["matched"],"곳"),"",whole),
        ("trend","결합 성공률",percent(quality["join_pct"]),"",f"최종 결합 / 정제 매장 {quality['clean']:,}곳"),
        ("plus","신규 개업 음식점",num(new_count,"곳"),"","선택한 지역 · 업종 · 기간"),
        ("alert","업종 미대응",num(quality["unmapped"],"곳"),percent(quality["unmapped_pct"]),whole),
    ]
    rows=[]
    for symbol,label,value,more,note in items:
        extra=f'<small>({escape(more)})</small>' if more and more!="—" else ""
        rows.append(f'<div class="ys-kpi ys-{symbol}"><div class="ys-icon">{icon(symbol)}</div>'
                    f'<div><div class="ys-label">{label}</div><strong>{value}{extra}</strong>'
                    f'<div class="ys-kpi-note">{note}</div></div></div>')
    return '<div class="ys-cards">'+''.join(rows)+'</div>'


def rank_table(rows, dimension, selected=""):
    body=[]
    for r in rows:
        label=r["지역"]
        emphasis=label==selected if selected else r["순위"]==1
        cls=' class="ys-focus"' if emphasis else ""
        b=r["기존 점포 수"]
        part=r["누락 조합"]>0 and b is not None
        marker='<sup aria-label="관측분 기준">＊</sup>' if part else ""
        stock=num(b,"개") if b is not None else r["점포 자료"]
        body.append(f'<tr{cls}><td>{r["순위"]}</td><th scope="row">{escape(label)}</th>'
                    f'<td>{num(r["신규 개업 수"],"곳")}</td><td>{escape(stock)}{marker}</td>'
                    f'<td>{percent(r["신규 개업 비율(%)"])}{marker}</td></tr>')
    return ('<div class="ys-table-wrap"><table class="ys-rank"><thead><tr><th>순위</th>'
            f'<th>{dimension}</th><th>신규 개업 수</th><th>기존 점포 수</th><th>신규 개업 비율</th></tr></thead>'
            '<tbody>'+''.join(body)+'</tbody></table></div>')


STYLE="""<style>
[data-testid="stMainBlockContainer"],.main .block-container{max-width:1640px;padding:2.15rem 2rem 3.5rem}
[data-testid="stSidebar"]{background:#f7f7fc;border-right:1px solid #e8e6f0}
[data-testid="stSidebar"] [data-testid="stSidebarUserContent"]{padding-top:1.8rem}
[data-testid="stTabs"] [role="tablist"]{gap:0;border:1px solid #e5e4ed;border-radius:10px;background:white;min-height:53px;overflow-x:auto}
[data-testid="stTabs"] [role="tab"]{flex:1 0 auto;justify-content:center;padding:.7rem .8rem;color:#34364a;font-weight:650}
[data-testid="stTabs"] [role="tab"][aria-selected="true"]{background:#f1efff;color:#5941bc}
[data-testid="stTabs"] [role="tabpanel"]{padding-top:.55rem}
.ys-head,.ys-side{display:flex;align-items:center;gap:13px}
.ys-head{margin:0 0 1rem}.ys-head h1{font-size:clamp(1.35rem,2.3vw,2rem);line-height:1.28;letter-spacing:-.04em;margin:0;padding:0;color:#181829}
.ys-head p,.ys-side p{margin:.24rem 0 0;color:#5e6174;font-size:.92rem}
.ys-emblem{display:grid;place-items:center;color:#6745c2;background:#f0ebff;border-radius:11px;width:48px;height:48px;flex:none}
.ys-side{margin-bottom:1rem;padding-bottom:1rem;border-bottom:1px solid #e6e3ee}
.ys-side b{font-size:1.5rem;color:#201c32}.ys-side p{font-size:.8rem}
.ys-cards{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:.25rem 0 .6rem}
.ys-kpi{border:1px solid #e4e2ed;border-radius:11px;padding:17px 12px;display:flex;gap:11px;align-items:flex-start;min-width:0}
.ys-icon{display:grid;place-items:center;border-radius:9px;padding:6px;flex:none}
.ys-store{background:#fbfaff}.ys-store .ys-icon{color:#6c45cf;background:#efe8ff}
.ys-trend{background:#f7faff}.ys-trend .ys-icon{color:#3569d1;background:#e9f0ff}
.ys-plus{background:#f4fbf7}.ys-plus .ys-icon{color:#188256;background:#dff4e9}
.ys-alert{background:#fff7f8}.ys-alert .ys-icon{color:#c13d58;background:#ffe7ec}
.ys-label{font-weight:650;color:#292739;font-size:.89rem}
.ys-kpi strong{display:block;color:#1d1d2d;font-size:clamp(1.15rem,1.9vw,1.82rem);line-height:1.4;letter-spacing:-.04em;font-variant-numeric:tabular-nums}
.ys-kpi small{font-size:.56em;color:#5a4a52;margin-left:4px;white-space:nowrap}
.ys-kpi-note{font-size:.72rem;color:#66687a;line-height:1.35;margin-top:3px}
.ys-table-wrap{overflow:auto;border:1px solid #e5e2ef;border-radius:9px}
table.ys-rank{width:100%;border-collapse:collapse;font-size:.91rem;font-variant-numeric:tabular-nums}
table.ys-rank :is(td,th){border:0;border-bottom:1px solid #eceaf1;padding:9px 14px;text-align:right;white-space:nowrap}
table.ys-rank thead th{color:#515167;background:#f7f6fb}
table.ys-rank :is(th,td):nth-child(-n+2){text-align:left}
table.ys-rank tbody th{font-weight:600}table.ys-rank .ys-focus :is(th,td){background:#eee8fc;color:#392570;font-weight:700}
.ys-rank sup{color:#6750a1}div[data-testid="stSidebar"] button[kind="primary"]{margin-top:.5rem}
@media(max-width:1100px){.ys-cards{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:640px){[data-testid="stMainBlockContainer"]{padding:1.1rem .85rem}.ys-kpi{padding:.7rem;gap:5px}.ys-kpi .ys-icon{display:none}.ys-head{gap:8px}}
</style>"""
