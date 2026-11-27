
from fastapi.testclient import TestClient

import backend.app.routes as routes

from backend.app.main import app


client = TestClient(app)


def sample_analysis_result():

    return {
        "project_name": "DemoProject",
        "project_path": "D:\\DemoProject",

        "summary": {
            "total_files_scanned": 1,
            "parsed_files": 1,
            "failed_files": 0,
            "total_lines": 10,
            "total_functions": 1,
            "total_classes": 0,
            "total_dependencies": 0,
        },

        "modules": [],
        "nodes": [],
        "edges": [],

        "circular_dependencies": [],
        "issues": [],
    }


def test_root_endpoint():

    response = client.get("/")

    assert response.status_code == 200

    data = response.json()

    assert data["application"] == "CodeNebula"
    assert data["status"] == "running"
    assert data["documentation"] == "/docs"


def test_health_endpoint():

    response = client.get("/api/health")

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "healthy"
    assert data["service"] == "CodeNebula Backend"


def test_analyze_endpoint_returns_project_analysis(
    monkeypatch,
):

    monkeypatch.setattr(
        routes,
        "analyze_project",
        lambda path: sample_analysis_result(),
    )

    response = client.post(
        "/api/analyze",
        json={
            "project_path": "D:\\DemoProject",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["project_name"] == "DemoProject"

    assert data["summary"]["total_files_scanned"] == 1

    assert isinstance(data["modules"], list)

    assert isinstance(data["nodes"], list)

    assert isinstance(data["edges"], list)


def test_analyze_endpoint_handles_missing_directory(
    monkeypatch,
):

    def raise_missing_directory(path):

        raise FileNotFoundError(
            "Project directory does not exist."
        )

    monkeypatch.setattr(
        routes,
        "analyze_project",
        raise_missing_directory,
    )

    response = client.post(
        "/api/analyze",
        json={
            "project_path": "D:\\MissingProject",
        },
    )

    assert response.status_code == 404

    assert "does not exist" in response.json()["detail"]


def test_analyze_endpoint_handles_invalid_directory(
    monkeypatch,
):

    def raise_invalid_directory(path):

        raise NotADirectoryError(
            "Provided path is not a directory."
        )

    monkeypatch.setattr(
        routes,
        "analyze_project",
        raise_invalid_directory,
    )

    response = client.post(
        "/api/analyze",
        json={
            "project_path": "D:\\DemoProject\\main.py",
        },
    )

    assert response.status_code == 400


def test_analyze_endpoint_validates_empty_path():

    response = client.post(
        "/api/analyze",
        json={
            "project_path": "   ",
        },
    )

    assert response.status_code == 422
