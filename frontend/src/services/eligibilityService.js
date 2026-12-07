/**
 * eligibilityService.js
 * Integrates with FastAPI deterministic eligibility engine and AI recommendation agent.
 */
import { getSchemeRecommendations } from './schemeService';

export async function getEligibilityResults(profile, userDocuments = []) {
  const res = await getSchemeRecommendations(profile || {}, userDocuments);
  if (res && Array.isArray(res.recommendations)) {
    return res.recommendations;
  }
  throw new Error('Unable to load eligibility recommendations from server.');
}
