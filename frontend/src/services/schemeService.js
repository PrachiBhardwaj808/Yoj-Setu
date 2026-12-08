import api from './api.js';
import {
  findSchemeByReference,
  normalizeScheme,
  normalizeSchemes,
} from '../utils/schemeUtils.js';

export const getAllSchemes = async (params = {}) => {
  const response = await api.get('/schemes', { params });

  if (!Array.isArray(response.data)) {
    throw new Error('Backend schemes endpoint returned an invalid catalogue.');
  }
  return normalizeSchemes(response.data);
};

export const getSchemeById = async (id) => {
  if (id === null || id === undefined || String(id).trim() === '') return undefined;
  const requestedId = String(id);

  if (/^\d+$/.test(requestedId)) {
    try {
      const response = await api.get(`/schemes/${requestedId}`);
      return response.data ? normalizeScheme(response.data) : undefined;
    } catch (err) {
      if (err.response?.status === 404) return undefined;
      throw err;
    }
  }

  const catalogue = await getAllSchemes();
  const matchedScheme = findSchemeByReference(requestedId, catalogue);
  if (!matchedScheme) return undefined;

  if (/^\d+$/.test(String(matchedScheme.id)) && matchedScheme.external_scheme_id) {
    try {
      const response = await api.get(`/schemes/${matchedScheme.id}`);
      return response.data ? normalizeScheme(response.data) : undefined;
    } catch (err) {
      if (err.response?.status === 404) return undefined;
      throw err;
    }
  }

  return matchedScheme;
};

export const getSchemeRecommendations = async (
  userProfile,
  userDocuments = [],
  category = null,
  options = {}
) => {
  const res = await api.post('/schemes/recommend', {
    user_profile: userProfile,
    user_documents: userDocuments,
    category: category,
    status_filter: options.statusFilter ?? null,
    sort_by: options.sortBy ?? 'priority',
    sort_order: options.sortOrder ?? 'ASC',
    limit: options.limit ?? 20,
    offset: options.offset ?? 0,
  });
  if (res?.data && Array.isArray(res.data.recommendations)) {
    return res.data;
  }
  throw new Error('Backend recommendation endpoint returned an invalid response.');
};

export const compareSchemes = async (schemeIds) => {
  if (!Array.isArray(schemeIds) || schemeIds.length < 2) {
    throw new Error('Select at least 2 schemes to compare.');
  }
  const res = await api.post('/schemes/compare', { scheme_ids: schemeIds });
  if (res?.data && Array.isArray(res.data.schemes)) {
    return res.data;
  }
  throw new Error('Backend scheme comparison endpoint returned an invalid response.');
};
