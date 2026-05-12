"""
ThinkMiles backend API.

FastAPI app reading from backend/app/db/thinkmiles.db.

Run from project root:
  uvicorn backend.app.main:app --reload
or from backend/:
  uvicorn app.main:app --reload
"""

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Generator

# Load .env before any service imports so API keys are available
try:
    from dotenv import load_dotenv
    # Try project root first (ThinkMiles1/.env), then parent directories
    for _candidate in [
        Path(__file__).parents[2] / ".env",   # running from backend/
        Path(__file__).parents[3] / ".env",   # running from project root
        Path(".env"),                          # CWD fallback
    ]:
        if _candidate.exists():
            load_dotenv(_candidate, override=False)
            break
except ImportError:
    pass

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

try:
    from backend.app.ingestion.seed_loader import (
        Route,
        SimulatedAwardPrice,
        TransferPartner,
        get_engine,
    )
    from backend.app.services.recommendation_service import get_recommendations
    from backend.app.services.multi_card_optimizer_service import (
        OptimizeMultiCardRequest,
        OptimizeMultiCardResultItem,
        optimize_multi_card,
    )
    from backend.app.services.explanation_service import (
        ExplainOptimizationRequest,
        ExplainOptimizationResponse,
        generate_explanation,
    )
    from backend.app.schemas.agent_query import AgentQueryRequest, AgentQueryResponse
    from backend.app.agents.orchestrator_agent import OrchestratorAgent
    from backend.app.agents.what_if_agent import WhatIfRequest, WhatIfResponse, run_what_if
    from backend.app.auth import (
        UserRegisterRequest,
        UserLoginRequest,
        TokenResponse,
        create_auth_tables,
        create_user,
        ensure_demo_user,
        get_user_by_username,
        verify_password,
        create_access_token,
    )
    from backend.app.rag.rag_service import query_rag
    from backend.app.agents.multi_agent_orchestrator import MultiAgentOrchestrator
except ImportError:
    from app.ingestion.seed_loader import (
        Route,
        SimulatedAwardPrice,
        TransferPartner,
        get_engine,
    )
    from app.services.recommendation_service import get_recommendations
    from app.services.multi_card_optimizer_service import (
        OptimizeMultiCardRequest,
        OptimizeMultiCardResultItem,
        optimize_multi_card,
    )
    from app.services.explanation_service import (
        ExplainOptimizationRequest,
        ExplainOptimizationResponse,
        generate_explanation,
    )
    from app.schemas.agent_query import AgentQueryRequest, AgentQueryResponse
    from app.agents.orchestrator_agent import OrchestratorAgent
    from app.agents.what_if_agent import WhatIfRequest, WhatIfResponse, run_what_if
    from app.auth import (
        UserRegisterRequest,
        UserLoginRequest,
        TokenResponse,
        create_auth_tables,
        create_user,
        ensure_demo_user,
        get_user_by_username,
        verify_password,
        create_access_token,
    )
    from app.rag.rag_service import query_rag
    from app.agents.multi_agent_orchestrator import MultiAgentOrchestrator


# ---------------------------------------------------------------------------
# Startup: ensure auth tables exist and demo user is seeded
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(app: FastAPI):
    engine = get_engine()
    create_auth_tables(engine)
    with Session(engine) as session:
        ensure_demo_user(session)
    yield


app = FastAPI(title="ThinkMiles API", lifespan=lifespan)

DEFAULT_LIMIT = 20
MAX_LIMIT = 1000

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Lock this down to your frontend domain in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Error handling
# ---------------------------------------------------------------------------


@app.exception_handler(Exception)
def handle_unexpected_error(request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected error occurred.", "error": str(exc)},
    )


# ---------------------------------------------------------------------------
# Database session dependency
# ---------------------------------------------------------------------------


def get_db() -> Generator[Session, None, None]:
    engine = get_engine()
    with Session(engine) as session:
        try:
            yield session
        finally:
            session.close()


# ---------------------------------------------------------------------------
# Serialization helper
# ---------------------------------------------------------------------------


def _row_to_dict(row: Any) -> dict[str, Any]:
    return {c.key: getattr(row, c.key) for c in row.__table__.columns}


# ---------------------------------------------------------------------------
# Auth routes
# ---------------------------------------------------------------------------


@app.post("/auth/register", response_model=TokenResponse)
def register(body: UserRegisterRequest, session: Session = Depends(get_db)) -> TokenResponse:
    """Register a new user. Returns a JWT access token."""
    if len(body.username.strip()) < 3:
        raise HTTPException(status_code=400, detail="Username must be at least 3 characters.")
    if len(body.password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters.")
    existing = get_user_by_username(session, body.username.strip())
    if existing:
        raise HTTPException(status_code=409, detail="Username already taken.")
    user = create_user(session, username=body.username.strip(), password=body.password, email=body.email)
    token = create_access_token({"sub": user.username})
    return TokenResponse(access_token=token, username=user.username)


@app.post("/auth/login", response_model=TokenResponse)
def login(body: UserLoginRequest, session: Session = Depends(get_db)) -> TokenResponse:
    """Login with username + password. Returns a JWT access token."""
    user = get_user_by_username(session, body.username.strip())
    if not user or not verify_password(body.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )
    token = create_access_token({"sub": user.username})
    return TokenResponse(access_token=token, username=user.username)


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Data routes
# ---------------------------------------------------------------------------


@app.get("/routes")
def list_routes(
    session: Session = Depends(get_db),
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
) -> list[dict[str, Any]]:
    rows = session.query(Route).limit(limit).all()
    return [_row_to_dict(r) for r in rows]


@app.get("/transfer-partners")
def list_transfer_partners(
    session: Session = Depends(get_db),
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
) -> list[dict[str, Any]]:
    rows = session.query(TransferPartner).limit(limit).all()
    return [_row_to_dict(r) for r in rows]


@app.get("/simulated-award-prices")
def list_simulated_award_prices(
    session: Session = Depends(get_db),
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
) -> list[dict[str, Any]]:
    rows = session.query(SimulatedAwardPrice).limit(limit).all()
    return [_row_to_dict(r) for r in rows]


@app.get("/recommend")
def recommend(
    session: Session = Depends(get_db),
    origin: str = Query(..., min_length=1),
    destination: str = Query(..., min_length=1),
    cabin_class: str = Query(...),
    card_program: str | None = Query(None),
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
) -> list[dict[str, Any]]:
    return get_recommendations(
        session,
        origin=origin,
        destination=destination,
        cabin_class=cabin_class,
        card_program=card_program,
        limit=limit,
    )


@app.post("/optimize-multi-card", response_model=list[OptimizeMultiCardResultItem])
def optimize_multi_card_endpoint(
    body: OptimizeMultiCardRequest,
    session: Session = Depends(get_db),
) -> list[OptimizeMultiCardResultItem]:
    raw = optimize_multi_card(
        session,
        origin=body.origin,
        destination=body.destination,
        cabin_class=body.cabin_class,
        balances=body.balances,
        limit=body.limit,
    )
    return [OptimizeMultiCardResultItem(**item) for item in raw]


@app.post("/explain-optimization", response_model=ExplainOptimizationResponse)
def explain_optimization_endpoint(body: ExplainOptimizationRequest) -> ExplainOptimizationResponse:
    return generate_explanation(
        results=body.optimization_results,
        user_request=body.user_request,
        balances=body.balances,
        mode=body.mode,
    )


@app.post("/agent/query", response_model=AgentQueryResponse)
def agent_query(body: AgentQueryRequest, session: Session = Depends(get_db)) -> AgentQueryResponse:
    agent = OrchestratorAgent()
    result = agent.run(
        session,
        message=body.message,
        balances=body.balances,
        origin=body.origin,
        destination=body.destination,
        cabin_class=body.cabin_class,
        limit=body.limit,
    )
    return AgentQueryResponse(**result)


@app.post("/agent/orchestrate", response_model=AgentQueryResponse)
def agent_orchestrate(body: AgentQueryRequest, session: Session = Depends(get_db)) -> AgentQueryResponse:
    """Multi-agent orchestration: Claude plans and dispatches to specialist tools."""
    agent = MultiAgentOrchestrator()
    result = agent.run(
        session,
        message=body.message,
        balances=body.balances or {},
        origin=body.origin or "",
        destination=body.destination or "",
        cabin_class=body.cabin_class or "",
        limit=body.limit or 20,
    )
    return AgentQueryResponse(**result)


@app.post("/agent/what-if", response_model=WhatIfResponse)
def agent_what_if(body: WhatIfRequest, session: Session = Depends(get_db)) -> WhatIfResponse:
    result = run_what_if(
        session,
        message=body.message,
        balances=body.balances,
        origin=body.origin,
        destination=body.destination,
        cabin_class=body.cabin_class,
        limit=body.limit,
    )
    return WhatIfResponse(**result)


# ---------------------------------------------------------------------------
# RAG routes
# ---------------------------------------------------------------------------


from pydantic import BaseModel as _BaseModel


class RAGQueryRequest(_BaseModel):
    query: str
    top_k: int = 5


class RAGQueryResponse(_BaseModel):
    answer: str
    sources: list[dict]


@app.post("/rag/query", response_model=RAGQueryResponse)
def rag_query(body: RAGQueryRequest) -> RAGQueryResponse:
    """Semantic search + AI-generated answer over award travel knowledge and route data."""
    result = query_rag(body.query, top_k=body.top_k)
    return RAGQueryResponse(**result)


# ---------------------------------------------------------------------------
# CLI entrypoint
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
