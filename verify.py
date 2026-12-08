# -*- coding: utf-8 -*-
"""
2단계: 정리 → 결합 → 건수 검증표 만들기

사용법 (API로 받은 파일 기준, 기본값)
  python verify.py

다른 파일로 돌려 보기 (예: 다운로드 받은 파일과 비교)
  python verify.py --restaurants 식품_일반음식점_서울특별시.csv --stores "서울시 상권분석서비스(점포-행정동)_2025년.csv" --out output_file

결과
  <out>/건수검증표.md        ← 제출용 표 (마크다운)
  <out>/건수검증표.xlsx      ← 같은 내용 + 실패 목록 시트
  <out>/joined_restaurants.csv ← 결합 결과 (음식점 1곳 = 1행)
"""
import os, sys, json, argparse, urllib.request
import pandas as pd
import geopandas as gpd

# ---------------- 설정 ----------------
BOUNDARY_VER = "ver20251231"
BOUNDARY_URL = f"https://raw.githubusercontent.com/vuski/admdongkor/master/{BOUNDARY_VER}/HangJeongDong_{BOUNDARY_VER}.geojson"
BOUNDARY_FILE = f"data/HangJeongDong_{BOUNDARY_VER}.geojson"
CRS_IN = 5174            # 인허가 좌표계 (공공데이터포털 안내: Bessel 중부원점 TM, EPSG:5174)
NEAREST_MAX_M = 300      # 경계 밖 매장을 가장 가까운 행정동에 붙일 때 허용 거리(m)
STORE_QUARTER = 20254    # 점포 데이터 기준 분기

# 컬럼 이름 후보 (API 응답 컬럼이 다르면 맨 앞에 실제 이름을 추가하세요)
COLS = {
    "id":     ["관리번호", "MNG_NO", "mngNo"],
    "name":   ["사업장명", "BPLC_NM", "bplcNm"],
    "status": ["영업상태명", "SALS_STTS_NM", "trdStateNm"],
    "date":   ["인허가일자", "LCPMT_YMD", "apvPermYmd"],
    "biz":    ["업태구분명", "BZSTAT_SE_NM", "uptaeNm"],
    "x":      ["좌표정보(X)", "좌표정보X", "CRD_INFO_X", "x"],
    "y":      ["좌표정보(Y)", "좌표정보Y", "CRD_INFO_Y", "y"],
    "jibun":  ["지번주소", "LOTNO_ADDR", "siteWhlAddr"],
    "road":   ["도로명주소", "ROAD_NM_ADDR", "rdnWhlAddr"],
    "gu":     ["OPN_ATMY_GRP_CD", "개방자치단체코드", "_수집_자치단체코드"],
}
GU_CODE = {"종로구":"3000000","중구":"3010000","용산구":"3020000","성동구":"3030000","광진구":"3040000",
 "동대문구":"3050000","중랑구":"3060000","성북구":"3070000","강북구":"3080000","도봉구":"3090000",
 "노원구":"3100000","은평구":"3110000","서대문구":"3120000","마포구":"3130000","양천구":"3140000",
 "강서구":"3150000","구로구":"3160000","금천구":"3170000","영등포구":"3180000","동작구":"3190000",
 "관악구":"3200000","서초구":"3210000","강남구":"3220000","송파구":"3230000","강동구":"3240000"}
STORE_COLS = {
    "q":    ["기준_년분기_코드", "STDR_YYQU_CD"],
    "hd":   ["행정동_코드", "ADSTRD_CD"],
    "hdnm": ["행정동_코드_명", "ADSTRD_CD_NM"],
    "svc":  ["서비스_업종_코드_명", "SVC_INDUTY_CD_NM"],
    "sim":  ["유사_업종_점포_수", "SIMILR_INDUTY_STOR_CO"],
}

from classification import BIZ_MAP, HD_NEW_TO_OLD, TARGET

# ---------------- 도우미 ----------------
def read_any(path):
    for enc in ("utf-8-sig", "cp949"):
        try:
            return pd.read_csv(path, encoding=enc, dtype=str, low_memory=False)
        except UnicodeDecodeError:
            continue
    sys.exit(f"파일을 읽을 수 없습니다: {path}")

def pick(df, cands, what, required=True):
    for c in cands:
        if c in df.columns:
            return c
    if required:
        sys.exit(f"[{what}] 컬럼을 못 찾았습니다. 후보 {cands}\n실제 컬럼: {list(df.columns)}\n→ verify.py 위쪽 COLS 에 실제 이름을 추가하세요.")
    return None


def _boundary():
    if not os.path.exists(BOUNDARY_FILE):
        print("행정동 경계 파일 내려받는 중...")
        urllib.request.urlretrieve(BOUNDARY_URL, BOUNDARY_FILE)
    return BOUNDARY_FILE


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--restaurants", default="data/raw_restaurants.csv")
    ap.add_argument("--stores", default="data/raw_stores.csv")
    ap.add_argument("--out", default="output")
    ap.add_argument("--gu", help="자치구 하나로 검증 (예: 강남구). 점포 데이터와 행정동 경계도 그 구로 좁힘")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True); os.makedirs("data", exist_ok=True)

    rows, fails = [], {}
    def add(section, step, n, note=""):
        rows.append({"구분": section, "단계": step, "건수": n, "확인 방법 / 비고": note})

    # ===== 정리 ① 일반음식점 =====
    d = read_any(a.restaurants)
    c = {k: pick(d, v, k, k not in ("jibun", "road", "gu")) for k, v in COLS.items()}
    n0 = len(d)
    _dt = d[c["date"]].astype(str).str.replace("-", "")
    d0_min, d0_max = _dt[_dt.str.len() == 8].min(), _dt[_dt.str.len() == 8].max()
    d0_col = (d["_수집일시"].min() + " ~ " + d["_수집일시"].max()) if "_수집일시" in d.columns else "기록 없음"
    add("정리 ① 일반음식점 (1행=음식점 1곳)", "원본 행", n0, os.path.basename(a.restaurants) + f" (인허가일자 {d0_min}~{d0_max})")

    if a.gu:
        if a.gu not in GU_CODE: sys.exit(f"--gu 값 확인: {a.gu}")
        if not c["gu"]: sys.exit("자치단체코드 컬럼이 없어 --gu 로 거를 수 없습니다.")
        og = d[c["gu"]].astype(str).str.strip() != GU_CODE[a.gu]
        add("", f"− 다른 자치구 (≠{a.gu})", int(og.sum()), f"{c['gu']} = {GU_CODE[a.gu]} 만 남김")
        d = d[~og].copy()

    st = d[c["status"]].fillna("")
    closed = st.str.contains("폐업")
    active = st.str.contains("영업") & ~closed
    other = ~closed & ~active
    add("", "− 폐업", int(closed.sum()), f"{c['status']}에 '폐업' 포함")
    add("", "− 기타 상태(휴업 등)", int(other.sum()),
        "상태값 목록: " + ", ".join(f"{k} {v:,}" for k, v in st.value_counts().items()))
    d = d[active].copy()

    dup = d.duplicated(c["id"], keep="first")
    add("", "− 중복 행", int(dup.sum()), f"{c['id']} 기준 중복 개수를 세어 확인")
    fails["중복_관리번호"] = d[d[c["id"]].isin(d.loc[dup, c["id"]])]
    d = d[~dup].copy()

    d["_x"] = pd.to_numeric(d[c["x"]].str.strip(), errors="coerce")
    d["_y"] = pd.to_numeric(d[c["y"]].str.strip(), errors="coerce")
    noxy = d["_x"].isna() | d["_y"].isna()
    add("", "− 좌표 결측", int(noxy.sum()), "좌표 X 또는 Y가 빈 값/숫자 아님")
    fails["좌표결측"] = d[noxy]
    d = d[~noxy].copy()
    n_clean = len(d)
    add("", "정리 후 행", n_clean,
        "검산: " + f"{n0:,} − " + " − ".join(f"{r['건수']:,}" for r in rows[1:]) + f" = {n_clean:,}")

    # ===== 정리 ② 점포-행정동 =====
    s = read_any(a.stores)
    sc = {k: pick(s, v, "점포:" + k) for k, v in STORE_COLS.items()}
    m0 = len(s)
    add("정리 ② 점포-행정동 (1행=분기×행정동×업종)", "원본 행", m0, os.path.basename(a.stores))
    s[sc["q"]] = s[sc["q"]].astype(str)
    other_q = s[sc["q"]] != str(STORE_QUARTER)
    add("", f"− 다른 분기 (≠{STORE_QUARTER})", int(other_q.sum()))
    s = s[~other_q]
    other_svc = ~s[sc["svc"]].isin(TARGET)
    add("", "− 대상 외 업종", int(other_svc.sum()), "대상: " + ", ".join(TARGET))
    s = s[~other_svc]
    if a.gu:
        gb = gpd.read_file(_boundary())
        gb = gb[(gb["sidonm"] == "서울특별시") & (gb["sggnm"] == a.gu)]
        if gb.empty: sys.exit(f"--gu 자치구를 경계 파일에서 못 찾았습니다: {a.gu}")
        codes = set(gb["adm_cd2"].astype(str).str[:8])
        codes |= {HD_NEW_TO_OLD[c] for c in codes if c in HD_NEW_TO_OLD}
        other_gu = ~s[sc["hd"]].astype(str).isin(codes)
        add("", f"− 다른 자치구 (≠{a.gu})", int(other_gu.sum()), "행정동 경계 파일 기준")
        s = s[~other_gu]
    sdup = s.duplicated([sc["hd"], sc["svc"]])
    add("", "− 중복 행", int(sdup.sum()), "행정동+업종 중복 개수를 세어 확인")
    s = s[~sdup]
    snull = s[[sc["hd"], sc["svc"], sc["sim"]]].isna().any(axis=1)
    add("", "− 결측 행", int(snull.sum()), "행정동·업종·유사업종점포수 중 빈 칸")
    s = s[~snull].copy()
    add("", "정리 후 행", len(s), f"관측된 행정동·업종 조합 {len(s):,}개")

    # ===== 결합 ① 음식점 → 행정동 (좌표) =====
    g = gpd.read_file(_boundary())
    g = g[g["sidonm"] == "서울특별시"]
    if a.gu: g = g[g["sggnm"] == a.gu]
    g = g.to_crs(CRS_IN)[["adm_cd2", "adm_nm", "sggnm", "geometry"]]
    pts = gpd.GeoDataFrame(d, geometry=gpd.points_from_xy(d["_x"], d["_y"]), crs=CRS_IN)
    j = gpd.sjoin(pts, g, how="left", predicate="within").drop(columns="index_right")
    j = j[~j.index.duplicated(keep="first")]
    miss = j["adm_cd2"].isna()
    add("결합 ① 음식점 → 행정동 (좌표가 경계 안에 있는지)", "전체 = 성공 + 실패",
        f"{len(j):,} = {int((~miss).sum()):,} + {int(miss.sum()):,}",
        f"실패 = {(a.gu or '서울')} 행정동 경계 밖 좌표 (목록: 실패_경계밖 시트)")
    fails["실패_경계밖"] = j[miss]

    # 보완: 가장 가까운 행정동
    if miss.any():
        near = gpd.sjoin_nearest(pts.loc[j.index[miss]], g, how="left", max_distance=NEAREST_MAX_M,
                                 distance_col="거리_m").drop(columns="index_right")
        near = near[~near.index.duplicated(keep="first")]
        fixed = near["adm_cd2"].notna()
        for col in ("adm_cd2", "adm_nm", "sggnm"):
            j.loc[near.index[fixed], col] = near.loc[fixed, col]
        fails["실패_경계밖"] = fails["실패_경계밖"].assign(
            보완_행정동=near["adm_nm"], 보완_거리_m=near["거리_m"].round(1))
        add("", f"보완 후 (가장 가까운 행정동, {NEAREST_MAX_M}m 이내)",
            f"{len(j):,} = {int(j['adm_cd2'].notna().sum()):,} + {int(j['adm_cd2'].isna().sum()):,}")

    # 주소 자치구와 교차 확인
    jj = j[j["adm_cd2"].notna()]
    addr = (jj[c["jibun"]] if c["jibun"] else jj[c["road"]]).fillna(jj[c["road"]] if c["road"] else "")
    same = (addr.str.split().str[1] == jj["sggnm"]).mean() * 100
    add("", "참고: 주소 자치구 = 경계 자치구", f"{same:.2f}%", "매칭이 맞는지 교차 확인")
    j = j[j["adm_cd2"].notna()].copy()

    # ===== 결합 ② 업태 → 업종 =====
    j["업종"] = j[c["biz"]].map(BIZ_MAP)
    nb = j["업종"].isna()
    add("결합 ② 업태 → 업종 (대응표)", "전체 = 성공 + 실패", f"{len(j):,} = {int((~nb).sum()):,} + {int(nb.sum()):,}",
        "실패 = 대응표에 없는 업태 (목록: 실패_업종미대응 시트)")
    fails["실패_업종미대응"] = j.loc[nb, c["biz"]].fillna("(빈값)").value_counts().rename_axis("업태").reset_index(name="건수")

    # ===== 결합 ③ 행정동 코드 → 점포 데이터 =====
    j["hd8"] = j["adm_cd2"].astype(str).str[:8]
    store_hd = set(s[sc["hd"]].astype(str))
    ok3 = j["hd8"].isin(store_hd)
    add("결합 ③ 행정동 코드 → 점포 데이터", "전체 = 성공 + 실패", f"{len(j):,} = {int(ok3.sum()):,} + {int((~ok3).sum()):,}",
        "실패 행정동: " + ", ".join(f"{k} {v:,}" for k, v in j.loc[~ok3, "adm_nm"].value_counts().items()))
    fails["실패_행정동코드"] = j.loc[~ok3, "adm_nm"].value_counts().rename_axis("행정동").reset_index(name="건수")
    j["hd_store"] = j["hd8"].map(lambda x: HD_NEW_TO_OLD.get(x, x))
    ok3b = j["hd_store"].isin(store_hd)
    add("", "보완 후 (개편 행정동 코드 대응)", f"{len(j):,} = {int(ok3b.sum()):,} + {int((~ok3b).sum()):,}",
        "신설·용두→용신, 개포3→일원2, 상일제1·2→상일 (추론, 확인 필요)")

    # ===== 결합 ④ (행정동, 업종) 키 → 점포 수 =====
    key = s.set_index([s[sc["hd"]].astype(str), sc["svc"]])[sc["sim"]]
    t = j[j["업종"].notna()].copy()
    t["B_유사업종점포수"] = [key.get((h, u)) for h, u in zip(t["hd_store"], t["업종"])]
    ok4 = t["B_유사업종점포수"].notna()
    add("결합 ④ (행정동, 업종) → 점포 수 B", "전체 = 성공 + 실패", f"{len(t):,} = {int(ok4.sum()):,} + {int((~ok4).sum()):,}",
        "실패 = 점포 데이터에 해당 행정동·업종 행이 없음")
    fails["실패_점포키없음"] = t.loc[~ok4].groupby(["adm_nm", "업종"]).size().reset_index(name="건수")

    # 지역 카드의 전 기간·전체 업종 공통 분모. 행정동 경계에 배정된 정제 매장이 대상이다.
    flags = pd.DataFrame({"hd8":j["hd8"], "unmapped":j["업종"].isna(),
                          "matched":j.index.isin(t.index[ok4]),
                          "missing_store":j.index.isin(t.index[~ok4])})
    flags.groupby("hd8")[["matched","unmapped","missing_store"]].sum().to_csv(
        f"{a.out}/area_quality.csv", encoding="utf-8-sig")

    # ===== 저장 =====
    tab = pd.DataFrame(rows)
    keep = [c[k] for k in ("id", "name", "status", "date", "biz") if c[k]] + [x for x in (c["jibun"], c["road"]) if x]
    keep += [x for x in ("DAT_UPDT_PNT", "LAST_MDFCN_PNT", "DAT_UPDT_SE", "_수집일시") if x in t.columns]
    t[keep + ["sggnm", "adm_cd2", "adm_nm", "hd_store", "업종", "B_유사업종점포수", "_x", "_y"]].rename(columns={"sggnm": "자치구", "_x": "X_EPSG5174", "_y": "Y_EPSG5174"}).to_csv(
        f"{a.out}/joined_restaurants.csv", index=False, encoding="utf-8-sig")

    md = ["# 건수 검증표", "",
          f"- 음식점 원본: `{a.restaurants}`", f"- 점포 원본: `{a.stores}`",
          f"- 행정동 경계: vuski/admdongkor {BOUNDARY_VER}", f"- 범위: {a.gu or '서울 전체'}",
          f"- 음식점 인허가일자 범위: {d0_min} ~ {d0_max} · 수집일시: {d0_col}", "",
          "| 구분 | 단계 | 건수 | 확인 방법 / 비고 |", "|---|---|---|---|"]
    for r in rows:
        n = f"{r['건수']:,}" if isinstance(r["건수"], (int,)) else r["건수"]
        md.append(f"| {r['구분']} | {r['단계']} | {n} | {r['확인 방법 / 비고']} |")
    fb = fails["실패_경계밖"]
    if len(fb):
        md += ["", "## 결합 ① 실패 목록 (경계 밖)", "", "| 사업장명 | 주소 | 보완 행정동 | 거리(m) |", "|---|---|---|---|"]
        for _, r in fb.iterrows():
            ad = r.get(c["jibun"]) if c["jibun"] else r.get(c["road"])
            md.append(f"| {r[c['name']]} | {ad} | {r.get('보완_행정동','')} | {r.get('보완_거리_m','')} |")
    open(f"{a.out}/건수검증표.md", "w", encoding="utf-8").write("\n".join(md))

    with pd.ExcelWriter(f"{a.out}/건수검증표.xlsx") as xw:
        tab.to_excel(xw, sheet_name="건수검증표", index=False)
        for name, df in fails.items():
            df = df.drop(columns=[x for x in ("geometry", "_x", "_y") if x in df.columns], errors="ignore")
            df.head(100000).to_excel(xw, sheet_name=name[:31], index=False)
    print("\n".join(md[:len(rows) + 7]))
    print(f"\n저장: {a.out}/건수검증표.md, {a.out}/건수검증표.xlsx, {a.out}/joined_restaurants.csv")


if __name__ == "__main__":
    main()
