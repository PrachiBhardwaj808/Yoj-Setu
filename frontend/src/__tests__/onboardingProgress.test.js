import test from 'node:test';
import assert from 'node:assert/strict';
import {
  EMPTY_PROFILE,
  calculateProfileCompletion,
  getCompletedOnboardingSections,
} from '../utils/profileUtils.js';
import api from '../services/api.js';
import { getProfile, saveProfileProgress } from '../services/profileService.js';
import { getProfileStorageKey } from '../utils/storage.js';
import { completeOnboardingFlow } from '../utils/onboardingCompletion.js';

function installStorage() {
  const records = new Map();
  const storage = {
    getItem: (key) => records.get(key) ?? null,
    setItem: (key, value) => records.set(key, String(value)),
    removeItem: (key) => records.delete(key),
  };
  globalThis.localStorage = storage;
  globalThis.window = {
    localStorage: storage,
    dispatchEvent: () => true,
  };
  return records;
}

function completeProfile() {
  return {
    ...EMPTY_PROFILE,
    full_name: 'Fictional Test Citizen',
    date_of_birth: '1990-05-15',
    age: 36,
    gender: 'Prefer not to say',
    phone: '9000000001',
    state: 'Rajasthan',
    district: 'Jaipur',
    rural_urban: 'Urban',
    occupation: 'Agricultural worker',
    annual_household_income: '₹1–2.5 lakh',
    social_category: 'Prefer not to say',
    disability_status: 'No',
    bpl_status: 'Not sure',
    minority_status: 'No',
    marital_status: 'Prefer not to say',
    family_size: '1',
    children_count: '0',
    housing_status: 'Rented',
    has_aadhaar: 'Yes',
    has_bank_account: 'No',
    has_ration_card: 'Not sure',
    has_income_certificate: 'No',
    preferred_language: 'English',
    notification_preferences: 'In-app Only',
  };
}

test('Onboarding progress starts empty and partial sections are not complete', () => {
  assert.equal(calculateProfileCompletion(EMPTY_PROFILE), 0);
  assert.deepEqual(getCompletedOnboardingSections(EMPTY_PROFILE), Array(6).fill(false));

  const partialProfile = {
    ...EMPTY_PROFILE,
    full_name: 'Fictional Test Citizen',
    state: 'Rajasthan',
    occupation: 'Farmer',
    social_category: 'OBC',
    family_size: '3',
    has_aadhaar: 'Yes',
  };
  assert.deepEqual(getCompletedOnboardingSections(partialProfile), Array(6).fill(false));
  assert.ok(calculateProfileCompletion(partialProfile) > 0);
  assert.ok(calculateProfileCompletion(partialProfile) < 100);
});

test('Completed onboarding sections and profile percentage use answered fields', () => {
  const profile = completeProfile();
  assert.deepEqual(getCompletedOnboardingSections(profile), Array(6).fill(true));
  assert.equal(calculateProfileCompletion(profile), 100);

  const farmerWithMissingLandHolding = {
    ...profile,
    occupation: 'Farmer',
    land_ownership: 'Own land',
    land_holding: '',
  };
  assert.equal(getCompletedOnboardingSections(farmerWithMissingLandHolding)[2], false);

  const disabilityDetailsMissing = {
    ...profile,
    disability_status: 'Yes',
    disability_percentage: '',
  };
  assert.equal(getCompletedOnboardingSections(disabilityDetailsMissing)[3], false);
});

test('Save Later persistence saves latest values and step under the active user key', async () => {
  const records = installStorage();
  const firstSave = {
    ...EMPTY_PROFILE,
    full_name: 'Fictional Test Citizen',
    state: 'Rajasthan',
  };

  await saveProfileProgress(firstSave, 2, 101);
  const latestValues = { ...firstSave, district: 'Jaipur', block: 'Test Block' };
  await saveProfileProgress(latestValues, 2, 101);

  const key = getProfileStorageKey(101);
  const saved = JSON.parse(records.get(key));
  assert.equal(saved.profile.district, 'Jaipur');
  assert.equal(saved.profile.block, 'Test Block');
  assert.equal(saved.step, 2);
  assert.equal(saved.onboardingComplete, undefined);
  assert.equal((await getProfile(101)).block, 'Test Block');
  assert.equal(records.has(getProfileStorageKey(102)), false);
});

test('Save Later synchronizes the merged profile to the backend for the active user', async () => {
  const records = installStorage();
  records.set('yojsetu_token', 'test-token');
  const originalPut = api.put;
  let request;
  api.put = async (...args) => {
    request = args;
    return { data: {} };
  };

  try {
    await saveProfileProgress({
      ...EMPTY_PROFILE,
      full_name: 'Fictional Test Citizen',
      state: 'Rajasthan',
      district: 'Jaipur',
    }, 2, 101);

    assert.equal(request[0], '/profile/me');
    assert.equal(request[1].full_name, 'Fictional Test Citizen');
    assert.equal(request[1].district, 'Jaipur');
  } finally {
    api.put = originalPut;
  }
});

test('Authenticated profile load and save fail visibly instead of falling back to localStorage', async () => {
  const records = installStorage();
  records.set('yojsetu_token', 'test-token');
  records.set(
    getProfileStorageKey(101),
    JSON.stringify({
      profile: { ...EMPTY_PROFILE, full_name: 'Stale Cached Citizen', state: 'Bihar' },
      step: 2,
    })
  );

  const originalGet = api.get;
  const originalPut = api.put;
  api.get = async () => {
    throw new Error('Backend offline');
  };
  api.put = async () => {
    throw new Error('Backend save failed');
  };

  try {
    await assert.rejects(() => getProfile(101), /Backend offline|Unable to load profile/);
    await assert.rejects(
      () => saveProfileProgress({ ...EMPTY_PROFILE, full_name: 'New Citizen', state: 'Kerala' }, 3, 101),
      /Backend save failed/
    );
    const cached = JSON.parse(records.get(getProfileStorageKey(101)));
    assert.equal(cached.profile.state, 'Bihar');
    assert.equal(cached.step, 2);
  } finally {
    api.get = originalGet;
    api.put = originalPut;
  }
});

test('Onboarding progress survives user switching without cross-account data', async () => {
  const records = installStorage();
  await saveProfileProgress({ ...EMPTY_PROFILE, full_name: 'Fictional User A' }, 3, 101);
  await saveProfileProgress({ ...EMPTY_PROFILE, full_name: 'Fictional User B' }, 2, 102);

  assert.equal((await getProfile(101)).full_name, 'Fictional User A');
  assert.equal((await getProfile(102)).full_name, 'Fictional User B');
  assert.equal(JSON.parse(records.get(getProfileStorageKey(101))).step, 3);
  assert.equal(JSON.parse(records.get(getProfileStorageKey(102))).step, 2);
});

test('Missing session and malformed saved data fail safely without shared-key writes', async () => {
  const records = installStorage();
  await assert.rejects(saveProfileProgress({ full_name: 'No session' }, 1, null), /No authenticated user session/);
  assert.equal(records.size, 0);

  const key = getProfileStorageKey(101);
  records.set(key, '{malformed');
  await assert.rejects(saveProfileProgress({ full_name: 'Overwrite attempt' }, 2, 101));
  assert.equal(records.get(key), '{malformed');
  assert.equal(getProfileStorageKey(null), null);
});

test('Onboarding completion saves first, then marks complete and shows success', async () => {
  const calls = [];
  const didComplete = await completeOnboardingFlow({
    saveProgress: async () => {
      calls.push('save');
      return true;
    },
    markOnboardingComplete: async () => {
      calls.push('complete');
    },
    onComplete: () => calls.push('success'),
  });

  assert.equal(didComplete, true);
  assert.deepEqual(calls, ['save', 'complete', 'success']);
});

test('Failed onboarding completion does not show success or hide the failure', async () => {
  const calls = [];
  await assert.rejects(
    completeOnboardingFlow({
      saveProgress: async () => {
        calls.push('save');
        return true;
      },
      markOnboardingComplete: async () => {
        calls.push('complete');
        throw new Error('completion request failed');
      },
      onComplete: () => calls.push('success'),
    }),
    /completion request failed/
  );

  assert.deepEqual(calls, ['save', 'complete']);
});

test('Unsuccessful profile save prevents the completion request', async () => {
  let completionCalls = 0;
  const didComplete = await completeOnboardingFlow({
    saveProgress: async () => false,
    markOnboardingComplete: async () => {
      completionCalls++;
    },
    onComplete: () => assert.fail('completion must not be shown after a failed save'),
  });

  assert.equal(didComplete, false);
  assert.equal(completionCalls, 0);
});
