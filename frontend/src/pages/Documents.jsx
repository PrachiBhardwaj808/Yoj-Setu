import { useCallback, useEffect, useState } from 'react';
import { useProfile } from '@/context/ProfileContext';
import { useAuth } from '@/context/AuthContext';
import { useLanguage } from '@/context/LanguageContext';
import { Link } from 'react-router-dom';
import { DOCUMENT_DEFINITIONS } from '@/data/documentCatalog';
import {
  deleteDocument,
  getDocuments,
  saveDocumentMetadata,
} from '@/services/documentService';
import { ArrowRightIcon, ChevronLeftIcon, ExternalLinkIcon, LightbulbIcon, XIcon } from '@/components/common/Icons';

const DOCUMENT_CATEGORY_KEYS = {
  'Identity Proof': 'documents.identityProof',
  Financial: 'documents.financialCategory',
  'Household & Food Security': 'documents.householdFoodSecurity',
  'Income Proof': 'documents.incomeProof',
  'Social Category': 'profile.socialCategory',
  'Agriculture & Property': 'documents.agricultureProperty',
  'Special Assistance': 'documents.specialAssistance',
};

export default function Documents() {
  const { user } = useAuth();
  const { profile, updateProfile } = useProfile();
  const { t } = useLanguage();
  const [filter, setFilter] = useState('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [toastMessage, setToastMessage] = useState(null);
  const [errorMessage, setErrorMessage] = useState('');
  const [loading, setLoading] = useState(true);
  const [savingKey, setSavingKey] = useState(null);
  const [dbDocumentsByType, setDbDocumentsByType] = useState({});

  const loadDocumentsFromDb = useCallback(async () => {
    if (!user?.id) {
      setDbDocumentsByType({});
      setLoading(false);
      return;
    }
    setLoading(true);
    setErrorMessage('');
    try {
      const docs = await getDocuments();
      const mapped = {};
      for (const d of docs) {
        if (d.document_type) {
          mapped[d.document_type] = d;
        }
      }
      setDbDocumentsByType(mapped);
    } catch (err) {
      console.error('Failed to fetch user documents from PostgreSQL:', err);
      setErrorMessage('Unable to load your saved documents from the database. Please try again.');
    } finally {
      setLoading(false);
    }
  }, [user?.id]);

  useEffect(() => {
    loadDocumentsFromDb();
  }, [loadDocumentsFromDb]);

  const getStatus = (doc) => {
    const dbDoc = dbDocumentsByType[doc.key];
    if (dbDoc?.verification_status) {
      return dbDoc.verification_status;
    }
    return profile[doc.key] || 'Not sure';
  };

  const handleStatusChange = async (doc, newStatus) => {
    setSavingKey(doc.key);
    setErrorMessage('');
    try {
      const savedDoc = await saveDocumentMetadata({
        document_type: doc.key,
        document_name: doc.title,
        verification_status: newStatus,
        metadata: { category: doc.category, authority: doc.authority },
      });
      setDbDocumentsByType((prev) => ({
        ...prev,
        [doc.key]: savedDoc,
      }));
      await updateProfile({ [doc.key]: newStatus });
      setToastMessage('documents.statusUpdated');
      setTimeout(() => setToastMessage(null), 3000);
    } catch (err) {
      console.error('Failed to update document metadata:', err);
      setErrorMessage(`Could not save status for ${doc.title}. Please try again.`);
    } finally {
      setSavingKey(null);
    }
  };

  const statusLabels = {
    Yes: t('onboarding.yes', 'Yes'),
    'In progress': t('common.inProgress', 'In progress'),
    'Not sure': t('common.notSure', 'Not Sure'),
    No: t('onboarding.no', 'No'),
    'Not applicable': t('common.notApplicable', 'Not Applicable'),
  };

  const handleResetDocument = async (doc) => {
    const dbDoc = dbDocumentsByType[doc.key];
    if (!dbDoc?.document_id) return;
    setSavingKey(doc.key);
    setErrorMessage('');
    try {
      await deleteDocument(dbDoc.document_id);
      setDbDocumentsByType((prev) => {
        const next = { ...prev };
        delete next[doc.key];
        return next;
      });
      await updateProfile({ [doc.key]: 'Not sure' });
      setToastMessage(`Removed saved status for ${doc.title}.`);
      setTimeout(() => setToastMessage(null), 3000);
    } catch (err) {
      console.error('Failed to delete document record:', err);
      setErrorMessage(`Could not remove saved record for ${doc.title}. Please try again.`);
    } finally {
      setSavingKey(null);
    }
  };

  const availableCount = DOCUMENT_DEFINITIONS.filter((d) => getStatus(d) === 'Yes').length;
  const inProgressCount = DOCUMENT_DEFINITIONS.filter((d) => {
    const s = getStatus(d);
    return s === 'In progress' || s === 'Not sure' || s === 'pending';
  }).length;
  const missingCount = DOCUMENT_DEFINITIONS.filter((d) => getStatus(d) === 'No').length;

  const filteredDocs = DOCUMENT_DEFINITIONS.filter((doc) => {
    const status = getStatus(doc);
    const matchesFilter =
      filter === 'all' ||
      (filter === 'ready' && status === 'Yes') ||
      (filter === 'pending' && (status === 'In progress' || status === 'Not sure' || status === 'pending')) ||
      (filter === 'missing' && status === 'No');

    const q = searchQuery.trim().toLowerCase();
    const matchesSearch =
      !q ||
      doc.title.toLowerCase().includes(q) ||
      doc.category.toLowerCase().includes(q) ||
      doc.description.toLowerCase().includes(q);

    return matchesFilter && matchesSearch;
  });

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">{t('documents.title', 'Citizen Document Vault')}</h1>
          <p className="text-sm text-gray-500 mt-1">
            {t('documents.subtitle', 'Keep track of verification documents needed for government welfare schemes and DBT transfers.')}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <a
            href="https://www.digilocker.gov.in"
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold rounded-xl shadow-sm transition-colors"
          >
            <span>{t('documents.digilockerConnected', 'Open DigiLocker')}</span>
            <ExternalLinkIcon className="w-4 h-4" />
          </a>
        </div>
      </div>

      {toastMessage && (
        <div className="p-3 bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-xl text-sm flex items-center justify-between">
          <span>{t(toastMessage, toastMessage)}</span>
          <button
            type="button"
            onClick={() => setToastMessage(null)}
            aria-label={t('common.dismiss', 'Dismiss')}
            className="text-emerald-600 hover:text-emerald-800 ml-2 p-1 rounded cursor-pointer transition-colors"
          >
            <XIcon className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {errorMessage && (
        <div role="alert" className="p-3 bg-rose-50 border border-rose-200 text-rose-800 rounded-xl text-sm flex items-center justify-between">
          <span>{errorMessage}</span>
          <button onClick={loadDocumentsFromDb} className="font-semibold underline ml-3 cursor-pointer">
            {t('common.retry', 'Retry')}
          </button>
        </div>
      )}

      {/* Summary Metrics */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="bg-white p-4 rounded-2xl border border-gray-100 shadow-sm">
          <span className="text-xs font-semibold text-gray-500 uppercase tracking-wider">{t('documents.totalDocuments', 'Total Documents')}</span>
          <p className="text-2xl font-bold text-gray-900 mt-1">{DOCUMENT_DEFINITIONS.length}</p>
        </div>
        <div className="bg-white p-4 rounded-2xl border border-emerald-100 shadow-sm">
          <span className="text-xs font-semibold text-emerald-600 uppercase tracking-wider">{t('documents.verifiedReady', 'Ready & Available')}</span>
          <p className="text-2xl font-bold text-emerald-600 mt-1">{availableCount}</p>
        </div>
        <div className="bg-white p-4 rounded-2xl border border-amber-100 shadow-sm">
          <span className="text-xs font-semibold text-amber-600 uppercase tracking-wider">
            {t('common.inProgress', 'In Progress')} / {t('common.notSure', 'Not Sure')}
          </span>
          <p className="text-2xl font-bold text-amber-600 mt-1">{inProgressCount}</p>
        </div>
        <div className="bg-white p-4 rounded-2xl border border-rose-100 shadow-sm">
          <span className="text-xs font-semibold text-rose-600 uppercase tracking-wider">{t('documents.missingAction', 'Missing / Needed')}</span>
          <p className="text-2xl font-bold text-rose-600 mt-1">{missingCount}</p>
        </div>
      </div>

      {/* Filter Tabs & Search */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-gray-200 pb-3">
        <div className="flex gap-2 overflow-x-auto">
          {[
            { id: 'all', label: `${t('schemes.allCategories', 'All')} (${DOCUMENT_DEFINITIONS.length})` },
            { id: 'ready', label: `${t('documents.availableInVault', 'Ready')} (${availableCount})` },
            { id: 'pending', label: `${t('common.inProgress', 'In Progress')} (${inProgressCount})` },
            { id: 'missing', label: `${t('documents.actionRequired', 'Missing')} (${missingCount})` },
          ].map((tab) => (
            <button
              key={tab.id}
              onClick={() => setFilter(tab.id)}
              className={`px-4 py-2 rounded-xl text-sm font-semibold transition-colors cursor-pointer shrink-0 ${
                filter === tab.id
                  ? 'bg-blue-600 text-white'
                  : 'text-gray-600 hover:bg-gray-100'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
        <input
          type="text"
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          placeholder={t('documents.searchPlaceholder', 'Search documents...')}
          className="w-full sm:w-64 rounded-xl border border-gray-200 bg-white px-3 py-2 text-xs text-gray-700 focus:outline-none focus:border-blue-500"
        />
      </div>

      {/* Documents List */}
      {loading ? (
        <div className="py-12 text-center text-sm text-gray-500">
          <div className="inline-block w-6 h-6 border-2 border-blue-600 border-t-transparent rounded-full animate-spin mb-2" />
          <p>Loading document records from database...</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {filteredDocs.map((doc) => {
            const status = getStatus(doc);
            const dbDoc = dbDocumentsByType[doc.key];
            const isReady = status === 'Yes';
            const isPending = status === 'In progress' || status === 'Not sure' || status === 'pending';
            const isNA = status === 'Not applicable';
            const isBusy = savingKey === doc.key;

            return (
              <div
                key={doc.key}
                className={`bg-white rounded-2xl p-5 border shadow-sm transition-all ${
                  isReady
                    ? 'border-emerald-200 ring-1 ring-emerald-100'
                    : isPending
                    ? 'border-amber-200'
                    : isNA
                    ? 'border-gray-200 opacity-75'
                    : 'border-rose-200'
                }`}
              >
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <span className="inline-block text-[11px] font-bold text-blue-600 uppercase tracking-wider bg-blue-50 px-2 py-0.5 rounded-md mb-1">
                      {t(DOCUMENT_CATEGORY_KEYS[doc.category], doc.category)}
                    </span>
                    <h3 className="text-base font-bold text-gray-900">{t(doc.titleKey, doc.title)}</h3>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span
                      className={`px-2.5 py-1 text-xs font-bold rounded-lg ${
                        isReady
                          ? 'bg-emerald-50 text-emerald-700'
                          : isPending
                          ? 'bg-amber-50 text-amber-700'
                          : isNA
                          ? 'bg-gray-100 text-gray-600'
                          : 'bg-rose-50 text-rose-700'
                      }`}
                    >
                      {statusLabels[status] || t('common.notAvailable', 'Not provided')}
                    </span>
                    {dbDoc?.document_id && (
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => handleResetDocument(doc)}
                        aria-label="Clear saved status"
                        className="text-gray-400 hover:text-rose-600 p-1 rounded cursor-pointer transition-colors"
                        title="Clear saved status"
                      >
                        <XIcon className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                </div>

                <p className="text-xs text-gray-600 mt-2 leading-relaxed">
                  {t(doc.descriptionKey, doc.description)}
                </p>

                {/* Required By */}
                <div className="mt-3 pt-3 border-t border-gray-100">
                  <p className="text-[11px] font-semibold text-gray-400 uppercase tracking-wider">{t('documents.requiredFor', 'Required by schemes:')}</p>
                  <div className="flex flex-wrap gap-1.5 mt-1.5">
                    {doc.requiredBy.map((s, idx) => (
                      <span key={idx} className="text-xs bg-slate-50 text-slate-700 border border-slate-200/60 px-2 py-0.5 rounded-md">
                        {s}
                      </span>
                    ))}
                  </div>
                </div>

                {/* Status Selector & Help */}
                <div className="mt-4 pt-3 border-t border-gray-100 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                  <div className="flex items-center gap-1.5 text-xs">
                    <label htmlFor={`status-${doc.key}`} className="text-gray-500 font-medium">{t('schemes.status', 'Status:')}</label>
                    <select
                      id={`status-${doc.key}`}
                      value={status}
                      disabled={isBusy}
                      onChange={(e) => handleStatusChange(doc, e.target.value)}
                      className="text-xs font-semibold bg-gray-50 border border-gray-200 rounded-lg px-2 py-1 text-gray-700 focus:outline-none focus:ring-2 focus:ring-blue-500 cursor-pointer disabled:opacity-50"
                    >
                      <option value="Yes">{t('documents.availableInVault', 'Ready (Available)')}</option>
                      <option value="In progress">{t('common.inProgress', 'In Progress')}</option>
                      <option value="Not sure">{t('common.notSure', 'Not Sure')}</option>
                      <option value="No">{t('onboarding.no', 'No')}</option>
                      <option value="Not applicable">{t('common.notApplicable', 'Not Applicable')}</option>
                    </select>
                  </div>

                  <a
                    href={doc.helpUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-xs text-blue-600 hover:text-blue-700 font-semibold inline-flex items-center gap-1"
                  >
                    <span>{t('applications.viewPortal', 'Official Portal')}</span>
                    <ArrowRightIcon className="w-3.5 h-3.5" />
                  </a>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Helpful Guidance */}
      <div className="p-4 bg-blue-50/70 border border-blue-100 rounded-2xl flex items-start gap-3">
        <div className="w-8 h-8 rounded-xl bg-blue-600 text-white flex items-center justify-center flex-shrink-0">
          <LightbulbIcon className="w-4 h-4" />
        </div>
        <div>
          <h4 className="text-sm font-bold text-blue-900">{t('documents.digilockerGuidanceTitle', 'DigiLocker guidance')}</h4>
          <p className="text-xs text-blue-700 mt-1 leading-relaxed">
            {t(
              'documents.digilockerGuidance',
              'Citizens can fetch legally valid electronic copies of Aadhaar, Driving License, Ration Card, and Class X/XII marksheet directly via DigiLocker. Documents stored in DigiLocker are treated at par with physical originals under Rule 9A of the Information Technology (Preservation and Retention of Information by Intermediaries Providing Digital Locker Facilities) Rules, 2016.'
            )}
          </p>
          <div className="mt-2">
            <Link to="/schemes" className="text-xs font-bold text-blue-800 hover:underline inline-flex items-center gap-1">
              <ChevronLeftIcon className="w-3.5 h-3.5" />
              <span>{t('home.exploreSchemes', 'Browse eligible schemes requiring these documents')}</span>
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
