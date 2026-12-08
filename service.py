"""영식의 저장 자료와 집계 규칙. API는 이 모듈의 결과만 전달한다."""
import csv
import json
from collections import Counter, defaultdict
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

from openpyxl import load_workbook
from classification import HD_NEW_TO_OLD

ROOT = Path(__file__).resolve().parent
DATES = {"seoul": ("2024-11-29", "2026-11-29"), "gangnam": ("1911-05-28", "2026-11-24")}
OUTPUT = {"seoul": ROOT/"output_seoul", "gangnam": ROOT/"data/sample/output"}
SOURCES = {
    "한식음식점": ("쌀", "육류", "채소·김치"),
    "중식음식점": ("밀가루·면", "육류", "식용유"),
    "일식음식점": ("수산물", "쌀"),
    "양식음식점": ("밀가루·면", "유제품", "육류"),
    "분식전문점": ("밀가루·면", "쌀", "채소·김치"),
    "치킨전문점": ("닭고기", "식용유"),
    "패스트푸드점": ("밀가루·면", "육류", "식용유"),
    "호프-간이주점": ("닭고기", "식용유"),
}
SHORT = dict(zip(SOURCES, ["한식","중식","일식","양식","분식","치킨","패스트푸드","호프·간이주점"]))


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


@lru_cache(maxsize=1)
def geography():
    geo = json.loads((ROOT/"data/HangJeongDong_ver20251231.geojson").read_text(encoding="utf-8"))
    areas = {}
    for feature in geo["features"]:
        row = feature["properties"]
        if row["sidonm"] == "서울특별시":
            code = str(row["adm_cd2"])[:8]
            areas[code] = (row["sggnm"], row["adm_nm"].split(maxsplit=2)[-1], HD_NEW_TO_OLD.get(code, code))
    return areas


@lru_cache(maxsize=1)
def stores():
    rows = read_csv(ROOT/"data/raw_stores.csv")
    return {(r["ADSTRD_CD"], r["SVC_INDUTY_CD_NM"]): int(float(r["SIMILR_INDUTY_STOR_CO"]))
            for r in rows if r["STDR_YYQU_CD"]=="20254" and r["SVC_INDUTY_CD_NM"] in SOURCES
            and r["SIMILR_INDUTY_STOR_CO"].strip()}


@lru_cache(maxsize=2)
def restaurants(dataset):
    return read_csv(OUTPUT[dataset]/"joined_restaurants.csv")


def catalog(dataset):
    areas = defaultdict(list)
    for gu, dong, _ in geography().values():
        if dataset=="seoul" or gu=="강남구":
            areas[gu].append(dong)
    lo, hi = DATES[dataset]
    return {"areas": {gu: sorted(areas[gu]) for gu in sorted(areas)}, "sectors": SHORT,
            "min_date": lo, "max_date": hi, "default_start":"2026-05-25", "default_end":"2026-11-24"}


@lru_cache(maxsize=2)
def audit(dataset):
    wb = load_workbook(OUTPUT[dataset]/"건수검증표.xlsx", read_only=True, data_only=False)
    try:
        rows = list(wb.worksheets[0].values)[1:]
        steps = [{"구분":r[0] or "", "단계":str(r[1] or "").lstrip("= "), "건수":str(r[2]),
                  "확인 방법": r[3] or ""} for r in rows]
        missing = dict(list(wb["실패_업종미대응"].values)[1:])
        failures = [{"행정동":dong,"업종":kind,"매장 수":count}
                    for dong,kind,count in list(wb["실패_점포키없음"].values)[1:]]
    finally:
        wb.close()
    by_key = defaultdict(set)
    for gu, dong, old in geography().values():
        if dataset=="seoul" or gu=="강남구":
            by_key[old].add((gu,dong))
    absent = []
    for old, names in sorted(by_key.items()):
        for kind in SOURCES:
            if (old, kind) not in stores():
                absent.append({"자치구": sorted(names)[0][0], "행정동": " / ".join(sorted(d for _,d in names)),
                               "점포 행정동 코드":old, "업종":kind})
    classified = len(restaurants(dataset))
    uncategorized = sum(missing.values())
    excluded_pct = round(100*uncategorized/(classified+uncategorized),1)
    return {"steps":steps, "unmapped":missing, "failed":failures, "missing":absent,
            "possible":len(by_key)*len(SOURCES), "unmapped_count":uncategorized,
            "excluded_pct":excluded_pct, "clean_mapped":classified+uncategorized}


@lru_cache(maxsize=2)
def area_quality(dataset):
    return {r["hd8"]:r for r in read_csv(OUTPUT[dataset]/"area_quality.csv")}


def quality_for(dataset, selected):
    # 미분류 매장에도 같은 지역 기준을 사용한다. 업종·기간을 제한하는 카드는 신규 개업 카드다.
    rows = [row for code,row in area_quality(dataset).items() if code in selected]
    totals = {k:sum(int(r[k]) for r in rows) for k in ("matched","unmapped","missing_store")}
    clean = sum(totals.values())
    return {**totals, "clean":clean,
            "join_pct":round(100*totals["matched"]/clean,1) if clean else None,
            "unmapped_pct":round(100*totals["unmapped"]/clean,1) if clean else None}


def calc_region(selected, sectors, outside_old, count):
    old_codes = {entry[2] for entry in selected}
    keys = [(old,kind) for old in old_codes for kind in sectors]
    data = stores()
    known = [data[key] for key in keys if key in data]
    available, possible = len(known), len(keys)
    if old_codes & outside_old:
        b, status = None, "개편 전 동과 공동 집계"
    elif not available:
        b, status = None, "데이터 없음"
    else:
        b = sum(known)
        status = "전체 확인" if available==possible else "관측분 합계"
    return {"신규 개업 수":count, "기존 점포 수":b,
            "신규 개업 비율(%)":round(count/b*100,1) if b else None, "점포 자료":status,
            "관측 조합":available, "대상 조합":possible, "누락 조합":possible-available}


def analyze(dataset, start, end, gu="", dong="", sectors=(), include_list=True):
    meta = catalog(dataset)
    if not date.fromisoformat(meta["min_date"])<=start<=end<=date.fromisoformat(meta["max_date"]):
        raise ValueError(f"조회 기간은 {meta['min_date']}부터 {meta['max_date']}까지입니다. 시작일과 종료일을 확인해 주세요.")
    if gu and gu not in meta["areas"] or dong and (not gu or dong not in meta["areas"][gu]):
        raise ValueError("선택한 자치구·행정동 조합을 확인해 주세요.")
    if set(sectors)-set(SOURCES):
        raise ValueError("분석 대상 8개 업종에서 선택해 주세요.")
    sectors = tuple(dict.fromkeys(sectors)) or tuple(SOURCES)
    areas = geography()
    peers = {code:v for code,v in areas.items() if (dataset=="seoul" or v[0]=="강남구") and (not gu or gu==v[0])}
    selected = {code:v for code,v in peers.items() if not dong or dong==v[1]}
    dimension = 1 if gu or dataset=="gangnam" else 0
    point_counts = Counter()
    start_s, end_s = start.isoformat(),end.isoformat()
    matches, incomplete = [],0
    for row in restaurants(dataset):
        code = row["adm_cd2"][:8]
        if code not in peers or row["업종"] not in sectors or not start_s<=row["LCPMT_YMD"]<=end_s:
            continue
        if not row["B_유사업종점포수"].strip():
            incomplete+=int(code in selected)
            continue
        point_counts[code] += 1
        if code in selected:
            matches.append(row)
    counts = Counter(r["업종"] for r in matches)
    months = Counter(r["LCPMT_YMD"][:7] for r in matches)
    month = start.replace(day=1)
    history = []
    while month<=end:
        following=(month.replace(day=28)+timedelta(days=4)).replace(day=1)
        history.append({"월":month.strftime("%Y-%m"), "신규 개업 수":months[month.strftime("%Y-%m")],
                        "기간":"일부" if start>month or end<following-timedelta(days=1) else "전체"})
        month=following
    uses = defaultdict(list)
    for kind in sectors:
        if counts[kind]:
            for food in SOURCES[kind]:
                uses[food].append((SHORT[kind],counts[kind]))
    foods = sorted(({"식재료":k, "점수":sum(n for _,n in v), "계산 근거":" + ".join(f"{k2} {n}" for k2,n in v)}
                    for k,v in uses.items()),key=lambda r:(-r["점수"],r["식재료"]))
    def rank_groups(level):
        groups = defaultdict(list)
        for code, (district, neighborhood, _) in peers.items():
            label = district if level=="district" else (neighborhood if gu or dataset=="gangnam" else f"{district} {neighborhood}")
            groups[label].append(code)
        ranked = []
        for label,codes in groups.items():
            values = [peers[c] for c in codes]
            region_codes = set(codes)
            outside_group = {v[2] for c,v in areas.items() if c not in region_codes}
            total = sum(point_counts[c] for c in codes)
            ranked.append({"지역":label, **calc_region(values,sectors,outside_group,total)})
        ranked.sort(key=lambda r:(-r["신규 개업 수"],-(r["기존 점포 수"] if r["기존 점포 수"] is not None else -1),r["지역"]))
        for i,row in enumerate(ranked,1):
            row["순위"]=i
        return ranked

    dong_ranking=rank_groups("dong")
    ranking=dong_ranking if dimension==1 else rank_groups("district")
    outside={v[2] for c,v in areas.items() if c not in selected}
    result = {"summary":calc_region(selected.values(),sectors,outside,len(matches)), "incomplete":incomplete,
              "sectors":[{"업종":SHORT[k], "신규 개업 수":counts[k]} for k in sectors],
              "monthly":history, "ranking":[r for r in ranking if not dong or r["지역"]==dong],
              "peer_ranking":ranking, "dong_ranking":dong_ranking, "quality":quality_for(dataset,selected), "foods":foods[:5]}
    if include_list:
        matches.sort(key=lambda r:(r["LCPMT_YMD"],r["MNG_NO"]),reverse=True)
        result["restaurants"]=[{"상호명":r["BPLC_NM"],"업종":SHORT[r["업종"]],"인허가일":r["LCPMT_YMD"],
            "자치구":r["자치구"],"행정동":selected[r["adm_cd2"][:8]][1],
            "주소":r["ROAD_NM_ADDR"] or r["LOTNO_ADDR"]} for r in matches]
    return result
