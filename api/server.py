"""
Production API Server for SDI Coding Agent
Provides REST API for code navigation and planning.
"""
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import List, Optional
import logging
from pathlib import Path

from sdi.coding_agent import CodingAgent
from sdi.model_coding_decomposer import ModelBackedCodeDecomposer

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize FastAPI
app = FastAPI(
    title="SDI Coding Agent API",
    description="AI-powered code navigation and planning assistant",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Request/Response Models
class PlanRequest(BaseModel):
    """Code planning request."""
    request: str = Field(..., description="Natural language coding task description")
    workspace_root: str = Field(..., description="Path to workspace root directory")
    use_model: bool = Field(default=True, description="Use ML model (vs rule-based)")

    class Config:
        json_schema_extra = {
            "example": {
                "request": "Add retry logic to API client",
                "workspace_root": "./my-project",
                "use_model": True
            }
        }


class FileHit(BaseModel):
    """Ranked file recommendation."""
    path: str
    score: float
    reasons: List[str]
    symbols: List[str]


class PlanStep(BaseModel):
    """Execution step in the plan."""
    title: str
    detail: str
    files: List[str]
    verification: Optional[List[str]] = None


class PlanResponse(BaseModel):
    """Code planning response."""
    request: str
    file_hits: List[FileHit]
    steps: List[PlanStep]
    metadata: dict

    class Config:
        json_schema_extra = {
            "example": {
                "request": "Add retry logic to API client",
                "file_hits": [
                    {
                        "path": "src/client.py",
                        "score": 2.8,
                        "reasons": ["structured", "lexical"],
                        "symbols": ["APIClient", "request"]
                    }
                ],
                "steps": [
                    {
                        "title": "Inspect likely files",
                        "detail": "Read top-ranked files",
                        "files": ["src/client.py", "src/http.py"],
                        "verification": None
                    }
                ],
                "metadata": {
                    "workspace_root": "./my-project",
                    "matched_file_count": 8
                }
            }
        }


class HealthResponse(BaseModel):
    """Health check response."""
    status: str
    version: str
    model_loaded: bool


# Global agent instance (lazy-loaded)
_agent_cache = {}


def get_agent(workspace_root: str, use_model: bool = True) -> CodingAgent:
    """Get or create CodingAgent for workspace."""
    cache_key = f"{workspace_root}:{use_model}"

    if cache_key not in _agent_cache:
        logger.info(f"Initializing agent for workspace: {workspace_root}")

        # Initialize decomposer
        if use_model:
            model_path = Path("models/coding-decomposer-v2")
            if not model_path.exists():
                # Fallback to artifacts directory
                model_path = Path("artifacts/coding-decomposer-qwen-swe200-v2")

            decomposer = ModelBackedCodeDecomposer(
                model_path=model_path,
                base_model_name="C:/models/Qwen2.5-0.5B",  # Configure via env
                max_new_tokens=384,
                temperature=0.0,
                fallback_to_rules=True,
            )
        else:
            decomposer = None  # Use rule-based

        # Create agent
        agent = CodingAgent(
            workspace_root=workspace_root,
            decomposer=decomposer,
        )

        _agent_cache[cache_key] = agent
        logger.info(f"Agent initialized: {cache_key}")

    return _agent_cache[cache_key]


# API Endpoints
@app.get("/", response_model=HealthResponse)
async def root():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "version": "1.0.0",
        "model_loaded": len(_agent_cache) > 0
    }


@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Detailed health check."""
    return {
        "status": "healthy",
        "version": "1.0.0",
        "model_loaded": len(_agent_cache) > 0
    }


@app.post("/api/plan", response_model=PlanResponse)
async def create_plan(request: PlanRequest):
    """
    Generate code navigation plan for a given task.

    Args:
        request: Planning request with task description and workspace

    Returns:
        PlanResponse: Ranked files, execution steps, and metadata

    Raises:
        HTTPException: If workspace not found or planning fails
    """
    workspace_path = Path(request.workspace_root)

    # Validate workspace
    if not workspace_path.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Workspace not found: {request.workspace_root}"
        )

    try:
        # Get agent
        agent = get_agent(str(workspace_path.resolve()), request.use_model)

        # Generate plan
        logger.info(f"Planning request: {request.request[:50]}...")
        plan = agent.plan_request(request.request)

        # Convert to response format
        file_hits = [
            FileHit(
                path=hit.path,
                score=hit.score,
                reasons=hit.reasons,
                symbols=hit.symbols
            )
            for hit in plan.file_hits
        ]

        steps = [
            PlanStep(
                title=step.title,
                detail=step.detail,
                files=step.files,
                verification=step.verification
            )
            for step in plan.steps
        ]

        return PlanResponse(
            request=plan.request,
            file_hits=file_hits,
            steps=steps,
            metadata=plan.metadata
        )

    except Exception as e:
        logger.error(f"Planning failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Planning failed: {str(e)}"
        )


@app.post("/api/clear-cache")
async def clear_cache():
    """Clear agent cache (useful for reloading models)."""
    global _agent_cache
    _agent_cache.clear()
    logger.info("Agent cache cleared")
    return {"status": "cache_cleared"}


# Run server
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "api.server:app",
        host="0.0.0.0",
        port=8000,
        reload=False,  # Set to True for development
        log_level="info"
    )
