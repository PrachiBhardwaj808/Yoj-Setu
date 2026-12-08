import { useState, useEffect, useCallback } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useProfile } from '../context/ProfileContext';
import { useLanguage } from '../context/LanguageContext';
import { getEligibilitySummary } from '../services/eligibilityService';
import { getSchemeRouteId } from '../utils/schemeUtils';
import { getApplications } from '../services/applicationService';
import { APPLICATIONS_UPDATED_EVENT } from '../utils/storage';
import {
  AlertTriangleIcon as WarningIcon,
  ArrowRightIcon,
  BotIcon,
  CheckIcon,
  FileTextIcon,
  GraduationCapIcon as GradHatIcon,
  HeartPulseIcon,
  HelpCircleIcon,
  LockIcon,
  MicIcon,
  SearchIcon,
  SproutIcon,
  SunIcon,
  TargetIcon,
  XIcon,
} from '../components/common/Icons';

// Map categories to icons
const CATEGORY_ICONS = {
  Agriculture: SproutIcon,
  Health: HeartPulseIcon,
  Healthcare: HeartPulseIcon,
  Education: GradHatIcon,
  Housing: SunIcon,
  'Solar Energy': SunIcon,
};

const CATEGORIES = ['All', 'Agriculture', 'Education', 'Health', 'Housing', 'Financial Support'];

const CATEGORY_KEYS = {
  All: 'dashboard.all',
  Agriculture: 'dashboard.agriculture',
  Education: 'dashboard.education',
  Health: 'dashboard.health',
  Housing: 'dashboard.housing',
  'Financial Support': 'dashboard.financialSupport',
};

export default function Dashboard() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const { profile, completionPercent } = useProfile();
  const { t } = useLanguage();

  const [recommendations, setRecommendations] = useState([]);
  const [recommendationSummary, setRecommendationSummary] = useState({
    total_evaluated: 0,
    eligible_count: 0,
    insufficient_information_count: 0,
    not_eligible_count: 0,
  });
  const [loading, setLoading] = useState(true);
  const [recommendationsError, setRecommendationsError] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('All');
  const [selectedSchemeModal, setSelectedSchemeModal] = useState(null);
  const [trackedApplications, setTrackedApplications] = useState([]);
  const [trackedApplicationsOwnerId, setTrackedApplicationsOwnerId] = useState(user?.id);
  const [trackerError, setTrackerError] = useState(false);
  const [trackerErrorOwnerId, setTrackerErrorOwnerId] = useState(user?.id);

  const userName = profile?.full_name || user?.full_name || t('profile.citizen', 'Citizen');
  const firstName = userName.split(' ')[0];

  const hour = new Date().getHours();
  const greeting = hour < 12
    ? t('dashboard.greetingMorning', 'Good morning')
    : hour < 17
      ? t('dashboard.greetingAfternoon', 'Good afternoon')
      : t('dashboard.greetingEvening', 'Good evening');

  const loadRecommendations = useCallback(async (isActiveCheck = () => true) => {
    setLoading(true);
    setRecommendationsError('');
    try {
      const summary = await getEligibilitySummary(profile || {});
      if (isActiveCheck()) {
        const recs = summary?.recommendations || [];
        setRecommendations(recs);
        setRecommendationSummary({
          total_evaluated: summary?.total_evaluated ?? recs.length,
          eligible_count: summary?.eligible_count ?? recs.filter(r => r.status === 'ELIGIBLE').length,
          insufficient_information_count:
            summary?.insufficient_information_count ??
            recs.filter(r => r.status === 'INSUFFICIENT_INFORMATION').length,
          not_eligible_count:
            summary?.not_eligible_count ??
            recs.filter(r => r.status === 'NOT_ELIGIBLE').length,
        });
      }
    } catch (err) {
      console.error('Failed to load scheme recommendations:', err);
      if (isActiveCheck()) {
        setRecommendationsError('Unable to load scheme recommendations from the server. Please check backend connectivity and try again.');
      }
    } finally {
      if (isActiveCheck()) setLoading(false);
    }
  }, [profile]);

  useEffect(() => {
    let isMounted = true;
    loadRecommendations(() => isMounted);
    return () => { isMounted = false; };
  }, [loadRecommendations]);

  useEffect(() => {
    let isMounted = true;
    const loadTrackedApplications = async () => {
      if (!user?.id) {
        setTrackedApplications([]);
        setTrackedApplicationsOwnerId(user?.id);
        setTrackerError(false);
        setTrackerErrorOwnerId(user?.id);
        return;
      }

      try {
        const applications = await getApplications(user.id);
        if (isMounted) {
          setTrackedApplications(applications);
          setTrackedApplicationsOwnerId(user.id);
          setTrackerError(false);
          setTrackerErrorOwnerId(user.id);
        }
      } catch (err) {
        console.error('Failed to load local application tracking records:', err);
        if (isMounted) {
          setTrackerError(true);
          setTrackerErrorOwnerId(user.id);
        }
      }
    };
    const handleApplicationsUpdated = (event) => {
      if (String(event.detail?.userId) === String(user?.id)) loadTrackedApplications();
    };

    loadTrackedApplications();
    window.addEventListener(APPLICATIONS_UPDATED_EVENT, handleApplicationsUpdated);
    return () => {
      isMounted = false;
      window.removeEventListener(APPLICATIONS_UPDATED_EVENT, handleApplicationsUpdated);
    };
  }, [user?.id]);

  const filteredRecommendations = selectedCategory === 'All'
    ? recommendations
    : recommendations.filter(r => (r.category || '').toLowerCase().includes(selectedCategory.toLowerCase()));

  const totalEvaluatedCount = recommendationSummary.total_evaluated ?? recommendations.length;
  const eligibleCount = recommendationSummary.eligible_count ?? recommendations.filter(r => r.status === 'ELIGIBLE').length;
  const reviewCount = recommendationSummary.insufficient_information_count ?? recommendations.filter(r => r.status === 'INSUFFICIENT_INFORMATION').length;
  const activeTrackedApplications = Object.is(trackedApplicationsOwnerId, user?.id)
    ? trackedApplications
    : [];
  const activeTrackerError = trackerError && Object.is(trackerErrorOwnerId, user?.id);

  return (
    <div className="space-y-8 pb-10 font-sans">
      {/* Dashboard Greeting Header */}
      <div className="space-y-1">
        <h1 className="text-2xl sm:text-3xl font-semibold text-[#0F1B3D] tracking-tight">
          {greeting}, {firstName}
        </h1>
        <p className="text-sm text-[#64748B]">
          {t('dashboard.subtitle', 'Explore schemes from the catalogue and review how their listed criteria compare with your profile.')}
        </p>
      </div>

      {/* Profile Completion Banner */}
      {completionPercent < 100 && (
        <div className="bg-white border border-[#E2E8F0] rounded-2xl p-5 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 shadow-xs">
          <div className="space-y-1 flex-1">
            <div className="flex items-center gap-3">
              <h3 className="text-sm font-semibold text-[#0F1B3D]">
                {t('dashboard.completeProfile', 'Complete your profile')}
              </h3>
              <span className="text-xs font-semibold text-[#2563EB] bg-blue-50 px-2.5 py-0.5 rounded-full border border-blue-100">
                {completionPercent}% {t('dashboard.completed', 'completed')}
              </span>
            </div>
            <p className="text-xs text-[#64748B]">
              {t('dashboard.completeProfileDesc', 'Add details like landholding and family income to unlock 100% accurate eligibility matching.')}
            </p>
            <div className="w-full max-w-md bg-[#F8FAFC] border border-[#E2E8F0] h-1.5 rounded-full mt-2 overflow-hidden">
              <div className="bg-[#2563EB] h-1.5 rounded-full transition-all duration-500" style={{ width: `${completionPercent}%` }} />
            </div>
          </div >

    <button
      onClick={() => navigate('/onboarding')}
      className="bg-white border border-[#E2E8F0] hover:border-gray-300 text-[#0F1B3D] font-medium text-xs px-4 py-2.5 rounded-xl transition-all shadow-xs shrink-0 cursor-pointer"
    >
      {t('dashboard.completeProfileBtn', 'Complete profile')}
    </button>
          </div >
        )
}

{/* ─── MAIN RECOMMENDATION SECTION ───────────────────────────────────── */ }
<div className="space-y-4">
  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
    <div>
      <h2 className="text-lg font-semibold text-[#0F1B3D] tracking-tight">
        {t('dashboard.recommendedSchemes', 'Recommended Schemes For You')}
      </h2>
      <p className="text-xs text-[#64748B]">
        {t('dashboard.ruleEngineDesc', 'Recommendations are based on the scheme catalogue and your profile information. Confirm details with the official scheme source.')}
      </p>
    </div>

    {/* Filter Pills */}
    <div className="flex items-center gap-2 overflow-x-auto pb-1 scrollbar-none">
      {CATEGORIES.map(cat => (
        <button
          key={cat}
          onClick={() => setSelectedCategory(cat)}
          className={`text-xs font-medium px-3 py-1.5 rounded-xl border transition-all cursor-pointer shrink-0 ${selectedCategory === cat
              ? 'bg-[#0F1B3D] text-white border-[#0F1B3D]'
              : 'bg-white text-[#64748B] border-[#E2E8F0] hover:border-gray-300'
            }`}
        >
          {t(CATEGORY_KEYS[cat] || cat, cat)}
        </button>
      ))}
    </div>
  </div>

  {/* Scheme Cards Grid */}
  {loading ? (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
      {[1, 2, 3, 4].map(n => (
        <div key={n} className="bg-white border border-[#E2E8F0] rounded-2xl p-6 h-64 animate-pulse space-y-4">
          <div className="w-10 h-10 bg-slate-100 rounded-xl" />
          <div className="h-5 bg-slate-100 rounded w-3/4" />
          <div className="h-4 bg-slate-100 rounded w-1/2" />
          <div className="h-12 bg-slate-100 rounded" />
        </div>
      ))}
    </div>
  ) : recommendationsError ? (
    <div role="alert" className="bg-rose-50 border border-rose-200 rounded-2xl p-6 text-sm text-rose-800 flex items-center justify-between gap-4">
      <span>{recommendationsError}</span>
      <button
        type="button"
        onClick={() => loadRecommendations()}
        className="font-semibold underline shrink-0 cursor-pointer"
      >
        {t('common.retry', 'Retry')}
      </button>
    </div>
  ) : filteredRecommendations.length === 0 ? (
    <div className="bg-white border border-[#E2E8F0] rounded-2xl p-8 text-center space-y-3">
      <SearchIcon className="w-8 h-8 text-[#64748B] mx-auto" />
      <p className="text-sm font-semibold text-[#0F1B3D]">{t('dashboard.noSchemesMatch', 'No schemes match this filter')}</p>
      <button
        onClick={() => setSelectedCategory('All')}
        className="text-xs font-medium text-[#2563EB] hover:underline"
      >
        {t('dashboard.resetFilter', 'Reset category filter')}
      </button>
    </div>
  ) : (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
      {filteredRecommendations.map((scheme, idx) => {
        const IconComp = CATEGORY_ICONS[scheme.category] || TargetIcon;
        const isEligible = scheme.status === 'ELIGIBLE';
        const isNeedsReview = scheme.status === 'INSUFFICIENT_INFORMATION';

        return (
          <div
            key={scheme.scheme_id || scheme.external_scheme_id || idx}
            className="bg-white border border-[#E2E8F0] rounded-2xl p-6 flex flex-col justify-between hover:border-blue-300 transition-all shadow-xs group relative overflow-hidden"
          >
            {/* Status accent top bar */}
            <div className={`absolute top-0 left-0 right-0 h-1 ${isEligible ? 'bg-emerald-500' : isNeedsReview ? 'bg-amber-500' : 'bg-rose-500'}`} />

            <div>
              {/* Top Header Row */}
              <div className="flex items-center justify-between mb-4">
                <div className="w-10 h-10 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] text-[#0F1B3D] group-hover:text-[#2563EB] group-hover:bg-blue-50 transition-colors flex items-center justify-center">
                  <IconComp className="w-5 h-5" />
                </div>

                <div className="flex items-center gap-2 flex-wrap justify-end">
                  <span className={`text-[11px] font-semibold px-2 py-1 rounded-md border ${isEligible
                      ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                      : isNeedsReview
                        ? 'bg-amber-50 text-amber-700 border-amber-200'
                        : 'bg-rose-50 text-rose-700 border-rose-200'
                    }`}>
                    {isEligible ? 'Eligible' : isNeedsReview ? 'Needs Info' : 'Not Eligible'}
                  </span>
                  <span className="text-xs font-semibold px-2.5 py-1 rounded-md border bg-slate-50 text-[#0F1B3D] border-slate-200">
                    {t('dashboard.match', '{score}% Match', { score: scheme.match_score ?? 0 })}
                  </span>
                  <span className="text-xs font-medium text-[#2563EB] bg-blue-50 px-2.5 py-1 rounded-md border border-blue-100">
                    {scheme.benefit}
                  </span>
                </div>
              </div>

              {/* Scheme Title & Description */}
              <h3 className="text-base font-semibold text-[#0F1B3D] group-hover:text-[#2563EB] transition-colors">
                {scheme.scheme_name}
              </h3>

              <p className="text-xs text-[#64748B] mt-1.5 leading-relaxed line-clamp-2">
                {scheme.reason || scheme.description}
              </p>

              {/* Why You Qualify Grounded Box */}
              <div className="mt-4 p-3 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-semibold text-[#0F1B3D] flex items-center gap-1.5">
                    {isEligible ? (
                      <CheckIcon className="w-3.5 h-3.5 text-emerald-600" />
                    ) : (
                      <WarningIcon className="w-3.5 h-3.5 text-amber-600" />
                    )}
                    {t('dashboard.whyQualify', 'Why you qualify:')}
                  </span>
                  <span className="text-[10px] text-[#64748B]">{t('dashboard.stateLabel', 'State:')} {scheme.state || t('dashboard.allIndia', 'All India')}</span>
                </div>
                <p className="text-[11px] text-[#64748B] leading-normal">
                  {scheme.reason}
                </p>
              </div>

              {/* Document Readiness Pill Row */}
              {scheme.documents && scheme.documents.length > 0 && (
                <div className="mt-3 flex items-center gap-2 overflow-x-auto text-[11px]">
                  <span className="text-[#64748B] font-medium shrink-0">{t('dashboard.docsLabel', 'Docs:')}</span>
                  {scheme.documents.slice(0, 3).map((d, i) => {
                    const docAvailable = d.status === 'AVAILABLE' || d.is_available === true;
                    const docMissing = d.status === 'MISSING' || d.is_available === false;
                    return (
                      <span
                        key={i}
                        className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full border text-[10px] shrink-0 ${docAvailable
                            ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                            : docMissing
                              ? 'bg-rose-50 text-rose-700 border-rose-200'
                              : 'bg-amber-50 text-amber-700 border-amber-200'
                          }`}
                      >
                        {docAvailable ? (
                          <CheckIcon className="w-3 h-3" />
                        ) : docMissing ? (
                          <XIcon className="w-3 h-3" />
                        ) : (
                          <HelpCircleIcon className="w-3 h-3" />
                        )}
                        <span>{d.name}</span>
                      </span>
                    );
                  })}
                  {scheme.documents.length > 3 && (
                    <span className="text-[10px] text-[#64748B]">{t('dashboard.moreDocs', '+{count} more', { count: scheme.documents.length - 3 })}</span>
                  )}
                </div>
              )}
            </div>

            {/* Footer Card Row */}
            <div className="pt-4 mt-4 border-t border-[#E2E8F0] flex items-center justify-between">
              <span className="text-xs text-[#64748B] flex items-center gap-2">
                <span>{t('dashboard.govtLabel', 'Govt:')} <strong className="text-[#0F1B3D]">{scheme.government_level || t('dashboard.centralGovernment', 'Central')}</strong></span>
                {(scheme.is_demo_data || scheme.verification_status !== 'verified') && (
                  <span className="text-[10px] font-medium px-1.5 py-0.5 rounded bg-amber-50 text-amber-700 border border-amber-200">
                    Demo · Needs Review
                  </span>
                )}
              </span>
              <button
                onClick={() => setSelectedSchemeModal(scheme)}
                className="text-xs font-medium text-[#2563EB] hover:text-blue-700 flex items-center gap-1 transition-colors cursor-pointer"
              >
                <span>{t('dashboard.viewSchemeDetails', 'View scheme details')}</span>
                <ArrowRightIcon className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        );
      })}
    </div>
  )}
</div>

{/* 2-Column Section: Eligibility Summary + Quick Actions */ }
<div className="grid grid-cols-1 lg:grid-cols-12 gap-6">

  {/* Deterministic Engine Summary */}
  <div className="lg:col-span-7 bg-white border border-[#E2E8F0] rounded-2xl p-6 space-y-4 shadow-xs">
    <div className="flex items-center justify-between pb-3 border-b border-[#E2E8F0]">
      <h3 className="text-base font-semibold text-[#0F1B3D]">{t('dashboard.summaryTitle', 'Deterministic Eligibility Summary')}</h3>
      <span className="text-xs text-[#64748B]">{t('dashboard.calculatedByEngine', 'Calculated by rule engine')}</span>
    </div>

    <div className="grid grid-cols-3 gap-4 text-center">
      <div className="p-4 bg-[#F8FAFC] border border-[#E2E8F0] rounded-xl">
        <span className="text-2xl font-bold text-[#0F1B3D]">{totalEvaluatedCount}</span>
        <p className="text-xs text-[#64748B] mt-1">{t('schemes.schemesCount', 'Total Evaluated')}</p>
      </div>

      <div className="p-4 bg-emerald-50 border border-emerald-100 rounded-xl">
        <span className="text-2xl font-bold text-[#16A34A]">{eligibleCount}</span>
        <p className="text-xs text-[#16A34A] font-medium mt-1">{t('dashboard.eligibleSchemes', 'Eligible Schemes')}</p>
      </div>

      <div className="p-4 bg-amber-50 border border-amber-100 rounded-xl">
        <span className="text-2xl font-bold text-amber-600">{reviewCount}</span>
        <p className="text-xs text-amber-700 font-medium mt-1">{t('dashboard.underReviewSchemes', 'Needs Information')}</p>
      </div>
    </div>

    <p className="text-[11px] text-[#64748B] pt-2 border-t border-[#E2E8F0] flex items-start gap-1.5">
      <LockIcon className="w-3.5 h-3.5 text-[#64748B] flex-shrink-0 mt-0.5" />
      <span>
        <strong>{t('dashboard.aiPrincipleTitle', 'AI principle enforced:')}</strong> {t('dashboard.aiPrincipleDescription', 'Rule evaluations are deterministic code based on official scheme attributes. The AI assistant only formats and ranks explanations based on those rules.')}
      </span>
    </p>
  </div>

  {/* Quick Actions */}
  <div className="lg:col-span-5 bg-white border border-[#E2E8F0] rounded-2xl p-6 space-y-4 shadow-xs">
    <h3 className="text-base font-semibold text-[#0F1B3D]">{t('dashboard.quickActionsTitle', 'Quick actions')}</h3>

    <div className="grid grid-cols-2 gap-3">
      <Link
        to="/schemes"
        className="p-3.5 bg-[#F8FAFC] hover:bg-blue-50 border border-[#E2E8F0] hover:border-blue-200 rounded-xl flex flex-col justify-between transition-colors group"
      >
        <SearchIcon className="w-5 h-5 text-[#0F1B3D] group-hover:text-[#2563EB]" />
        <span className="text-xs font-semibold text-[#0F1B3D] mt-3 group-hover:text-[#2563EB]">{t('home.exploreSchemes', 'Discover all schemes')}</span>
      </Link>

      <Link
        to="/onboarding"
        className="p-3.5 bg-[#F8FAFC] hover:bg-blue-50 border border-[#E2E8F0] hover:border-blue-200 rounded-xl flex flex-col justify-between transition-colors group"
      >
        <TargetIcon className="w-5 h-5 text-[#0F1B3D] group-hover:text-[#2563EB]" />
        <span className="text-xs font-semibold text-[#0F1B3D] mt-3 group-hover:text-[#2563EB]">{t('dashboard.updateProfileTitle', 'Update profile')}</span>
      </Link>

      <Link
        to="/assistant"
        className="p-3.5 bg-[#F8FAFC] hover:bg-blue-50 border border-[#E2E8F0] hover:border-blue-200 rounded-xl flex flex-col justify-between transition-colors group"
      >
        <BotIcon className="w-5 h-5 text-[#0F1B3D] group-hover:text-[#2563EB]" />
        <span className="text-xs font-semibold text-[#0F1B3D] mt-3 group-hover:text-[#2563EB]">{t('dashboard.askSathiTitle', 'Ask AI Assistant')}</span>
      </Link>

      <Link
        to="/applications"
        className="p-3.5 bg-[#F8FAFC] hover:bg-blue-50 border border-[#E2E8F0] hover:border-blue-200 rounded-xl flex flex-col justify-between transition-colors group"
      >
        <FileTextIcon className="w-5 h-5 text-[#0F1B3D] group-hover:text-[#2563EB]" />
        <span className="text-xs font-semibold text-[#0F1B3D] mt-3 group-hover:text-[#2563EB]">{t('nav.applications', 'My Applications')}</span>
      </Link>
    </div>
  </div>

</div>

{/* 2-Column Section: Applications Overview + Recent Updates */ }
<div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
  <div className="lg:col-span-7 bg-white border border-[#E2E8F0] rounded-2xl p-6 space-y-4 shadow-xs">
    <div className="flex items-center justify-between pb-3 border-b border-[#E2E8F0]">
      <h3 className="text-base font-semibold text-[#0F1B3D]">{t('applications.title', 'Your applications')}</h3>
      <Link to="/applications" className="text-xs font-medium text-[#2563EB] hover:underline">
        {t('dashboard.applicationStatusLink', 'View status →')}
      </Link>
    </div>

    {activeTrackerError ? (
      <p role="alert" className="p-5 rounded-xl bg-red-50 text-sm text-red-700">
        {t('applications.loadError', 'Unable to load your tracked schemes from the database.')}
      </p>
    ) : activeTrackedApplications.length === 0 ? (
      <div className="p-8 text-center bg-[#F8FAFC] border border-[#E2E8F0] rounded-xl space-y-3">
        <FileTextIcon className="w-8 h-8 text-[#64748B] mx-auto" />
        <div className="space-y-1">
          <p className="text-sm font-semibold text-[#0F1B3D]">{t('applications.noApplications', 'No schemes tracked yet')}</p>
          <p className="text-xs text-[#64748B]">{t('applications.noApplicationsDesc', 'Add a scheme to keep a private reminder. Tracking does not submit an application.')}</p>
        </div>
        <Link
          to="/schemes"
          className="inline-block bg-[#2563EB] hover:bg-blue-700 text-white font-medium text-xs px-5 py-2.5 rounded-xl transition-all shadow-xs mt-2"
        >
          {t('home.exploreSchemes', 'Explore schemes')}
        </Link>
      </div>
    ) : (
      <div className="space-y-2">
        {activeTrackedApplications.slice(0, 3).map((application) => (
          <Link
            key={application.id}
            to={`/schemes/${application.external_scheme_id}`}
            className="flex items-center justify-between gap-3 p-3 bg-[#F8FAFC] border border-[#E2E8F0] rounded-xl hover:border-blue-200"
          >
            <span className="text-sm font-semibold text-[#0F1B3D]">{application.schemeName}</span>
            <span className="text-[11px] text-gray-600">
              {application.status === 'applied_by_user'
                ? t('applications.reportedCount', 'Applied (self-reported)')
                : application.status === 'planning'
                  ? t('applications.planningCount', 'Planning')
                  : t('applications.statusNeedsReview', 'Status needs review')}
            </span>
          </Link>
        ))}
        <p className="text-[11px] text-[#64748B]">
          {t('dashboard.localTrackingNotice', 'These are private, self-reported tracking notes, not government status updates.')}
        </p>
      </div>
    )}
  </div>

  <div className="lg:col-span-5 bg-white border border-[#E2E8F0] rounded-2xl p-6 space-y-4 shadow-xs">
    <div className="flex items-center justify-between pb-3 border-b border-[#E2E8F0]">
      <h3 className="text-base font-semibold text-[#0F1B3D]">{t('dashboard.localTrackingTitle', 'About your tracker')}</h3>
    </div>

    <div className="space-y-3 text-xs text-[#64748B]">
      <p>{t('dashboard.localTrackingStorage', 'Tracker records are stored in this browser under your account-specific key.')}</p>
      <p>{t('dashboard.localTrackingStatuses', 'You can mark a scheme as planning or applied (self-reported).')}</p>
      <p>{t('dashboard.trackingDisclaimer', 'Tracking does not submit an application or provide official status updates.')}</p>
    </div>
  </div>
</div>

{/* Persistent AI Assistant Callout */ }
<div className="bg-[#0F1B3D] text-white rounded-2xl p-6 flex flex-col sm:flex-row items-center justify-between gap-4 shadow-xs">
  <div className="flex items-center gap-4">
    <div className="w-10 h-10 rounded-xl bg-blue-600 text-white flex items-center justify-center shrink-0">
      <BotIcon className="w-5 h-5" />
    </div>
    <div>
      <h4 className="text-sm font-semibold text-white">{t('dashboard.assistantCalloutTitle', 'Have questions about eligibility or required documents?')}</h4>
      <p className="text-xs text-slate-300">{t('dashboard.assistantCalloutDescription', 'Yojsetu Scheme Sathi can explain rules and guide you through document preparation.')}</p>
      </div>
    </div>

    <button
      onClick={() => navigate('/assistant')}
      className="bg-[#2563EB] hover:bg-blue-600 text-white font-medium text-xs px-5 py-2.5 rounded-xl transition-all shadow-xs flex items-center gap-2 cursor-pointer shrink-0"
    >
      <MicIcon className="w-4 h-4" />
      <span>{t('dashboard.askSathiTitle', 'Ask Yojsetu AI')}</span>
    </button>
  </div>

  {/* ─── RICH SCHEME DETAILS MODAL ────────────────────────────────────────── */}
  {selectedSchemeModal && (
    <div className="fixed inset-0 z-50 bg-black/40 backdrop-blur-xs flex items-center justify-center p-4">
      <div className="bg-white border border-[#E2E8F0] rounded-2xl max-w-xl w-full p-6 space-y-5 shadow-lg relative max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between pb-3 border-b border-[#E2E8F0]">
          <div>
            <h3 className="text-base font-semibold text-[#0F1B3D]">{selectedSchemeModal.scheme_name}</h3>
            <span className="text-xs text-[#64748B]">{selectedSchemeModal.department || t('dashboard.governmentDepartment', 'Government Department')}</span>
          </div>
          <button
            onClick={() => setSelectedSchemeModal(null)}
            className="text-[#64748B] hover:text-[#111827] text-lg font-bold cursor-pointer p-1"
          >
            ×
          </button>
        </div>

        <div className="space-y-4">
          <div className="flex items-center justify-between bg-blue-50 border border-blue-100 p-3 rounded-xl">
            <div>
              <span className="text-[10px] text-[#2563EB] font-semibold uppercase tracking-wider block">{t('dashboard.benefit', 'Benefit')}</span>
              <span className="text-sm font-bold text-[#0F1B3D]">{selectedSchemeModal.benefit}</span>
            </div>
            <div className="text-right">
              <span className="text-[10px] text-emerald-700 font-semibold uppercase tracking-wider block">
                {selectedSchemeModal.status === 'ELIGIBLE'
                  ? 'Eligible'
                  : selectedSchemeModal.status === 'INSUFFICIENT_INFORMATION'
                    ? 'Insufficient Info'
                    : 'Not Eligible'}
              </span>
              <span className="text-sm font-bold text-emerald-700">{selectedSchemeModal.match_score ?? 0}% {t('dashboard.matchSuffix', 'Match')}</span>
            </div>
          </div>

          <div className="p-3 bg-[#F8FAFC] border border-[#E2E8F0] rounded-xl text-xs space-y-1">
            <span className="font-semibold text-[#0F1B3D] block">{t('dashboard.whyQualify', 'Why you qualify:')}</span>
            <p className="text-[#64748B] leading-relaxed">{selectedSchemeModal.reason}</p>
          </div>

          {/* Passed & Evaluated Rules */}
          {selectedSchemeModal.passed_conditions && selectedSchemeModal.passed_conditions.length > 0 && (
            <div className="space-y-2">
              <span className="text-xs font-semibold text-[#0F1B3D] block">{t('dashboard.passedConditions', 'Passed conditions:')}</span>
              <div className="space-y-1.5">
                {selectedSchemeModal.passed_conditions.map((cond, idx) => (
                  <div key={idx} className="flex items-center justify-between text-xs p-2 bg-emerald-50/60 border border-emerald-100 rounded-lg">
                    <span className="text-emerald-900 font-medium inline-flex items-center gap-1.5">
                      <CheckIcon className="w-3.5 h-3.5 text-emerald-600 flex-shrink-0" />
                      <span>{cond.description}</span>
                    </span>
                    <span className="text-[11px] text-emerald-700 font-mono">{t('dashboard.profileValueLabel', 'Your profile:')} {String(cond.user_value)}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Unknown / Missing Conditions */}
          {selectedSchemeModal.unknown_conditions && selectedSchemeModal.unknown_conditions.length > 0 && (
            <div className="space-y-2">
              <span className="text-xs font-semibold text-[#0F1B3D] block">Missing / Unknown Information:</span>
              <div className="space-y-1.5">
                {selectedSchemeModal.unknown_conditions.map((cond, idx) => (
                  <div key={idx} className="flex items-center justify-between text-xs p-2 bg-amber-50/70 border border-amber-100 rounded-lg">
                    <span className="text-amber-900 font-medium inline-flex items-center gap-1.5">
                      <HelpCircleIcon className="w-3.5 h-3.5 text-amber-600 flex-shrink-0" />
                      <span>{cond.reason || cond.description}</span>
                    </span>
                    <span className="text-[11px] text-amber-700 font-mono">UNKNOWN</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Failed Mandatory Conditions */}
          {selectedSchemeModal.failed_mandatory_conditions && selectedSchemeModal.failed_mandatory_conditions.length > 0 && (
            <div className="space-y-2">
              <span className="text-xs font-semibold text-[#0F1B3D] block">Unmet Mandatory Criteria:</span>
              <div className="space-y-1.5">
                {selectedSchemeModal.failed_mandatory_conditions.map((cond, idx) => (
                  <div key={idx} className="flex items-center justify-between text-xs p-2 bg-rose-50/70 border border-rose-100 rounded-lg">
                    <span className="text-rose-900 font-medium inline-flex items-center gap-1.5">
                      <XIcon className="w-3.5 h-3.5 text-rose-600 flex-shrink-0" />
                      <span>{cond.reason || cond.description}</span>
                    </span>
                    <span className="text-[11px] text-rose-700 font-mono">FAIL</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Document Readiness Checklist */}
          {selectedSchemeModal.documents && selectedSchemeModal.documents.length > 0 && (
            <div className="space-y-2">
              <span className="text-xs font-semibold text-[#0F1B3D] block">{t('schemes.requiredDocuments', 'Required Documents:')}</span>
              <div className="space-y-1.5">
                {selectedSchemeModal.documents.map((doc, idx) => {
                  const docAvailable = doc.status === 'AVAILABLE' || doc.is_available === true;
                  const docMissing = doc.status === 'MISSING' || doc.is_available === false;
                  return (
                  <div key={idx} className="flex items-center justify-between text-xs p-2 bg-[#F8FAFC] border border-[#E2E8F0] rounded-lg">
                    <span className="text-[#0F1B3D]">{doc.name} {doc.is_mandatory && <span className="text-red-500">*</span>}</span>
                    <span className={`inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-md ${docAvailable
                        ? 'bg-emerald-100 text-emerald-800'
                        : docMissing
                          ? 'bg-rose-100 text-rose-800'
                          : 'bg-amber-100 text-amber-800'
                      }`}>
                      {docAvailable ? (
                        <>
                          <CheckIcon className="w-3 h-3" />
                          <span>{t('dashboard.ready', 'Ready')}</span>
                        </>
                      ) : docMissing ? (
                        <>
                          <XIcon className="w-3 h-3" />
                          <span>{t('documents.missingAction', 'Missing')}</span>
                        </>
                      ) : (
                        <>
                          <HelpCircleIcon className="w-3 h-3" />
                          <span>{t('common.notSure', 'Unknown')}</span>
                        </>
                      )}
                    </span>
                  </div>
                  );
                })}
                  </div >
                </div >
              )}
            </div >

  <div className="pt-4 border-t border-[#E2E8F0] flex items-center justify-between gap-3">
    {selectedSchemeModal.source_url && (
      <a
        href={selectedSchemeModal.source_url}
        target="_blank"
        rel="noopener noreferrer"
        className="text-xs font-medium text-[#64748B] hover:text-[#0F1B3D] underline"
      >
        {t('dashboard.officialSourcePortal', 'Official Source Portal ↗')}
      </a>
    )}
    <div className="flex items-center gap-2 ml-auto">
      <button
        onClick={() => setSelectedSchemeModal(null)}
        className="px-4 py-2 border border-[#E2E8F0] rounded-xl text-xs font-medium text-[#0F1B3D] hover:bg-slate-50 cursor-pointer"
      >
        {t('common.close', 'Close')}
      </button>
      <button
        onClick={() => {
          setSelectedSchemeModal(null);
          navigate(`/schemes/${getSchemeRouteId(selectedSchemeModal)}`);
        }}
        className="px-5 py-2 bg-[#2563EB] text-white rounded-xl text-xs font-semibold hover:bg-blue-700 cursor-pointer"
      >
        {t('schemes.applyNow', 'Apply Now →')}
      </button>
    </div>
  </div>
          </div >
        </div >
      )}
    </div >
  );
}
