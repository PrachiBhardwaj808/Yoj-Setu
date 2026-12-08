import { useState, useRef, useEffect } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';
import { useLanguage } from '../context/LanguageContext';
import LanguageSelector from '../components/common/LanguageSelector';

export default function Login() {
  const navigate = useNavigate();
  const { theme } = useTheme();
  const { t } = useLanguage();
  const logoSrc = theme === 'dark' ? '/yojsetu-logo-dark.png' : '/yojsetu-logo-light.png';
  const { login, loginWithOTP, requestLoginOTP, requestForgotPasswordOTP, verifyForgotPasswordOTP, resetPassword } = useAuth();

  const [activeTab, setActiveTab] = useState('password'); // 'password' | 'otp'
  
  // Password Login State
  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  
  // OTP Login State
  const [phone, setPhone] = useState('');
  const [otpSent, setOtpSent] = useState(false);
  const [otpDigits, setOtpDigits] = useState(['', '', '', '', '', '']);
  const [cooldown, setCooldown] = useState(0);
  const [devOtpHint, setDevOtpHint] = useState('');

  // Common UI State
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');
  const [loading, setLoading] = useState(false);

  // Forgot Password Modal State
  const [showForgotModal, setShowForgotModal] = useState(false);
  const [forgotStep, setForgotStep] = useState(1); // 1: Phone, 2: OTP, 3: New Password
  const [forgotPhone, setForgotPhone] = useState('');
  const [forgotOtpDigits, setForgotOtpDigits] = useState(['', '', '', '', '', '']);
  const [forgotResetToken, setForgotResetToken] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');

  // Refs for 6-digit OTP inputs
  const otpInputRefs = useRef([]);
  const forgotOtpInputRefs = useRef([]);

  // Resend Cooldown Countdown Timer
  useEffect(() => {
    let timer;
    if (cooldown > 0) {
      timer = setInterval(() => setCooldown(prev => prev - 1), 1000);
    }
    return () => clearInterval(timer);
  }, [cooldown]);

  // Handle 6-digit OTP Box Inputs
  const handleOtpChange = (index, value, isForgot = false) => {
    if (!/^\d*$/.test(value)) return;
    const digits = isForgot ? [...forgotOtpDigits] : [...otpDigits];
    const refs = isForgot ? forgotOtpInputRefs : otpInputRefs;

    digits[index] = value.slice(-1);
    if (isForgot) setForgotOtpDigits(digits);
    else setOtpDigits(digits);

    // Auto-focus next input box
    if (value && index < 5) {
      refs.current[index + 1]?.focus();
    }
  };

  const handleOtpKeyDown = (index, e, isForgot = false) => {
    const digits = isForgot ? forgotOtpDigits : otpDigits;
    const refs = isForgot ? forgotOtpInputRefs : otpInputRefs;

    if (e.key === 'Backspace' && !digits[index] && index > 0) {
      refs.current[index - 1]?.focus();
    }
  };

  const handleOtpPaste = (e, isForgot = false) => {
    e.preventDefault();
    const pasted = e.clipboardData.getData('text').trim();
    if (/^\d{6}$/.test(pasted)) {
      const digits = pasted.split('');
      if (isForgot) setForgotOtpDigits(digits);
      else setOtpDigits(digits);
      const refs = isForgot ? forgotOtpInputRefs : otpInputRefs;
      refs.current[5]?.focus();
    }
  };

  // ── Password Submit ──
  const handlePasswordLogin = async (e) => {
    e.preventDefault();
    setError('');
    if (!identifier || !password) {
      setError(t('auth.fillRequired', 'Please enter your mobile number/email and password.'));
      return;
    }
    setLoading(true);
    try {
      await login(identifier, password);
      navigate('/dashboard');
    } catch (err) {
      setError(err.message || t('auth.invalidCredentials', 'Invalid credentials'));
    } finally {
      setLoading(false);
    }
  };

  // ── OTP Request ──
  const handleSendLoginOtp = async (e) => {
    e.preventDefault();
    setError('');
    setSuccessMsg('');
    if (!phone || phone.length < 10) {
      setError(t('auth.validPhone', 'Please enter a valid 10-digit mobile number.'));
      return;
    }
    setLoading(true);
    try {
      const res = await requestLoginOTP(phone);
      setOtpSent(true);
      setCooldown(res.cooldown || 60);
      setSuccessMsg(t('auth.otpSent', 'OTP code sent successfully.'));
      if (res.dev_otp) setDevOtpHint(res.dev_otp);
    } catch (err) {
      setError(err.response?.data?.detail || err.message || t('auth.loginOtpFailed', 'Failed to send OTP.'));
    } finally {
      setLoading(false);
    }
  };

  // ── OTP Verify Login ──
  const handleVerifyLoginOtp = async (e) => {
    e.preventDefault();
    setError('');
    const fullOtp = otpDigits.join('');
    if (fullOtp.length !== 6) {
      setError(t('auth.otpRequired', 'Please enter the complete 6-digit OTP.'));
      return;
    }
    setLoading(true);
    try {
      await loginWithOTP(phone, fullOtp);
      navigate('/dashboard');
    } catch (err) {
      setError(err.response?.data?.detail || err.message || t('auth.invalidOtp', 'Invalid OTP code.'));
    } finally {
      setLoading(false);
    }
  };

  // ── Forgot Password Handlers ──
  const handleRequestForgotOtp = async (e) => {
    e.preventDefault();
    setError('');
    if (!forgotPhone || forgotPhone.length < 10) {
      setError(t('auth.validPhone', 'Please enter a valid 10-digit mobile number.'));
      return;
    }
    setLoading(true);
    try {
      const res = await requestForgotPasswordOTP(forgotPhone);
      setForgotStep(2);
      setSuccessMsg(t('auth.resetOtpSent', 'OTP sent to your mobile number.'));
      if (res.dev_otp) setDevOtpHint(res.dev_otp);
    } catch (err) {
      setError(err.message || t('auth.resetOtpFailed', 'Failed to request password reset OTP.'));
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyForgotOtp = async (e) => {
    e.preventDefault();
    setError('');
    const fullOtp = forgotOtpDigits.join('');
    if (fullOtp.length !== 6) {
      setError(t('auth.otpRequired', 'Please enter the 6-digit OTP code.'));
      return;
    }
    setLoading(true);
    try {
      const res = await verifyForgotPasswordOTP(forgotPhone, fullOtp);
      setForgotResetToken(res.reset_token);
      setForgotStep(3);
      setSuccessMsg(t('auth.otpVerified', 'OTP verified. Set a new password below.'));
    } catch (err) {
      setError(err.message || t('auth.invalidOtp', 'Invalid OTP code.'));
    } finally {
      setLoading(false);
    }
  };

  const handleResetPasswordSubmit = async (e) => {
    e.preventDefault();
    setError('');
    if (newPassword.length < 6) {
      setError(t('auth.passwordLength', 'Password must be at least 6 characters.'));
      return;
    }
    if (newPassword !== confirmPassword) {
      setError(t('auth.passwordsMatch', 'Passwords do not match.'));
      return;
    }
    setLoading(true);
    try {
      await resetPassword(forgotResetToken, newPassword);
      setShowForgotModal(false);
      setForgotStep(1);
      setActiveTab('password');
      setSuccessMsg(t('auth.resetSuccess', 'Password updated successfully. Please sign in with your new password.'));
    } catch (err) {
      setError(err.message || t('auth.resetFailed', 'Failed to reset password.'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#F8FAFC] dark:bg-gray-950 text-[#111827] dark:text-gray-100 flex flex-col justify-between font-sans">
      
      {/* Top Navbar Header */}
      <header className="bg-white dark:bg-gray-900 border-b border-[#E2E8F0] dark:border-gray-800 px-6 h-16 flex items-center justify-between">
        <Link to="/" className="flex items-center gap-2.5" aria-label={t('home.accessibilityLogo', 'YojSetu Home')}>
          <img
            src={logoSrc}
            alt="YojSetu Logo"
            className="h-12 md:h-14 w-auto object-contain hover:opacity-95 transition-opacity"
          />
        </Link>
        <div className="flex items-center gap-3">
          <LanguageSelector compact align="right" />
          <Link to="/register" className="text-sm font-medium text-[#2563EB] hover:text-blue-700">
            {t('nav.register', 'Create Account')}
          </Link>
        </div>
      </header>

      {/* Main Login Card */}
      <div className="flex-1 flex items-center justify-center p-6 py-12">
        <div className="w-full max-w-md bg-white dark:bg-gray-900 border border-[#E2E8F0] dark:border-gray-700 rounded-2xl shadow-sm p-8 space-y-6">
          
          <div className="text-center space-y-2">
            <div className="flex justify-center mb-3">
              <img
                src={logoSrc}
                alt="YojSetu Logo"
                className="h-24 md:h-28 w-auto object-contain"
              />
            </div>
            <h1 className="text-2xl font-semibold text-[#0F1B3D] dark:text-gray-100 tracking-tight">
              {t('auth.loginTitle', 'Welcome back')}
            </h1>
            <p className="text-sm text-[#64748B] dark:text-gray-300">
              {t('auth.loginSubtitle', 'Sign in to access your saved schemes and applications')}
            </p>
          </div>

          {/* Mode Switcher Tabs */}
          <div className="flex bg-[#F8FAFC] dark:bg-gray-800 p-1 rounded-xl border border-[#E2E8F0] dark:border-gray-700">
            <button
              onClick={() => { setActiveTab('password'); setError(''); setSuccessMsg(''); }}
              className={`flex-1 py-2 text-xs font-medium rounded-lg transition-all cursor-pointer ${
                activeTab === 'password' ? 'bg-white dark:bg-gray-700 text-[#0F1B3D] dark:text-white shadow-xs' : 'text-[#64748B] dark:text-gray-400 hover:text-[#111827] dark:hover:text-white'
              }`}
            >
              {t('auth.tabPassword', 'Password Login')}
            </button>
            <button
              onClick={() => { setActiveTab('otp'); setError(''); setSuccessMsg(''); }}
              className={`flex-1 py-2 text-xs font-medium rounded-lg transition-all cursor-pointer ${
                activeTab === 'otp' ? 'bg-white dark:bg-gray-700 text-[#0F1B3D] dark:text-white shadow-xs' : 'text-[#64748B] dark:text-gray-400 hover:text-[#111827] dark:hover:text-white'
              }`}
            >
              {t('auth.tabOtp', 'Login with OTP')}
            </button>
          </div>

          {/* Error & Success Messages */}
          {error && (
            <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded-xl text-xs flex items-center justify-between">
              <span>{error}</span>
              <button onClick={() => setError('')} aria-label={t('common.close', 'Close')} className="font-bold text-red-500 hover:text-red-700">×</button>
            </div>
          )}

          {successMsg && (
            <div className="bg-emerald-50 border border-emerald-200 text-emerald-700 px-4 py-3 rounded-xl text-xs">
              {successMsg}
            </div>
          )}

          {devOtpHint && (
            <div className="bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 text-[#2563EB] dark:text-blue-300 px-4 py-2.5 rounded-xl text-xs font-mono text-center font-semibold">
              Demo OTP: {devOtpHint}
            </div>
          )}

          {/* ── PASSWORD LOGIN FORM ── */}
          {activeTab === 'password' && (
            <form onSubmit={handlePasswordLogin} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-[#111827] dark:text-gray-200 mb-1.5">
                  {t('auth.identifierLabel', 'Mobile Number or Email')}
                </label>
                <input
                  type="text"
                  required
                  placeholder={t('auth.identifierPlaceholder', 'Enter 10-digit phone or email')}
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  className="w-full px-3.5 py-2.5 bg-white dark:bg-gray-800 border border-[#E2E8F0] dark:border-gray-700 rounded-xl text-sm text-[#111827] dark:text-gray-100 focus:outline-none focus:border-[#2563EB] transition-colors"
                />
              </div>

              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label className="block text-xs font-medium text-[#111827] dark:text-gray-200">
                    {t('auth.passwordLabel', 'Password')}
                  </label>
                  <button
                    type="button"
                    onClick={() => { setShowForgotModal(true); setForgotStep(1); setError(''); setSuccessMsg(''); }}
                    className="text-xs font-medium text-[#2563EB] hover:underline cursor-pointer"
                  >
                    {t('auth.forgotPasswordLink', 'Forgot password?')}
                  </button>
                </div>
                <input
                  type="password"
                  required
                  placeholder="••••••••"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full px-3.5 py-2.5 bg-white dark:bg-gray-800 border border-[#E2E8F0] dark:border-gray-700 rounded-xl text-sm text-[#111827] dark:text-gray-100 focus:outline-none focus:border-[#2563EB] transition-colors"
                />
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full bg-[#2563EB] hover:bg-blue-700 text-white font-medium text-sm py-3 rounded-xl transition-all shadow-xs disabled:opacity-50 cursor-pointer"
              >
                {loading ? t('auth.signingIn', 'Signing in...') : t('auth.signInButton', 'Sign in')}
              </button>
            </form>
          )}

          {/* ── OTP LOGIN FORM ── */}
          {activeTab === 'otp' && (
            <div className="space-y-4">
              {!otpSent ? (
                <form onSubmit={handleSendLoginOtp} className="space-y-4">
                  <div>
                    <label className="block text-xs font-medium text-[#111827] dark:text-gray-200 mb-1.5">
                      {t('auth.phoneLabel', 'Mobile Number')}
                    </label>
                    <input
                      type="tel"
                      required
                      placeholder={t('auth.phonePlaceholder', '10-digit mobile number')}
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      className="w-full px-3.5 py-2.5 bg-white dark:bg-gray-800 border border-[#E2E8F0] dark:border-gray-700 rounded-xl text-sm text-[#111827] dark:text-gray-100 focus:outline-none focus:border-[#2563EB] transition-colors"
                    />
                  </div>

                  <button
                    type="submit"
                    disabled={loading}
                    className="w-full bg-[#2563EB] hover:bg-blue-700 text-white font-medium text-sm py-3 rounded-xl transition-all shadow-xs disabled:opacity-50 cursor-pointer"
                  >
                    {loading ? t('auth.sendingOtp', 'Sending code...') : t('auth.sendOtpButton', 'Request OTP')}
                  </button>
                </form>
              ) : (
                <form onSubmit={handleVerifyLoginOtp} className="space-y-5">
                  <div className="text-center space-y-1">
                    <p className="text-xs font-medium text-[#111827] dark:text-gray-200">
                      {t('auth.verifyPhoneTitle', 'Verify your mobile number')}
                    </p>
                    <p className="text-xs text-[#64748B] dark:text-gray-400">
                      {t('auth.enterOtpPrompt', 'Enter the 6-digit code sent to')} {phone}
                    </p>
                  </div>

                  {/* 6 OTP Boxes */}
                  <div className="flex justify-between gap-2" onPaste={(e) => handleOtpPaste(e, false)}>
                    {otpDigits.map((digit, idx) => (
                      <input
                        key={idx}
                        ref={(el) => (otpInputRefs.current[idx] = el)}
                        type="text"
                        inputMode="numeric"
                        maxLength={1}
                        value={digit}
                        onChange={(e) => handleOtpChange(idx, e.target.value, false)}
                        onKeyDown={(e) => handleOtpKeyDown(idx, e, false)}
                        className="w-11 h-12 text-center text-lg font-semibold bg-white dark:bg-gray-800 border border-[#E2E8F0] dark:border-gray-700 rounded-xl focus:outline-none focus:border-[#2563EB] transition-colors"
                      />
                    ))}
                  </div>

                  <button
                    type="submit"
                    disabled={loading}
                    className="w-full bg-[#2563EB] hover:bg-blue-700 text-white font-medium text-sm py-3 rounded-xl transition-all shadow-xs disabled:opacity-50 cursor-pointer"
                  >
                    {loading ? t('auth.verifying', 'Verifying...') : t('auth.verifyOtpSignIn', 'Verify & Login')}
                  </button>

                  <div className="text-center pt-2 border-t border-[#E2E8F0] dark:border-gray-800">
                    {cooldown > 0 ? (
                      <span className="text-xs text-[#64748B] dark:text-gray-400">
                        {t('auth.resendOtpIn', 'Resend code in {sec}s', { sec: cooldown })}
                      </span>
                    ) : (
                      <button
                        type="button"
                        onClick={handleSendLoginOtp}
                        className="text-xs font-medium text-[#2563EB] hover:underline cursor-pointer"
                      >
                        {t('auth.resendOtp', 'Resend OTP')}
                      </button>
                    )}
                  </div>
                </form>
              )}
            </div>
          )}

          {/* Footer Link */}
          <div className="text-center pt-4 border-t border-[#E2E8F0] dark:border-gray-800">
            <p className="text-xs text-[#64748B] dark:text-gray-400">
              {t('auth.noAccount', "Don't have an account?")}{' '}
              <Link to="/register" className="font-medium text-[#2563EB] hover:underline">
                {t('auth.registerLink', 'Register now')}
              </Link>
            </p>
          </div>

        </div>
      </div>

      {/* ── FORGOT PASSWORD MODAL ── */}
      {showForgotModal && (
        <div className="fixed inset-0 z-50 bg-black/40 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white dark:bg-gray-900 border border-[#E2E8F0] dark:border-gray-700 rounded-2xl max-w-md w-full p-6 space-y-5 relative shadow-lg">
            
            <div className="flex items-center justify-between pb-3 border-b border-[#E2E8F0] dark:border-gray-800">
              <h3 className="text-base font-semibold text-[#0F1B3D] dark:text-gray-100">
                {t('auth.forgotModalTitle', 'Reset Password')}
              </h3>
              <button
                onClick={() => setShowForgotModal(false)}
                className="text-[#64748B] hover:text-[#111827] dark:hover:text-white font-bold text-lg cursor-pointer"
              >
                ×
              </button>
            </div>

            {error && (
              <div className="bg-red-50 border border-red-200 text-red-700 p-3 rounded-xl text-xs">
                {error}
              </div>
            )}

            {/* Step 1: Phone */}
            {forgotStep === 1 && (
              <form onSubmit={handleRequestForgotOtp} className="space-y-4">
                <div>
                  <label className="block text-xs font-medium text-[#111827] dark:text-gray-200 mb-1.5">
                    {t('auth.phoneLabel', 'Mobile Number')}
                  </label>
                  <input
                    type="tel"
                    required
                    placeholder={t('auth.phonePlaceholder', 'Enter registered 10-digit number')}
                    value={forgotPhone}
                    onChange={(e) => setForgotPhone(e.target.value)}
                    className="w-full px-3.5 py-2.5 bg-white dark:bg-gray-800 border border-[#E2E8F0] dark:border-gray-700 rounded-xl text-sm focus:outline-none focus:border-[#2563EB]"
                  />
                </div>
                <button
                  type="submit"
                  disabled={loading}
                  className="w-full bg-[#2563EB] text-white py-2.5 rounded-xl font-medium text-sm hover:bg-blue-700 cursor-pointer"
                >
                  {loading ? t('auth.sendingOtp', 'Sending code...') : t('auth.sendResetCode', 'Send OTP Code')}
                </button>
              </form>
            )}

            {/* Step 2: OTP Verification */}
            {forgotStep === 2 && (
              <form onSubmit={handleVerifyForgotOtp} className="space-y-4">
                {devOtpHint && (
                  <div className="bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 text-[#2563EB] dark:text-blue-300 px-4 py-2 rounded-xl text-xs font-mono text-center font-semibold">
                    Demo OTP: {devOtpHint}
                  </div>
                )}
                <p className="text-xs text-[#64748B] dark:text-gray-400">
                  {t('auth.enterOtpPrompt', 'Enter the 6-digit code sent to')} {forgotPhone}
                </p>
                <div className="flex justify-between gap-2" onPaste={(e) => handleOtpPaste(e, true)}>
                  {forgotOtpDigits.map((digit, idx) => (
                    <input
                      key={idx}
                      ref={(el) => (forgotOtpInputRefs.current[idx] = el)}
                      type="text"
                      inputMode="numeric"
                      maxLength={1}
                      value={digit}
                      onChange={(e) => handleOtpChange(idx, e.target.value, true)}
                      onKeyDown={(e) => handleOtpKeyDown(idx, e, true)}
                      className="w-11 h-12 text-center text-lg font-semibold bg-white dark:bg-gray-800 border border-[#E2E8F0] dark:border-gray-700 rounded-xl focus:outline-none focus:border-[#2563EB]"
                    />
                  ))}
                </div>
                <button
                  type="submit"
                  disabled={loading}
                  className="w-full bg-[#2563EB] text-white py-2.5 rounded-xl font-medium text-sm hover:bg-blue-700 cursor-pointer"
                >
                  {loading ? t('auth.verifying', 'Verifying...') : t('auth.verifyResetCode', 'Verify OTP')}
                </button>
              </form>
            )}

            {/* Step 3: Set New Password */}
            {forgotStep === 3 && (
              <form onSubmit={handleResetPasswordSubmit} className="space-y-4">
                <div>
                  <label className="block text-xs font-medium text-[#111827] dark:text-gray-200 mb-1">
                    {t('auth.newPasswordLabel', 'New Password')}
                  </label>
                  <input
                    type="password"
                    required
                    placeholder={t('auth.createPasswordPlaceholder', 'At least 6 characters')}
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    className="w-full px-3.5 py-2.5 bg-white dark:bg-gray-800 border border-[#E2E8F0] dark:border-gray-700 rounded-xl text-sm focus:outline-none focus:border-[#2563EB]"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-[#111827] dark:text-gray-200 mb-1">
                    {t('auth.confirmPasswordLabel', 'Confirm New Password')}
                  </label>
                  <input
                    type="password"
                    required
                    placeholder={t('auth.confirmPasswordPlaceholder', 'Re-enter new password')}
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    className="w-full px-3.5 py-2.5 bg-white dark:bg-gray-800 border border-[#E2E8F0] dark:border-gray-700 rounded-xl text-sm focus:outline-none focus:border-[#2563EB]"
                  />
                </div>
                <button
                  type="submit"
                  disabled={loading}
                  className="w-full bg-[#2563EB] text-white py-2.5 rounded-xl font-medium text-sm hover:bg-blue-700 cursor-pointer"
                >
                  {loading ? t('common.loading', 'Updating...') : t('auth.setNewPassword', 'Set New Password')}
                </button>
              </form>
            )}

          </div>
        </div>
      )}

      <footer className="py-4 text-center text-xs text-[#64748B]">
        {t('home.copyright', '© Yojsetu. All rights reserved.')}
      </footer>
    </div>
  );
}
