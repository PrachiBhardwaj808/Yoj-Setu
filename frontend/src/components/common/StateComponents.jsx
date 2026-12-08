import { useLanguage } from '@/context/LanguageContext';
import { AlertTriangleIcon, InboxIcon } from '@/components/common/Icons';

/** LoadingState — consistent loading skeleton for all data-driven pages */
export function LoadingState({ message, _rows = 4 }) {
  const { t } = useLanguage();
  const displayMsg = message !== undefined ? message : t('common.loading', 'Loading…');

  return (
    <div className="flex flex-col items-center justify-center py-16 gap-4">
      <svg className="w-8 h-8 text-blue-600 animate-spin" viewBox="0 0 24 24" fill="none">
        <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
        <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
      </svg>
      <p className="text-sm text-gray-500 font-medium">{displayMsg}</p>
    </div>
  );
}

/** ErrorState — consistent error display */
export function ErrorState({ message, onRetry }) {
  const { t } = useLanguage();
  const displayMsg = message !== undefined ? message : t('common.somethingWentWrong', 'Something went wrong.');

  return (
    <div className="flex flex-col items-center justify-center py-16 gap-4 text-center px-4">
      <div className="w-12 h-12 rounded-full bg-red-50 dark:bg-red-900/20 flex items-center justify-center text-red-600 dark:text-red-400">
        <AlertTriangleIcon className="w-6 h-6" />
      </div>
      <div>
        <p className="font-semibold text-gray-800 dark:text-slate-100 mb-1">{t('common.errorTitle', 'Unable to load')}</p>
        <p className="text-sm text-gray-500 dark:text-slate-400 max-w-sm">{displayMsg}</p>
      </div>
      {onRetry && (
        <button
          onClick={onRetry}
          className="px-5 py-2.5 bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold rounded-xl transition-colors cursor-pointer"
        >
          {t('common.tryAgain', 'Try Again')}
        </button>
      )}
    </div>
  );
}

/** EmptyState — no results / empty list placeholder */
export function EmptyState({ icon = null, title, description = '', action }) {
  const { t } = useLanguage();
  const displayTitle = title !== undefined ? title : t('common.nothingHere', 'Nothing here yet');

  return (
    <div className="flex flex-col items-center justify-center py-16 gap-3 text-center px-4">
      <div className="w-12 h-12 rounded-full bg-gray-100 dark:bg-slate-800 flex items-center justify-center text-gray-400 dark:text-slate-400">
        {icon || <InboxIcon className="w-6 h-6" />}
      </div>
      <p className="font-semibold text-gray-800 dark:text-slate-100">{displayTitle}</p>
      {description && <p className="text-sm text-gray-500 dark:text-slate-400 max-w-sm">{description}</p>}
      {action && (
        <button
          onClick={action.onClick}
          className="mt-2 px-5 py-2.5 bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold rounded-xl transition-colors cursor-pointer"
        >
          {action.label}
        </button>
      )}
    </div>
  );
}
