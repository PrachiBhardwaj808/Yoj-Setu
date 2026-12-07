import { useCallback, useEffect, useState } from "react";
import { getAllSchemes } from "@/services/schemeService";
import { useLanguage } from "@/context/LanguageContext";
import SchemeCard from "./SchemeCard";
import { filterSchemes, getSchemeRouteId } from '../../utils/schemeUtils';

export default function SchemeList() {
    const { t } = useLanguage();
    const [schemes, setSchemes] = useState([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");
    const [searchText, setSearchText] = useState("");
    const [category, setCategory] = useState("All");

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

    const categories = ["All", ...new Set(schemes.map(s => s.category).filter(Boolean))];

    const filteredSchemes = filterSchemes(schemes, searchText, category);

    return (
        <div className="space-y-4">
            <div className="flex flex-col sm:flex-row gap-3">
                <div className="relative flex-1">
                    <input
                        type="text"
                        placeholder={t('schemes.searchPlaceholder', 'Search by scheme name, keywords, or benefits...')}
                        value={searchText}
                        onChange={(e) => setSearchText(e.target.value)}
                        className="w-full bg-white border border-gray-200 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:border-blue-500 shadow-xs"
                    />
                    {searchText && (
                        <button
                            onClick={() => setSearchText("")}
                            className="absolute right-3 top-2.5 text-xs text-gray-400 hover:text-gray-600"
                        >
                            ✕
                        </button>
                    )}
                </div>
                <select
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                    className="bg-white border border-gray-200 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:border-blue-500 shadow-xs text-[#0F1B3D]"
                >
                    {categories.map((cat) => (
                        <option key={cat} value={cat}>
                            {cat === "All" ? t('schemes.allCategories', 'All Categories') : cat}
                        </option>
                    ))}
                </select>
            </div>

            <div className="flex items-center justify-between text-xs text-gray-500 px-1">
                <span>{t('schemes.showing', 'Showing')} {filteredSchemes.length} {t('schemes.schemesCount', 'schemes')}</span>
                {category !== "All" && (
                    <button
                        onClick={() => setCategory("All")}
                        className="text-blue-600 hover:underline"
                    >
                        {t('schemes.resetFilter', 'Reset category filter')}
                    </button>
                )}
            </div>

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
                    {filteredSchemes.map((scheme) => (
                        <SchemeCard
                            key={getSchemeRouteId(scheme)}
                            scheme={scheme}
                        />
                    ))}
                </div>
            )}
        </div>
    );
}
