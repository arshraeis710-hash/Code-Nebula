
const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'
).replace(/\/+$/, '');


/**
 * Extract a useful error message from an API response.
 *
 * Supports ordinary FastAPI string errors and validation errors.
 */
function extractErrorMessage(data, status) {
  const detail = data?.detail;

  if (typeof detail === 'string' && detail.trim()) {
    return detail;
  }

  if (Array.isArray(detail) && detail.length > 0) {
    return detail
      .map((item) => {
        const location = Array.isArray(item.loc)
          ? item.loc.join('.')
          : '';

        const message = item.msg || 'Invalid request';

        return location
          ? `${location}: ${message}`
          : message;
      })
      .join('\n');
  }

  return `Request failed with status ${status}.`;
}


/**
 * Shared API request handler.
 *
 * Handles:
 * - Request timeouts
 * - Network failures
 * - JSON responses
 * - API errors
 */
async function apiRequest(endpoint, options = {}) {
  const controller = new AbortController();

  const timeout = setTimeout(() => {
    controller.abort();
  }, 120000);

  try {
    const response = await fetch(
      `${API_BASE_URL}${endpoint}`,
      {
        ...options,
        signal: controller.signal,
      }
    );

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
      throw new Error(
        extractErrorMessage(data, response.status)
      );
    }

    return data;

  } catch (error) {
    if (error.name === 'AbortError') {
      throw new Error(
        'The request timed out. Try analyzing a smaller project.'
      );
    }

    if (error instanceof TypeError) {
      throw new Error(
        'Cannot reach the CodeNebula backend. Make sure the backend API is running.'
      );
    }

    throw error;

  } finally {
    clearTimeout(timeout);
  }
}


/**
 * Check whether the CodeNebula backend is operational.
 */
export async function checkHealth() {
  return apiRequest('/api/health', {
    method: 'GET',
  });
}


/**
 * Analyze a complete project.
 *
 * Supports all languages registered by the backend adapters.
 *
 * @param {string} projectPath Absolute project directory.
 */
export async function analyzeProject(projectPath) {
  if (typeof projectPath !== 'string' || !projectPath.trim()) {
    throw new Error(
      'Please enter a valid project directory.'
    );
  }

  return apiRequest('/api/analyze', {
    method: 'POST',

    headers: {
      'Content-Type': 'application/json',
    },

    body: JSON.stringify({
      project_path: projectPath.trim(),
    }),
  });
}


/**
 * Analyze the potential impact of changing a source module.
 *
 * The module identifier may represent a Python, JavaScript,
 * CSS, or HTML source file.
 *
 * @param {string} projectPath Absolute project directory.
 * @param {string} moduleName Source module identifier.
 */
export async function analyzeProjectImpact(
  projectPath,
  moduleName
) {
  if (typeof projectPath !== 'string' || !projectPath.trim()) {
    throw new Error(
      'Please enter a valid project directory.'
    );
  }

  if (typeof moduleName !== 'string' || !moduleName.trim()) {
    throw new Error(
      'Please select a valid source module.'
    );
  }

  return apiRequest('/api/impact', {
    method: 'POST',

    headers: {
      'Content-Type': 'application/json',
    },

    body: JSON.stringify({
      project_path: projectPath.trim(),
      module_name: moduleName.trim(),
    }),
  });
}
