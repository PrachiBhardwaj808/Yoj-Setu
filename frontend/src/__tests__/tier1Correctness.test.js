import test from 'node:test';
import assert from 'node:assert/strict';
import { EMPTY_PROFILE, calculateProfileCompletion } from '../utils/profileUtils.js';
import { mockSchemes } from '../data/mockSchemes.js';
import { getEligibilitySummary } from '../services/eligibilityService.js';
import api from '../services/api.js';

globalThis.localStorage = {
  getItem: () => null,
  removeItem: () => {},
};

test('EMPTY_PROFILE does not fabricate socioeconomic or document defaults', () => {
  assert.equal(EMPTY_PROFILE.electricity_connection, '');
  assert.equal(EMPTY_PROFILE.cooking_fuel, '');
  assert.equal(EMPTY_PROFILE.tribal_status, '');
  assert.equal(EMPTY_PROFILE.senior_citizen_in_household, '');
  assert.equal(EMPTY_PROFILE.disability_in_household, '');
  assert.equal(EMPTY_PROFILE.pregnant_woman_in_household, '');
  assert.equal(EMPTY_PROFILE.has_aadhaar, '');
  assert.equal(EMPTY_PROFILE.has_caste_certificate, '');
  assert.equal(EMPTY_PROFILE.has_disability_certificate, '');
  assert.equal(EMPTY_PROFILE.has_land_document, '');
  assert.equal(calculateProfileCompletion(EMPTY_PROFILE), 0);
});

test('mockSchemes explicitly flag demo and review metadata', () => {
  for (const scheme of mockSchemes) {
    assert.equal(scheme.is_demo_data, true);
    assert.equal(scheme.verification_status, 'needs_review');
    assert.ok(scheme.source_name);
    assert.ok(scheme.source_url.startsWith('https://'));
    assert.ok(scheme.rule_version);
    assert.ok(scheme.trust_note);
  }
});

test('getEligibilitySummary preserves full-dataset totals from backend recommendation response', async () => {
  const originalAdapter = api.defaults.adapter;
  api.defaults.adapter = async (config) => ({
    data: {
      total_evaluated: 6,
      eligible_count: 2,
      insufficient_information_count: 3,
      not_eligible_count: 1,
      high_confidence_count: 1,
      more_to_explore_count: 4,
      returned_count: 1,
      recommendations: [
        {
          scheme_id: 1,
          external_scheme_id: 'SCH-PM-KISAN-001',
          scheme_name: 'PM Kisan Samman Nidhi',
          category: 'Agriculture',
          benefit: '₹6,000 / year',
          status: 'ELIGIBLE',
          match_score: 0,
          priority: 1,
          reason: 'Eligible',
          document_readiness_score: 0,
          documents: [],
        },
      ],
    },
    status: 200,
    statusText: 'OK',
    headers: {},
    config,
    request: {},
  });

  try {
    const summary = await getEligibilitySummary({ state: 'Punjab' }, [], { limit: 1, offset: 0 });
    assert.equal(summary.total_evaluated, 6);
    assert.equal(summary.eligible_count, 2);
    assert.equal(summary.insufficient_information_count, 3);
    assert.equal(summary.recommendations.length, 1);
    assert.equal(summary.recommendations[0].match_score, 0);
  } finally {
    api.defaults.adapter = originalAdapter;
  }
});
