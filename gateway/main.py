import logging
import os
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

LOG = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app):
    async with httpx.AsyncClient(
        base_url=os.environ["CATALOG_URL"],
        timeout=httpx.Timeout(3.0, connect=1.0),
    ) as client:
        app.state.catalog = client
        yield


app = FastAPI(title="Шлюз оборудования", lifespan=lifespan)


async def relay(request, target, *, body=None):
    try:
        options = {"json": body} if body is not None else {}
        response = await request.app.state.catalog.request(
            request.method, target, params=request.query_params, **options,
        )
        if response.status_code == 503:
            LOG.warning("catalog reported unavailable for %s %s", request.method, target)
            raise HTTPException(503, "Каталог временно недоступен. Повторите запрос позже.")
        if response.status_code >= 500 or response.status_code in {301, 302, 307, 308}:
            LOG.warning("catalog returned HTTP %s for %s %s", response.status_code, request.method, target)
            raise HTTPException(502, "Каталог вернул некорректный ответ.")
        data = response.json()
    except httpx.TimeoutException:
        LOG.warning("catalog timeout for %s %s", request.method, target)
        raise HTTPException(503, "Каталог не ответил вовремя. Повторите запрос позже.") from None
    except httpx.RemoteProtocolError:
        LOG.warning("catalog protocol error for %s %s", request.method, target)
        raise HTTPException(502, "Каталог вернул некорректный ответ.") from None
    except httpx.RequestError:
        LOG.warning("catalog connection unavailable for %s %s", request.method, target)
        raise HTTPException(503, "Каталог временно недоступен. Повторите запрос позже.") from None
    except ValueError:
        LOG.warning("catalog returned invalid JSON for %s %s", request.method, target)
        raise HTTPException(502, "Каталог вернул некорректный ответ.") from None
    return response.status_code, data


@app.get("/healthz")
def health():
    return {"status": "ok"}


@app.get("/api/status")
async def status(request: Request):
    try:
        code, data = await relay(request, "/healthz")
        ready = code == 200 and data == {"status": "ok"}
    except HTTPException:
        ready = False
    return JSONResponse(
        status_code=200 if ready else 503,
        content={"gateway": "ok", "catalog": "ok" if ready else "unavailable"},
    )


@app.get("/api/items")
async def items(request: Request):
    code, data = await relay(request, "/items")
    return JSONResponse(status_code=code, content=data)


@app.post("/api/items", status_code=201)
async def create_item(request: Request, body: dict):
    code, data = await relay(request, "/items", body=body)
    return JSONResponse(status_code=code, content=data)


@app.patch("/api/items/{item_id}")
async def change_quantity(request: Request, item_id: int, body: dict):
    code, data = await relay(request, f"/items/{item_id}", body=body)
    return JSONResponse(status_code=code, content=data)
