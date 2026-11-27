# CodeNebula

**An interactive observatory for software architecture.**

[View the CodeNebula repository on GitHub](https://github.com/arshraeis710-hash/Code-Nebula)

CodeNebula is a local source-code architecture analyzer. It scans a project, builds an interactive dependency graph, surfaces structural metrics, and helps estimate the impact of changing a source file.

It currently supports **Python, JavaScript, CSS, and HTML**.

## Features

- **Multi-language source discovery:** scans supported Python, JavaScript, CSS, and HTML files.
- **Interactive Dependency Galaxy:** explores project dependencies in a graph powered by Cytoscape.js.
- **Module inspection:** examines discovered files, symbols, and available language-specific metrics.
- **Dependency analysis:** builds a unified dependency graph and identifies circular dependencies.
- **Change Impact Analysis:** finds direct and transitive dependents of a selected module and summarizes the potential blast radius.
- **Resource-reference separation:** distinguishes code dependencies from resource references such as linked assets. Resource-only references are not treated as code dependencies during impact analysis.
- **Analysis issue reporting:** surfaces files or source constructs that could not be fully analyzed.

CodeNebula performs static source analysis; it does not need to execute the project being inspected.

## Supported source files

| Language | Extensions |
|---|---|
| Python | `.py` |
| JavaScript | `.js`, `.jsx`, `.mjs`, `.cjs` |
| CSS | `.css` |
| HTML | `.html`, `.htm` |

TypeScript is not currently supported as a source language.

## Technology stack

**Backend**

- Python
- FastAPI and Uvicorn
- NetworkX for dependency-graph operations
- Tree-sitter Language Pack for JavaScript, CSS, and HTML parsing
- Python's AST-based parsing for Python source

**Frontend**

- JavaScript and Vite
- Cytoscape.js for interactive graph visualization
- HTML and CSS

**Development and testing**

- npm and `concurrently` for the combined development command
- pytest and HTTPX2 through FastAPI's `TestClient` for backend tests

## Requirements

- **Python 3.12 or newer.** The project has been validated with Python 3.13.7.
- **Node.js 20.19+ or 22.12+** and npm (or a newer compatible Node.js release). Vite 8 requires a supported Node.js release.
- Git

Activate the project's Python virtual environment before using the combined `npm run dev` command so that `python` resolves to the environment containing the backend dependencies.

## Getting started

### 1. Clone the repository

```bash
git clone https://github.com/arshraeis710-hash/Code-Nebula.git
cd Code-Nebula
```

### 2. Create and activate a Python virtual environment

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install backend dependencies

From the repository root, with the virtual environment activated:

```bash
python -m pip install --upgrade pip
python -m pip install -r backend/requirements-dev.txt
```

`backend/requirements.txt` contains runtime dependencies. `backend/requirements-dev.txt` includes those dependencies plus the test tools.

### 4. Install frontend dependencies

Run both commands from the repository root:

```bash
npm ci
npm ci --prefix frontend
```

The root package installs the development process orchestrator. The frontend package installs Vite and Cytoscape.js. The committed lockfiles keep npm installations aligned with the declared package dependencies.

### 5. Start CodeNebula

With the Python virtual environment activated, run this from the repository root:

```bash
npm run dev
```

The root development script starts the API and frontend together. By default:

- Frontend: `http://127.0.0.1:5173`
- Backend: `http://127.0.0.1:8000`

The frontend development server is configured to open the application in a browser. Use `Ctrl+C` in the terminal to stop both processes.

### Run the services separately

Start the backend from the repository root:

```bash
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload
```

In a second terminal, start the frontend:

```bash
npm --prefix frontend run dev -- --host 127.0.0.1 --strictPort --open
```

The Python virtual environment must be activated in the backend terminal.

## API endpoints

The backend exposes these endpoints:

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health` | Checks whether the backend is operational. |
| `POST` | `/api/analyze` | Analyzes a project directory and returns its modules, graph data, metrics, circular dependencies, resource references, and issues. |
| `POST` | `/api/impact` | Analyzes the potential impact of changing a selected module. |

### Analyze a project

`POST /api/analyze`

```json
{
  "project_path": "ABSOLUTE_PATH_TO_THE_PROJECT_DIRECTORY"
}
```

### Analyze change impact

`POST /api/impact`

```json
{
  "project_path": "ABSOLUTE_PATH_TO_THE_PROJECT_DIRECTORY",
  "module_name": "javascript:src/main.js"
}
```

Use a module identifier returned by the analysis response for `module_name`. Identifiers are language-aware; for example, JavaScript modules may use the `javascript:` prefix.

## Configuration

The frontend reads its backend base URL from `VITE_API_BASE_URL`. When this variable is not set, it uses:

```text
http://127.0.0.1:8000
```

The repository includes `frontend/.env.example` as a configuration example. To create a local override, copy it to `frontend/.env.local` and edit the value as needed.

**Windows PowerShell**

```powershell
Copy-Item frontend/.env.example frontend/.env.local
```

**macOS / Linux**

```bash
cp frontend/.env.example frontend/.env.local
```

Restart the Vite development server after changing environment variables. Variables prefixed with `VITE_` are exposed to browser-side code; do not put secrets in them.

## Run tests and build the frontend

Activate the Python virtual environment first.

**Backend tests**

```bash
python -m pytest backend/tests -q
```

**Frontend production build**

```bash
npm --prefix frontend run build
```

**Preview the production build locally**

```bash
npm --prefix frontend run preview
```

The `frontend/dist/` directory is generated by the production build and should not be committed.

## Project structure

```text
Code-Nebula/
├── backend/
│   ├── app/
│   │   ├── engine/
│   │   │   ├── adapters/          # Language adapters and registry
│   │   │   ├── graph.py           # Unified dependency graph construction
│   │   │   ├── impact.py          # Dependency impact calculations
│   │   │   ├── metrics.py         # Source metrics
│   │   │   ├── parser.py          # Python parsing support
│   │   │   ├── scanner.py         # Source-file discovery
│   │   │   └── source_models.py   # Shared source-analysis models
│   │   ├── impact_service.py      # Change impact analysis pipeline
│   │   ├── main.py                # FastAPI application entry point
│   │   ├── routes.py              # API routes
│   │   ├── schemas.py             # Request and response schemas
│   │   └── service.py             # Project analysis pipeline
│   ├── tests/                     # Backend test suite
│   ├── requirements.txt           # Runtime Python dependencies
│   └── requirements-dev.txt       # Runtime plus development/test dependencies
├── frontend/
│   ├── public/                    # Public frontend assets
│   ├── src/
│   │   ├── assets/                # Frontend assets
│   │   ├── api.js                 # Backend API client
│   │   ├── graph.js               # Cytoscape graph behavior
│   │   ├── main.js                # Frontend application and UI logic
│   │   ├── impact.css             # Impact-analysis styles
│   │   └── style.css              # Main application styles
│   ├── .env.example               # Example frontend configuration
│   ├── .gitignore
│   ├── index.html
│   ├── package.json
│   └── package-lock.json
├── .gitignore
├── LICENSE                       # MIT License
├── package.json                  # Root development orchestrator
├── package-lock.json
└── README.md
```

## Analysis notes and limitations

- CodeNebula scans source files in a directory selected by the user and analyzes them locally through its backend.
- Dependency discovery is based on statically parsed source references. It is not a complete runtime execution trace.
- Resource references are represented separately from code dependencies and are excluded from code change-impact calculations.
- Analysis results depend on the constructs and references the language adapters can recognize and resolve. Review reported analysis issues when interpreting a graph.
- TypeScript is not currently supported. JavaScript path aliases and project-specific module resolution rules may require additional configuration that is not currently interpreted by the analyzer.

## Validation

The project has been validated in its development environment with:

- 55 backend tests passing, including a run in a newly created Python virtual environment.
- Python backend compilation completing successfully.
- Root and frontend npm lockfile checks completing successfully.
- Vite production build completing successfully.
- The combined backend/frontend development command starting both services.
- The application UI and frontend/backend integration working during manual verification.

Run the test and build commands again after making changes.

## License

CodeNebula is licensed under the **MIT License**. See the [`LICENSE`](LICENSE) file for the full license text.
