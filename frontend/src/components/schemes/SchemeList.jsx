import { useCallback, useEffect, useState } from "react";
import { compareSchemes, getAllSchemes } from "@/services/schemeService";
import { useLanguage } from "@/context/LanguageContext";
import SchemeCard from "./SchemeCard";
import { filterSchemes, getSchemeRouteId } from '../../utils/schemeUtils';
import { SearchIcon, XIcon } from '@/components/common/Icons';

export default function SchemeList() {
    const { t } = useLanguage();
    const [schemes, setSchemes] = useState([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");
    const [searchText, setSearchText] = useState("");
    const [category, setCategory] = useState("All");
    const [compareIds, setCompareIds] = useState([]);
    const [compareResult, setCompareResult] = useState(null);
    const [comparing, setComparing] = useState(false);
    const [compareError, setCompareError] = useState("");

    const loadSchemes = useCallback(async () => {
        setLoading(true);
        setError("");
        try {
            const data = await getAllSchemes({}, { throwOnError: true });
            setSchemes(Array.isArray(data) ? data : []);
        } catch (err) {
            console.error("Error fetching schemes in SchemeList:", err);
            setError(t('schemes.loadError', 'Unable to load schemes from the database. Please verify the backend is running.'));
        } finally {
            setLoading(false);
        }
    }, [t]);

    useEffect(() => {
        loadSchemes();
    }, [loadSchemes]);

    const toggleCompare = (scheme) => {
        const refId = scheme.external_scheme_id || scheme.id;
        setCompareError("");
        setCompareIds((prev) => {
            if (prev.includes(refId)) {
                return prev.filter((id) => id !== refId);
            }
            if (prev.length >= 3) {
                return [...prev.slice(1), refId];
            }
            return [...prev, refId];
        });
    };

    const handleCompareNow = async () => {
        if (compareIds.length < 2) return;
        setComparing(true);
        setCompareError("");
        try {
            const data = await compareSchemes(compareIds);
            setCompareResult(data.schemes || []);
        } catch (err) {
            setCompareError(err?.response?.data?.detail || err?.message || "Unable to compare selected schemes.");
        } finally {
            setComparing(false);
        }
    };

    const categories = ["All", ...new Set(schemes.map(s => s.category).filter(Boolean))];

    const filteredSchemes = filterSchemes(schemes, searchText, category);

    return (
        <div className="space-y-4">
            <div className="flex flex-col sm:flex-row gap-3">
                <div className="relative flex-1">
                    <SearchIcon className="w-4 h-4 text-gray-400 pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2" />
                    <input
                        type="text"
                        placeholder={t('schemes.searchPlaceholder', 'Search by scheme name, keywords, or benefits...')}
                        value={searchText}
                        onChange={(e) => setSearchText(e.target.value)}
                        className="w-full bg-white dark:bg-slate-900 border border-gray-200 dark:border-slate-700 rounded-xl pl-10 pr-9 py-2.5 text-sm focus:outline-none focus:border-blue-500 shadow-xs"
                    />
                    {searchText && (
                        <button
                            type="button"
                            onClick={() => setSearchText("")}
                            aria-label="Clear search"
                            className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 rounded-md text-gray-400 hover:text-gray-600 transition-colors cursor-pointer"
                        >
                            <XIcon className="w-3.5 h-3.5" />
                        </button>
                    )}
                </div>
                <select
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                    className="bg-white dark:bg-slate-900 border border-gray-200 dark:border-slate-700 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:border-blue-500 shadow-xs text-[#0F1B3D] dark:text-slate-100"
                >
                    {categories.map((cat) => (
                        <option key={cat} value={cat}>
                            {cat === "All" ? t('schemes.allCategories', 'All Categories') : cat}
                        </option>
                    ))}
                </select>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-gray-500 px-1">
                <span>{t('schemes.showing', 'Showing')} {filteredSchemes.length} {t('schemes.schemesCount', 'schemes')}</span>
                <div className="flex items-center gap-3">
                    {compareIds.length > 0 && (
                        <div className="flex items-center gap-2">
                            <button
                                type="button"
                                disabled={compareIds.length < 2 || comparing}
                                onClick={handleCompareNow}
                                className="bg-blue-600 hover:bg-blue-700 disabled:bg-blue-300 text-white px-3 py-1 rounded-lg font-medium transition-colors cursor-pointer"
                            >
                                {comparing ? "Comparing..." : `Compare (${compareIds.length}/3)`}
                            </button>
                            <button
                                type="button"
                                onClick={() => { setCompareIds([]); setCompareResult(null); }}
                                className="text-gray-500 hover:text-gray-700 underline cursor-pointer"
                            >
                                Clear
                            </button>
                        </div>
                    )}
                    {category !== "All" && (
                        <button
                            onClick={() => setCategory("All")}
                            className="text-blue-600 hover:underline cursor-pointer"
                        >
                            {t('schemes.resetFilter', 'Reset category filter')}
                        </button>
                    )}
                </div>
            </div>

            {compareError && (
                <div role="alert" className="p-3 bg-rose-50 border border-rose-200 rounded-xl text-xs text-rose-800">
                    {compareError}
                </div>
            )}

            {Array.isArray(compareResult) && compareResult.length >= 2 && (
                <div className="bg-white dark:bg-slate-900 border border-blue-200 dark:border-blue-800 rounded-2xl p-4 shadow-sm space-y-3 overflow-x-auto">
                    <div className="flex items-center justify-between">
                        <h3 className="text-sm font-bold text-[#0F1B3D] dark:text-white">Scheme Comparison</h3>
                        <button
                            type="button"
                            onClick={() => setCompareResult(null)}
                            className="text-xs text-gray-500 hover:text-gray-700 cursor-pointer"
                        >
                            ✕
                        </button>
                    </div>
                    <table className="w-full text-xs text-left border-collapse">
                        <thead>
                            <tr className="border-b border-gray-200 dark:border-slate-700">
                                <th className="py-2 pr-3 font-semibold text-gray-500">Attribute</th>
                                {compareResult.map((s) => (
                                    <th key={s.external_scheme_id} className="py-2 px-3 font-bold text-[#0F1B3D] dark:text-white">
                                        {s.name}
                                    </th>
                                ))}
                            </tr>
                        </thead>
                        <tbody className="divide-y divide-gray-100 dark:divide-slate-800">
                            <tr>
                                <td className="py-2 pr-3 font-medium text-gray-500">Category / Dept</td>
                                {compareResult.map((s) => (
                                    <td key={s.external_scheme_id} className="py-2 px-3">{s.category} · {s.department}</td>
                                ))}
                            </tr>
                            <tr>
                                <td className="py-2 pr-3 font-medium text-gray-500">Benefits</td>
                                {compareResult.map((s) => (
                                    <td key={s.external_scheme_id} className="py-2 px-3 font-medium text-emerald-700 dark:text-emerald-400">{s.benefits}</td>
                                ))}
                            </tr>
                            <tr>
                                <td className="py-2 pr-3 font-medium text-gray-500">Income Limit</td>
                                {compareResult.map((s) => (
                                    <td key={s.external_scheme_id} className="py-2 px-3">{s.income_limit}</td>
                                ))}
                            </tr>
                            <tr>
                                <td className="py-2 pr-3 font-medium text-gray-500">Eligibility Rules</td>
                                {compareResult.map((s) => (
                                    <td key={s.external_scheme_id} className="py-2 px-3">
                                        {(s.eligibility_rules || []).length > 0
                                            ? s.eligibility_rules.map((r) => r.description).join('; ')
                                            : 'See official portal'}
                                    </td>
                                ))}
                            </tr>
                            <tr>
                                <td className="py-2 pr-3 font-medium text-gray-500">Required Documents</td>
                                {compareResult.map((s) => (
                                    <td key={s.external_scheme_id} className="py-2 px-3">
                                        {(s.required_documents || []).map((d) => d.document_name).join(', ') || 'See official portal'}
                                    </td>
                                ))}
                            </tr>
                            <tr>
                                <td className="py-2 pr-3 font-medium text-gray-500">Official Portal</td>
                                {compareResult.map((s) => (
                                    <td key={s.external_scheme_id} className="py-2 px-3">
                                        {(s.application_url || s.source_url) && (
                                            <a
                                                href={s.application_url || s.source_url}
                                                target="_blank"
                                                rel="noopener noreferrer"
                                                className="text-blue-600 hover:underline"
                                            >
                                                Open Portal ↗
                                            </a>
                                        )}
                                    </td>
                                ))}
                            </tr>
                        </tbody>
                    </table>
                </div>
            )}

            {error && (
                <div role="alert" className="p-4 bg-rose-50 border border-rose-200 rounded-2xl text-sm text-rose-800 flex items-center justify-between">
                    <span>{error}</span>
                    <button type="button" onClick={loadSchemes} className="font-semibold underline ml-3 cursor-pointer">
                        {t('common.retry', 'Retry')}
                    </button>
                </div>
            )}

            {loading ? (
                <div className="py-12 text-center text-sm text-gray-500">
                    <div className="inline-block w-6 h-6 border-2 border-blue-600 border-t-transparent rounded-full animate-spin mb-2" />
                    <p>{t('schemes.loading', 'Loading government schemes catalog...')}</p>
                </div>
            ) : filteredSchemes.length === 0 ? (
                <div className="p-8 text-center bg-white border border-gray-200 rounded-2xl">
                    <p className="text-gray-600 font-medium text-sm">{t('schemes.noSchemes', 'No schemes match your search criteria.')}</p>
                    <p className="text-xs text-gray-400 mt-1">{t('schemes.noSchemesDesc', 'Try adjusting keywords or selecting "All Categories".')}</p>
                </div>
            ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                    {filteredSchemes.map((scheme) => {
                        const refId = scheme.external_scheme_id || scheme.id;
                        const isSelected = compareIds.includes(refId);
                        return (
                            <div key={getSchemeRouteId(scheme)} className="relative flex flex-col">
                                <div className="flex-1">
                                    <SchemeCard scheme={scheme} />
                                </div>
                                <button
                                    type="button"
                                    onClick={() => toggleCompare(scheme)}
                                    className={`mt-1.5 text-[11px] font-medium px-2.5 py-1 rounded-lg border transition-colors self-end cursor-pointer ${
                                        isSelected
                                            ? 'bg-blue-50 border-blue-400 text-blue-700'
                                            : 'bg-white dark:bg-slate-900 border-gray-200 dark:border-slate-700 text-gray-500 hover:text-blue-600'
                                    }`}
                                >
                                    {isSelected ? '✓ Selected for Compare' : '+ Compare'}
                                </button>
                            </div>
                        );
                    })}
                </div>
            )}
        </div>
    );
}
