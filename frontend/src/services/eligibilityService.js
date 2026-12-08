/**
 * eligibilityService.js
 * Integrates with FastAPI deterministic eligibility engine and recommendation service.
 */
import { getSchemeRecommendations } from './schemeService.js';

export async function getEligibilitySummary(profile, userDocuments = [], options = {}) {
  const res = await getSchemeRecommendations(
    profile || {},
    userDocuments,
    options.category ?? null,
    options
  );
  if (res && Array.isArray(res.recommendations)) {
    return res;
  }
  throw new Error('Unable to load eligibility recommendations from server.');
}

export async function getEligibilityResults(profile, userDocuments = []) {
  const res = await getEligibilitySummary(profile, userDocuments);
  return res.recommendations;
}
