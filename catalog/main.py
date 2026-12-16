import logging
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI, HTTPException, Path, Query, Request
from fastapi.responses import JSONResponse
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

LOG = logging.getLogger("uvicorn.error")
MAX_INTEGER = 2_147_483_647


def connect():
    return psycopg.connect(connect_timeout=2, row_factory=dict_row)


@asynccontextmanager
async def lifespan(app):
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS items (
                id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                name varchar(120) NOT NULL,
                quantity integer NOT NULL CHECK (quantity >= 0)
            )
        """)
    yield


app = FastAPI(title="Каталог оборудования", lifespan=lifespan)


class QuantityInput(BaseModel):
    quantity: int = Field(ge=0, le=MAX_INTEGER, strict=True)


class NewItem(QuantityInput):
    name: str = Field(min_length=1, max_length=120, pattern=r"\S")


@app.exception_handler(psycopg.OperationalError)
async def unavailable(request: Request, error: psycopg.OperationalError):
    LOG.warning("database unavailable for %s", request.url.path)
    return JSONResponse(status_code=503, content={"detail": "Хранилище каталога временно недоступно."})


@app.get("/healthz")
def health():
    with connect() as db:
        db.execute("SELECT 1 FROM items LIMIT 1")
    return {"status": "ok"}


@app.get("/items")
def items(min_quantity: int = Query(0, ge=0, le=MAX_INTEGER)):
    with connect() as db:
        return db.execute(
            "SELECT id, name, quantity FROM items WHERE quantity >= %s ORDER BY id",
            (min_quantity,),
        ).fetchall()


@app.post("/items", status_code=201)
def create_item(item: NewItem):
    with connect() as db:
        return db.execute(
            "INSERT INTO items (name, quantity) VALUES (%s, %s) RETURNING id, name, quantity",
            (item.name.strip(), item.quantity),
        ).fetchone()


@app.patch("/items/{item_id}")
def change_quantity(item: QuantityInput, item_id: int = Path(ge=1, le=MAX_INTEGER)):
    with connect() as db:
        row = db.execute(
            "UPDATE items SET quantity = %s WHERE id = %s RETURNING id, name, quantity",
            (item.quantity, item_id),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "Позиция оборудования не найдена.")
        return row
