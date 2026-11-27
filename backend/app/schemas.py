
from typing import Any

from pydantic import BaseModel, Field, field_validator


# =========================================================
# PROJECT ANALYSIS REQUEST
# =========================================================

class AnalysisRequest(BaseModel):
    """Request sent by the frontend to analyze a project."""

    project_path: str = Field(
        min_length=1,
        max_length=4096,
        description=(
            "Absolute path to a project directory containing "
            "Python, JavaScript, CSS or HTML files."
        ),
    )

    @field_validator("project_path")
    @classmethod
    def validate_project_path(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Project path cannot be empty.")

        return value


# =========================================================
# IMPACT ANALYSIS REQUEST
# =========================================================

class ImpactRequest(BaseModel):
    """Request to analyze the impact of changing a source module."""

    project_path: str = Field(
        min_length=1,
        max_length=4096,
        description="Absolute path to the project directory.",
    )

    module_name: str = Field(
        min_length=1,
        max_length=1024,
        description=(
            "Module identifier, such as a dotted Python module "
            "name or a language-prefixed identifier like "
            "javascript:src/main.js."
        ),
    )

    @field_validator("project_path")
    @classmethod
    def validate_project_path(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Project path cannot be empty.")

        return value

    @field_validator("module_name")
    @classmethod
    def validate_module_name(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Module name cannot be empty.")

        return value


# =========================================================
# HEALTH RESPONSE
# =========================================================

class HealthResponse(BaseModel):
    """Backend health-check response."""

    status: str
    service: str


# =========================================================
# PROJECT ANALYSIS RESPONSE
# =========================================================

class AnalysisResponse(BaseModel):
    """Structured response returned after project analysis."""

    project_name: str
    project_path: str

    summary: dict[str, Any] = Field(
        default_factory=dict
    )

    modules: list[dict[str, Any]] = Field(
        default_factory=list
    )

    nodes: list[dict[str, Any]] = Field(
        default_factory=list
    )

    edges: list[dict[str, Any]] = Field(
        default_factory=list
    )

    resource_edges: list[dict[str, Any]] = Field(
        default_factory=list
    )

    circular_dependencies: list[list[str]] = Field(
        default_factory=list
    )

    issues: list[dict[str, Any]] = Field(
        default_factory=list
    )


# =========================================================
# IMPACT ANALYSIS RESPONSE
# =========================================================

class ImpactResponse(BaseModel):
    """Structured response returned by change impact analysis."""

    selected_module: str

    summary: dict[str, Any] = Field(
        default_factory=dict
    )

    circular_dependency_component: list[str] = Field(
        default_factory=list
    )

    affected_modules: list[dict[str, Any]] = Field(
        default_factory=list
    )

    parsing_issues: list[dict[str, Any]] = Field(
        default_factory=list
    )

    files_scanned: int

    files_parsed: int

    files_failed: int = 0
