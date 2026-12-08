/**
 * Application tracking service backed exclusively by FastAPI `/applications` (Supabase PostgreSQL).
 */
import api from './api.js';
import { getAllSchemes } from './schemeService.js';
import {
  APPLICATIONS_UPDATED_EVENT,
  TOKEN_KEY,
  getCurrentUserId,
  getStorage,
  isValidUserId,
} from '../utils/storage.js';
import { findSchemeByReference } from '../utils/schemeUtils.js';

export { APPLICATIONS_UPDATED_EVENT };

export const TRACKING_STATUSES = Object.freeze([
  'planning',
  'interested',
  'checking_eligibility',
  'preparing_documents',
  'ready_to_apply',
  'applied_by_user',
  'completed',
]);

function requireAuthenticatedUser(userId) {
  const ownerId = userId ?? getCurrentUserId();
  if (!isValidUserId(ownerId)) {
    throw new Error('Application tracking requires an authenticated user.');
  }
  const storage = getStorage();
  const token = storage?.getItem?.(TOKEN_KEY);
  const currentUserId = getCurrentUserId();
  const matchesCurrentSession = currentUserId === null || String(ownerId) === String(currentUserId);
  if (!token || !matchesCurrentSession) {
    throw new Error('Application tracking requires an authenticated user. Please sign in.');
  }
  return ownerId;
}

function notifyApplicationsUpdated(userId) {
  if (typeof window !== 'undefined' && typeof CustomEvent !== 'undefined') {
    window.dispatchEvent(
      new CustomEvent(APPLICATIONS_UPDATED_EVENT, {
        detail: { userId },
      })
    );
  }
}

function extractApiError(err, fallbackMessage) {
  const detail = err?.response?.data?.detail;
  if (detail) return new Error(detail);
  if (err instanceof Error && err.message) return err;
  return new Error(fallbackMessage);
}

async function getCanonicalScheme(reference) {
  if (reference === null || reference === undefined || String(reference).trim() === '') {
    throw new Error('A valid scheme reference is required to track an application.');
  }
  const schemes = await getAllSchemes();
  const scheme = findSchemeByReference(reference, schemes);
  if (!scheme?.external_scheme_id || !scheme.name) {
    throw new Error(`Scheme "${reference}" is not in the current catalogue.`);
  }
  return scheme;
}

function normalizeApplicationRecord(application, ownerId, schemes) {
  const scheme = findSchemeByReference(
    application.external_scheme_id || application.schemeId,
    schemes
  );
  const extId = application.external_scheme_id || application.schemeId || scheme?.external_scheme_id;
  if (!extId && !scheme) return null;

  const publicId = application.application_id || application.id;
  return {
    ...application,
    id: publicId,
    application_id: application.application_id || publicId,
    userId: ownerId,
    schemeId: extId,
    external_scheme_id: extId,
    schemeName: application.scheme_name || application.schemeName || scheme?.name || extId,
    category: application.category || scheme?.category || 'General',
    benefitAmount: application.benefits || application.benefitAmount || scheme?.benefitAmount || scheme?.benefits || '',
    status: TRACKING_STATUSES.includes(application.status) ? application.status : 'unverified',
    trackedAt: application.created_at || application.trackedAt || new Date().toISOString(),
    updatedAt: application.updated_at || application.updatedAt || application.created_at || new Date().toISOString(),
    trackingType: 'database',
  };
}

export async function getApplications(userId, filters = {}) {
  const ownerId = requireAuthenticatedUser(userId);
  try {
    const [schemes, response] = await Promise.all([
      getAllSchemes(),
      api.get('/applications', {
        params: {
          ...(filters.status && filters.status !== 'all' ? { status: filters.status } : {}),
          ...(filters.search ? { search: filters.search } : {}),
        },
      }),
    ]);

    if (!Array.isArray(response?.data)) {
      throw new Error('Backend applications endpoint returned an invalid response.');
    }

    return response.data
      .map((app) => normalizeApplicationRecord(app, ownerId, schemes))
      .filter(Boolean);
  } catch (err) {
    throw extractApiError(err, 'Unable to load your tracked applications from the server.');
  }
}

export async function getApplicationById(id, userId) {
  const applications = await getApplications(userId);
  return applications.find((application) => String(application.id) === String(id)) ?? null;
}

export async function createApplication(schemeReference, userId) {
  const ownerId = requireAuthenticatedUser(userId);
  const scheme = await getCanonicalScheme(schemeReference);

  try {
    const response = await api.post('/applications', {
      external_scheme_id: scheme.external_scheme_id,
      scheme_id: typeof scheme.id === 'number' ? scheme.id : undefined,
      status: 'planning',
    });
    const created = response?.data;
    if (!created || typeof created !== 'object' || !created.application_id) {
      throw new Error('Backend failed to persist application record.');
    }

    const normalized = normalizeApplicationRecord(created, ownerId, [scheme]);
    notifyApplicationsUpdated(ownerId);
    return normalized;
  } catch (err) {
    throw extractApiError(err, 'Unable to save this scheme to your tracked applications.');
  }
}

export async function updateApplicationStatus(id, status, userId) {
  const ownerId = requireAuthenticatedUser(userId);
  if (!TRACKING_STATUSES.includes(status)) {
    throw new Error(`Unsupported tracking status "${status}".`);
  }

  try {
    const response = await api.patch(`/applications/${encodeURIComponent(id)}`, { status });
    const updatedRow = response?.data;
    if (!updatedRow || typeof updatedRow !== 'object') {
      throw new Error('Backend failed to update application status.');
    }

    const schemes = await getAllSchemes();
    const updated = normalizeApplicationRecord(updatedRow, ownerId, schemes);
    notifyApplicationsUpdated(ownerId);
    return updated;
  } catch (err) {
    throw extractApiError(err, 'Unable to update application status on the server.');
  }
}

export async function deleteApplication(id, userId) {
  const ownerId = requireAuthenticatedUser(userId);
  try {
    await api.delete(`/applications/${encodeURIComponent(id)}`);
    notifyApplicationsUpdated(ownerId);
    return true;
  } catch (err) {
    throw extractApiError(err, 'Unable to remove tracked application from the server.');
  }
}
