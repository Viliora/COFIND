import { authService } from './authService';

import { API_BASE } from '../config/apiBase.js';
import { clearCatalogCache } from './catalogCache';

function buildQuery(params = {}) {
  const query = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') {
      query.set(key, value);
    }
  });
  const queryString = query.toString();
  return queryString ? `?${queryString}` : '';
}

async function apiCall(endpoint, options = {}) {
  const token = authService.getToken();
  const headers = {
    'Content-Type': 'application/json',
    ...(options.headers || {}),
  };

  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE}${endpoint}`, {
    ...options,
    headers,
  });

  let data = null;
  try {
    data = await response.json();
  } catch {
    data = { status: 'error', message: 'Invalid JSON response from server' };
  }

  if (!response.ok) {
    throw new Error(data?.message || 'Request failed');
  }

  return data;
}

export const adminService = {
  getDashboard() {
    return apiCall('/api/admin/dashboard');
  },

  getUsers(params = {}) {
    return apiCall(`/api/admin/users${buildQuery(params)}`);
  },

  createUser(payload) {
    return apiCall('/api/admin/users', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  updateUser(userId, payload) {
    return apiCall(`/api/admin/users/${userId}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  },

  deleteUser(userId) {
    return apiCall(`/api/admin/users/${userId}`, {
      method: 'DELETE',
    });
  },

  getShops(params = {}) {
    return apiCall(`/api/admin/shops${buildQuery(params)}`);
  },

  getFacilityEntry(placeId) {
    return apiCall(`/api/admin/facilities/${placeId}`);
  },

  updateFacilityEntry(placeId, payload) {
    return apiCall(`/api/admin/facilities/${placeId}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  },

  createShop(payload) {
    return apiCall('/api/admin/shops', {
      method: 'POST',
      body: JSON.stringify(payload),
    }).then((res) => {
      clearCatalogCache();
      return res;
    });
  },

  updateShop(placeId, payload) {
    return apiCall(`/api/admin/shops/${placeId}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }).then((res) => {
      clearCatalogCache();
      return res;
    });
  },

  deleteShop(placeId) {
    return apiCall(`/api/admin/shops/${placeId}`, {
      method: 'DELETE',
    }).then((res) => {
      clearCatalogCache();
      return res;
    });
  },

  refreshShopProsCons(placeId) {
    return apiCall(`/api/admin/shops/${encodeURIComponent(placeId)}/pros-cons/refresh`, {
      method: 'POST',
    });
  },

  getReviews(params = {}) {
    return apiCall(`/api/admin/reviews${buildQuery(params)}`);
  },

  getReviewReports(params = {}) {
    return apiCall(`/api/admin/review-reports${buildQuery(params)}`);
  },

  updateReviewReport(reportId, payload) {
    return apiCall(`/api/admin/review-reports/${reportId}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  },

  deleteReview(reviewId) {
    return apiCall(`/api/admin/reviews/${reviewId}`, {
      method: 'DELETE',
    });
  },

  getSettings() {
    return apiCall('/api/admin/settings');
  },

  getCacheHealth() {
    return apiCall('/api/admin/cache-health');
  },
};
