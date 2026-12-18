"""Local teaching service. Start with python -m uvicorn backend.api:app."""

import asyncio
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from .parameters import PARAMETERS, TEMPLATES
from .requests import Batch, Comparison, Interaction, Run
from .service import VERSION, Baselines, calculate

app = FastAPI(title="三次分配教学仿真", version=VERSION)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
pool = ThreadPoolExecutor(max_workers=1)
slot = BoundedSemaphore(1)
cache = Baselines()


def error(status, code, message):
    return JSONResponse(
        {"error": {"code": code, "message": message}}, status_code=status
    )


@app.middleware("http")
async def limit(request: Request, call_next):
    if request.method == "POST":
        length = request.headers.get("content-length", "")
        if (
            not length.isascii()
            or not length.isdigit()
            or len(length) > 8
            or int(length) > 4_194_304
            or "transfer-encoding" in request.headers
        ):
            return error(413, "SIZE_LIMIT", "请提供长度明确且不超过 4 MiB 的请求")
        if (
            request.headers.get("content-type", "").split(";")[0].strip()
            != "application/json"
        ):
            return error(415, "JSON_REQUIRED", "请使用 application/json")
    return await call_next(request)


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    field = ".".join(map(str, exc.errors()[0]["loc"][:4]))[:100]
    return error(
        422, "INVALID_INPUT", f"请检查字段 {field} 是否完整、类型和范围是否正确"
    )


def encode(req):
    result = calculate(req, cache)
    return json.dumps(
        result, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode()


async def execute(req, download=False):
    paths = (
        len(req.experiments)
        if isinstance(req, Batch)
        else 4
        if isinstance(req, Interaction)
        else 2
        if isinstance(req, Comparison)
        else 1
    )
    if len(req.households) * max(req.years, 1) * paths > 1_000_000:
        return error(413, "WORK_LIMIT", "请减少实验数、家庭数或年份")
    if not slot.acquire(False):
        return error(429, "BUSY", "正在计算其他实验，请稍后重试")
    job = pool.submit(encode, req)
    job.add_done_callback(lambda _: slot.release())
    try:
        raw = await asyncio.wait_for(asyncio.wrap_future(job), timeout=90)
    except TimeoutError:
        return error(504, "TIMEOUT", "计算超时，请缩小实验规模")
    except (ValueError, TypeError, KeyError, ArithmeticError):
        return error(422, "INVALID_MODEL", "请检查家庭、税档、政策年份、分组或账户配置")
    except Exception:
        logging.getLogger(__name__).exception("simulation failed")
        return error(500, "INTERNAL", "计算失败，请联系维护人员")
    headers = {"Cache-Control": "no-store"}
    if download:
        headers["Content-Disposition"] = 'attachment; filename="comparison.json"'
    return Response(raw, media_type="application/json", headers=headers)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "version": VERSION,
        "maxYears": 50,
        "maxHouseholds": 5000,
        "capabilities": [
            "simulate",
            "compare",
            "interaction",
            "experiments",
            "export",
            "tracking",
        ],
    }


@app.post("/api/simulate")
async def single(req: Run):
    return await execute(req)


@app.post("/api/compare")
async def comparison(req: Comparison):
    return await execute(req)


@app.post("/api/experiments")
async def experiments(req: Batch):
    return await execute(req)


@app.post("/api/interaction")
async def interaction(req: Interaction):
    return await execute(req)


@app.post("/api/export")
async def export(req: Comparison):
    return await execute(req, download=True)


@app.get("/api/parameters")
def parameters():
    return {
        "parameters": PARAMETERS,
        "templates": TEMPLATES,
        "reset": {"policy": {}, "template": "reset"},
        "examples": [
            {"source": "examples/phase4-test.json", "confirmationStatus": "仅测试"}
        ],
    }
