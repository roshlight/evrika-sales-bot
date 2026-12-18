"""Operator API and local delivery of the built Vue dashboard."""

import os
import secrets
from contextlib import asynccontextmanager
from ipaddress import ip_address
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from dotenv import dotenv_values
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator

from applications.store import ApplicationConflict, ApplicationNotFound, ApplicationStatus, ApplicationStore
from experiments.access import Identity, PanelAccess, PanelRole
from experiments.stats import METRICS
from experiments.store import Conflict, ExperimentStore, NotFound

ROOT = Path(__file__).resolve().parents[1]
WEB_DIST = ROOT / "web" / "dist"


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Variant(Payload):
    id: Literal["a", "b"]
    name: str = Field(min_length=1, max_length=80)
    weight: Annotated[int, Field(strict=True, ge=1, le=99)]
    mode: Literal["ai", "human"]
    delay_seconds: Annotated[int, Field(strict=True, ge=0, le=3600)]


class Experiment(Payload):
    name: str = Field(min_length=1, max_length=120)
    hypothesis: str = Field(default="", max_length=1000)
    variants: list[Variant] = Field(min_length=2, max_length=2)
    metrics: list[str] = Field(min_length=1, max_length=len(METRICS))
    primary_metric: str

    @model_validator(mode="after")
    def validate_experiment(self):
        if {v.id for v in self.variants} != {"a", "b"}:
            raise ValueError("Добавьте варианты A и B")
        if sum(v.weight for v in self.variants) != 100:
            raise ValueError("Сумма долей групп должна быть 100%")
        selected = set(self.metrics)
        if selected - METRICS.keys() or len(selected) != len(self.metrics):
            raise ValueError("Выберите неповторяющиеся метрики из списка")
        if self.primary_metric not in selected:
            raise ValueError("Основная метрика должна входить в выбранные")
        return self


class Status(Payload):
    status: Literal["running", "paused", "completed"]


class Simulation(Payload):
    count: Annotated[int, Field(strict=True, ge=1, le=2000)] = 100


class Outcome(Payload):
    subject: str = Field(pattern=r"^telegram:[1-9]\d{0,18}$")
    key: str = Field(min_length=1, max_length=200)


class Invite(Payload):
    name: str = Field(min_length=1, max_length=100)
    role: PanelRole


class ApplicationUpdate(Payload):
    status: ApplicationStatus
    version: Annotated[int, Field(strict=True, ge=1)]
    customer_message: str | None = Field(default=None, max_length=1000)
    internal_note: str | None = Field(default=None, max_length=2000)


def _is_loopback(host: str | None) -> bool:
    if not host:
        return False
    if host.lower() == "localhost":
        return True
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return False


def _config_value(settings: dict, key: str) -> str:
    return (settings.get(key) or "").strip()


def create_app(store: ExperimentStore | None = None, *, token: str | None = None) -> FastAPI:
    settings = {**dotenv_values(ROOT / ".env"), **os.environ}
    path = ROOT / (_config_value(settings, "EXPERIMENTS_DB_PATH") or "data/experiments.sqlite3")
    secret = _config_value(settings, "EXPERIMENTS_SECRET")
    access_token = _config_value(settings, "EXPERIMENTS_API_TOKEN") if token is None else token

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.store = store if store is not None else ExperimentStore(path, secret or secrets.token_hex(32))
        app.state.panel_access = PanelAccess(app.state.store.path, access_token)
        app.state.applications = ApplicationStore(app.state.store.path)
        yield

    app = FastAPI(
        title="Рабочее пространство Evrika", lifespan=lifespan,
        docs_url=None, redoc_url=None, openapi_url=None,
    )

    @app.exception_handler(NotFound)
    @app.exception_handler(ApplicationNotFound)
    async def missing(_request: Request, exc: NotFound | ApplicationNotFound):
        return JSONResponse({"detail": str(exc)}, status_code=404)

    @app.exception_handler(Conflict)
    @app.exception_handler(ApplicationConflict)
    async def conflict(_request: Request, exc: Conflict | ApplicationConflict):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.middleware("http")
    async def disable_api_cache(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    def authorize(request: Request) -> Identity:
        scheme, _, supplied = request.headers.get("authorization", "").partition(" ")
        actor = request.app.state.panel_access.verify(supplied) if scheme.lower() == "bearer" and supplied else None
        if actor is None:
            raise HTTPException(401, "Укажите действующий токен доступа", headers={"WWW-Authenticate": "Bearer"})
        if not access_token and (not _is_loopback(request.url.hostname) or not _is_loopback(
            request.client.host if request.client else None
        )):
            raise HTTPException(403, "Удалённый доступ требует настройки владельца")

        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            if request.method in {"POST", "PUT", "PATCH"}:
                content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                if content_type != "application/json":
                    raise HTTPException(415, "Ожидается application/json")
            origin = request.headers.get("origin")
            if origin:
                try:
                    source = urlsplit(origin)
                    same_host = source.netloc == request.url.netloc
                    local_source = _is_loopback(source.hostname) and _is_loopback(request.url.hostname)
                except ValueError:
                    raise HTTPException(403, "Недопустимый источник запроса") from None
                if source.scheme not in {"http", "https"} or not (same_host or local_source):
                    raise HTTPException(403, "Недопустимый источник запроса")
        return actor

    router = APIRouter(prefix="/api", dependencies=[Depends(authorize)])
    Actor = Annotated[Identity, Depends(authorize)]

    def administrator(actor: Actor) -> Identity:
        if actor.role != "admin":
            raise HTTPException(403, "Для управления доступом нужны права администратора")
        return actor

    Admin = Annotated[Identity, Depends(administrator)]

    def experiment_user(actor: Actor, request: Request) -> None:
        if actor.role == "admin" or (actor.role == "viewer" and request.method in {"GET", "HEAD"}):
            return
        raise HTTPException(403, "Недостаточно прав для работы с экспериментами")

    def application_user(actor: Actor) -> Identity:
        if actor.role not in {"admin", "operator"}:
            raise HTTPException(403, "Для работы с заявками нужны права оператора")
        return actor

    def diagnostics_user(actor: Actor) -> None:
        if actor.role not in {"admin", "developer"}:
            raise HTTPException(403, "Для просмотра диагностики нужны права разработчика")

    experiment_router = APIRouter(dependencies=[Depends(experiment_user)])
    application_router = APIRouter(dependencies=[Depends(application_user)])
    ApplicationActor = Annotated[Identity, Depends(application_user)]

    def repository(request: Request) -> ExperimentStore:
        return request.app.state.store

    Repo = Annotated[ExperimentStore, Depends(repository)]

    def application_repository(request: Request) -> ApplicationStore:
        return request.app.state.applications

    Applications = Annotated[ApplicationStore, Depends(application_repository)]

    @router.get("/health")
    def health():
        return {"status": "ok"}

    @router.get("/session")
    def session(actor: Actor):
        return {"role": actor.role, "name": actor.name}

    @router.get("/access")
    def list_access(request: Request, _admin: Admin):
        return request.app.state.panel_access.list()

    @router.post("/access", status_code=201)
    def issue_access(invite: Invite, request: Request, _admin: Admin):
        return request.app.state.panel_access.issue(invite.name, invite.role)

    @router.delete("/access/{credential_id}")
    def revoke_access(credential_id: str, request: Request, admin: Admin):
        if admin.credential_id == credential_id:
            raise HTTPException(409, "Нельзя отозвать свой текущий токен")
        return request.app.state.panel_access.revoke(credential_id)

    @experiment_router.get("/metrics")
    def list_metrics():
        return [{"id": metric, **definition} for metric, definition in METRICS.items()]

    @experiment_router.get("/experiments")
    def list_experiments(repo: Repo):
        return repo.list()

    @experiment_router.post("/experiments", status_code=201)
    def create_experiment(experiment: Experiment, repo: Repo):
        return repo.create(experiment.model_dump())

    @experiment_router.get("/experiments/{experiment_id}")
    def get_experiment(experiment_id: str, repo: Repo):
        return repo.get(experiment_id)

    @experiment_router.put("/experiments/{experiment_id}")
    def update_experiment(experiment_id: str, experiment: Experiment, repo: Repo):
        return repo.update(experiment_id, experiment.model_dump())

    @experiment_router.post("/experiments/{experiment_id}/status")
    def change_status(experiment_id: str, body: Status, repo: Repo):
        return repo.set_status(experiment_id, body.status)

    @experiment_router.get("/experiments/{experiment_id}/results")
    def results(experiment_id: str, repo: Repo, data: Literal["live", "demo"] = "live"):
        return repo.results(experiment_id, data)

    @experiment_router.post("/experiments/{experiment_id}/simulate")
    def simulate(experiment_id: str, body: Simulation, repo: Repo):
        return {"created": repo.simulate(experiment_id, body.count), "data": "demo"}

    def outcome(experiment_id: str, body: Outcome, repo: ExperimentStore, event: str) -> dict:
        if not (store or secret):
            raise HTTPException(503, "Для учёта реальных результатов задайте EXPERIMENTS_SECRET")
        recorded = repo.record_for_subject(experiment_id, body.subject, event, key=body.key)
        return {"recorded": recorded}

    @experiment_router.post("/experiments/{experiment_id}/lead")
    def lead(experiment_id: str, body: Outcome, repo: Repo):
        return outcome(experiment_id, body, repo, "lead")

    @experiment_router.post("/experiments/{experiment_id}/conversion")
    def conversion(experiment_id: str, body: Outcome, repo: Repo):
        return outcome(experiment_id, body, repo, "conversion")

    @application_router.get("/applications")
    def list_applications(
        applications: Applications,
        status: ApplicationStatus | None = None,
        query: Annotated[str, Query(max_length=100)] = "",
    ):
        return applications.list(status=status, query=query)

    @application_router.get("/applications/{number}")
    def get_application(number: str, applications: Applications):
        return applications.get(number)

    @application_router.patch("/applications/{number}")
    def update_application(number: str, body: ApplicationUpdate, applications: Applications, actor: ApplicationActor):
        return applications.update(
            number, status=body.status, version=body.version, actor=actor.name,
            actor_id=actor.credential_id or "owner", customer_message=body.customer_message,
            internal_note=body.internal_note,
        )

    @router.get("/developer/diagnostics", dependencies=[Depends(diagnostics_user)])
    def diagnostics(applications: Applications, experiments: Repo):
        counts = applications.counts()
        tests = experiments.list()
        return {
            "storage": "ok",
            "applications": {"total": sum(counts.values()), "counts": counts},
            "experiments": {"total": len(tests), "running": sum(test["status"] == "running" for test in tests)},
            "telegram_status": applications.telegram_health(),
        }

    @app.get("/", include_in_schema=False)
    def dashboard():
        homepage = WEB_DIST / "index.html"
        if not homepage.is_file():
            return {"status": "ok", "detail": "Соберите Vue-интерфейс в каталоге web"}
        return FileResponse(homepage)

    @app.get("/assets/{name:path}", include_in_schema=False)
    def dashboard_asset(name: str):
        assets = (WEB_DIST / "assets").resolve()
        asset = (assets / name).resolve()
        if not asset.is_relative_to(assets) or not asset.is_file():
            raise HTTPException(404, "Файл не найден")
        return FileResponse(asset)

    router.include_router(experiment_router)
    router.include_router(application_router)
    app.include_router(router)
    return app


app = create_app()
