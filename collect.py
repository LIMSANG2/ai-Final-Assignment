# -*- coding: utf-8 -*-
"""
1단계: API로 데이터 수집
  - 행정안전부_식품_일반음식점 조회서비스 (공공데이터포털) → data/raw_restaurants.csv
  - 서울시 상권분석서비스(점포-행정동) (서울 열린데이터광장)  → data/raw_stores.csv
  - 수집 로그(API 전체건수 vs 받은 건수) → data/collect_log_restaurants.csv, data/collect_log_stores.csv

사용법
  python collect.py --probe            # 응답 구조 확인용 (각 API 1페이지만 받아서 출력)
  python collect.py --only restaurants            # 최근 24개월 인허가 매장만 (서울 25개 구, 처음 수집)
  python collect.py --only restaurants --update   # 지난 수집 이후 바뀐 매장만 받아 합치기 (매일)
  python collect.py --only restaurants --full     # (예전) 폐업 포함 전체 이력
  python collect.py                    # 전체 수집
  python collect.py --only restaurants # 음식점만
  python collect.py --only stores      # 점포만
  python collect.py --refresh          # 이미 받은 구도 처음부터 다시
  python collect.py --only restaurants --gu 강남구   # 자치구 하나만 (교차 실행용 샘플)

음식점은 100건(1페이지)마다 중간 저장돼서, 끊기거나 컴퓨터를 꺼도 같은 명령을 다시 실행하면 이어서 받음.

인증키는 .env 또는 환경변수 DATA_GO_KR_KEY / SEOUL_KEY 로 넣으세요.
인증키를 채팅·깃허브에 올리지 마세요.
"""
import os, sys, json, time, argparse, csv
import xml.etree.ElementTree as ET
import requests
from dotenv import load_dotenv

load_dotenv()

DATA_GO_KR_KEY = os.environ.get("DATA_GO_KR_KEY", "")   # 공공데이터포털 '일반 인증키(Decoding)'
SEOUL_KEY      = os.environ.get("SEOUL_KEY", "")        # 서울 열린데이터광장 인증키

# 공공데이터포털 API (확인됨: https://apis.data.go.kr/1741000/general_restaurants/info)
RESTAURANT_URL = "https://apis.data.go.kr/1741000/general_restaurants/info"
NUM_ROWS = 100           # 이 API는 한 번에 최대 100건만 돌려줌 (실제 응답으로 확인)
SLEEP = 0.1              # 호출 간격(초)
MAX_TRIES = 8            # 서버 시간초과(504) 대비 재시도 횟수
EMPTY_RETRY = 3          # 중간에 빈 페이지가 오면 다시 요청할 횟수

# 서울시 개방자치단체코드 (받은 파일에서 확인한 25개 구)
SEOUL_GU = {
 "3000000":"종로구","3010000":"중구","3020000":"용산구","3030000":"성동구","3040000":"광진구",
 "3050000":"동대문구","3060000":"중랑구","3070000":"성북구","3080000":"강북구","3090000":"도봉구",
 "3100000":"노원구","3110000":"은평구","3120000":"서대문구","3130000":"마포구","3140000":"양천구",
 "3150000":"강서구","3160000":"구로구","3170000":"금천구","3180000":"영등포구","3190000":"동작구",
 "3200000":"관악구","3210000":"서초구","3220000":"강남구","3230000":"송파구","3240000":"강동구"}

# 서울 열린데이터광장 OpenAPI
#  ※ 서비스명은 데이터셋 페이지(OA-22172)의 'Open API' 탭에서 꼭 확인 후 바꾸세요. (아래 값은 미확인)
SEOUL_SERVICE = "VwsmAdstrdStorW"
SEOUL_QUARTER = "20254"  # 받을 기준 분기 (빈 문자열이면 전체)

os.makedirs("data", exist_ok=True)
REFRESH = False
TARGET_GU = dict(SEOUL_GU)   # --gu 로 좁힘


# ---------- 응답 파싱 (JSON/XML 모두 대응) ----------
def _find_records(obj):
    """응답 안에서 '딕셔너리들의 리스트'를 찾아 레코드로 돌려준다."""
    if isinstance(obj, list):
        if obj and all(isinstance(x, dict) for x in obj):
            return obj
        for x in obj:
            r = _find_records(x)
            if r is not None:
                return r
    elif isinstance(obj, dict):
        for k in ("items", "item", "row", "data", "body", "response"):
            if k in obj:
                r = _find_records(obj[k])
                if r is not None:
                    return r
                if isinstance(obj[k], dict) and k in ("item", "row"):
                    return [obj[k]]
        for v in obj.values():
            r = _find_records(v)
            if r is not None:
                return r
    return None

def _find_total(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.lower() in ("totalcount", "list_total_count", "total_count"):
                try: return int(v)
                except: pass
        for v in obj.values():
            t = _find_total(v)
            if t is not None: return t
    elif isinstance(obj, list):
        for v in obj:
            t = _find_total(v)
            if t is not None: return t
    return None

def _xml_to_obj(el):
    kids = list(el)
    if not kids:
        return (el.text or "").strip()
    d = {}
    for c in kids:
        v = _xml_to_obj(c)
        if c.tag in d:
            if not isinstance(d[c.tag], list): d[c.tag] = [d[c.tag]]
            d[c.tag].append(v)
        else:
            d[c.tag] = v
    return d

def parse(text):
    t = text.strip()
    if t.startswith("{") or t.startswith("["):
        obj = json.loads(t)
    else:
        root = ET.fromstring(t)
        obj = {root.tag: _xml_to_obj(root)}
        # item 이 1개일 때 dict 로만 오는 경우 처리
    recs = _find_records(obj) or []
    return obj, recs, _find_total(obj)

_CALLS = [0]

def get(url, params=None, tries=MAX_TRIES):
    for i in range(1, tries + 1):
        _CALLS[0] += 1
        try:
            r = requests.get(url, params=params, timeout=90,
                             headers={"Accept": "application/json"})
            if r.status_code == 200:
                return r.text
            msg = f"HTTP {r.status_code}"
            if 400 <= r.status_code < 500 and r.status_code != 429:
                raise RuntimeError(f"{msg}: {r.text[:300]}")
        except requests.RequestException as e:
            msg = type(e).__name__
        if i == tries:
            break
        wait = min(60, 3 * 2 ** (i - 1))
        print(f"  재시도 {i}/{tries - 1} ({msg}), {wait}초 후 다시 요청")
        time.sleep(wait)
    raise RuntimeError(f"요청 실패({tries}번 시도): 같은 명령을 다시 실행하면 이어서 받아요.")


# ---------- 1) 일반음식점 ----------
def restaurant_page(code, page, rows, extra=None):
    params = {"serviceKey": DATA_GO_KR_KEY, "pageNo": page, "numOfRows": rows,
              "returnType": "json", "cond[OPN_ATMY_GRP_CD::EQ]": code, **(extra or {})}
    return get(RESTAURANT_URL, params)

def collect_restaurants(probe=False):
    if not DATA_GO_KR_KEY:
        sys.exit("DATA_GO_KR_KEY 가 비어 있습니다.")
    if probe:
        text = restaurant_page("3000000", 1, 3)
        open("data/probe_restaurants.txt", "w", encoding="utf-8").write(text)
        obj, recs, total = parse(text)
        print("[음식점] 응답 앞부분:\n", text[:1500])
        print(f"\n[음식점] 레코드 {len(recs)}건, totalCount={total}")
        if recs: print("[음식점] 컬럼:", list(recs[0].keys()))
        return
    os.makedirs("data/restaurants_by_gu", exist_ok=True)
    log = []
    for code, gu in TARGET_GU.items():
        path = f"data/restaurants_by_gu/{code}.csv"
        part = path + ".partial.jsonl"      # 페이지 단위 중간 저장
        logp = path + ".log.json"
        if os.path.exists(path) and not REFRESH:
            done = _read_csv_rows(path)
            lg = json.load(open(logp, encoding="utf-8")) if os.path.exists(logp) else {}
            tot = lg.get("API_전체건수")
            if tot and len(done) < int(tot) and len(done) % NUM_ROWS == 0:
                # 덜 받은 채 저장된 구 → 중간 저장분으로 바꿔서 이어받기
                with open(part, "w", encoding="utf-8") as f:
                    f.write(json.dumps({"page": len(done) // NUM_ROWS, "total": int(tot), "items": done},
                                       ensure_ascii=False) + "\n")
                print(f"  {gu}: {len(done)}/{tot}건만 받은 상태 → 이어받기")
            else:
                print(f"  {gu}: 이미 받음 ({len(done)}건) → 건너뜀 (다시 받으려면 --refresh)")
                log.append(_load_gu_log(code, gu, len(done)))
                continue
        rows, page, got, total = [], 1, 0, None
        if os.path.exists(part) and not REFRESH:
            for line in open(part, encoding="utf-8"):
                p = json.loads(line)
                rows.extend(p["items"]); page = p["page"] + 1; total = p["total"]
            got = len(rows)
            print(f"  {gu}: 중간 저장분 {got}건 이어받기 ({page}페이지부터)")
        elif os.path.exists(part):
            os.remove(part)
        while total is None or got < total:
            for k in range(EMPTY_RETRY + 1):
                text = restaurant_page(code, page, NUM_ROWS)
                obj, recs, t = parse(text)
                total = t if t is not None else total
                if recs or (total is not None and got >= total):
                    break
                # 전체 건수에 못 미쳤는데 빈 페이지 → 서버 오류로 보고 다시 요청
                dbg = f"data/debug_empty_{code}_p{page}.txt"
                open(dbg, "w", encoding="utf-8").write(text)
                if k < EMPTY_RETRY:
                    print(f"  {page}페이지가 빈 응답 (누적 {got}/{total}) → 20초 후 다시 요청 (응답 내용: {dbg})")
                    time.sleep(20)
            if not recs:
                if total is not None and got < total:
                    raise RuntimeError(f"{page}페이지가 계속 빈 응답이에요 ({got}/{total}). 응답 내용은 {dbg} 에 저장했어요. "
                                       "나중에 같은 명령을 다시 실행하면 이 페이지부터 이어서 받아요.")
                break
            recs = [{k: (v if not isinstance(v, (dict, list)) else json.dumps(v, ensure_ascii=False))
                     for k, v in r.items()} | {"_수집_자치단체코드": code} for r in recs]
            rows.extend(recs); got += len(recs)
            with open(part, "a", encoding="utf-8") as f:
                f.write(json.dumps({"page": page, "total": total, "items": recs}, ensure_ascii=False) + "\n")
            if page % 20 == 0 or (total is not None and got >= total):
                print(f"  {gu} {page}페이지: 누적 {got}/{total}")
            page += 1
            time.sleep(SLEEP)
        fields = []
        for r in rows:
            for k in r:
                if k not in fields: fields.append(k)
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)
        entry = {"데이터": "일반음식점", "구분": gu, "코드": code, "API_전체건수": total, "받은_건수": got,
                 "일치": (total == got) if total is not None else "totalCount 없음"}
        json.dump(entry, open(logp, "w", encoding="utf-8"), ensure_ascii=False)
        if os.path.exists(part): os.remove(part)
        log.append(entry)
    # 구별 파일 합치기
    out, fields = [], []
    for code in TARGET_GU:
        for r in _read_csv_rows(f"data/restaurants_by_gu/{code}.csv"):
            out.append(r)
            for k in r:
                if k not in fields: fields.append(k)
    with open("data/raw_restaurants.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(out)
    _write_log("restaurants", log)
    print(f"[음식점] 저장 완료: {len(out)}건 → data/raw_restaurants.csv")



# ---------- 1-2) 신규 개업 수집 (최근 N개월) + 매일 업데이트 ----------
# 확인한 사실 (probe_filters2.py, 종로구):
#  - 날짜 조건은 YYYYMMDD(붙여 쓰기)로 넣어야 맞게 걸림. 2024-11-28 형식은 잘못 걸림.
#  - cond[LCPMT_YMD::GTE]   : 인허가일자 이후만 (799건 받아서 이른 날짜 0건 확인)
#  - cond[DAT_UPDT_PNT::GTE]: 그 날 이후 바뀐 행만 (I=새로 등록, U=변경·폐업 처리)
RECENT_DIR = "data/recent"

def _yyyymmdd(d): return d.strftime("%Y%m%d")

def _window_start(months):
    import datetime as dt
    t = dt.date.today()
    y, m = t.year, t.month - months
    while m <= 0: y, m = y - 1, m + 12
    import calendar
    return dt.date(y, m, min(t.day, calendar.monthrange(y, m)[1]))

def _fetch_pages(code, gu, extra, part=None):
    """조건에 맞는 페이지를 끝까지 받는다. part 파일이 있으면 이어받기."""
    rows, page, got, total = [], 1, 0, None
    if part and os.path.exists(part) and not REFRESH:
        for line in open(part, encoding="utf-8"):
            p = json.loads(line); rows.extend(p["items"]); page = p["page"] + 1; total = p["total"]
        got = len(rows)
        print(f"  {gu}: 중간 저장분 {got}건 이어받기 ({page}페이지부터)")
    elif part and os.path.exists(part):
        os.remove(part)
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    while total is None or got < total:
        for k in range(EMPTY_RETRY + 1):
            text = restaurant_page(code, page, NUM_ROWS, extra)
            obj, recs, t = parse(text)
            total = t if t is not None else total
            if recs or (total is not None and got >= total):
                break
            dbg = f"data/debug_empty_{code}_p{page}.txt"
            open(dbg, "w", encoding="utf-8").write(text)
            if k < EMPTY_RETRY:
                print(f"  {page}페이지가 빈 응답 (누적 {got}/{total}) → 20초 후 다시 요청")
                time.sleep(20)
        if not recs:
            if total is not None and got < total:
                raise RuntimeError(f"{gu} {page}페이지가 계속 빈 응답이에요 ({got}/{total}). 같은 명령을 다시 실행하면 이어서 받아요.")
            break
        recs = [{k: (v if not isinstance(v, (dict, list)) else json.dumps(v, ensure_ascii=False))
                 for k, v in r.items()} | {"_수집_자치단체코드": code, "_수집일시": now} for r in recs]
        rows.extend(recs); got += len(recs)
        if part:
            with open(part, "a", encoding="utf-8") as f:
                f.write(json.dumps({"page": page, "total": total, "items": recs}, ensure_ascii=False) + "\n")
        if page % 20 == 0 or (total is not None and got >= total):
            print(f"  {gu} {page}페이지: 누적 {got}/{total}")
        page += 1
        time.sleep(SLEEP)
    return rows, total

def _write_rows(path, rows):
    fields = []
    for r in rows:
        for k in r:
            if k not in fields: fields.append(k)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)

def collect_recent(months=24, update=False):
    """최근 months개월 인허가 매장만 수집. update=True 면 지난 수집 이후 바뀐 것만 받아 합친다."""
    if not DATA_GO_KR_KEY:
        sys.exit("DATA_GO_KR_KEY 가 비어 있습니다.")
    os.makedirs(RECENT_DIR, exist_ok=True)
    start = _window_start(months); start_s = _yyyymmdd(start)
    today_s = time.strftime("%Y%m%d")
    print(f"신규 개업 기준: 인허가일자 {start} 이후 (최근 {months}개월) · {'업데이트' if update else '처음 수집'}")
    log = []
    t0 = time.time(); calls0 = _CALLS[0]
    for code, gu in TARGET_GU.items():
        path = f"{RECENT_DIR}/{code}.csv"; part = path + ".partial.jsonl"; statep = path + ".state.json"
        state = json.load(open(statep, encoding="utf-8")) if os.path.exists(statep) else None
        if update:
            if not state or not os.path.exists(path):
                print(f"  {gu}: 처음 수집 기록이 없어 건너뜀 (먼저 --recent 로 받기)"); continue
            since = state["last_run"]
            changed, total = _fetch_pages(code, gu, {"cond[LCPMT_YMD::GTE]": start_s, "cond[DAT_UPDT_PNT::GTE]": since})
            old = {r["MNG_NO"]: r for r in _read_csv_rows(path)}
            n_new = sum(1 for r in changed if r["MNG_NO"] not in old)
            n_chg = len(changed) - n_new
            n_closed = sum(1 for r in changed if "폐업" in str(r.get("SALS_STTS_NM", "")))
            for r in changed: old[r["MNG_NO"]] = r
            kept = [r for r in old.values() if str(r.get("LCPMT_YMD", "")).replace("-", "") >= start_s]
            n_out = len(old) - len(kept)
            _write_rows(path, kept)
            state.update({"last_run": today_s, "start": start_s, "rows": len(kept)})
            json.dump(state, open(statep, "w", encoding="utf-8"), ensure_ascii=False)
            print(f"  {gu}: 바뀐 {len(changed)}건 (새 매장 {n_new}, 변경 {n_chg}, 그중 폐업 {n_closed}), 기간 지나 뺀 {n_out}건 → {len(kept)}건")
            log.append({"데이터": "일반음식점(업데이트)", "구분": gu, "코드": code, "API_전체건수": total, "받은_건수": len(changed),
                        "일치": total == len(changed) if total is not None else "totalCount 없음"})
        else:
            if os.path.exists(path) and state and state.get("start") == start_s and not REFRESH:
                print(f"  {gu}: 이미 받음 ({state.get('rows')}건) → 건너뜀"); 
                log.append({"데이터": "일반음식점(신규)", "구분": gu, "코드": code, "API_전체건수": state.get("total"),
                            "받은_건수": state.get("rows"), "일치": state.get("total") == state.get("rows")})
                continue
            rows, total = _fetch_pages(code, gu, {"cond[LCPMT_YMD::GTE]": start_s}, part)
            _write_rows(path, rows)
            json.dump({"start": start_s, "last_run": today_s, "total": total, "rows": len(rows)},
                      open(statep, "w", encoding="utf-8"), ensure_ascii=False)
            if os.path.exists(part): os.remove(part)
            log.append({"데이터": "일반음식점(신규)", "구분": gu, "코드": code, "API_전체건수": total, "받은_건수": len(rows),
                        "일치": total == len(rows) if total is not None else "totalCount 없음"})
    out = []
    for code in TARGET_GU:
        p = f"{RECENT_DIR}/{code}.csv"
        if os.path.exists(p): out += _read_csv_rows(p)
    _write_rows("data/raw_restaurants.csv", out)
    _write_log("restaurants", log)
    mins = (time.time() - t0) / 60
    print(f"[음식점] 저장 완료: {len(out)}건 → data/raw_restaurants.csv · API 호출 {_CALLS[0]-calls0}번 · {mins:.1f}분")


# ---------- 2) 점포-행정동 ----------
def seoul_page(start, end):
    url = f"http://openapi.seoul.go.kr:8088/{SEOUL_KEY}/json/{SEOUL_SERVICE}/{start}/{end}/"
    if SEOUL_QUARTER: url += f"{SEOUL_QUARTER}/"
    return get(url)

def collect_stores(probe=False):
    if not SEOUL_KEY:
        sys.exit("SEOUL_KEY 가 비어 있습니다.")
    if probe:
        text = seoul_page(1, 3)
        open("data/probe_stores.txt", "w", encoding="utf-8").write(text)
        obj, recs, total = parse(text)
        print("[점포] 응답 앞부분:\n", text[:1500])
        print(f"\n[점포] 레코드 {len(recs)}건, list_total_count={total}")
        if recs: print("[점포] 컬럼:", list(recs[0].keys()))
        return
    out, fields, start, total = [], [], 1, None
    while True:
        obj, recs, t = parse(seoul_page(start, start + 999))
        total = t if t is not None else total
        if not recs: break
        for r in recs:
            out.append(r)
            for k in r:
                if k not in fields: fields.append(k)
        print(f"  {start}~{start+999}: {len(recs)}건 (누적 {len(out)}/{total})")
        if total is not None and len(out) >= total: break
        start += 1000
        time.sleep(SLEEP)
    with open("data/raw_stores.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(out)
    _write_log("stores", [{"데이터": "점포-행정동", "구분": SEOUL_QUARTER or "전체", "코드": SEOUL_SERVICE,
                  "API_전체건수": total, "받은_건수": len(out), "일치": total == len(out)}])
    print(f"[점포] 저장 완료: {len(out)}건 → data/raw_stores.csv")


def _read_csv_rows(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

def _load_gu_log(code, gu, n):
    p = f"data/restaurants_by_gu/{code}.csv.log.json"
    if os.path.exists(p):
        return json.load(open(p, encoding="utf-8"))
    return {"데이터": "일반음식점", "구분": gu, "코드": code, "API_전체건수": None, "받은_건수": n, "일치": "로그 없음"}

def _write_log(name, rows):
    with open(f"data/collect_log_{name}.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["데이터", "구분", "코드", "API_전체건수", "받은_건수", "일치"])
        w.writeheader(); w.writerows(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--only", choices=["restaurants", "stores"])
    ap.add_argument("--refresh", action="store_true", help="이미 받은 구도 다시 받기")
    ap.add_argument("--gu", help="자치구 하나만 받기 (예: 강남구)")
    ap.add_argument("--full", action="store_true", help="(예전 방식) 폐업 포함 전체 이력 수집")
    ap.add_argument("--update", action="store_true", help="지난 수집 이후 바뀐 매장만 받아 합치기 (매일 실행용)")
    ap.add_argument("--months", type=int, default=24, help="신규 개업 기준 기간(개월), 기본 24")
    a = ap.parse_args()
    REFRESH = a.refresh
    if a.gu:
        TARGET_GU = {k: v for k, v in SEOUL_GU.items() if a.gu in (k, v)}
        if not TARGET_GU:
            sys.exit(f"--gu 값을 찾을 수 없습니다: {a.gu} (예: 강남구 또는 3220000)")
        print("대상 자치구:", ", ".join(TARGET_GU.values()))
    if a.only in (None, "restaurants"):
        if a.probe or a.full: collect_restaurants(a.probe)
        else: collect_recent(a.months, a.update)
    if a.only in (None, "stores"): collect_stores(a.probe)
