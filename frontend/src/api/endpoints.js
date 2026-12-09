import { apiClient } from './client';

export const authApi = {
  login: (credentials) => apiClient.post('/auth/login', credentials),
  register: (data) => apiClient.post('/auth/register', data),
  getMe: () => apiClient.get('/auth/me'),
  logout: () => apiClient.post('/auth/logout'),
};

export const invoicesApi = {
  list: (params) => apiClient.get('/invoices', params),
  get: (id) => apiClient.get(`/invoices/${id}`),
  upload: (formData) => apiClient.upload('/invoices/upload', formData),
  update: (id, data) => apiClient.put(`/invoices/${id}`, data),
  approve: (id, notes = '') => apiClient.post(`/invoices/${id}/approve`, { notes }),
  reject: (id, notes = '') => apiClient.post(`/invoices/${id}/reject`, { notes }),
  getValidation: (id) => apiClient.get(`/invoices/${id}/validation`),
  getMatching: (id) => apiClient.get(`/invoices/${id}/matching`),
  getDuplicates: (id) => apiClient.get(`/invoices/${id}/duplicates`),
  getRisk: (id) => apiClient.get(`/invoices/${id}/risk`),
  reprocess: (id) => apiClient.post(`/invoices/${id}/reprocess`),
};

export const purchaseOrdersApi = {
  list: (params) => apiClient.get('/purchase-orders', params),
  get: (id) => apiClient.get(`/purchase-orders/${id}`),
  upload: (formData) => apiClient.upload('/purchase-orders/upload', formData),
  match: (poId, invoiceId) => apiClient.post(`/purchase-orders/${poId}/match`, { invoice_id: invoiceId }),
};

export const vendorsApi = {
  list: (params) => apiClient.get('/vendors', params),
  get: (id) => apiClient.get(`/vendors/${id}`),
  create: (data) => apiClient.post('/vendors', data),
  update: (id, data) => apiClient.put(`/vendors/${id}`, data),
};

export const dashboardApi = {
  getOverview: () => apiClient.get('/dashboard/overview'),
  getMetrics: () => apiClient.get('/dashboard/metrics'),
  getVolumeOverTime: (params) => apiClient.get('/dashboard/volume', params),
  getVendorSummary: () => apiClient.get('/dashboard/vendors'),
  getRiskDistribution: () => apiClient.get('/dashboard/risk-distribution'),
};

export const reportsApi = {
  getInvoiceReport: (filters) => apiClient.get('/reports/invoices', filters),
  getVendorReport: (filters) => apiClient.get('/reports/vendors', filters),
  getMatchReport: (filters) => apiClient.get('/reports/matching', filters),
  exportCsv: (reportType, filters) =>
    apiClient.download(`/reports/export/${reportType}`, filters, `${reportType}_report_${new Date().toISOString().slice(0, 10)}.csv`),
};

export const auditApi = {
  getLogs: (params) => apiClient.get('/audit/logs', params),
  getReviewHistory: (invoiceId) => apiClient.get(`/audit/reviews/${invoiceId}`),
};

export const settingsApi = {
  getCompany: () => apiClient.get('/company/me'),
  updateCompany: (data) => apiClient.put('/company/me', data),
  updateProfile: (data) => apiClient.put('/auth/profile', data),
};

export default {
  auth: authApi,
  invoices: invoicesApi,
  purchaseOrders: purchaseOrdersApi,
  vendors: vendorsApi,
  dashboard: dashboardApi,
  reports: reportsApi,
  audit: auditApi,
  settings: settingsApi,
};
