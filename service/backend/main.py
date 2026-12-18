import asyncio
import json
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from service.backend.config import RequestSettings, settings
from service.backend.goe_service import ModelConnectionError, ModelNotConfigured, TruthTraceService
from service.backend.job_store import JobStore
from service.backend.settings_store import MODEL_TEST_SECONDS, SettingsStore


class ConfiguredRequest(BaseModel):
    settings: RequestSettings | None = None


class IntentRequest(ConfiguredRequest):
    input: str = Field(min_length=1)


class VerifyRequest(ConfiguredRequest):
    claim: str = Field(min_length=1)
    claim_id: str | None = None
    background: bool = False


class DiscussionRequest(ConfiguredRequest):
    job_ids: list[str] = Field(min_length=1)
    mode: Literal["follow_up", "initial_summary"] = "follow_up"
    message: str = ""
    history: list[dict[str, str]] = Field(default_factory=list)
    response_language: str = "en"


@asynccontextmanager
async def lifespan(app):
    app.state.settings_store = SettingsStore(settings)
    app.state.verifier = TruthTraceService(search_skills=getattr(app.state, "search_skills", ()))
    app.state.jobs = JobStore(settings.job_workers, settings.jobs_file)
    try:
        yield
    finally:
        app.state.jobs.close()


app = FastAPI(title="TruthTrace", version=settings.version, lifespan=lifespan)


@app.exception_handler(ModelNotConfigured)
async def model_configuration_error(_request, error):
    return JSONResponse(status_code=503, content={"detail": str(error)})


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/settings")
def settings_defaults(request: Request):
    return request.app.state.settings_store.current.public_defaults()


@app.post("/api/settings/test-model")
def test_model(overrides: RequestSettings, request: Request):
    try:
        request.app.state.settings_store.test_model(overrides, request.app.state.verifier.test_model_connection)
    except ModelConnectionError as error:
        raise HTTPException(502, str(error)) from error
    except (ValueError, ModelNotConfigured) as error:
        raise HTTPException(422, str(error)) from error
    return {"status": "ok", "expires_in": MODEL_TEST_SECONDS}


@app.post("/api/settings")
def save_settings(overrides: RequestSettings, request: Request):
    try:
        return request.app.state.settings_store.save(overrides).public_defaults()
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


def configured_verifier(request: Request, overrides: RequestSettings | None):
    try:
        configuration = request.app.state.settings_store.current
        return request.app.state.verifier.configured(configuration, overrides, timezone=request.headers.get("X-User-Timezone"))
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@app.post("/api/intent")
def intent(payload: IntentRequest, request: Request):
    return configured_verifier(request, payload.settings).analyze_intent(payload.input)


@app.post("/api/verify", responses={202: {"description": "Verification queued"}})
def verify(payload: VerifyRequest, request: Request):
    verifier = configured_verifier(request, payload.settings)
    if payload.background:
        job = request.app.state.jobs.submit(payload.claim, payload.claim_id, verifier.verify_claim)
        return JSONResponse(status_code=202, content=job, headers={"Location": f'/api/jobs/{job["job_id"]}'})
    return verifier.verify_claim(payload.claim, claim_id=payload.claim_id)


@app.post("/api/verify/{job_id}/retry", status_code=202)
def retry_verification(job_id: str, request: Request, payload: ConfiguredRequest | None = None):
    verifier = configured_verifier(request, payload.settings if payload is not None else None)
    job = request.app.state.jobs.retry(job_id, verifier.verify_claim)
    if job is None:
        raise HTTPException(404, "Unknown job")
    if job["status"] != "queued":
        raise HTTPException(409, "Only failed, interrupted, or cancelled tasks can be retried")
    return job


@app.get("/api/jobs")
def list_jobs(request: Request, limit: int = Query(50, ge=1, le=200)):
    return request.app.state.jobs.recent(limit)


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str, request: Request):
    job = request.app.state.jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "Unknown job")
    return job


@app.post("/api/verify/{job_id}/cancel")
def cancel_job(job_id: str, request: Request):
    job = request.app.state.jobs.cancel(job_id)
    if job is None:
        raise HTTPException(404, "Unknown job")
    return job


@app.get("/api/jobs/{job_id}/result")
def get_result(job_id: str, request: Request):
    job = get_job(job_id, request)
    if job["status"] not in {"done", "rejected"}:
        raise HTTPException(409, job["error"] or "Result is pending")
    return job["result"]


@app.get("/api/jobs/{job_id}/events")
async def job_events(job_id: str, request: Request, attempt: int | None = None):
    job = get_job(job_id, request)
    attempt = attempt if attempt is not None else job["attempt"]
    store = request.app.state.jobs

    async def stream():
        offset = int(request.headers.get("Last-Event-ID", 0))
        idle = 0
        while True:
            events, finished = store.events(job_id, attempt, offset)
            for seq, payload in events:
                offset = seq
                yield f"id: {seq}\ndata: {payload}\n\n"
            if finished:
                return
            idle = 0 if events else idle + 1
            if idle == 40:
                yield ": heartbeat\n\n"
                idle = 0
            await asyncio.sleep(0.25)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.post("/api/discussion")
def discuss(payload: DiscussionRequest, request: Request):
    jobs = [get_job(job_id, request) for job_id in payload.job_ids]
    if any(job["status"] != "done" for job in jobs):
        raise HTTPException(409, "Discussion requires completed results")
    if payload.mode == "follow_up" and not payload.message.strip():
        raise HTTPException(422, "A follow-up question is required")
    message = payload.message
    if payload.mode == "initial_summary":
        message = (
            "Summarize the completed verification results in a concise integrated conclusion. "
            "Mention uncertainty and gaps in evidence where relevant."
        )
    verifier = configured_verifier(request, payload.settings)
    return verifier.discuss_results(jobs, message, payload.history, payload.response_language)
