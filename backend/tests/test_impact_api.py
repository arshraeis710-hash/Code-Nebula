
from fastapi.testclient import TestClient

import backend.app.routes as routes

from backend.app.main import app


client = TestClient(app)


# =========================================================
# TEST DATA
# =========================================================

def sample_impact_result():

    return {
        "selected_module": "core",

        "summary": {
            "total_modules": 5,
            "direct_dependents": 2,
            "transitive_dependents": 2,
            "total_affected_modules": 4,
            "blast_radius_percentage": 100.0,
            "selected_module_in_cycle": False,
        },

        "circular_dependency_component": [],

        "affected_modules": [
            {
                "module_name": "api",
                "path": "api.py",
                "relationship": "direct",
                "dependency_distance": 1,
                "priority_rank": 1,
                "fan_in": 0,
                "fan_out": 1,
                "betweenness_centrality": 0.0,
                "is_in_cycle": False,
            },
            {
                "module_name": "service",
                "path": "service.py",
                "relationship": "direct",
                "dependency_distance": 1,
                "priority_rank": 2,
                "fan_in": 1,
                "fan_out": 1,
                "betweenness_centrality": 0.5,
                "is_in_cycle": False,
            },
            {
                "module_name": "ui",
                "path": "ui.py",
                "relationship": "transitive",
                "dependency_distance": 2,
                "priority_rank": 3,
                "fan_in": 1,
                "fan_out": 0,
                "betweenness_centrality": 0.0,
                "is_in_cycle": False,
            },
        ],

        "parsing_issues": [],

        "files_scanned": 5,
        "files_parsed": 5,
    }


# =========================================================
# SUCCESSFUL REQUEST
# =========================================================

def test_impact_endpoint_returns_analysis(monkeypatch):

    monkeypatch.setattr(
        routes,
        "analyze_project_impact",
        lambda project_path, module_name: sample_impact_result(),
    )

    response = client.post(
        "/api/impact",
        json={
            "project_path": "D:\\DemoProject",
            "module_name": "core",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["selected_module"] == "core"

    assert data["summary"]["total_affected_modules"] == 4

    assert data["summary"]["blast_radius_percentage"] == 100.0

    assert len(data["affected_modules"]) == 3

    assert data["files_scanned"] == 5


# =========================================================
# VALIDATION TESTS
# =========================================================

def test_impact_endpoint_rejects_empty_project_path():

    response = client.post(
        "/api/impact",
        json={
            "project_path": "   ",
            "module_name": "core",
        },
    )

    assert response.status_code == 422


def test_impact_endpoint_rejects_empty_module_name():

    response = client.post(
        "/api/impact",
        json={
            "project_path": "D:\\DemoProject",
            "module_name": "   ",
        },
    )

    assert response.status_code == 422


# =========================================================
# ERROR HANDLING TESTS
# =========================================================

def test_impact_endpoint_handles_missing_directory(
    monkeypatch,
):

    def raise_missing_directory(project_path, module_name):

        raise FileNotFoundError(
            "Project directory does not exist."
        )

    monkeypatch.setattr(
        routes,
        "analyze_project_impact",
        raise_missing_directory,
    )

    response = client.post(
        "/api/impact",
        json={
            "project_path": "D:\\MissingProject",
            "module_name": "core",
        },
    )

    assert response.status_code == 404

    assert "does not exist" in response.json()["detail"]


def test_impact_endpoint_handles_unknown_module(
    monkeypatch,
):

    def raise_unknown_module(project_path, module_name):

        raise ValueError(
            f"Module '{module_name}' was not found."
        )

    monkeypatch.setattr(
        routes,
        "analyze_project_impact",
        raise_unknown_module,
    )

    response = client.post(
        "/api/impact",
        json={
            "project_path": "D:\\DemoProject",
            "module_name": "unknown",
        },
    )

    assert response.status_code == 400

    assert "was not found" in response.json()["detail"]


def test_impact_endpoint_handles_invalid_directory(
    monkeypatch,
):

    def raise_invalid_directory(project_path, module_name):

        raise NotADirectoryError(
            "Provided path is not a directory."
        )

    monkeypatch.setattr(
        routes,
        "analyze_project_impact",
        raise_invalid_directory,
    )

    response = client.post(
        "/api/impact",
        json={
            "project_path": "D:\\DemoProject\\main.py",
            "module_name": "main",
        },
    )

    assert response.status_code == 400
