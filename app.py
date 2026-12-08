from datetime import date
import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

import pandas as pd
import streamlit as st

from presentation import STYLE, calendar_period, cards, icon, num, percent, rank_table

st.set_page_config(page_title="영식 | B2B 식자재 영업 타겟 분석",page_icon="🍽️",layout="wide")
BASE=os.getenv("YOUNGSIK_API_URL","http://127.0.0.1:8000").rstrip("/")
ALL="전체"
DATASETS={"서울 전체":"seoul","강남구 검산 샘플":"gangnam"}
st.markdown(STYLE,unsafe_allow_html=True)


@st.cache_data(ttl=90,show_spinner=False)
def fetch(url):
    with urlopen(url,timeout=20) as response:
        return json.load(response)


def request(path, **params):
    try:
        return fetch(BASE+path+"?"+urlencode(params,doseq=True))
    except HTTPError as exc:
        st.error(str(json.load(exc).get("detail","조회 조건을 확인해 주세요.")))
    except (OSError,URLError):
        st.error("조회 API에 연결할 수 없습니다. 프로젝트 폴더의 실행 파일(Windows: run_windows.cmd / macOS: run_macos.command)로 다시 열어 주세요.")
    st.stop()


def table(rows):
    if rows:
        st.dataframe(pd.DataFrame(rows),hide_index=True,use_container_width=True)
    else:
        st.caption("표시할 항목이 없습니다.")


def chart(rows,category,kind):
    order=[r[category] for r in rows]
    x={"field":category,"type":"ordinal","sort":order,"axis":{"title":None,"labelAngle":0,"labelOverlap":True}}
    y={"field":"신규 개업 수","type":"quantitative","title":None,
       "axis":{"tickMinStep":1,"tickCount":5}, "scale":{"zero":True,"nice":True}}
    tools=[{"field":category,"type":"nominal"},{"field":"신규 개업 수","type":"quantitative"}]
    if kind=="line":
        tools.append({"field":"기간","type":"nominal"})
        layers=[{"mark":{"type":"area","color":"#4b79de","opacity":0.11}},
                {"mark":{"type":"line","strokeWidth":3,"color":"#3468ca","point":{"filled":True,"size":50}}}]
    else:
        layers=[{"mark":{"type":"bar","size":32,"color":"#7657ce","cornerRadiusTopLeft":3,"cornerRadiusTopRight":3}},
                {"mark":{"type":"text","dy":-8,"fontSize":12,"fontWeight":600,"color":"#45336e"},
                 "encoding":{"text":{"field":"신규 개업 수","type":"quantitative","format":",d"}}}]
    spec={"height":185,"padding":{"top":15,"left":0,"right":8,"bottom":0},"encoding":{"x":x,"y":y,"tooltip":tools},
          "layer":layers,"config":{"view":{"stroke":None},"axis":{"gridColor":"#eeedf4","domain":False}}}
    st.vega_lite_chart(pd.DataFrame(rows),spec,use_container_width=True)


def reset_gu():
    st.session_state["draft_dong"]=ALL


def reset_dataset():
    st.session_state["draft_gu"]=ALL if st.session_state["draft_source"]=="서울 전체" else "강남구"
    reset_gu()
    st.session_state["draft_kinds"]=[]
    st.session_state["preset"]="최근 6개월"
    st.session_state.pop("custom_dates",None)


def apply_region(level,value):
    # 현재 보고 있는 분석의 다른 조건까지 복원해 탐색 도중 미적용 초안이 섞이지 않게 한다.
    state=st.session_state
    active=dict(state["applied"])
    active["gu"]=value if level=="자치구" else active["gu"]
    active["dong"]="" if level=="자치구" else value
    state["applied"]=active
    state["draft_source"]=next(k for k,v in DATASETS.items() if v==active["dataset"])
    state["draft_gu"]=active["gu"] or ALL
    state["draft_dong"]=active["dong"] or ALL
    state["draft_kinds"]=list(active["sector"])
    state["preset"]=state["applied_preset"]
    if state["preset"]=="직접 선택":
        state["custom_dates"]=(date.fromisoformat(active["start"]),date.fromisoformat(active["end"]))


def pretty_rank(rows,dimension):
    result=[]
    for r in rows:
        result.append({"순위":r["순위"], dimension:r["지역"], "신규 개업 수":num(r["신규 개업 수"],"곳"),
                       "기존 점포 수":num(r["기존 점포 수"],"개") if r["기존 점포 수"] is not None else r["점포 자료"],
                       "신규 개업 비율":percent(r["신규 개업 비율(%)"]),
                       "점포 자료":r["점포 자료"],"관측 / 대상 조합":f"{r['관측 조합']} / {r['대상 조합']}"})
    return result


initial={"dataset":"seoul","start":"2026-05-25","end":"2026-11-24","gu":"","dong":"","sector":[]}
st.session_state.setdefault("applied",initial)
st.session_state.setdefault("applied_preset","최근 6개월")

with st.sidebar:
    st.markdown('<div class="ys-side"><span class="ys-emblem">'+icon("store")+
                '</span><div><b>영식</b><p>B2B 식자재 영업 지원</p></div></div>',unsafe_allow_html=True)
    st.subheader("분석 조건")
    draft_source=st.selectbox("분석 자료",list(DATASETS),key="draft_source",on_change=reset_dataset)
    draft_ds=DATASETS[draft_source]
    options=request("/options",dataset=draft_ds)
    gus=([ALL] if draft_ds=="seoul" else [])+list(options["areas"])
    draft_gu=st.selectbox("자치구",gus,key="draft_gu",on_change=reset_gu)
    draft_dong=st.selectbox("행정동",[ALL]+options["areas"].get(draft_gu,[]),key="draft_dong",disabled=draft_gu==ALL)
    draft_sectors=st.multiselect("업종",list(options["sectors"]),format_func=options["sectors"].get,
                                 placeholder="전체 업종",key="draft_kinds")
    preset=st.radio("개업일 기간",["최근 6개월","최근 1개월","최근 3개월","직접 선택"],key="preset")
    anchor=date.fromisoformat(options["default_end"])
    if preset=="직접 선택":
        period=st.date_input("인허가일 시작·종료",(date.fromisoformat(options["default_start"]),anchor),
                             min_value=date.fromisoformat(options["min_date"]),max_value=date.fromisoformat(options["max_date"]),
                             key="custom_dates",format="YYYY-MM-DD")
    else:
        period=calendar_period(anchor,{"최근 1개월":1,"최근 3개월":3,"최근 6개월":6}[preset])
    valid=isinstance(period,(list,tuple)) and len(period)==2 and period[0]<=period[1]
    draft=None
    if valid:
        draft={"dataset":draft_ds,"gu":"" if draft_gu==ALL else draft_gu,"dong":"" if draft_dong==ALL else draft_dong,
               "sector":list(draft_sectors),"start":period[0].isoformat(),"end":period[1].isoformat()}
        st.caption(f"{period[0]:%Y.%m.%d} – {period[1]:%Y.%m.%d}")
    else:
        st.caption("시작일과 종료일을 모두 선택해 주세요.")
    if st.button("분석 실행",type="primary",icon=":material/search:",use_container_width=True,disabled=not valid):
        st.session_state["applied"]=draft
        st.session_state["applied_preset"]=preset
    if draft!=st.session_state["applied"]:
        st.caption("변경한 조건은 ‘분석 실행’을 누르면 반영됩니다.")
    with st.expander("데이터 안내",expanded=True):
        st.write("분석 기준일　2026.11.24")
        st.caption("인허가일은 일반음식점 인허가 API, 기존 점포 수는 서울시 점포-행정동 API의 2025년 4분기 자료입니다.")

active=st.session_state["applied"]
dataset=active["dataset"]
source=next(k for k,v in DATASETS.items() if v==dataset)
meta=options if draft_ds==dataset else request("/options",dataset=dataset)
gu_filter,dong_filter=active["gu"],active["dong"]
dimension="행정동" if gu_filter or dataset=="gangnam" else "자치구"
scope=" · ".join(x for x in [gu_filter or "서울 전체",dong_filter,
                            ", ".join(meta["sectors"][k] for k in active["sector"]) or "전체 업종"] if x)
with st.spinner("분석 자료를 읽고 있습니다."):
    result=request("/analysis",**active)
    audit=request("/validation",dataset=dataset)
summary=result["summary"]
context=f"{scope}　|　{active['start']} – {active['end']}"
st.markdown('<div class="ys-head"><span class="ys-emblem">'+icon("store")+
            '</span><div><h1>영식 | B2B 식자재 영업 타겟 분석</h1>'+
            '<p>신규 개업 음식점 데이터를 기반으로 우선 방문할 지역과 제안할 식재료를 확인합니다.</p></div></div>',
            unsafe_allow_html=True)
overview,priority,targets,ingredients,checks=st.tabs([
    ":material/home: 영업 대시보드",":material/bar_chart: 상권별 우선순위",":material/assignment: 신규 음식점 탐색",
    ":material/shopping_cart: 식재료 추천",":material/database: 데이터 검증"])

with overview:
    st.header("영업 대시보드")
    st.caption(context)
    st.markdown(cards(result["quality"],summary["신규 개업 수"]),unsafe_allow_html=True)
    left,right=st.columns(2)
    with left:
        with st.container(border=True):
            st.subheader("업종별 신규 개업 현황")
            chart(sorted(result["sectors"],key=lambda r:-r["신규 개업 수"]),"업종","bar")
    with right:
        with st.container(border=True):
            st.subheader("월별 신규 개업 추이")
            chart(result["monthly"],"월","line")
    if not summary["신규 개업 수"]:
        st.info("해당 조건의 신규 개업 음식점이 없습니다.")
    if any(r["기간"]=="일부" for r in result["monthly"]):
        st.caption("월별 추이의 첫 달과 마지막 달은 선택한 기간 안의 날짜만 집계합니다.")
    with st.container(border=True):
        st.subheader("행정동 영업 우선순위")
        rank_scope=gu_filter or "서울 전체"
        st.caption(f"{rank_scope} · 선택 업종·기간 기준 상위 5개 동")
        top=result["dong_ranking"][:5]
        st.markdown(rank_table(top,"행정동",dong_filter),unsafe_allow_html=True)
        if dong_filter:
            selected_row=result["ranking"][0]
            st.caption(f"선택 지역 순위 · {dong_filter} · {rank_scope} {len(result['dong_ranking'])}개 동 중 {selected_row['순위']}위")
        if any(r["누락 조합"] and r["기존 점포 수"] is not None for r in top):
            st.caption("＊ 점포 자료가 있는 조합만 합산한 값과 그 비율입니다.")
    with st.expander("선택 범위의 기존 점포 수와 비율",expanded=True):
        b,status=summary["기존 점포 수"],summary["점포 자료"]
        b_text=num(b,"개") if b is not None else status
        st.write(f"기존 점포 {b_text}　·　신규 개업 비율 {percent(summary['신규 개업 비율(%)'])}")
        st.caption(f"2025년 4분기 | {status} | {summary['대상 조합']:,}개 조합 중 {summary['관측 조합']:,}개 관측. "
                   "부분 집계의 비율은 같은 관측 조합의 신규 개업 수 ÷ 기존 점포 수입니다.")

with priority:
    st.header("상권별 우선순위")
    st.caption(context)
    st.markdown(f"**{gu_filter or '서울 전체'} {dimension} 순위**")
    st.caption("신규 개업 수가 많은 순이며, 동률이면 확인된 기존 점포 수가 많은 지역을 먼저 표시합니다.")
    table(pretty_rank(result["peer_ranking"],dimension))
    st.caption("‘관측분 합계’ 행은 자료가 있는 조합만 합산했습니다. 비율의 분자와 분모에는 같은 조합을 사용합니다.")
    choice=st.selectbox(f"상세 조회할 {dimension}",[r["지역"] for r in result["peer_ranking"]],
                        key=f"detail_{dataset}_{gu_filter}")
    st.button("이 지역 분석",on_click=apply_region,args=(dimension,choice))

with targets:
    st.header("신규 음식점 탐색")
    st.caption(context)
    st.subheader(f"방문 후보 {summary['신규 개업 수']:,}곳")
    if result["restaurants"]:
        table(result["restaurants"])
        df=pd.DataFrame(result["restaurants"])
        for field in df.columns:
            df[field]=df[field].map(lambda v:"'"+v if isinstance(v,str) and v.startswith(("=","+","-","@","\t","\r")) else v)
        st.download_button("방문 목록 CSV 저장",df.to_csv(index=False).encode("utf-8-sig"),
                           f"영식_{gu_filter or '서울'}_{active['start']}_{active['end']}.csv","text/csv")
    else:
        st.info("해당 조건의 신규 개업 음식점이 없습니다.")
    if result["incomplete"]:
        st.caption(f"이 조건에서 점포 자료와 연결되지 않은 음식점 {result['incomplete']}곳은 방문 목록에서 제외했습니다.")

with ingredients:
    st.header("식재료 추천")
    st.caption(context)
    st.write("업종별 신규 개업 수를 바탕으로 제안할 식재료를 최대 5개까지 표시합니다.")
    table(result["foods"])
    st.caption("점수는 팀의 업종·식재료 대응표에서 해당 품목을 제안할 수 있는 매장 수입니다. 한 매장이 여러 품목에 기여합니다.")

with checks:
    st.subheader(f"{source} 데이터 검증")
    st.caption("아래 수집·검증 건수는 선택한 분석 자료 전체 기준입니다. 영업 화면의 지역·업종·기간 필터와 집계 범위가 다릅니다.")
    st.write("인허가 수집일은 "+("2026년 11월 29일(최근 24개월 원본 수집일시 기준)" if dataset=="seoul" else "2026년 11월 24일(강남구 전체 이력)")+
             "이며, 기존 점포 수는 2025년 4분기의 유사 업종 점포 수입니다. 인허가일과 실제 개점일에는 차이가 있을 수 있습니다.")
    st.markdown("[행정안전부 일반음식점 인허가](https://www.data.go.kr/data/15154916/openapi.do) · "
                "[서울시 점포-행정동](https://data.seoul.go.kr/dataList/OA-22172/S/1/datasetView.do) · "
                "[행정동 경계 2025.12.31](https://github.com/vuski/admdongkor)")
    table(audit["steps"])
    st.subheader("업종 미분류")
    st.write(f"정제 후 {audit['clean_mapped']:,}곳 중 {audit['unmapped_count']:,}곳({audit['excluded_pct']:.1f}%)이 대상 8개 업종에 대응하지 않았습니다.")
    table([{"인허가 업태":k,"제외 매장 수":v} for k,v in audit["unmapped"].items()])
    st.subheader("점포 데이터가 없는 조합")
    st.write(f"점포 기준 행정동·업종 {audit['possible']:,}개 조합 중 {len(audit['missing'])}개에 원표의 행이 없습니다. "
             f"이로 인해 {len(audit['failed'])}개 조합에서 음식점 {sum(r['매장 수'] for r in audit['failed'])}곳이 결합되지 않았습니다.")
    with st.expander("누락된 행정동·업종 목록"):
        table(audit["missing"])
    with st.expander("실제 결합 실패 매장 수"):
        table(audit["failed"])
    st.caption("서로 다른 시점의 행정동 코드 5개는 팀 대응표로 보정했습니다. 분동 전 점포 자료를 공유하는 동은 단일 동 분모를 표시하지 않습니다.")
