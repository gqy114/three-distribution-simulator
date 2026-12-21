"""Local teaching service. Start with python -m uvicorn backend.api:app."""

import asyncio
import json
import logging
import os
import re
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from hashlib import sha256
from threading import BoundedSemaphore, Event, RLock
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from .b3 import B3, catalog_b3, encode_b3
from .errors import Invalid, classify, validate_request
from .parameters import PARAMETERS, TEMPLATES, capabilities
from .presets import SIZES, Expanded, PresetRequest, catalog, expand_request
from .presets import VERSION as PRESET_VERSION
from .requests import Batch, Comparison, Interaction, Run
from .service import VERSION, Baselines, calculate, request_key
from .simulation import cancel_event


def allowed_origins():
    configured = os.getenv("TDS_CORS_ORIGINS")
    if configured is None:
        return [
            f"http://{host}:{port}"
            for host in ("localhost", "127.0.0.1")
            for port in (5173, 4173)
        ]
    origins = [x.strip() for x in configured.split(",") if x.strip()]
    for origin in origins:
        if (
            not re.fullmatch(r"https?://[A-Za-z0-9.-]+(?::[0-9]{1,5})?", origin)
            or urlsplit(origin).port == 0
        ):
            raise ValueError("TDS_CORS_ORIGINS 只接受完整的 HTTP(S) 来源")
    return origins


app = FastAPI(title="三次分配教学仿真", version=VERSION)
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins(),
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
pool = ThreadPoolExecutor(max_workers=1)
slot = BoundedSemaphore(1)
cache = Baselines()


def error(status, code, message, field=None):
    return JSONResponse(
        {"error": {"code": code, "message": message, "field": field, "details": {}}},
        status_code=status,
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
    first = exc.errors()[0]
    if request.url.path == "/api/compare/preset":
        loc = first["loc"]
        if len(loc) > 1 and loc[1] in ("preset_id", "preset_version"):
            return error(422, "INVALID_PRESET", "请提供预设编号及版本", loc[1])
    issue = classify(first["loc"], first["type"])
    return error(422, issue.code, issue.message, issue.field)


@app.get("/api/research/presets/b3")
def b3_catalog():
    return catalog_b3()


@app.post("/api/research/compare/b3")
async def b3_compare(req: B3, request: Request):
    return await execute(req, request=request)


def encode(req):
    if isinstance(req, B3):
        return encode_b3(req)
    key = None
    if req.cache and not isinstance(req, (Batch, Interaction)):
        key, raw = cache.response(req)
        if raw is not None:
            return raw
    validate_request(req)
    result = calculate(req, cache)
    if isinstance(req, Expanded):
        key_id, version, checksum = req._identity
        result["metadata"]["preset"] = {
            "preset_id": key_id,
            "preset_version": version,
            "sample_hash": checksum,
            "source": "backend.compare",
        }
    intensity = getattr(getattr(req, "policy", None), "intensity", None)
    if intensity is None:
        intensity = req.baseline.intensity
    if intensity > 2:
        result["metadata"]["intensityWarning"] = (
            f"强度为{intensity:g}倍，超出课堂建议0至2倍，未换算或截断"
        )
    if key is not None:
        result["cache"] = result.pop("cache")

    def dump():
        return json.dumps(
            result, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        ).encode()

    raw = dump()
    if key is not None and result["cache"] != "off":
        # 只替换服务端写入的顶层状态，不再重复序列化整个响应。
        prefix, sep, suffix = raw.rpartition(b'"cache":"miss"')
        cache.remember(key, prefix + b'"cache":"hit"' + suffix if sep else raw)
    return raw


@dataclass
class Flight:
    job: Future
    cancel: Event
    listeners: int = 1


_lock = RLock()
_active = {}
TIMEOUT_SECONDS = 90


def _compute(req, flag):
    token = cancel_event.set(flag)
    try:
        return encode(req)
    finally:
        cancel_event.reset(token)


def _join(req):
    # 共享的只有不可变响应字节。跨事件循环也只允许一个线程访问缓存。
    key = (type(req), sha256(request_key(req).encode()).digest())
    with _lock:
        flight = _active.get(key)
        if flight and not flight.cancel.is_set() and flight.listeners < 4:
            flight.listeners += 1
            return flight
        if not slot.acquire(False):
            return None
        flag = Event()
        try:
            flight = Flight(pool.submit(_compute, req, flag), flag)
        except Exception:
            slot.release()
            raise
        _active[key] = flight

        def done(_):
            with _lock:
                _active.pop(key, None)
                slot.release()

        flight.job.add_done_callback(done)
        return flight


async def _wait_for_result(flight, request):
    future = asyncio.wrap_future(flight.job)
    # 调用方超时或断连不能取消其他等待者的结果，也不能释放仍在运行的名额。
    try:
        while not future.done():
            await asyncio.wait([future], timeout=0.1)
            if (
                not future.done()
                and request is not None
                and await request.is_disconnected()
            ):
                raise ConnectionAbortedError
        return future.result()
    finally:
        if not future.done():
            future.add_done_callback(lambda f: None if f.cancelled() else f.exception())


async def execute(req, download=False, request=None):
    paths = (
        len(req.experiments)
        if isinstance(req, Batch)
        else 4
        if isinstance(req, Interaction)
        else 2
        if isinstance(req, Comparison)
        else 1
    )
    if not isinstance(req, B3) and len(req.households) * max(req.years, 1) * paths > 1_000_000:
        return error(413, "WORK_LIMIT", "请减少实验数、家庭数或年份")
    flight = _join(req)
    if flight is None:
        return error(429, "BUSY", "正在计算其他实验，请稍后重试")
    try:
        raw = await asyncio.wait_for(
            _wait_for_result(flight, request), timeout=TIMEOUT_SECONDS
        )
    except ConnectionAbortedError:
        return error(499, "DISCONNECTED", "请求已断开")
    except TimeoutError:
        return error(504, "TIMEOUT", "计算超时，请缩小实验规模")
    except Invalid as exc:
        return error(422, exc.code, exc.message, exc.field)
    except ArithmeticError:
        logging.getLogger(__name__).exception("calculation failed")
        return error(422, "UNAVAILABLE_RESULT", "结果无法计算，请检查数值范围。")
    except (ValueError, TypeError, KeyError):
        logging.getLogger(__name__).info("invalid experiment", exc_info=True)
        return error(
            422,
            "INVALID_EXPERIMENT",
            "实验配置不兼容，请核对样本编号、模板和政策组合。",
            "request",
        )
    except Exception:
        logging.getLogger(__name__).exception("simulation failed")
        return error(500, "INTERNAL", "计算失败，请联系维护人员")
    finally:
        with _lock:
            flight.listeners -= 1
            if not flight.listeners and not flight.job.done():
                flight.cancel.set()
    headers = {"Cache-Control": "no-store"}
    if download:
        headers["Content-Disposition"] = 'attachment; filename="comparison.json"'
    return Response(raw, media_type="application/json", headers=headers)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "version": VERSION,
        "parameterCapabilities": capabilities(),
        "maxYears": 50,
        "maxHouseholds": 5000,
        "capabilities": [
            "simulate",
            "compare",
            "presets",
            "interaction",
            "experiments",
            "export",
            "tracking",
        ],
    }


@app.post("/api/simulate")
async def single(req: Run, request: Request):
    return await execute(req, request=request)


@app.post("/api/compare")
async def comparison(req: Comparison, request: Request):
    return await execute(req, request=request)


@app.post("/api/experiments")
async def experiments(req: Batch, request: Request):
    return await execute(req, request=request)


@app.post("/api/interaction")
async def interaction(req: Interaction, request: Request):
    return await execute(req, request=request)


@app.post("/api/export")
async def export(req: Comparison, request: Request):
    return await execute(req, download=True, request=request)


@app.get("/api/parameters")
def parameters():
    return {
        "capabilities": capabilities(),
        "parameters": PARAMETERS,
        "templates": TEMPLATES,
        "reset": {"policy": {}, "template": "reset"},
        "examples": [
            {"source": "examples/phase4-test.json", "confirmationStatus": "仅测试"},
            {"source": "examples/phase42-test.json", "confirmationStatus": "TEST_ONLY"},
            {
                "source": "examples/phase421-request.json",
                "confirmationStatus": "TEST_ONLY",
            },
        ],
    }


@app.get("/api/presets")
def presets():
    return catalog()


@app.post("/api/compare/preset")
async def preset_compare(req: PresetRequest, request: Request):
    if req.preset_id not in SIZES:
        return error(422, "UNKNOWN_PRESET", "请选择已有预设", "preset_id")
    if req.preset_version != PRESET_VERSION:
        return error(422, "UNKNOWN_PRESET_VERSION", "请刷新预设版本", "preset_version")
    return await execute(expand_request(req), request=request)
