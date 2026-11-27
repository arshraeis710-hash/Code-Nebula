
import './style.css';
import './impact.css';

import {
  analyzeProject,
  analyzeProjectImpact,
  checkHealth,
} from './api.js';

import {
  createDependencyGraph,
} from './graph.js';


// =========================================================
// APPLICATION STATE
// =========================================================

const DEFAULT_PROJECT_PATH = String.raw`D:\CodeNebula`;

const app = document.querySelector('#app');

let currentAnalysis = null;
let graphControls = null;
let currentImpact = null;
let currentSelectedModule = null;
let impactRequestToken = 0;


// =========================================================
// HELPERS
// =========================================================

function escapeHTML(value) {
  return String(value ?? '').replace(/[&<>"']/g, (character) => {
    const entities = {
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#39;',
    };

    return entities[character];
  });
}


function formatNumber(value) {
  if (value === null || value === undefined || value === '') {
    return '—';
  }

  const number = Number(value);

  if (!Number.isFinite(number)) {
    return '—';
  }

  return new Intl.NumberFormat('en-US').format(number);
}


function formatPercentage(value) {
  const number = Number(value);

  if (!Number.isFinite(number)) {
    return '—';
  }

  return `${number.toFixed(2)}%`;
}


function formatDecimal(value, digits = 3) {
  if (value === null || value === undefined || value === '') {
    return '—';
  }

  const number = Number(value);

  return Number.isFinite(number)
    ? number.toFixed(digits)
    : '—';
}


function getArray(value) {
  return Array.isArray(value) ? value : [];
}


function getLanguage(value) {
  const language = String(value ?? '').toLowerCase();

  if (['py', 'python'].includes(language)) {
    return 'python';
  }

  if (
    ['js', 'javascript', 'jsx', 'mjs', 'cjs'].includes(language)
  ) {
    return 'javascript';
  }

  if (language === 'css') {
    return 'css';
  }

  if (['html', 'htm'].includes(language)) {
    return 'html';
  }

  return language || 'unknown';
}


function getLanguageLabel(language) {
  const labels = {
    python: 'Python',
    javascript: 'JavaScript',
    css: 'CSS',
    html: 'HTML',
    unknown: 'Source',
  };

  return labels[getLanguage(language)] || 'Source';
}


function getLanguageIcon(language) {
  const icons = {
    python: 'PY',
    javascript: 'JS',
    css: 'CSS',
    html: 'HTML',
    unknown: 'SRC',
  };

  return icons[getLanguage(language)] || 'SRC';
}


function getModuleLanguage(module, nodeData = {}) {
  return getLanguage(
    module?.language ??
    nodeData.language ??
    module?.metadata?.language ??
    'unknown'
  );
}


function getModuleLabel(moduleName, path = '') {
  if (path) {
    const normalized = String(path).replace(/\\/g, '/');
    return normalized.split('/').pop() || normalized;
  }

  const value = String(moduleName ?? '');

  if (value.includes(':')) {
    return value.split(':').pop().split('/').pop();
  }

  return value.split('.').pop() || value;
}


function getMetric(metrics, ...keys) {
  if (!metrics) {
    return null;
  }

  for (const key of keys) {
    if (
      Object.prototype.hasOwnProperty.call(metrics, key) &&
      metrics[key] !== null &&
      metrics[key] !== undefined
    ) {
      return metrics[key];
    }
  }

  return null;
}


function getModuleById(moduleName) {
  return getArray(currentAnalysis?.modules).find(
    (item) => item.module_name === moduleName
  );
}


function getModuleSymbols(module) {
  if (!module) {
    return [];
  }

  const symbols = getArray(module.symbols);

  if (symbols.length > 0) {
    return symbols;
  }

  // Compatibility fallback for responses that contain
  // functions and classes but do not contain symbols.
  return [
    ...getArray(module.functions),
    ...getArray(module.classes),
  ];
}


function getSymbolLabel(symbol) {
  return (
    symbol.qualified_name ||
    symbol.name ||
    'Unnamed symbol'
  );
}


function getSymbolKindLabel(symbol) {
  return String(symbol.kind || 'symbol')
    .replace(/[_-]/g, ' ')
    .toUpperCase();
}


function getSymbolComplexity(symbol) {
  return (
    symbol.complexity ??
    symbol.cyclomatic_complexity ??
    null
  );
}


function getLanguageCounts(analysis) {
  const counts = {
    python: 0,
    javascript: 0,
    css: 0,
    html: 0,
    unknown: 0,
  };

  const modules = getArray(analysis?.modules);

  if (modules.length > 0) {
    for (const module of modules) {
      const language = getModuleLanguage(module);

      if (Object.prototype.hasOwnProperty.call(counts, language)) {
        counts[language]++;
      } else {
        counts.unknown++;
      }
    }

    return counts;
  }

  // Fallback to graph nodes if module records are unavailable.
  for (const node of getArray(analysis?.nodes)) {
    const language = getModuleLanguage(node);

    if (Object.prototype.hasOwnProperty.call(counts, language)) {
      counts[language]++;
    } else {
      counts.unknown++;
    }
  }

  return counts;
}


function getTotalSourceFiles(analysis) {
  const summary = analysis?.summary ?? {};

  return (
    summary.total_files_scanned ??
    summary.analyzed_files ??
    summary.parsed_files ??
    getArray(analysis?.modules).length
  );
}


function getLanguageDescription(counts) {
  const descriptions = [
    counts.python > 0
      ? `${counts.python} Python`
      : null,

    counts.javascript > 0
      ? `${counts.javascript} JavaScript`
      : null,

    counts.css > 0
      ? `${counts.css} CSS`
      : null,

    counts.html > 0
      ? `${counts.html} HTML`
      : null,
  ].filter(Boolean);

  return descriptions.length > 0
    ? descriptions.join(' · ')
    : 'Supported source files';
}


// =========================================================
// APPLICATION LAYOUT
// =========================================================

app.innerHTML = `

<div class="app-shell">

  <aside class="sidebar">

    <div class="brand">

      <div class="brand-mark">

        <svg viewBox="0 0 40 40" fill="none">

          <circle cx="20" cy="20" r="5" fill="currentColor"/>

          <ellipse
            cx="20"
            cy="20"
            rx="16"
            ry="7"
            stroke="currentColor"
            stroke-width="1.5"
            transform="rotate(-35 20 20)"
          />

          <circle cx="33" cy="11" r="2.5" fill="#8C9BFF"/>

        </svg>

      </div>

      <div>
        <div class="brand-name">CodeNebula</div>
        <div class="brand-subtitle">SOFTWARE OBSERVATORY</div>
      </div>

    </div>


    <div class="sidebar-label">WORKSPACE</div>

    <nav class="sidebar-nav">

      <a href="#overview" class="nav-item active">
        <span class="nav-icon">◈</span>
        Overview
      </a>

      <a href="#dependency-graph" class="nav-item">
        <span class="nav-icon">⌘</span>
        Dependency Galaxy
      </a>

      <a href="#insights" class="nav-item">
        <span class="nav-icon">◷</span>
        Code Insights
      </a>

    </nav>


    <div class="sidebar-divider"></div>

    <div class="sidebar-label">SYSTEM</div>

    <div class="sidebar-system">

      <div class="system-icon">⌬</div>

      <div>
        <div class="system-title">Analysis Engine</div>
        <div class="system-description">
          Multi-language AST + Tree-sitter + NetworkX
        </div>
      </div>

    </div>


    <div class="sidebar-bottom">

      <div class="connection-card">

        <div class="connection-heading">
          BACKEND CONNECTION
        </div>

        <div id="backend-status" class="backend-status">

          <span class="status-dot checking"></span>

          <span>Checking connection...</span>

        </div>

        <button id="refresh-backend" class="text-button">
          Refresh connection
        </button>

      </div>

      <div class="sidebar-version">
        <span>CODENEBULA</span>
        <span>v1.0.0</span>
      </div>

    </div>

  </aside>


  <main class="main-content">

    <header class="topbar">

      <div class="breadcrumb">
        <span>Workspace</span>
        <span class="breadcrumb-separator">/</span>
        <strong>Overview</strong>
      </div>

      <div class="topbar-right">

        <div class="local-indicator">
          <span class="local-dot"></span>
          LOCAL ENVIRONMENT
        </div>

        <div class="topbar-avatar">CN</div>

      </div>

    </header>


    <section id="overview" class="page-heading">

      <div class="heading-copy">

        <div class="eyebrow">
          <span class="eyebrow-line"></span>
          PROJECT INTELLIGENCE
        </div>

        <h1>Architecture <span>Overview</span></h1>

        <p>
          Explore the hidden structure, relationships and complexity
          of your multi-language codebase.
        </p>

      </div>

      <div class="scan-indicator">
        <span class="scan-indicator-dot"></span>
        READY TO ANALYZE
      </div>

    </section>


    <section class="project-section">

      <form id="project-form" class="project-form">

        <div class="project-input-area">

          <div class="input-icon">⌘</div>

          <div class="project-input-content">

            <label for="project-path">
              PROJECT DIRECTORY
            </label>

            <input
              id="project-path"
              type="text"
              value="${DEFAULT_PROJECT_PATH}"
              placeholder="D:\\YourProject"
              autocomplete="off"
              spellcheck="false"
            />

          </div>

        </div>

        <button
          id="analyze-button"
          class="primary-button"
          type="submit"
        >

          <span class="button-icon">✦</span>

          <span id="analyze-button-label">Analyze project</span>

        </button>

      </form>


      <div class="project-hint">
        <span>ⓘ</span>
        Enter an absolute Windows directory path.
        Python, JavaScript, CSS and HTML files are analyzed locally.
      </div>


      <div
        id="notice"
        class="notice"
        role="status"
        aria-live="polite"
        hidden
      ></div>

    </section>


    <section class="stats-grid">

      <article class="stat-card">

        <div class="stat-top">
          <span class="stat-label">SOURCE FILES</span>
          <span class="stat-icon blue">◇</span>
        </div>

        <div id="stat-files" class="stat-value">—</div>

        <div class="stat-description">
          Discovered source files
        </div>

      </article>


      <article class="stat-card">

        <div class="stat-top">
          <span class="stat-label">DEPENDENCIES</span>
          <span class="stat-icon violet">⌘</span>
        </div>

        <div id="stat-dependencies" class="stat-value">—</div>

        <div class="stat-description">
          Internal code connections
        </div>

      </article>


      <article class="stat-card">

        <div class="stat-top">
          <span class="stat-label">SOURCE SYMBOLS</span>
          <span class="stat-icon cyan">ƒ</span>
        </div>

        <div id="stat-functions" class="stat-value">—</div>

        <div class="stat-description">
          Functions, classes, rules and elements
        </div>

      </article>


      <article class="stat-card warning-stat">

        <div class="stat-top">
          <span class="stat-label">MODULES IN CYCLES</span>
          <span class="stat-icon red">↻</span>
        </div>

        <div id="stat-cycles" class="stat-value">—</div>

        <div class="stat-description">
          Modules involved in circular dependencies
        </div>

      </article>

    </section>


    <section id="dependency-graph" class="analysis-grid">

      <article class="panel graph-panel">

        <div class="panel-header">

          <div>
            <div class="panel-title">Dependency Galaxy</div>

            <div id="graph-subtitle" class="panel-subtitle">
              Your project's internal architecture
            </div>
          </div>

          <div class="graph-actions">

            <span id="graph-count" class="graph-count">
              0 MODULES
            </span>

            <div
              class="graph-zoom-controls"
              aria-label="Galaxy zoom controls"
            >

              <button
                id="zoom-out-graph"
                class="icon-button zoom-control-button"
                type="button"
                title="Zoom out"
                aria-label="Zoom out"
              >−</button>

              <span id="graph-zoom-level" class="graph-zoom-level">
                100%
              </span>

              <button
                id="zoom-in-graph"
                class="icon-button zoom-control-button"
                type="button"
                title="Zoom in"
                aria-label="Zoom in"
              >+</button>

            </div>

            <button
              id="fit-graph"
              class="icon-button"
              type="button"
              title="Fit graph to screen"
              aria-label="Fit graph to screen"
            >⛶</button>

            <button
              id="clear-selection"
              class="icon-button"
              type="button"
              title="Clear selection"
              aria-label="Clear selection"
            >×</button>

          </div>

        </div>


        <div class="graph-legend">

          <span>
            <i class="legend-dot normal-dot"></i>
            Standard module
          </span>

          <span>
            <i class="legend-dot important-dot"></i>
            Highly depended upon
          </span>

          <span>
            <i class="legend-dot cycle-dot"></i>
            Circular dependency
          </span>

          <span>
            <i class="legend-dot impact-direct-dot"></i>
            Direct impact
          </span>

          <span>
            <i class="legend-dot impact-transitive-dot"></i>
            Transitive impact
          </span>

        </div>


        <div class="graph-stage">

          <div id="graph-canvas"></div>

          <div id="graph-empty" class="graph-empty">

            <div class="empty-orbit">
              <div class="orbit-circle orbit-one"></div>
              <div class="orbit-circle orbit-two"></div>
              <div class="orbit-core">✦</div>
            </div>

            <h3>Your software universe awaits</h3>

            <p>
              Analyze a project to reveal its source files,
              connections and architectural structure.
            </p>

          </div>

        </div>


        <div class="graph-footer">

          <span>
            DRAG TO MOVE · SCROLL TO ZOOM · SELECT A NODE TO INSPECT
          </span>

          <span class="graph-engine-label">
            POWERED BY CYTOSCAPE.JS
          </span>

        </div>

      </article>


      <aside class="panel inspector-panel">

        <div class="panel-header inspector-header">

          <div>
            <div class="panel-title">Module Inspector</div>

            <div class="panel-subtitle">
              Structural intelligence
            </div>
          </div>

          <span class="inspector-symbol">⌕</span>

        </div>

        <div id="inspector-content" class="inspector-content">

          <div class="inspector-empty">

            <div class="inspector-empty-icon">◇</div>

            <h3>No module selected</h3>

            <p>
              Select any node in the dependency galaxy
              to inspect its architecture.
            </p>

          </div>

        </div>

      </aside>

    </section>


    <section id="insights" class="insights-section">

      <div class="section-heading">

        <div>

          <div class="eyebrow">
            <span class="eyebrow-line"></span>
            STRUCTURAL INTELLIGENCE
          </div>

          <h2>Codebase Insights</h2>

        </div>

        <div class="insight-caption">
          Derived from the latest analysis
        </div>

      </div>


      <div class="insights-grid">

        <article class="panel insight-panel">

          <div class="panel-header">

            <div>
              <div class="panel-title">Complexity Hotspots</div>

              <div class="panel-subtitle">
                Functions with the highest measurable complexity
              </div>
            </div>

            <span class="insight-icon violet">⌁</span>

          </div>

          <div id="hotspots-list" class="insight-list">

            <div class="insight-placeholder">
              Run an analysis to discover complexity hotspots.
            </div>

          </div>

        </article>


        <article class="panel insight-panel">

          <div class="panel-header">

            <div>
              <div class="panel-title">Circular Dependencies</div>

              <div class="panel-subtitle">
                Strongly connected source groups
              </div>
            </div>

            <span class="insight-icon red">↻</span>

          </div>

          <div id="cycles-list" class="insight-list">

            <div class="insight-placeholder">
              Circular dependency analysis will appear here.
            </div>

          </div>

        </article>


        <article class="panel insight-panel">

          <div class="panel-header">

            <div>
              <div class="panel-title">Analysis Issues</div>

              <div class="panel-subtitle">
                Files requiring attention
              </div>
            </div>

            <span class="insight-icon amber">!</span>

          </div>

          <div id="issues-list" class="insight-list">

            <div class="insight-placeholder">
              Analysis issues will appear here.
            </div>

          </div>

        </article>

      </div>

    </section>


    <footer class="app-footer">

      <div>
        CODENEBULA <span>·</span> SOFTWARE OBSERVATORY
      </div>

      <div>
        BUILT FOR STRUCTURAL CLARITY
      </div>

    </footer>

  </main>

</div>

`;


// =========================================================
// DOM REFERENCES
// =========================================================

const projectForm = document.querySelector('#project-form');

const projectPathInput = document.querySelector('#project-path');

const analyzeButton = document.querySelector('#analyze-button');

const analyzeButtonLabel = document.querySelector(
  '#analyze-button-label'
);

const notice = document.querySelector('#notice');

const backendStatus = document.querySelector('#backend-status');

const graphCanvas = document.querySelector('#graph-canvas');

const graphEmpty = document.querySelector('#graph-empty');

const inspectorContent = document.querySelector(
  '#inspector-content'
);


function updateZoomDisplay(zoom) {
  const readout = document.querySelector('#graph-zoom-level');

  if (readout && Number.isFinite(zoom)) {
    readout.textContent = `${Math.round(zoom * 100)}%`;
  }
}


// =========================================================
// NOTIFICATIONS
// =========================================================

function showNotice(message, type = 'info') {
  notice.textContent = message;
  notice.className = `notice ${type}`;
  notice.hidden = false;
}


function hideNotice() {
  notice.hidden = true;
  notice.textContent = '';
}


// =========================================================
// BACKEND STATUS
// =========================================================

function updateBackendStatus(online, message = '') {
  backendStatus.innerHTML = `

    <span class="status-dot ${online ? 'online' : 'offline'}"></span>

    <span>
      ${online ? 'Connected to backend' : 'Backend offline'}
    </span>

  `;

  backendStatus.title = message || (
    online ? 'API is healthy.' : 'API is unreachable.'
  );
}


async function refreshBackendStatus() {
  updateBackendStatus(
    false,
    'Checking API connection...'
  );

  try {
    const result = await checkHealth();

    updateBackendStatus(
      result.status === 'healthy',
      result.service
    );

  } catch (error) {
    updateBackendStatus(
      false,
      error.message
    );
  }
}


document.querySelector('#refresh-backend').addEventListener(
  'click',
  refreshBackendStatus
);


// =========================================================
// LOADING STATE
// =========================================================

function setLoading(loading) {
  analyzeButton.disabled = loading;

  analyzeButton.classList.toggle(
    'is-loading',
    loading
  );

  analyzeButtonLabel.textContent = loading
    ? 'Analyzing project...'
    : 'Analyze project';
}


// =========================================================
// SUMMARY METRICS
// =========================================================

function renderSummary(summary = {}) {
  document.querySelector('#stat-files').textContent =
    formatNumber(summary.total_files_scanned);

  document.querySelector('#stat-dependencies').textContent =
    formatNumber(summary.total_dependencies);

  document.querySelector('#stat-functions').textContent =
    formatNumber(summary.total_symbols);

  document.querySelector('#stat-cycles').textContent =
    formatNumber(summary.modules_in_cycles);
}


// =========================================================
// MODULE CONNECTION LISTS
// =========================================================

function renderConnectionList(title, connections) {
  if (connections.length === 0) {
    return `
      <div class="connection-empty">
        No direct connections
      </div>
    `;
  }

  return `

    <div class="connection-group">

      <div class="connection-group-title">

        ${escapeHTML(title)}

        <span>${connections.length}</span>

      </div>

      <div class="connection-items">

        ${connections.map((moduleName) => `

          <button
            type="button"
            class="connection-item"
            data-inspector-module-id="${escapeHTML(moduleName)}"
          >

            <span class="connection-node-dot"></span>

            <span>${escapeHTML(moduleName)}</span>

            <span class="connection-arrow">↗</span>

          </button>

        `).join('')}

      </div>

    </div>

  `;
}


// =========================================================
// LANGUAGE-SPECIFIC METRICS
// =========================================================

function renderMetricRows(rows) {
  const availableRows = rows.filter(
    (row) => row.value !== null && row.value !== undefined
  );

  if (availableRows.length === 0) {
    return `
      <div class="connection-empty">
        No measurable metrics available.
      </div>
    `;
  }

  return `
    <div class="module-metrics-list">

      ${availableRows.map((row) => `
        <div>
          <span>${escapeHTML(row.label)}</span>
          <strong class="${escapeHTML(row.className || '')}">
            ${escapeHTML(formatNumber(row.value))}
          </strong>
        </div>
      `).join('')}

    </div>
  `;
}


function buildModuleMetricRows(language, metrics, nodeData) {
  const rows = [];

  function add(label, value, className = '') {
    if (value !== null && value !== undefined) {
      rows.push({
        label,
        value,
        className,
      });
    }
  }

  const complexity = getMetric(
    metrics,
    'max_function_complexity',
    'max_complexity'
  );

  const complexityClass = complexity === null
    ? ''
    : complexity >= 10
      ? 'severity-high'
      : complexity >= 5
        ? 'severity-medium'
        : 'severity-low';

  add(
    'Total lines',
    getMetric(metrics, 'total_lines')
  );

  if (language === 'python') {
    add(
      'Code lines',
      getMetric(metrics, 'code_lines')
    );

    add(
      'Classes',
      getMetric(metrics, 'class_count', 'total_classes') ??
      nodeData.class_count
    );

    add(
      'Functions',
      getMetric(metrics, 'function_count', 'total_functions') ??
      nodeData.function_count
    );

    add(
      'Max complexity',
      complexity,
      complexityClass
    );

    add(
      'Average complexity',
      getMetric(
        metrics,
        'average_function_complexity',
        'average_complexity'
      )
    );

  } else if (language === 'javascript') {
    add(
      'Functions and methods',
      getMetric(metrics, 'function_count') ??
      nodeData.function_count
    );

    add(
      'Classes',
      getMetric(metrics, 'class_count') ??
      nodeData.class_count
    );

    add(
      'Max function complexity',
      complexity,
      complexityClass
    );

    add(
      'Average function complexity',
      getMetric(
        metrics,
        'average_function_complexity',
        'average_complexity'
      )
    );

  } else if (language === 'css') {
    add('CSS rules', getMetric(metrics, 'rule_count'));
    add('Selectors', getMetric(metrics, 'selector_count'));
    add('Declarations', getMetric(metrics, 'declaration_count'));
    add('Class selectors', getMetric(metrics, 'class_selector_count'));
    add('ID selectors', getMetric(metrics, 'id_selector_count'));
    add('At-rules', getMetric(metrics, 'at_rule_count'));
    add('CSS imports', getMetric(metrics, 'import_count'));

  } else if (language === 'html') {
    add('HTML elements', getMetric(metrics, 'element_count'));
    add('Unique element types', getMetric(metrics, 'unique_element_types'));
    add('Unique IDs', getMetric(metrics, 'unique_ids'));
    add('Duplicate IDs', getMetric(metrics, 'duplicate_ids'));
    add('Unique classes', getMetric(metrics, 'unique_classes'));
    add('Forms', getMetric(metrics, 'form_count'));
    add('Script elements', getMetric(metrics, 'script_element_count'));
    add('Link elements', getMetric(metrics, 'link_element_count'));
  }

  return rows;
}


// =========================================================
// SOURCE SYMBOL PRESENTATION
// =========================================================

function getSymbolHeading(language) {
  const headings = {
    python: 'FUNCTIONS AND CLASSES',
    javascript: 'FUNCTIONS AND CLASSES',
    css: 'CSS RULES',
    html: 'HTML ELEMENTS',
  };

  return headings[language] || 'SOURCE SYMBOLS';
}


function renderSourceSymbol(symbol, language) {
  const symbolName = getSymbolLabel(symbol);
  const symbolKind = getSymbolKindLabel(symbol);
  const complexity = getSymbolComplexity(symbol);

  let secondaryText = `${symbolKind} · Line ${symbol.line ?? '—'}`;
  let trailingText = complexity !== null
    ? `CC ${complexity}`
    : '—';

  if (language === 'css') {
    const selectorCount = symbol.metadata?.selector_count;

    secondaryText = `CSS RULE · Line ${symbol.line ?? '—'}`;

    trailingText = selectorCount !== undefined
      ? `${selectorCount} selectors`
      : '—';
  }

  if (language === 'html') {
    const elementId = symbol.metadata?.id;

    const classes = getArray(
      symbol.metadata?.classes
    );

    const details = [];

    if (elementId) {
      details.push(`#${elementId}`);
    }

    for (const className of classes.slice(0, 2)) {
      details.push(`.${className}`);
    }

    secondaryText = details.length > 0
      ? `${symbolKind} · ${details.join(' ')}`
      : `${symbolKind} · Line ${symbol.line ?? '—'}`;

    trailingText = `L${symbol.line ?? '—'}`;
  }

  return `
    <div class="function-item">

      <div>

        <div class="function-name">
          ${escapeHTML(symbolName)}
        </div>

        <div class="function-location">
          ${escapeHTML(secondaryText)}
        </div>

      </div>

      <span class="function-complexity">
        ${escapeHTML(trailingText)}
      </span>

    </div>
  `;
}


function renderSymbolList(module, language) {
  const symbols = getModuleSymbols(module);

  const heading = getSymbolHeading(language);

  if (symbols.length === 0) {
    return `
      <div class="inspector-section-title">
        ${heading}
      </div>

      <div class="function-list">

        <div class="connection-empty">
          No source symbols found.
        </div>

      </div>
    `;
  }

  return `
    <div class="inspector-section-title">
      ${heading}
    </div>

    <div class="function-list">

      ${symbols.slice(0, 12).map((symbol) => (
        renderSourceSymbol(symbol, language)
      )).join('')}

      ${symbols.length > 12 ? `
        <div class="connection-empty">
          Showing 12 of ${symbols.length} symbols.
        </div>
      ` : ''}

    </div>
  `;
}


// =========================================================
// RESOURCE REFERENCE PRESENTATION
// =========================================================

function renderResourceReferences(moduleName) {
  const resources = getArray(currentAnalysis?.resource_edges)
    .filter((edge) => edge.source === moduleName);

  if (resources.length === 0) {
    return '';
  }

  return `
    <div class="inspector-section-title">
      RESOURCE REFERENCES
    </div>

    <div class="function-list">

      ${resources.slice(0, 8).map((resource) => `
        <div class="function-item">

          <div>

            <div class="function-name">
              ${escapeHTML(resource.target)}
            </div>

            <div class="function-location">
              ${escapeHTML(resource.reference_type)}
              · Line ${escapeHTML(resource.line ?? '—')}
            </div>

          </div>

          <span class="function-complexity">
            RESOURCE
          </span>

        </div>
      `).join('')}

      ${resources.length > 8 ? `
        <div class="connection-empty">
          Showing 8 of ${resources.length} references.
        </div>
      ` : ''}

    </div>
  `;
}


// =========================================================
// CHANGE IMPACT REPORT
// =========================================================

function renderImpactResults(result) {
  const container = document.querySelector(
    '#impact-results'
  );

  if (!container) {
    return;
  }

  const summary = result.summary ?? {};

  const affectedModules = getArray(
    result.affected_modules
  );

  const directCount = summary.direct_dependents ?? 0;

  const transitiveCount = summary.transitive_dependents ?? 0;

  const affectedCount = summary.total_affected_modules ?? 0;

  const blastRadius = summary.blast_radius_percentage ?? 0;

  const cycleComponent = getArray(
    result.circular_dependency_component
  );

  const parsingIssues = getArray(
    result.parsing_issues
  );


  // No affected modules.
  if (affectedCount === 0) {
    container.innerHTML = `

      <div class="impact-empty">

        <span class="impact-clean-icon">✓</span>

        <strong>No dependent modules detected</strong>

        <p>
          No other discovered project module directly or
          transitively depends on this module.
        </p>

      </div>

      ${renderImpactLimitations(parsingIssues)}

    `;

    return;
  }


  // Severity is a descriptive blast-radius indicator,
  // not a prediction of failure.
  const severityClass =
    blastRadius >= 50
      ? 'impact-severity-high'
      : blastRadius >= 20
        ? 'impact-severity-medium'
        : 'impact-severity-low';


  container.innerHTML = `

    <div class="impact-summary-grid">

      <div class="impact-summary-card">

        <span>BLAST RADIUS</span>

        <strong class="${severityClass}">
          ${formatPercentage(blastRadius)}
        </strong>

      </div>


      <div class="impact-summary-card">

        <span>AFFECTED MODULES</span>

        <strong>${formatNumber(affectedCount)}</strong>

      </div>


      <div class="impact-summary-card">

        <span>DIRECT</span>

        <strong class="impact-direct-text">
          ${formatNumber(directCount)}
        </strong>

      </div>


      <div class="impact-summary-card">

        <span>TRANSITIVE</span>

        <strong class="impact-transitive-text">
          ${formatNumber(transitiveCount)}
        </strong>

      </div>

    </div>


    <div class="impact-visual-status">

      <span class="impact-status-dot"></span>

      IMPACT HIGHLIGHTING ACTIVE

    </div>


    <div class="impact-ranking-heading">

      <span>AFFECTED MODULES</span>

      <span>${affectedModules.length} RESULTS</span>

    </div>


    <div class="impact-module-list">

      ${affectedModules.map((module) => `

        <button
          type="button"
          class="impact-module-row ${module.relationship === 'direct'
            ? 'direct'
            : 'transitive'
          }"
          data-impact-module-id="${escapeHTML(module.module_name)}"
        >

          <span class="impact-rank">
            #${escapeHTML(module.priority_rank ?? '—')}
          </span>

          <span class="impact-module-details">

            <strong>
              ${escapeHTML(module.module_name)}
            </strong>

            <span>
              ${escapeHTML(module.path)}
            </span>

          </span>

          <span class="impact-module-meta">

            <span class="impact-relationship">
              ${escapeHTML(module.relationship)}
            </span>

            <span class="impact-distance">
              Distance ${escapeHTML(module.dependency_distance ?? '—')}
            </span>

          </span>

        </button>

      `).join('')}

    </div>


    ${cycleComponent.length > 0 ? `

      <div class="impact-cycle-warning">

        <strong>
          Selected module participates in a circular dependency
        </strong>

        <p>
          ${cycleComponent.map(escapeHTML).join(' ↔ ')}
        </p>

      </div>

    ` : ''}


    ${renderImpactLimitations(parsingIssues)}

  `;
}


function renderImpactLimitations(parsingIssues = []) {
  return `

    <div class="impact-disclaimer">

      Potential impact is based on static code dependency relationships.
      It does not guarantee that every affected module will fail
      after a modification. Dynamic imports and runtime behavior
      may not be captured. Resource references are not treated as
      code dependencies in Change Impact Analysis.

    </div>


    ${parsingIssues.length > 0 ? `

      <div class="impact-parsing-warning">

        ${parsingIssues.length} file(s) could not be parsed
        during this impact analysis. Results may be incomplete.

      </div>

    ` : ''}

  `;
}


// =========================================================
// MODULE INSPECTOR
// =========================================================

function renderInspector(nodeData = null) {

  // Invalidate any impact request for a previously selected module.
  impactRequestToken++;

  currentSelectedModule = nodeData?.module_name ?? null;


  if (!nodeData || !currentAnalysis) {
    inspectorContent.innerHTML = `

      <div class="inspector-empty">

        <div class="inspector-empty-icon">◇</div>

        <h3>No module selected</h3>

        <p>
          Select any node in the dependency galaxy
          to inspect its architecture.
        </p>

      </div>

    `;

    return;
  }


  const moduleName = nodeData.module_name;

  const module = getModuleById(moduleName);


  const incoming = getArray(currentAnalysis.edges)

    .filter((edge) => edge.target === moduleName)

    .map((edge) => edge.source);


  const outgoing = getArray(currentAnalysis.edges)

    .filter((edge) => edge.source === moduleName)

    .map((edge) => edge.target);


  const metrics = module?.metrics ?? {};

  const language = getModuleLanguage(module, nodeData);

  const languageLabel = getLanguageLabel(language);

  const languageIcon = getLanguageIcon(language);


  const metricRows = buildModuleMetricRows(
    language,
    metrics,
    nodeData
  );


  const betweenness = nodeData.betweenness_centrality;

  const inDegreeCentrality = nodeData.in_degree_centrality;


  inspectorContent.innerHTML = `

    <div class="selected-module">

      <div class="module-file-icon">
        ${escapeHTML(languageIcon)}
      </div>

      <div class="module-name">
        ${escapeHTML(
          nodeData.label ||
          getModuleLabel(moduleName, nodeData.path)
        )}
      </div>

      <div class="module-full-name">
        ${escapeHTML(moduleName)}
      </div>

      <div class="module-path">
        ${escapeHTML(nodeData.path)}
      </div>

      <div class="module-full-name">
        ${escapeHTML(languageLabel)}
      </div>

      ${nodeData.is_in_cycle ? `

        <span class="module-cycle-badge">
          Circular dependency detected
        </span>

      ` : ''}

    </div>


    <div class="inspector-section-title">
      DEPENDENCY STRUCTURE
    </div>


    <div class="inspector-stat-grid">

      <div class="inspector-stat">
        <span>Fan-in</span>
        <strong>${formatNumber(nodeData.fan_in)}</strong>
      </div>

      <div class="inspector-stat">
        <span>Fan-out</span>
        <strong>${formatNumber(nodeData.fan_out)}</strong>
      </div>

      <div class="inspector-stat">
        <span>Betweenness</span>
        <strong>
          ${formatDecimal(betweenness)}
        </strong>
      </div>

      <div class="inspector-stat">
        <span>In-degree centrality</span>
        <strong>
          ${formatDecimal(inDegreeCentrality)}
        </strong>
      </div>

    </div>


    <div class="inspector-section-title">
      ${language === 'css' || language === 'html'
        ? 'STRUCTURAL METRICS'
        : 'CODE METRICS'
      }
    </div>


    ${renderMetricRows(metricRows)}


    <div class="inspector-section-title">
      CONNECTIONS
    </div>


    ${renderConnectionList('DEPENDS ON', outgoing)}


    ${renderConnectionList('DEPENDED UPON BY', incoming)}


    ${renderSymbolList(module, language)}


    ${renderResourceReferences(moduleName)}


    <div class="impact-action-section">

      <div class="inspector-section-title">
        CHANGE IMPACT ANALYSIS
      </div>

      <p class="impact-intro">
        Explore which other modules may be affected
        by modifying this source file.
      </p>

      <button
        id="analyze-impact-button"
        class="impact-action-button"
        type="button"
        data-module-name="${escapeHTML(moduleName)}"
      >

        <span class="impact-button-icon">⌘</span>

        <span>Analyze Impact</span>

        <span class="impact-button-arrow">↗</span>

      </button>

      <div
        id="impact-results"
        aria-live="polite"
      >

        <div class="impact-placeholder">
          Run an impact analysis to calculate the potential blast radius.
        </div>

      </div>

    </div>

  `;
}


// =========================================================
// IMPACT ANALYSIS REQUEST
// =========================================================

async function runImpactAnalysis(moduleName) {

  if (!currentAnalysis) {
    showNotice(
      'Analyze a project before requesting impact analysis.',
      'error'
    );

    return;
  }


  const projectPath = currentAnalysis.project_path;

  const button = document.querySelector(
    '#analyze-impact-button'
  );

  const resultsContainer = document.querySelector(
    '#impact-results'
  );


  if (!button || !resultsContainer) {
    return;
  }


  // Unique request token prevents outdated responses
  // from overwriting a newer selection.
  const requestToken = ++impactRequestToken;


  button.disabled = true;

  button.classList.add('is-loading');

  button.innerHTML = `
    <span class="impact-spinner"></span>
    <span>Calculating impact...</span>
  `;


  resultsContainer.innerHTML = `

    <div class="impact-loading">

      <div class="impact-loading-orbit"></div>

      <strong>Tracing dependency paths</strong>

      <p>
        Re-scanning project source files and calculating
        direct and transitive dependents.
      </p>

    </div>

  `;


  try {

    const result = await analyzeProjectImpact(
      projectPath,
      moduleName
    );


    // Ignore stale responses.
    if (
      requestToken !== impactRequestToken ||
      currentSelectedModule !== moduleName
    ) {
      return;
    }


    currentImpact = result;


    const graphUpdated = graphControls?.highlightImpact(
      result
    );


    renderImpactResults(result);


    if (graphUpdated === false) {

      showNotice(
        'Impact results were calculated, but the graph could not highlight the selected module.',
        'info'
      );

    } else {

      showNotice(
        `Impact analysis complete: ${formatNumber(
          result.summary?.total_affected_modules
        )} potentially affected modules identified.`,
        'success'
      );

    }


  } catch (error) {

    if (requestToken !== impactRequestToken) {
      return;
    }

    resultsContainer.innerHTML = `

      <div class="impact-error">
        ${escapeHTML(error.message)}
      </div>

    `;


  } finally {

    if (requestToken === impactRequestToken) {

      const currentButton = document.querySelector(
        '#analyze-impact-button'
      );

      if (currentButton) {

        currentButton.disabled = false;

        currentButton.classList.remove('is-loading');

        currentButton.innerHTML = `

          <span class="impact-button-icon">⌘</span>

          <span>Analyze Impact Again</span>

          <span class="impact-button-arrow">↗</span>

        `;

      }

    }

  }

}


// =========================================================
// COMPLEXITY HOTSPOTS
// =========================================================

function renderHotspots(modules) {

  const hotspots = getArray(modules)

    .filter((module) => {
      const complexity = getMetric(
        module.metrics,
        'max_function_complexity',
        'max_complexity'
      );

      return (
        complexity !== null &&
        Number(complexity) > 0
      );
    })

    .sort((a, b) => {

      const complexityA = Number(
        getMetric(
          a.metrics,
          'max_function_complexity',
          'max_complexity'
        )
      );

      const complexityB = Number(
        getMetric(
          b.metrics,
          'max_function_complexity',
          'max_complexity'
        )
      );

      if (complexityB !== complexityA) {
        return complexityB - complexityA;
      }


      const linesA = Number(
        getMetric(a.metrics, 'total_lines') ?? 0
      );

      const linesB = Number(
        getMetric(b.metrics, 'total_lines') ?? 0
      );

      return linesB - linesA;

    })

    .slice(0, 6);


  const container = document.querySelector(
    '#hotspots-list'
  );


  if (hotspots.length === 0) {

    container.innerHTML = `

      <div class="insight-placeholder">
        No measurable function complexity was found.
      </div>

    `;

    return;
  }


  container.innerHTML = hotspots.map((module) => {

    const complexity = Number(
      getMetric(
        module.metrics,
        'max_function_complexity',
        'max_complexity'
      )
    );


    const severityClass = complexity >= 10
      ? 'severity-high'
      : complexity >= 5
        ? 'severity-medium'
        : 'severity-low';


    const language = getModuleLanguage(module);

    const icon = getLanguageIcon(language);


    return `

      <button
        type="button"
        class="hotspot-row"
        data-module-id="${escapeHTML(module.module_name)}"
      >

        <div class="hotspot-file-icon">
          ${escapeHTML(icon)}
        </div>

        <div class="hotspot-details">

          <div class="hotspot-name">
            ${escapeHTML(module.module_name)}
          </div>

          <div class="hotspot-path">
            ${formatNumber(
              getMetric(module.metrics, 'total_lines')
            )} lines
          </div>

        </div>

        <span class="complexity-badge ${severityClass}">
          CC ${formatNumber(complexity)}
        </span>

      </button>

    `;

  }).join('');

}


// =========================================================
// CIRCULAR DEPENDENCIES
// =========================================================

function renderCycles(circularDependencies) {

  const container = document.querySelector(
    '#cycles-list'
  );

  const cycles = getArray(circularDependencies);


  if (cycles.length === 0) {

    container.innerHTML = `

      <div class="clean-state">

        <span class="clean-check">✓</span>

        <div>

          <strong>No circular dependencies</strong>

          <p>
            No cyclic source groups were detected.
          </p>

        </div>

      </div>

    `;

    return;
  }


  container.innerHTML = cycles.map(
    (component, index) => `

      <div class="cycle-group">

        <div class="cycle-heading">

          <span>GROUP ${index + 1}</span>

          <span>${component.length} MODULES</span>

        </div>

        <div class="cycle-modules">

          ${component.map((moduleName) => `

            <button
              type="button"
              class="cycle-module"
              data-module-id="${escapeHTML(moduleName)}"
            >

              ${escapeHTML(moduleName)}

            </button>

          `).join('')}

        </div>

      </div>

    `
  ).join('');

}


// =========================================================
// ANALYSIS ISSUES
// =========================================================

function renderIssues(issues) {

  const container = document.querySelector(
    '#issues-list'
  );

  const issueList = getArray(issues);


  if (issueList.length === 0) {

    container.innerHTML = `

      <div class="clean-state">

        <span class="clean-check">✓</span>

        <div>

          <strong>No analysis issues</strong>

          <p>
            All discovered files were processed.
          </p>

        </div>

      </div>

    `;

    return;
  }


  container.innerHTML = issueList.map((issue) => `

    <div class="issue-row">

      <div class="issue-icon">!</div>

      <div class="issue-details">

        <strong>
          ${escapeHTML(issue.path)}
        </strong>

        <p>
          ${escapeHTML(issue.stage)}
          ·
          ${escapeHTML(issue.error_type)}
        </p>

        <div class="issue-message">
          ${escapeHTML(issue.message)}
        </div>

      </div>

    </div>

  `).join('');

}


// =========================================================
// COMPLETE ANALYSIS RENDERING
// =========================================================

function renderAnalysis(analysis) {

  currentAnalysis = analysis;

  currentImpact = null;

  currentSelectedModule = null;

  impactRequestToken++;


  const nodes = getArray(analysis.nodes);

  const modules = getArray(analysis.modules);

  const edges = getArray(analysis.edges);

  const counts = getLanguageCounts(analysis);


  const languageDescription = getLanguageDescription(counts);


  document.querySelector(
    '#graph-subtitle'
  ).textContent = (
    `${analysis.project_name} · ${languageDescription}`
  );


  document.querySelector(
    '#graph-count'
  ).textContent = (
    `${formatNumber(nodes.length)} MODULES`
  );


  renderSummary(analysis.summary ?? {});


  renderHotspots(modules);


  renderCycles(
    analysis.circular_dependencies
  );


  renderIssues(
    analysis.issues
  );


  // Clean up the previous graph.
  if (graphControls) {

    graphControls.destroy();

    graphControls = null;

  }


  graphEmpty.hidden = nodes.length > 0;


  if (nodes.length === 0) {

    graphEmpty.querySelector('h3').textContent =
      'No supported source files discovered';

    graphEmpty.querySelector('p').textContent =
      'The selected folder does not contain analyzable Python, JavaScript, CSS or HTML source files.';

  } else {

    graphControls = createDependencyGraph(

      graphCanvas,

      {
        ...analysis,
        nodes,
        edges,
      },

      {

        onNodeSelect: renderInspector,

        onBackgroundTap: () => {
          renderInspector(null);
        },

        onZoomChange: updateZoomDisplay,

      }

    );

  }


  renderInspector(null);

}


// =========================================================
// PROJECT ANALYSIS REQUEST
// =========================================================

projectForm.addEventListener(

  'submit',

  async (event) => {

    event.preventDefault();


    const projectPath = projectPathInput.value.trim();


    if (!projectPath) {

      showNotice(
        'Please enter a valid project directory.',
        'error'
      );

      return;

    }


    setLoading(true);

    hideNotice();


    try {

      const analysis = await analyzeProject(
        projectPath
      );


      renderAnalysis(analysis);


      const parsedFiles = getTotalSourceFiles(analysis);

      const failedFiles =
        analysis.summary?.failed_files ??
        analysis.summary?.files_failed ??
        0;


      const languageCounts = getLanguageCounts(analysis);

      const languagesFound = [
        languageCounts.python ? 'Python' : null,
        languageCounts.javascript ? 'JavaScript' : null,
        languageCounts.css ? 'CSS' : null,
        languageCounts.html ? 'HTML' : null,
      ].filter(Boolean);


      const languageText = languagesFound.length > 0
        ? languagesFound.join(', ')
        : 'supported source';


      showNotice(

        `Analysis complete. ${formatNumber(
          parsedFiles
        )} source files discovered (${languageText}).${
          failedFiles > 0
            ? ` ${formatNumber(failedFiles)} files could not be processed.`
            : ''
        }`,

        failedFiles > 0 ? 'info' : 'success'

      );


      await refreshBackendStatus();


    } catch (error) {

      showNotice(
        error.message,
        'error'
      );


      if (error.message.toLowerCase().includes('backend')) {

        updateBackendStatus(
          false,
          error.message
        );

      }


    } finally {

      setLoading(false);

    }

  }

);


// =========================================================
// GRAPH CONTROLS
// =========================================================

document.querySelector('#zoom-in-graph').addEventListener(
  'click',
  () => graphControls?.zoomIn()
);


document.querySelector('#zoom-out-graph').addEventListener(
  'click',
  () => graphControls?.zoomOut()
);


document.querySelector('#fit-graph').addEventListener(
  'click',
  () => graphControls?.fit()
);


document.querySelector('#clear-selection').addEventListener(
  'click',
  () => graphControls?.clearSelection()
);


// =========================================================
// INSPECTOR INTERACTIONS
// =========================================================

inspectorContent.addEventListener(

  'click',

  async (event) => {

    // Run impact analysis.
    const impactButton = event.target.closest(
      '#analyze-impact-button'
    );


    if (impactButton) {

      const moduleName = impactButton.dataset.moduleName;

      await runImpactAnalysis(moduleName);

      return;

    }


    // Navigate to a module from the impact report.
    const impactModuleButton = event.target.closest(
      '[data-impact-module-id]'
    );


    if (impactModuleButton) {

      graphControls?.focusNode(
        impactModuleButton.dataset.impactModuleId
      );

      return;

    }


    // Navigate to an incoming or outgoing dependency.
    const connectionButton = event.target.closest(
      '[data-inspector-module-id]'
    );


    if (connectionButton) {

      graphControls?.focusNode(
        connectionButton.dataset.inspectorModuleId
      );

    }

  }

);


// =========================================================
// INSIGHT NAVIGATION
// =========================================================

function handleModuleNavigation(event) {

  const button = event.target.closest(
    '[data-module-id]'
  );


  if (!button || !graphControls) {
    return;
  }


  graphControls.focusNode(
    button.dataset.moduleId
  );


  document.querySelector(
    '#dependency-graph'
  ).scrollIntoView({

    behavior: 'smooth',

    block: 'center',

  });

}


document.querySelector(
  '#hotspots-list'
).addEventListener(
  'click',
  handleModuleNavigation
);


document.querySelector(
  '#cycles-list'
).addEventListener(
  'click',
  handleModuleNavigation
);


// =========================================================
// SIDEBAR NAVIGATION
// =========================================================

document.querySelectorAll('.nav-item').forEach((link) => {

  link.addEventListener('click', () => {

    document.querySelectorAll('.nav-item').forEach(
      (item) => item.classList.remove('active')
    );

    link.classList.add('active');

  });

});


// =========================================================
// CLEANUP
// =========================================================

window.addEventListener(

  'beforeunload',

  () => {

    graphControls?.destroy();

  }

);


// =========================================================
// INITIALIZATION
// =========================================================

projectPathInput.value = DEFAULT_PROJECT_PATH;

refreshBackendStatus();
