const API_BASE_URL = import.meta.env.VITE_API_URL || '/api/v1';

export class ApiError extends Error {
  constructor(message, status, data) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.data = data;
  }
}

/**
 * Builds a query string from an object of params.
 */
function buildQueryString(params) {
  if (!params) return '';
  const searchParams = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== '') {
      searchParams.append(key, value);
    }
  }
  const queryString = searchParams.toString();
  return queryString ? `?${queryString}` : '';
}

/**
 * Core HTTP client wrapping fetch with token injection, error extraction,
 * and JSON/multipart support.
 */
export async function request(endpoint, options = {}) {
  const token = localStorage.getItem('invoiceai_token');
  const url = `${API_BASE_URL}${endpoint.startsWith('/') ? endpoint : `/${endpoint}`}`;

  const headers = {
    ...options.headers,
  };

  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  // Handle body: JSON vs FormData
  let body = options.body;
  if (body && !(body instanceof FormData) && typeof body === 'object') {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(body);
  }

  const config = {
    ...options,
    headers,
    body,
  };

  try {
    const response = await fetch(url, config);

    // 401 Unauthorized handling
    if (response.status === 401) {
      localStorage.removeItem('invoiceai_token');
      localStorage.removeItem('invoiceai_user');
      window.dispatchEvent(new CustomEvent('auth:unauthorized'));
      throw new ApiError('Session expired. Please log in again.', 401, null);
    }

    // Handle 204 No Content
    if (response.status === 204) {
      return null;
    }

    // Handle Blob/File responses (e.g. CSV exports)
    const contentType = response.headers.get('content-type') || '';
    if (contentType.includes('text/csv') || contentType.includes('application/octet-stream') || options.responseType === 'blob') {
      if (!response.ok) {
        throw new ApiError('Failed to download file.', response.status);
      }
      return await response.blob();
    }

    const data = await response.json().catch(() => null);

    if (!response.ok) {
      let errorMessage = 'An unexpected error occurred.';
      if (data) {
        if (typeof data.detail === 'string') {
          errorMessage = data.detail;
        } else if (Array.isArray(data.detail)) {
          // Pydantic validation errors
          errorMessage = data.detail.map((err) => `${err.loc ? err.loc.join('.') + ': ' : ''}${err.msg}`).join(', ');
        } else if (data.message) {
          errorMessage = data.message;
        }
      }
      throw new ApiError(errorMessage, response.status, data);
    }

    return data;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    throw new ApiError(error.message || 'Network connection failed.', 0, null);
  }
}

export const apiClient = {
  get(endpoint, params = null, options = {}) {
    const fullUrl = `${endpoint}${buildQueryString(params)}`;
    return request(fullUrl, { method: 'GET', ...options });
  },

  post(endpoint, data = null, options = {}) {
    return request(endpoint, {
      method: 'POST',
      body: data,
      ...options,
    });
  },

  put(endpoint, data = null, options = {}) {
    return request(endpoint, {
      method: 'PUT',
      body: data,
      ...options,
    });
  },

  patch(endpoint, data = null, options = {}) {
    return request(endpoint, {
      method: 'PATCH',
      body: data,
      ...options,
    });
  },

  delete(endpoint, options = {}) {
    return request(endpoint, {
      method: 'DELETE',
      ...options,
    });
  },

  upload(endpoint, formData, options = {}) {
    return request(endpoint, {
      method: 'POST',
      body: formData,
      ...options,
    });
  },

  async download(endpoint, params = null, defaultFilename = 'export.csv') {
    const fullUrl = `${endpoint}${buildQueryString(params)}`;
    const blob = await request(fullUrl, {
      method: 'GET',
      responseType: 'blob',
    });
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', defaultFilename);
    document.body.appendChild(link);
    link.click();
    link.parentNode.removeChild(link);
    window.URL.revokeObjectURL(url);
  },
};

export default apiClient;
