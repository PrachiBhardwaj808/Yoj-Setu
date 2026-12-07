import { createContext, useContext, useState, useEffect, useCallback, useRef } from 'react';
import { useAuth } from './AuthContext';
import { EMPTY_PROFILE, calculateProfileCompletion } from '../utils/profileUtils';
import {
  getProfile as fetchRemoteProfile,
  saveProfileProgress as persistProfileProgress,
} from '../services/profileService';
import {
  getProfileStorageKey,
  getStorage,
  PROFILE_UPDATED_EVENT,
  TOKEN_KEY,
  isValidUserId,
} from '../utils/storage';

export { EMPTY_PROFILE, calculateProfileCompletion, PROFILE_UPDATED_EVENT };

const ProfileContext = createContext(null);

export function ProfileProvider({ children }) {
  const { user } = useAuth();
  const userId = user?.id;

  const [profile, setProfile] = useState(() => {
    if (!isValidUserId(userId)) return { ...EMPTY_PROFILE };
    const storageKey = getProfileStorageKey(userId);
    const storage = getStorage();
    if (storage && storageKey) {
      try {
        const saved = storage.getItem(storageKey);
        if (saved) {
          const parsed = JSON.parse(saved);
          return parsed.profile ? { ...EMPTY_PROFILE, ...parsed.profile } : { ...EMPTY_PROFILE };
        }
      } catch (err) {
        console.warn(`[ProfileContext] Failed to load initial profile for user ${userId}:`, err);
      }
    }
    return { ...EMPTY_PROFILE };
  });
  const [hydratedUserId, setHydratedUserId] = useState(userId);
  const [profileLoading, setProfileLoading] = useState(false);
  const [profileError, setProfileError] = useState('');

  const [onboardingStep, setOnboardingStep] = useState(() => {
    if (!isValidUserId(userId)) return 1;
    const storageKey = getProfileStorageKey(userId);
    const storage = getStorage();
    if (storage && storageKey) {
      try {
        const saved = storage.getItem(storageKey);
        if (saved) {
          return JSON.parse(saved).step ?? 1;
        }
      } catch {
        return 1;
      }
    }
    return 1;
  });

  const profileRef = useRef(profile);
  const stepRef = useRef(onboardingStep);
  const userIdRef = useRef(userId);

  useEffect(() => {
    profileRef.current = profile;
  }, [profile]);

  useEffect(() => {
    stepRef.current = onboardingStep;
  }, [onboardingStep]);

  useEffect(() => {
    userIdRef.current = userId;
  }, [userId]);

  const loadProfileForUser = useCallback((targetUserId) => {
    if (!isValidUserId(targetUserId)) {
      setProfile({ ...EMPTY_PROFILE });
      setOnboardingStep(1);
      setHydratedUserId(targetUserId);
      profileRef.current = { ...EMPTY_PROFILE };
      stepRef.current = 1;
      return;
    }

    const storageKey = getProfileStorageKey(targetUserId);
    const storage = getStorage();
    if (storage && storageKey) {
      try {
        const saved = storage.getItem(storageKey);
        if (saved) {
          const parsed = JSON.parse(saved);
          const loadedProfile = parsed.profile ? { ...EMPTY_PROFILE, ...parsed.profile } : { ...EMPTY_PROFILE };
          const loadedStep = parsed.step ?? 1;
          setProfile(loadedProfile);
          setOnboardingStep(loadedStep);
          setHydratedUserId(targetUserId);
          profileRef.current = loadedProfile;
          stepRef.current = loadedStep;
          return;
        }
      } catch (err) {
        console.warn(`[ProfileContext] Error parsing profile for user ${targetUserId}:`, err);
      }
    }

    setProfile({ ...EMPTY_PROFILE });
    setOnboardingStep(1);
    setHydratedUserId(targetUserId);
    profileRef.current = { ...EMPTY_PROFILE };
    stepRef.current = 1;
  }, []);

  const refreshProfile = useCallback(async (targetUserId = userIdRef.current) => {
    if (!isValidUserId(targetUserId)) return { ...EMPTY_PROFILE };
    const storage = getStorage();
    const token = storage?.getItem?.(TOKEN_KEY);
    if (!token) return profileRef.current;

    setProfileLoading(true);
    setProfileError('');
    try {
      const remoteProfile = await fetchRemoteProfile(targetUserId);
      if (Object.is(userIdRef.current, targetUserId)) {
        const nextProfile = { ...EMPTY_PROFILE, ...remoteProfile };
        setProfile(nextProfile);
        setHydratedUserId(targetUserId);
        profileRef.current = nextProfile;
      }
      return remoteProfile;
    } catch (err) {
      console.warn(`[ProfileContext] Failed to fetch profile from backend for user ${targetUserId}:`, err);
      if (Object.is(userIdRef.current, targetUserId)) {
        setProfileError('Unable to sync profile from server.');
      }
      return profileRef.current;
    } finally {
      if (Object.is(userIdRef.current, targetUserId)) {
        setProfileLoading(false);
      }
    }
  }, []);

  // Hydrate from cache immediately then sync from PostgreSQL backend whenever user changes
  useEffect(() => {
    loadProfileForUser(userId);
    if (isValidUserId(userId)) {
      refreshProfile(userId);
    } else {
      setProfileLoading(false);
      setProfileError('');
    }
  }, [userId, loadProfileForUser, refreshProfile]);

  useEffect(() => {
    const activeKey = getProfileStorageKey(userId);

    const handleStorage = (e) => {
      if (activeKey && (!e.key || e.key === activeKey)) {
        loadProfileForUser(userId);
      }
    };

    const handleSameTabUpdate = (e) => {
      if (userId && e.detail?.userId === userId) {
        if (e.detail?.profile) {
          const updated = { ...EMPTY_PROFILE, ...e.detail.profile };
          const step = e.detail.step ?? stepRef.current;
          setProfile(updated);
          setOnboardingStep(step);
          profileRef.current = updated;
          stepRef.current = step;
        } else {
          loadProfileForUser(userId);
        }
      }
    };

    if (typeof window !== 'undefined') {
      window.addEventListener('storage', handleStorage);
      window.addEventListener(PROFILE_UPDATED_EVENT, handleSameTabUpdate);
      return () => {
        window.removeEventListener('storage', handleStorage);
        window.removeEventListener(PROFILE_UPDATED_EVENT, handleSameTabUpdate);
      };
    }
  }, [userId, loadProfileForUser]);

  const persist = useCallback((updatedProfile, step) => {
    const activeUserId = userIdRef.current;
    if (!isValidUserId(activeUserId)) {
      return;
    }

    const storageKey = getProfileStorageKey(activeUserId);
    if (!storageKey) return;

    const storage = getStorage();
    if (storage) {
      try {
        storage.setItem(storageKey, JSON.stringify({ profile: updatedProfile, step }));
      } catch (err) {
        console.warn(`[ProfileContext] Failed to persist profile for user ${activeUserId}:`, err);
      }
    }
  }, []);

  const updateProfile = useCallback(async (changes) => {
    const activeUserId = userIdRef.current;
    const merged = { ...profileRef.current, ...changes };

    if (!isValidUserId(activeUserId)) {
      setProfile(merged);
      profileRef.current = merged;
      return merged;
    }

    const storage = getStorage();
    const token = storage?.getItem?.(TOKEN_KEY);
    if (token) {
      const saved = await persistProfileProgress(merged, stepRef.current, activeUserId);
      const nextProfile = { ...EMPTY_PROFILE, ...saved.profile };
      setProfile(nextProfile);
      profileRef.current = nextProfile;
      setProfileError('');
      return nextProfile;
    }

    setProfile(merged);
    profileRef.current = merged;
    persist(merged, stepRef.current);
    return merged;
  }, [persist]);

  const saveStep = useCallback((step) => {
    setOnboardingStep(step);
    stepRef.current = step;
    persist(profileRef.current, step);
  }, [persist]);

  const saveProgress = useCallback(async (updatedProfile, step) => {
    const activeUserId = userId;
    const saved = await persistProfileProgress(updatedProfile, step, activeUserId);
    const nextProfile = { ...EMPTY_PROFILE, ...saved.profile };
    setProfile(nextProfile);
    setOnboardingStep(saved.step);
    setHydratedUserId(activeUserId);
    profileRef.current = nextProfile;
    stepRef.current = saved.step;
    return saved;
  }, [userId]);

  const clearProfile = useCallback(() => {
    const activeUserId = userIdRef.current;
    setProfile({ ...EMPTY_PROFILE });
    setOnboardingStep(1);
    profileRef.current = { ...EMPTY_PROFILE };
    stepRef.current = 1;

    if (isValidUserId(activeUserId)) {
      const storageKey = getProfileStorageKey(activeUserId);
      const storage = getStorage();
      if (storage && storageKey) {
        try {
          storage.removeItem(storageKey);
        } catch {
          // ignore
        }
      }
    }
  }, []);

  const isCurrentUserHydrated = Object.is(hydratedUserId, userId);
  const activeProfile = isCurrentUserHydrated ? profile : { ...EMPTY_PROFILE };
  const activeOnboardingStep = isCurrentUserHydrated ? onboardingStep : 1;
  const completionPercent = calculateProfileCompletion(activeProfile);

  const value = {
    profile: activeProfile,
    onboardingStep: activeOnboardingStep,
    completionPercent,
    profileLoading,
    profileError,
    refreshProfile,
    updateProfile,
    saveStep,
    saveProgress,
    clearProfile,
  };

  return (
    <ProfileContext.Provider value={value}>
      {children}
    </ProfileContext.Provider>
  );
}

export function useProfile() {
  const ctx = useContext(ProfileContext);
  if (!ctx) throw new Error('useProfile must be used within ProfileProvider');
  return ctx;
}
