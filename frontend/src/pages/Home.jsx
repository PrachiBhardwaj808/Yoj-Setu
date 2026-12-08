import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useTheme } from '../context/ThemeContext';
import { useLanguage } from '@/context/LanguageContext';
import LanguageSelector from '@/components/common/LanguageSelector';
import { getAllSchemes } from '@/services/schemeService';
import { filterSchemes, getSchemeRouteId } from '@/utils/schemeUtils';
import {
  ArrowRightIcon,
  BriefcaseIcon,
  FileTextIcon,
  GlobeIcon,
  GraduationCapIcon as GradHatIcon,
  HeartPulseIcon,
  HomeIcon,
  MenuIcon,
  MicIcon,
  SproutIcon,
  SunIcon,
  ThemeToggleIcon,
  XIcon as CloseIcon,
} from '@/components/common/Icons';

function SparklesIcon({ className = "w-5 h-5" }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" className={className} stroke="currentColor" strokeWidth="1.75" aria-hidden="true">
      <path strokeLinecap="round" strokeLinejoin="round" d="M12 3v3m0 12v3m9-9h-3M6 12H3m15.364-6.364l-2.121 2.121M7.757 16.243l-2.121 2.121m12.728 0l-2.121-2.121M7.757 7.757L5.636 5.636" />
    </svg>
  );
}

// ─── Data Definitions ────────────────────────────────────────────────────────

const SCHEME_CATEGORIES = ['All', 'Agriculture', 'Health', 'Education', 'Housing', 'Employment'];
const CATEGORY_ICONS = {
  agriculture: SproutIcon,
  health: HeartPulseIcon,
  education: GradHatIcon,
  housing: HomeIcon,
  employment: BriefcaseIcon,
};

const TESTIMONIALS = [
  {
    quote: "Yojsetu helped me find PM Kisan benefits in 5 minutes. The eligibility check was clear and completely straightforward.",
    name: "Ramesh Kumar",
    location: "Farmer, Uttar Pradesh"
  },
  {
    quote: "Finding health coverage for my aging parents was stressful until I checked Yojsetu. Ayushman Bharat card steps were crystal clear.",
    name: "Priya Sharma",
    location: "Homemaker, Jaipur"
  },
  {
    quote: "As a student, discovering post-matric scholarship options took just two clicks. Truly empowering and simple tool.",
    name: "Arjun Nair",
    location: "Student, Kochi"
  }
];

// ─── Main Component ──────────────────────────────────────────────────────────

export default function Home() {
  const navigate = useNavigate();
  const { theme, toggleTheme } = useTheme();
  const { language, setLanguage, supportedLanguages, t } = useLanguage();
  const logoSrc = theme === 'dark' ? '/yojsetu-logo-dark.png' : '/yojsetu-logo-light.png';
  const [selectedCategory, setSelectedCategory] = useState('All');
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [schemes, setSchemes] = useState([]);
  const [schemesLoading, setSchemesLoading] = useState(true);
  const [schemesError, setSchemesError] = useState('');

  const loadSchemes = () => {
    setSchemesLoading(true);
    setSchemesError('');
    return getAllSchemes()
      .then((data) => {
        setSchemes(Array.isArray(data) ? data : []);
      })
      .catch((err) => {
        console.error('Error loading schemes on Home:', err);
        setSchemes([]);
        setSchemesError(
          t('home.schemesLoadError', 'Unable to load schemes from the server. Please check backend connectivity and try again.')
        );
      })
      .finally(() => {
        setSchemesLoading(false);
      });
  };

  useEffect(() => {
    let isMounted = true;
    setSchemesLoading(true);
    setSchemesError('');
    getAllSchemes()
      .then((data) => {
        if (isMounted) setSchemes(Array.isArray(data) ? data : []);
      })
      .catch((err) => {
        console.error('Error loading schemes on Home:', err);
        if (isMounted) {
          setSchemes([]);
          setSchemesError(
            t('home.schemesLoadError', 'Unable to load schemes from the server. Please check backend connectivity and try again.')
          );
        }
      })
      .finally(() => {
        if (isMounted) setSchemesLoading(false);
      });

    return () => { isMounted = false; };
  }, []);

  const categories = [...new Set([
    ...SCHEME_CATEGORIES,
    ...schemes.map((scheme) => scheme.category).filter(Boolean),
  ])];
  const filteredSchemes = filterSchemes(schemes, '', selectedCategory);

  return (
    <div className="min-h-screen bg-[#F8FAFC] dark:bg-gray-950 text-[#111827] dark:text-gray-100 flex flex-col font-sans selection:bg-blue-100 selection:text-[#2563EB]">

      {/* ─── NAVBAR ────────────────────────────────────────────────────────── */}
      <header className="sticky top-0 z-50 bg-white dark:bg-gray-900/95 backdrop-blur-md border-b border-[#E2E8F0] dark:border-gray-700">
        <div className="max-w-[1440px] mx-auto px-4 sm:px-6 lg:px-10 xl:px-12 h-16 xl:h-24 grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-3 xl:gap-8">

        {/* Left: Brand Logo & Wordmark */}
      <Link to="/" className="flex items-center gap-2.5 group" aria-label={t('home.accessibilityLogo', 'YojSetu Home')}>
        <img
          src={logoSrc}
          alt="YojSetu Logo"
          className="h-12 sm:h-14 xl:h-[88px] w-auto object-contain hover:opacity-95 transition-opacity"
        />
      </Link>

      {/* Center Links (Desktop) */}
      <nav className="hidden xl:flex items-center justify-center gap-8 whitespace-nowrap">
        <a href="#about" className="text-lg font-medium text-[#64748B] dark:text-gray-300 hover:text-[#111827] dark:hover:text-white transition-colors">
          {t('nav.about', 'About')}
        </a>
        <a href="#schemes" className="text-lg font-medium text-[#64748B] dark:text-gray-300 hover:text-[#111827] dark:hover:text-white transition-colors">
          {t('nav.schemes', 'Schemes')}
        </a>
        <Link to="/applications" className="text-lg font-medium text-[#64748B] dark:text-gray-300 hover:text-[#111827] dark:hover:text-white transition-colors">
          {t('nav.trackApplication', 'Track Application')}
        </Link>
        <Link to="/safety-centre" className="text-lg font-medium text-[#64748B] dark:text-gray-300 hover:text-[#111827] dark:hover:text-white transition-colors">
          {t('nav.safetyCentre', 'Safety Centre')}
        </Link>
        <a href="#how-it-works" className="text-lg font-medium text-[#64748B] dark:text-gray-300 hover:text-[#111827] dark:hover:text-white transition-colors">
          {t('nav.help', 'Help')}
        </a>
      </nav>

      {/* Right Actions (Desktop) */}
      <div className="hidden xl:flex items-center justify-self-end gap-3">
        <button
          onClick={toggleTheme}
          className="flex h-10 items-center gap-2 text-sm font-medium text-[#64748B] dark:text-gray-300 hover:text-[#2563EB] border border-[#E2E8F0] dark:border-gray-700 px-4 rounded-lg transition-colors cursor-pointer"
          aria-label={t('home.toggleDarkMode', 'Toggle dark mode')}
          title={theme === 'dark' ? t('nav.switchToLightMode', 'Switch to light mode') : t('nav.switchToDarkMode', 'Switch to dark mode')}
        >
          <ThemeToggleIcon theme={theme} className="w-4 h-4" />
          <span>{theme === 'dark' ? t('nav.lightMode', 'Light') : t('nav.darkMode', 'Dark')}</span>
        </button>

        {/* Language Selector */}
        <LanguageSelector align="right" />

        {/* Login */}
        <Link
          to="/login"
          className="text-base font-medium text-[#0F1B3D] dark:text-white hover:text-[#2563EB] px-2 py-2 transition-colors"
        >
          {t('nav.login', 'Login')}
        </Link>

        {/* Register CTA */}
        <Link
          to="/register"
          className="flex h-[42px] items-center bg-[#2563EB] hover:bg-blue-700 text-white text-base font-medium px-5 rounded-xl transition-all shadow-sm active:scale-[0.98]"
        >
          {t('nav.register', 'Register')}
        </Link>
      </div>

      {/* Mobile Hamburger Toggle */}
      <button
        onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
        className="col-start-3 xl:hidden p-2 text-[#0F1B3D] dark:text-white hover:bg-slate-100 dark:hover:bg-gray-800 rounded-lg transition-colors justify-self-end cursor-pointer"
        aria-label={t('home.toggleMenu', 'Toggle menu')}
      >
        {mobileMenuOpen ? <CloseIcon className="w-6 h-6" /> : <MenuIcon className="w-6 h-6" />}
      </button>
    </div>

    {/* Mobile Dropdown Menu */}
    {mobileMenuOpen && (
      <div className="xl:hidden border-t border-[#E2E8F0] dark:border-gray-700 bg-white dark:bg-gray-900 px-6 py-4 space-y-3">
        <a
          href="#about"
          onClick={() => setMobileMenuOpen(false)}
          className="block text-sm font-medium text-[#111827] dark:text-gray-100 py-1.5"
        >
          {t('nav.about', 'About')}
        </a>
        <a
          href="#schemes"
          onClick={() => setMobileMenuOpen(false)}
          className="block text-sm font-medium text-[#111827] dark:text-gray-100 py-1.5"
        >
          {t('nav.schemes', 'Schemes')}
        </a>
        <Link
          to="/applications"
          onClick={() => setMobileMenuOpen(false)}
          className="block text-sm font-medium text-[#111827] dark:text-gray-100 py-1.5"
        >
          {t('nav.trackApplication', 'Track Application')}
        </Link>
        <Link
          to="/safety-centre"
          onClick={() => setMobileMenuOpen(false)}
          className="block text-sm font-medium text-[#111827] dark:text-gray-100 py-1.5"
        >
          {t('nav.safetyCentre', 'Safety Centre')}
        </Link>
        <a
          href="#how-it-works"
          onClick={() => setMobileMenuOpen(false)}
          className="block text-sm font-medium text-[#111827] dark:text-gray-100 py-1.5"
        >
          {t('nav.help', 'Help')}
        </a>

        <div className="pt-3 border-t border-[#E2E8F0] dark:border-gray-700 flex flex-col gap-2">
          <div className="w-full">
            <LanguageSelector />
          </div>
          <button
            onClick={toggleTheme}
            className="w-full flex items-center justify-center gap-2 text-sm font-medium text-[#0F1B3D] dark:text-gray-100 py-2 border border-[#E2E8F0] dark:border-gray-700 rounded-xl cursor-pointer"
            aria-label={t('home.toggleDarkMode', 'Toggle dark mode')}
            title={theme === 'dark' ? t('nav.switchToLightMode', 'Switch to light mode') : t('nav.switchToDarkMode', 'Switch to dark mode')}
          >
            <ThemeToggleIcon theme={theme} className="w-4 h-4" />
            <span>{theme === 'dark' ? t('nav.lightMode', 'Light Mode') : t('nav.darkMode', 'Dark Mode')}</span>
          </button>
          <Link
            to="/login"
            onClick={() => setMobileMenuOpen(false)}
            className="w-full text-center text-sm font-medium text-[#0F1B3D] dark:text-white py-2 border border-[#E2E8F0] dark:border-gray-700 rounded-xl"
          >
            {t('nav.login', 'Login')}
          </Link>
          <Link
            to="/register"
            onClick={() => setMobileMenuOpen(false)}
            className="w-full text-center text-sm font-medium text-white bg-[#2563EB] py-2.5 rounded-xl"
          >
            {t('nav.register', 'Register')}
          </Link>
        </div>
        </div >
      )
}
    </header >


  {/* ─── HERO SECTION ──────────────────────────────────────────────────── */ }
  < section className = "max-w-[1240px] mx-auto px-6 py-16 md:py-24" >
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 lg:gap-16 items-center">

      {/* LEFT COLUMN: Clean Messaging & CTAs */}
      <div className="lg:col-span-7 space-y-6">

        {/* Small Eyebrow */}
        <div className="inline-flex items-center gap-1.5 bg-blue-50 dark:bg-blue-950 border border-blue-100 dark:border-blue-900 text-[#2563EB] px-3 py-1 rounded-full text-xs md:text-sm font-medium">
          <span>{t('home.heroBadge', 'Government schemes, made simple.')}</span>
        </div>

        {/* Main Heading */}
        <h1 className="text-3xl sm:text-5xl lg:text-[56px] leading-[1.15] font-semibold text-[#0F1B3D] dark:text-white tracking-tight">
          {t('home.heroTitleLine1', 'Find the schemes')} <br className="hidden sm:inline" />
          <span className="text-[#2563EB]">{t('home.heroTitleLine2', 'you qualify for.')}</span>
        </h1>

        {/* Supporting text */}
        <p className="text-base sm:text-lg text-[#64748B] dark:text-gray-300 font-regular leading-relaxed max-w-xl">
          {t('home.heroSubtitle', 'Tell us about yourself. Yojsetu helps you discover government benefits relevant to you.')}
        </p>

        {/* Action Buttons */}
        <div className="pt-2 flex flex-col sm:flex-row items-stretch sm:items-center gap-3">
          <button
            onClick={() => navigate('/schemes')}
            className="bg-[#2563EB] hover:bg-blue-700 text-white font-medium text-base px-6 py-3.5 rounded-xl transition-all shadow-sm flex items-center justify-center gap-2 cursor-pointer active:scale-[0.99]"
          >
            <span>{t('home.checkEligibility', 'Check eligibility')}</span>
            <ArrowRightIcon className="w-4 h-4" />
          </button>

          <a
            href="#schemes"
            className="bg-white dark:bg-gray-900 border border-[#E2E8F0] dark:border-gray-700 hover:border-gray-300 text-[#0F1B3D] dark:text-white font-medium text-base px-6 py-3.5 rounded-xl transition-all flex items-center justify-center cursor-pointer"
          >
            {t('home.exploreSchemes', 'Explore schemes')}
          </a>
        </div>

        {/* Subtle Subtext */}
        <p className="text-xs text-[#64748B] dark:text-gray-300 flex items-center gap-2 pt-1">
          <span className="w-1.5 h-1.5 rounded-full bg-[#16A34A]"></span>
          <span>{t('home.heroSubtext', 'Free to use · No Aadhaar required to explore')}</span>
        </p>
      </div>

      {/* RIGHT COLUMN: Single Preview Card */}
      <div className="lg:col-span-5">
        <div className="bg-white dark:bg-gray-900 border border-[#E2E8F0] dark:border-gray-700 rounded-2xl p-6 shadow-sm hover:shadow-md transition-shadow">

          {/* Header */}
          <div className="flex items-center justify-between pb-4 border-b border-[#E2E8F0] dark:border-gray-700">
            <h3 className="text-sm font-semibold text-[#0F1B3D] dark:text-white">
              {t('home.previewTitle', 'Your recommendations')}
            </h3>
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium bg-emerald-50 text-[#16A34A] border border-emerald-100">
              <span className="w-1.5 h-1.5 rounded-full bg-[#16A34A] animate-pulse"></span>
              {t('home.matchedForYou', 'Matched for you')}
            </span>
          </div>

          {/* 3 Scheme Rows */}
          <div className="mt-4 space-y-3">

            {/* Row 1 */}
            <div className="flex items-center justify-between p-3.5 rounded-xl bg-[#F8FAFC] dark:bg-gray-950 border border-[#E2E8F0] dark:border-gray-700">
              <div className="flex items-center gap-3">
                <div className="w-9 h-9 rounded-lg bg-blue-50 dark:bg-blue-950 text-[#2563EB] flex items-center justify-center shrink-0">
                  <SproutIcon className="w-5 h-5" />
                </div>
                <div>
                  <p className="text-sm font-semibold text-[#0F1B3D] dark:text-white">{t('home.previewKisanTitle', 'PM Kisan')}</p>
                  <p className="text-xs text-[#64748B] dark:text-gray-300">{t('home.previewKisanDesc', 'Direct income support')}</p>
                </div>
              </div>
              <span className="text-xs font-semibold text-[#0F1B3D] dark:text-white bg-white dark:bg-gray-900 px-2.5 py-1 rounded-md border border-[#E2E8F0] dark:border-gray-700">
                {t('home.previewKisanBenefit', '₹6,000/year')}
              </span>
            </div>

            {/* Row 2 */}
            <div className="flex items-center justify-between p-3.5 rounded-xl bg-[#F8FAFC] dark:bg-gray-950 border border-[#E2E8F0] dark:border-gray-700">
              <div className="flex items-center gap-3">
                <div className="w-9 h-9 rounded-lg bg-blue-50 dark:bg-blue-950 text-[#2563EB] flex items-center justify-center shrink-0">
                  <HeartPulseIcon className="w-5 h-5" />
                </div>
                <div>
                  <p className="text-sm font-semibold text-[#0F1B3D] dark:text-white">{t('home.previewAyushmanTitle', 'Ayushman Bharat')}</p>
                  <p className="text-xs text-[#64748B] dark:text-gray-300">{t('home.previewAyushmanDesc', 'Secondary & tertiary care')}</p>
                </div>
              </div>
              <span className="text-xs font-semibold text-[#0F1B3D] dark:text-white bg-white dark:bg-gray-900 px-2.5 py-1 rounded-md border border-[#E2E8F0] dark:border-gray-700">
                {t('home.previewAyushmanBenefit', 'Health coverage')}
              </span>
            </div>

            {/* Row 3 */}
            <div className="flex items-center justify-between p-3.5 rounded-xl bg-[#F8FAFC] dark:bg-gray-950 border border-[#E2E8F0] dark:border-gray-700">
              <div className="flex items-center gap-3">
                <div className="w-9 h-9 rounded-lg bg-blue-50 dark:bg-blue-950 text-[#2563EB] flex items-center justify-center shrink-0">
                  <SunIcon className="w-5 h-5" />
                </div>
                <div>
                  <p className="text-sm font-semibold text-[#0F1B3D] dark:text-white">{t('home.previewSuryaTitle', 'PM Surya Ghar')}</p>
                  <p className="text-xs text-[#64748B] dark:text-gray-300">{t('home.previewSuryaDesc', 'Free rooftop solar electricity')}</p>
                </div>
              </div>
              <span className="text-xs font-semibold text-[#0F1B3D] dark:text-white bg-white dark:bg-gray-900 px-2.5 py-1 rounded-md border border-[#E2E8F0] dark:border-gray-700">
                {t('home.previewSuryaBenefit', 'Solar subsidy')}
              </span>
            </div>

          </div>

          {/* Matching Footer Hint */}
          <div className="mt-4 pt-3 border-t border-[#E2E8F0] dark:border-gray-700 flex items-center justify-between text-xs text-[#64748B] dark:text-gray-300">
            <span>{t('home.basedOnFilters', 'Based on profile filters')}</span>
            <span className="font-medium text-[#2563EB] hover:underline cursor-pointer" onClick={() => navigate('/schemes')}>
              {t('home.viewAllSchemes', 'View all schemes →')}
            </span>
          </div>

        </div>
      </div>

    </div>
    </section >


  {/* ─── TRUST STRIP ───────────────────────────────────────────────────── */ }
  < div className = "border-y border-[#E2E8F0] dark:border-gray-700 bg-white dark:bg-gray-900 py-6" >
    <div className="max-w-[1240px] mx-auto px-6">
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 text-center md:text-left">

        <div className="flex items-center justify-center md:justify-start gap-3">
          <div className="w-8 h-8 rounded-lg bg-[#F8FAFC] dark:bg-gray-950 border border-[#E2E8F0] dark:border-gray-700 text-[#0F1B3D] dark:text-white flex items-center justify-center shrink-0">
            <FileTextIcon className="w-4 h-4" />
          </div>
          <span className="text-sm sm:text-base font-medium text-[#111827] dark:text-gray-100">
            {t('home.trustSchemes', 'Government schemes')}
          </span>
        </div>

        <div className="flex items-center justify-center md:justify-start gap-3">
          <div className="w-8 h-8 rounded-lg bg-[#F8FAFC] dark:bg-gray-950 border border-[#E2E8F0] dark:border-gray-700 text-[#0F1B3D] dark:text-white flex items-center justify-center shrink-0">
            <SparklesIcon className="w-4 h-4" />
          </div>
          <span className="text-sm sm:text-base font-medium text-[#111827] dark:text-gray-100">
            {t('home.trustRecommendations', 'Personalized recommendations')}
          </span>
        </div>

        <div className="flex items-center justify-center md:justify-start gap-3">
          <div className="w-8 h-8 rounded-lg bg-[#F8FAFC] dark:bg-gray-950 border border-[#E2E8F0] dark:border-gray-700 text-[#0F1B3D] dark:text-white flex items-center justify-center shrink-0">
            <GlobeIcon className="w-4 h-4" />
          </div>
          <span className="text-sm sm:text-base font-medium text-[#111827] dark:text-gray-100">
            {t('home.trustLanguages', 'Available in Indian languages')}
          </span>
        </div>

      </div>
    </div>
    </div >


  {/* ─── SCHEME DISCOVERY SECTION ──────────────────────────────────────── */ }
  < section id = "schemes" className = "max-w-[1240px] mx-auto px-6 py-20 md:py-24 w-full" >

    {/* Section Header */ }
    < div className = "space-y-2" >
        <h2 className="text-2xl sm:text-3xl font-semibold text-[#0F1B3D] dark:text-white tracking-tight">
          {t('home.schemesSectionTitle', 'Explore government schemes')}
        </h2>
        <p className="text-base text-[#64748B] dark:text-gray-300">
          {t('home.schemesSectionSubtitle', 'Find benefits across health, education, farming, housing and more.')}
        </p>
      </div >

  {/* Category Filters */ }
  < div className = "flex items-center gap-2 overflow-x-auto pt-6 pb-2 scrollbar-none" >
  {
    categories.map(cat => {
      const catLabel = cat === 'All' ? t('dashboard.all', 'All')
        : cat === 'Agriculture' ? t('dashboard.agriculture', 'Agriculture')
          : cat === 'Health' ? t('dashboard.health', 'Health')
            : cat === 'Education' ? t('dashboard.education', 'Education')
              : cat === 'Housing' ? t('dashboard.housing', 'Housing')
                : cat === 'Employment' ? t('dashboard.employment', 'Employment')
                  : cat;
      return (
        <button
          key={cat}
          onClick={() => setSelectedCategory(cat)}
          className={`px-4 py-2 rounded-xl text-sm font-medium transition-all whitespace-nowrap cursor-pointer ${selectedCategory === cat
            ? 'bg-[#0F1B3D] text-white shadow-sm'
            : 'bg-white dark:bg-gray-900 text-[#64748B] dark:text-gray-300 hover:text-[#111827] border border-[#E2E8F0] dark:border-gray-700'
            }`}
        >
          {catLabel}
        </button>
      );
    })
  }
      </div >

  {/* Scheme Cards Grid / Loading / Error / Empty State */ }
{
  schemesLoading ? (
    <div className="mt-8 py-12 text-center text-sm text-[#64748B] dark:text-gray-300">
      <div className="inline-block w-6 h-6 border-2 border-[#2563EB] border-t-transparent rounded-full animate-spin mb-2" />
      <p>{t('home.loadingSchemes', 'Loading government schemes...')}</p>
    </div>
  ) : schemesError ? (
    <div role="alert" className="mt-8 p-6 bg-rose-50 dark:bg-rose-950/30 border border-rose-200 dark:border-rose-800 rounded-xl text-sm text-rose-800 dark:text-rose-200 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
      <span>{schemesError}</span>
      <button
        type="button"
        onClick={loadSchemes}
        className="self-start sm:self-auto px-4 py-2 bg-white dark:bg-gray-900 border border-rose-300 dark:border-rose-700 rounded-lg text-xs font-semibold text-rose-700 dark:text-rose-200 hover:bg-rose-100 cursor-pointer"
      >
        {t('common.retry', 'Retry')}
      </button>
    </div>
  ) : filteredSchemes.length === 0 ? (
    <div className="mt-8 p-8 bg-white dark:bg-gray-900 border border-[#E2E8F0] dark:border-gray-700 rounded-xl text-center text-sm text-[#64748B] dark:text-gray-300">
      {t('home.noSchemesFound', 'No government schemes are available right now.')}
    </div>
  ) : (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6 mt-8">
      {filteredSchemes.map(scheme => {
        const categoryName = (scheme.category || '').toLowerCase();
        const IconComponent = scheme.icon ||
          Object.entries(CATEGORY_ICONS).find(([category]) => categoryName.includes(category))?.[1] ||
          SunIcon;
        const schemeRouteId = getSchemeRouteId(scheme);
        return (
          <div
            key={schemeRouteId}
            className="bg-white dark:bg-gray-900 border border-[#E2E8F0] dark:border-gray-700 rounded-xl p-6 flex flex-col justify-between hover:border-blue-300 transition-all shadow-sm group"
          >
            <div>
              <div className="flex items-center justify-between mb-4">
                <div className="w-10 h-10 rounded-lg bg-[#F8FAFC] dark:bg-gray-950 border border-[#E2E8F0] dark:border-gray-700 text-[#0F1B3D] dark:text-white group-hover:text-[#2563EB] group-hover:bg-blue-50 transition-colors flex items-center justify-center">
                  <IconComponent className="w-5 h-5" />
                </div>
                <span className="text-xs font-medium text-[#64748B] dark:text-gray-300 bg-[#F8FAFC] dark:bg-gray-950 border border-[#E2E8F0] dark:border-gray-700 px-2.5 py-1 rounded-md">
                  {scheme.category}
                </span>
              </div>

              <h3 className="text-lg font-semibold text-[#0F1B3D] dark:text-white group-hover:text-[#2563EB] transition-colors">
                {scheme.name}
              </h3>

              <p className="text-sm text-[#64748B] dark:text-gray-300 mt-2 line-clamp-2 leading-relaxed">
                {scheme.description}
              </p>
            </div>

            <div className="pt-6 mt-4 border-t border-[#E2E8F0] dark:border-gray-700 flex items-center justify-between">
              <span className="text-xs font-semibold text-[#0F1B3D] dark:text-white">
                {scheme.benefitAmount || scheme.benefits}
              </span>

              {schemeRouteId && (
                <button
                  onClick={() => navigate(`/schemes/${schemeRouteId}`)}
                  className="text-sm font-medium text-[#2563EB] hover:text-blue-700 inline-flex items-center gap-1 transition-colors cursor-pointer"
                >
                  <span>{t('home.viewScheme', 'View scheme')}</span>
                  <ArrowRightIcon className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
          </div>
        );
      })}
    </div>
  )
}

    </section >


  {/* ─── HOW IT WORKS SECTION ──────────────────────────────────────────── */ }
  < section id = "how-it-works" className = "bg-white dark:bg-gray-900 border-y border-[#E2E8F0] dark:border-gray-700 py-20 md:py-24" >
    <div className="max-w-[1240px] mx-auto px-6">

      <div className="text-center max-w-2xl mx-auto mb-14">
        <h2 className="text-2xl sm:text-3xl font-semibold text-[#0F1B3D] dark:text-white tracking-tight">
          {t('home.howItWorksTitle', 'Simple from start to finish')}
        </h2>
        <p className="text-base text-[#64748B] dark:text-gray-300 mt-2">
          {t('home.howItWorksSubtitle', 'Discovering and applying for benefits requires only three clear steps.')}
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-8">

          {/* Step 1 */}
        <div className="bg-[#F8FAFC] dark:bg-gray-950 border border-[#E2E8F0] dark:border-gray-700 rounded-2xl p-8 flex flex-col justify-between">
          <div>
            <span className="inline-block text-xs font-semibold text-[#2563EB] bg-blue-50 dark:bg-blue-950 border border-blue-100 dark:border-blue-900 rounded-lg px-2.5 py-1 mb-6">
              01
            </span>
            <h3 className="text-lg font-semibold text-[#0F1B3D] dark:text-white">
              {t('home.step1Title', 'Tell us about yourself')}
            </h3>
            <p className="text-sm text-[#64748B] dark:text-gray-300 leading-relaxed mt-2">
              {t('home.step1Desc', 'Answer a few simple questions regarding age, occupation, location, and income in under 2 minutes.')}
            </p>
          </div>
          <div className="mt-8 pt-4 border-t border-[#E2E8F0] dark:border-gray-700 text-xs text-[#64748B] dark:text-gray-300">
            {t('home.step1Note', 'No Aadhaar or personal ID required to explore')}
          </div>
        </div>

        {/* Step 2 */}
        <div className="bg-[#F8FAFC] dark:bg-gray-950 border border-[#E2E8F0] dark:border-gray-700 rounded-2xl p-8 flex flex-col justify-between">
          <div>
            <span className="inline-block text-xs font-semibold text-[#2563EB] bg-blue-50 dark:bg-blue-950 border border-blue-100 dark:border-blue-900 rounded-lg px-2.5 py-1 mb-6">
              02
            </span>
            <h3 className="text-lg font-semibold text-[#0F1B3D] dark:text-white">
              {t('home.step2Title', 'Discover eligible schemes')}
            </h3>
            <p className="text-sm text-[#64748B] dark:text-gray-300 leading-relaxed mt-2">
              {t('home.step2Desc', 'Our matching engine checks the available schemes against your profile and shows benefits and requirements.')}
            </p>
          </div>
          <div className="mt-8 pt-4 border-t border-[#E2E8F0] dark:border-gray-700 text-xs text-[#64748B] dark:text-gray-300">
            {t('home.step2Note', 'Clear breakdown of benefits & requirements')}
          </div>
        </div>

        {/* Step 3 */}
        <div className="bg-[#F8FAFC] dark:bg-gray-950 border border-[#E2E8F0] dark:border-gray-700 rounded-2xl p-8 flex flex-col justify-between">
          <div>
            <span className="inline-block text-xs font-semibold text-[#2563EB] bg-blue-50 dark:bg-blue-950 border border-blue-100 dark:border-blue-900 rounded-lg px-2.5 py-1 mb-6">
              03
            </span>
            <h3 className="text-lg font-semibold text-[#0F1B3D] dark:text-white">
              {t('home.step3Title', 'Apply with confidence')}
            </h3>
            <p className="text-sm text-[#64748B] dark:text-gray-300 leading-relaxed mt-2">
              {t('home.step3Desc', 'Get document checklists and direct access to official application portals without middlemen.')}
            </p>
          </div>
          <div className="mt-8 pt-4 border-t border-[#E2E8F0] dark:border-gray-700 text-xs text-[#64748B] dark:text-gray-300">
            {t('home.step3Note', 'Step-by-step guidance & status tracking')}
          </div>
        </div>

    </div>

      </div>
    </section >


  {/* ─── AI ASSISTANT SECTION ──────────────────────────────────────────── */ }
  < section id = "assistant" className = "max-w-[1240px] mx-auto px-6 py-20 md:py-24 w-full" >

    <div className="text-center max-w-2xl mx-auto">
      <h2 className="text-2xl sm:text-3xl font-semibold text-[#0F1B3D] dark:text-white tracking-tight">
        {t('home.assistantTitle', 'Need help finding the right scheme?')}
      </h2>
      <p className="text-base text-[#64748B] dark:text-gray-300 mt-2">
        {t('home.assistantSubtitle', 'Ask Yojsetu in your language.')}
      </p>
    </div>

{/* Minimal Chat Interface Preview */ }
<div className="bg-white dark:bg-gray-900 border border-[#E2E8F0] dark:border-gray-700 rounded-2xl p-6 sm:p-8 max-w-2xl mx-auto shadow-sm mt-10">

  {/* Header */}
  <div className="flex items-center justify-between pb-4 border-b border-[#E2E8F0] dark:border-gray-700 mb-6">
    <div className="flex items-center gap-2.5">
      <div className="w-8 h-8 rounded-lg bg-[#0F1B3D] text-white flex items-center justify-center text-xs font-bold">
        Y
      </div>
      <div>
        <p className="text-sm font-semibold text-[#0F1B3D] dark:text-white">{t('home.assistantCardTitle', 'Yojsetu Assistant')}</p>
        <p className="text-[11px] text-[#64748B] dark:text-gray-300">{t('home.assistantCardSubtitle', 'Multilingual Civic Guide')}</p>
      </div>
    </div>
    <span className="inline-flex items-center gap-1 text-xs font-medium text-[#16A34A] bg-emerald-50 border border-emerald-100 px-2.5 py-0.5 rounded-full">
      <span className="w-1.5 h-1.5 rounded-full bg-[#16A34A]"></span>
      {t('home.assistantOnline', 'Online')}
    </span>
  </div>

  {/* Messages */}
  <div className="space-y-4 mb-6">

    {/* User message */}
    <div className="flex justify-end">
      <div className="bg-[#F8FAFC] dark:bg-gray-950 text-[#111827] dark:text-gray-100 border border-[#E2E8F0] dark:border-gray-700 px-4 py-3 rounded-2xl rounded-tr-xs text-sm max-w-md">
        {t('home.assistantQueryPreview', 'Which schemes can help my family?')}
      </div>
    </div>

    {/* Yojsetu message */}
    <div className="flex justify-start">
      <div className="bg-[#0F1B3D] text-white px-4 py-3 rounded-2xl rounded-tl-xs text-sm max-w-md space-y-1.5 leading-relaxed">
        <p>{t('home.assistantReplyPreview', 'Examples from the current scheme catalogue:')}</p>
        <ul className="text-xs text-slate-300 space-y-1 pt-1 list-disc list-inside">
          <li>PM Kisan Samman Nidhi</li>
          <li>Ayushman Bharat (PM-JAY)</li>
          <li>PM Surya Ghar: Muft Bijli Yojana</li>
        </ul>
      </div>
    </div>

  </div>

  {/* Input Bar Preview */}
  <div className="flex items-center gap-2 bg-[#F8FAFC] dark:bg-gray-950 border border-[#E2E8F0] dark:border-gray-700 rounded-xl p-2">
    <input
      type="text"
      readOnly
      value={t('home.assistantInputPlaceholder', 'Type your question in Hindi, English, Punjabi...')}
      className="bg-transparent text-sm text-[#64748B] dark:text-gray-300 px-3 w-full focus:outline-none cursor-pointer"
      onClick={() => navigate('/assistant')}
    />
    <button
      onClick={() => navigate('/assistant')}
      className="p-2.5 bg-blue-50 dark:bg-blue-950 hover:bg-blue-100 text-[#2563EB] rounded-lg transition-colors cursor-pointer shrink-0"
      title="Voice Input"
    >
      <MicIcon className="w-4 h-4" />
    </button>
    <button
      onClick={() => navigate('/assistant')}
      className="bg-[#2563EB] hover:bg-blue-700 text-white text-xs font-medium px-4 py-2.5 rounded-lg transition-all cursor-pointer shrink-0"
    >
      {t('home.assistantAskBtn', 'Ask')}
    </button>
  </div>

</div>

    </section >


  {/* ─── LANGUAGE SECTION ──────────────────────────────────────────────── */ }
  < section id = "languages" className = "bg-white dark:bg-gray-900 border-y border-[#E2E8F0] dark:border-gray-700 py-16 md:py-20" >
    <div className="max-w-[1240px] mx-auto px-6">

      <div className="text-center max-w-2xl mx-auto mb-8">
        <h2 className="text-2xl sm:text-3xl font-semibold text-[#0F1B3D] dark:text-white tracking-tight">
          {t('home.languageSectionTitle', 'Your language. Your benefits.')}
        </h2>
        <p className="text-base text-[#64748B] dark:text-gray-300 mt-2">
          {t('home.languageSectionSubtitle', "Explore Yojsetu in the language you're most comfortable with.")}
        </p>
      </div>

      <div className="flex flex-wrap items-center justify-center gap-3 max-w-3xl mx-auto">
        {supportedLanguages.map(lang => (
          <button
            key={lang.code}
            onClick={() => setLanguage(lang.code)}
            className={`px-4 py-2.5 rounded-xl text-sm font-medium transition-all cursor-pointer ${language === lang.code
              ? 'bg-[#0F1B3D] dark:bg-blue-600 text-white shadow-sm'
              : 'bg-white dark:bg-gray-900 text-[#111827] dark:text-gray-100 border border-[#E2E8F0] dark:border-gray-700 hover:border-[#2563EB]'
              }`}
          >
            <span>{lang.nativeName}</span>
            <span className="text-[11px] ml-1.5 opacity-60">({lang.name})</span>
          </button>
        ))}
      </div>

    </div>
    </section >


  {/* ─── CITIZEN STORIES ───────────────────────────────────────────────── */ }
  < section id = "about" className = "max-w-[1240px] mx-auto px-6 py-20 md:py-24 w-full" >

      <div className="text-center max-w-2xl mx-auto mb-12">
        <h2 className="text-2xl sm:text-3xl font-semibold text-[#0F1B3D] dark:text-white tracking-tight">
          {t('home.testimonialsTitle', 'Built for citizens')}
        </h2>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {TESTIMONIALS.map((testimonialItem, idx) => (
          <div
            key={idx}
            className="bg-white dark:bg-gray-900 border border-[#E2E8F0] dark:border-gray-700 rounded-xl p-6 flex flex-col justify-between shadow-sm"
          >
            <p className="text-sm text-[#111827] dark:text-gray-100 leading-relaxed italic">
              "{testimonialItem.quote}"
            </p>

            <div className="mt-6 pt-4 border-t border-[#E2E8F0] dark:border-gray-700">
              <p className="text-sm font-semibold text-[#0F1B3D] dark:text-white">{testimonialItem.name}</p>
              <p className="text-xs text-[#64748B] dark:text-gray-300">{testimonialItem.location}</p>
            </div>
          </div>
        ))}
      </div>

    </section >


  {/* ─── FINAL CTA ─────────────────────────────────────────────────────── */ }
  < section className = "max-w-[1240px] mx-auto px-6 pb-20 md:pb-24 w-full" >
    <div className="bg-[#0F1B3D] text-white rounded-3xl p-8 sm:p-12 md:p-16 text-center shadow-sm relative overflow-hidden">

      <div className="relative z-10 max-w-xl mx-auto space-y-4">
        <h2 className="text-2xl sm:text-4xl font-semibold tracking-tight text-white">
          {t('home.ctaTitle', 'Ready to find your benefits?')}
        </h2>
        <p className="text-slate-300 text-base sm:text-lg">
          {t('home.ctaSubtitle', 'Check your eligibility in a few simple steps.')}
        </p>
        <div className="pt-4">
          <button
            onClick={() => navigate('/schemes')}
            className="bg-[#2563EB] hover:bg-blue-600 text-white font-medium text-base px-8 py-3.5 rounded-xl transition-all shadow-sm inline-flex items-center gap-2 cursor-pointer active:scale-[0.99]"
          >
            <span>{t('home.ctaButton', 'Check my eligibility')}</span>
            <ArrowRightIcon className="w-4 h-4" />
          </button>
        </div>
      </div>

    </div>
    </section >


{/* ─── FOOTER ────────────────────────────────────────────────────────── */ }
<footer className="bg-white dark:bg-gray-900 border-t border-[#E2E8F0] dark:border-gray-700 mt-auto">
  <div className="max-w-[1240px] mx-auto px-6 py-12">
    <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-8">

      {/* Left Brand */}
      <div>
        <Link to="/" className="flex items-center gap-2.5" aria-label={t('home.accessibilityLogo', 'YojSetu Home')}>
          <img
            src={logoSrc}
            alt="YojSetu Logo"
            className="h-12 md:h-14 w-auto object-contain hover:opacity-95 transition-opacity"
          />
        </Link>
        <p className="text-sm text-[#64748B] dark:text-gray-300 mt-2 max-w-xs">
          {t('home.footerTagline', 'Making government benefits easier to discover.')}
        </p>
      </div>

      {/* Nav Links */}
      <div className="flex flex-wrap items-center gap-6 text-sm text-[#64748B] dark:text-gray-300">
        <a href="#about" className="hover:text-[#111827] transition-colors">{t('nav.about', 'About')}</a>
        <a href="#schemes" className="hover:text-[#111827] transition-colors">{t('nav.schemes', 'Schemes')}</a>
        <Link to="/applications" className="hover:text-[#111827] transition-colors">{t('nav.trackApplication', 'Track Application')}</Link>
        <a href="#how-it-works" className="hover:text-[#111827] transition-colors">{t('nav.help', 'Help')}</a>
        <span className="text-[#E2E8F0]">|</span>
        <span className="hover:text-[#111827] cursor-pointer">{t('home.privacy', 'Privacy')}</span>
        <span className="hover:text-[#111827] cursor-pointer">{t('home.terms', 'Terms')}</span>
      </div>

    </div>

    <div className="mt-8 pt-6 border-t border-[#E2E8F0] dark:border-gray-700 flex items-center justify-between text-xs text-[#64748B] dark:text-gray-300">
      <p>{t('home.copyright', '© Yojsetu. All rights reserved.')}</p>
      <p>{t('home.madeForCitizens', 'Made for Indian Citizens')}</p>
    </div>
    </div>
      </footer >

  </div >
);
}
