from datetime import date
from typing import Annotated, Literal
from fastapi import FastAPI, HTTPException, Query
import service

app = FastAPI(title="영식 · 식자재 영업 지원", version="1.0")
Dataset = Literal["seoul","gangnam"]


@app.get("/health")
def health():
    return {"status":"ok"}


@app.get("/options")
def options(dataset: Dataset="seoul"):
    return service.catalog(dataset)


@app.get("/validation")
def validation(dataset: Dataset="seoul"):
    return service.audit(dataset)


@app.get("/analysis")
def analysis(dataset: Dataset="seoul", start: date=date(2026,5,25), end: date=date(2026,11,24),
             gu: str="", dong: str="", sector: Annotated[list[str] | None, Query()]=None):
    try:
        return service.analyze(dataset,start,end,gu,dong,sector or ())
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
