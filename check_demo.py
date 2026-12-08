"""실제 API의 시연 수치와 예외 처리를 확인. python check_demo.py"""
import json
from pathlib import Path
import subprocess
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen
from launch import free_port, wait_for
from presentation import calendar_period
from datetime import date


def main():
    port=free_port()
    base=f"http://127.0.0.1:{port}"
    server=subprocess.Popen([sys.executable,"-m","uvicorn","api:app","--port",str(port),"--host","127.0.0.1",
                             "--log-level","error"],cwd=Path(__file__).resolve().parent)
    def get(path,**params):
        with urlopen(base+path+"?"+urlencode(params,doseq=True),timeout=20) as resp:
            return json.load(resp)
    try:
        wait_for(base+"/health",server)
        cases=[
            ({},3457),({"gu":"마포구"},263),({"gu":"마포구","dong":"서교동"},71),
            ({"gu":"마포구","dong":"서교동","sector":"일식음식점"},10),
            ({"dataset":"gangnam","gu":"강남구","dong":"역삼1동"},58),
            ({"dataset":"gangnam","gu":"강남구","dong":"역삼1동","sector":"한식음식점"},34),
        ]
        for params,n in cases:
            r=get("/analysis",**params)
            assert r["summary"]["신규 개업 수"]==len(r["restaurants"])==n,params
            assert sum(m["신규 개업 수"] for m in r["monthly"])==sum(y["신규 개업 수"] for y in r["sectors"])==n
            assert sum(k["신규 개업 수"] for k in r["ranking"])==n
            dates=[x["인허가일"] for x in r["restaurants"]]
            assert dates==sorted(dates,reverse=True)
            if n==3457: assert r["ranking"][0]["지역"]=="마포구"
            if n==34: assert (r["summary"]["기존 점포 수"],r["summary"]["신규 개업 비율(%)"])==(1187,2.9)
            if n==58:
                assert r["summary"]["기존 점포 수"]==2373 and r["foods"][0]["점수"]==49
            if n==10:
                assert r["summary"]["기존 점포 수"]==230 and {v["식재료"] for v in r["foods"]}=={"수산물","쌀"}
            print("OK",params,n)
        for name,total,absent,miss,pct in [("seoul",3400,49,11,30.8),("gangnam",176,6,4,20.0)]:
            a=get("/validation",dataset=name)
            assert a["possible"]==total and len(a["missing"])==absent and a["excluded_pct"]==pct
            assert sum(x["매장 수"] for x in a["failed"])==miss
        assert len(get("/options")["areas"])==25
        empty=get("/analysis",dataset="gangnam",gu="강남구",dong="개포1동",sector="일식음식점")
        assert not empty["restaurants"] and empty["summary"]["기존 점포 수"] is None
        split=get("/analysis",gu="동대문구",dong="용두동",sector="한식음식점")
        assert split["summary"]["기존 점포 수"] is None
        seoul=get("/analysis")
        summary=seoul["summary"]
        assert (summary["기존 점포 수"],summary["신규 개업 비율(%)"],summary["관측 조합"],summary["누락 조합"])==(120473,2.9,3351,49)
        assert len(seoul["peer_ranking"])==25 and sum(r["기존 점포 수"] for r in seoul["peer_ranking"])==120473
        assert sum(r["점포 자료"]=="관측분 합계" for r in seoul["peer_ranking"])==18
        assert sum(r["신규 개업 수"] for r in seoul["dong_ranking"])==3457 and len(seoul["dong_ranking"])==427
        assert seoul["quality"]=={"matched":13402,"missing_store":11,"unmapped":5962,"clean":19375,"join_pct":69.2,"unmapped_pct":30.8}
        sample=get("/analysis",dataset="gangnam",gu="강남구")
        assert sample["quality"]=={"matched":9679,"missing_store":4,"unmapped":2417,"clean":12100,"join_pct":80.0,"unmapped_pct":20.0}
        assert sample["summary"]["관측 조합"]==170
        filtered=get("/analysis",dataset="gangnam",gu="강남구",sector="한식음식점",start="2026-10-25")
        assert filtered["quality"]==sample["quality"]
        selected=get("/analysis",gu="마포구",dong="서교동",sector="일식음식점")
        assert selected["quality"]["clean"]==453 and len(selected["peer_ranking"])==16
        assert {r["지역"] for r in selected["peer_ranking"]}==set(get("/options")["areas"]["마포구"])
        assert empty["summary"]["점포 자료"]=="데이터 없음" and empty["summary"]["신규 개업 비율(%)"] is None
        assert split["summary"]["점포 자료"]=="개편 전 동과 공동 집계"
        zero=get("/analysis",gu="양천구",dong="신월1동",sector="양식음식점")["summary"]
        assert zero["기존 점포 수"]==0 and zero["점포 자료"]=="전체 확인" and zero["신규 개업 비율(%)"] is None
        for months,start in [(1,"2026-10-25"),(3,"2026-08-25"),(6,"2026-05-25")]:
            assert calendar_period(date(2026,11,24),months)==(date.fromisoformat(start),date(2026,11,24))
        print("OK · 관측분 합계, 지역별 네 카드, 비교 순위, 기간 선택")
        for query in [dict(start="2026-11-25",end="2026-11-24"),dict(end="2027-01-01"),
                      dict(gu="마포구",dong="역삼1동"),dict(sector="없는업종")]:
            try:
                get("/analysis",**query)
            except HTTPError as e:
                assert e.code==422
            else:
                raise AssertionError(query)
        print("OK · 검증표, 누락·공동 집계·빈 결과·잘못된 필터")
    finally:
        server.terminate()
        server.wait(timeout=10)


if __name__=="__main__":
    main()
