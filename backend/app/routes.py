
from fastapi import APIRouter, HTTPException

from .schemas import (
    AnalysisRequest,
    AnalysisResponse,
    HealthResponse,
    ImpactRequest,
    ImpactResponse,
)

from .service import analyze_project
from .impact_service import analyze_project_impact


# =========================================================
# ROUTER CONFIGURATION
# =========================================================

router = APIRouter(
    prefix="/api",
    tags=["CodeNebula API"],
)


# =========================================================
# HEALTH CHECK
# =========================================================

@router.get(
    "/health",
    response_model=HealthResponse,
)
def health_check() -> HealthResponse:
    """Verify that the backend API is operational."""

    return HealthResponse(
        status="healthy",
        service="CodeNebula Backend",
    )


# =========================================================
# PROJECT ANALYSIS
# =========================================================

@router.post(
    "/analyze",
    response_model=AnalysisResponse,
)
def analyze_endpoint(
    request: AnalysisRequest,
) -> AnalysisResponse:
    """
    Analyze a project containing supported source languages.

    Supports Python, JavaScript, CSS and HTML.

    Returns project structure, code metrics,
    dependency graph information, resource references
    and analysis issues.
    """

    try:
        result = analyze_project(
            request.project_path
        )

        return AnalysisResponse(**result)

    except FileNotFoundError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        ) from error

    except PermissionError as error:
        raise HTTPException(
            status_code=403,
            detail=f"Permission denied: {error}",
        ) from error

    except NotADirectoryError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except OSError as error:
        raise HTTPException(
            status_code=400,
            detail=f"Unable to access project: {error}",
        ) from error


# =========================================================
# CHANGE IMPACT ANALYSIS
# =========================================================

@router.post(
    "/impact",
    response_model=ImpactResponse,
)
def impact_endpoint(
    request: ImpactRequest,
) -> ImpactResponse:
    """
    Analyze the potential impact of changing a source module.

    Supports Python, JavaScript, CSS and HTML modules.

    Identifies direct and transitive dependents,
    calculates blast radius and returns impact rankings.

    Resource-only references are excluded from code
    dependency impact calculations.

    The project is freshly scanned for this request.
    """

    try:
        result = analyze_project_impact(
            project_path=request.project_path,
            module_name=request.module_name,
        )

        return ImpactResponse(**result)

    except FileNotFoundError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        ) from error

    except PermissionError as error:
        raise HTTPException(
            status_code=403,
            detail=f"Permission denied: {error}",
        ) from error

    except NotADirectoryError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except OSError as error:
        raise HTTPException(
            status_code=400,
            detail=f"Unable to access project: {error}",
        ) from error
