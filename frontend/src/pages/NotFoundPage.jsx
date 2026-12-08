import { Link } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { useLanguage } from '@/context/LanguageContext';
import { SearchIcon } from '@/components/common/Icons';

export default function NotFoundPage() {
  const { t } = useLanguage();

  return (
    <div className="min-h-[calc(100vh-8rem)] flex flex-col items-center justify-center text-center px-4">
      <div
        className="w-16 h-16 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-300 flex items-center justify-center mb-5"
        aria-label={t('common.magnifyingGlass', 'magnifying glass')}
      >
        <SearchIcon className="w-7 h-7" />
      </div>
      <h1 className="text-4xl font-extrabold text-slate-900 dark:text-white mb-2">
        {t('common.notFoundTitle', '404 — Page Not Found')}
      </h1>
      <p className="text-slate-500 dark:text-slate-400 text-sm max-w-sm mb-6">
        {t('common.notFoundDesc', "The page you are looking for doesn't exist, has been removed, or is temporarily unavailable.")}
      </p>
      
      <Button variant="default" asChild>
        <Link to="/">
          {t('common.goHome', 'Go to Home Page')}
        </Link>
      </Button>
    </div>
  );
}
