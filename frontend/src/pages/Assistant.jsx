import { useState, useRef, useEffect, useCallback } from 'react';
import {
  sendChatMessage,
  getSuggestedQuestions,
  getConversations,
  getConversationDetail,
  deleteConversation,
} from '@/services/chatService';
import { useLanguage } from '@/context/LanguageContext';
import { BotIcon, GlobeIcon, LightbulbIcon, ArrowRightIcon } from '@/components/common/Icons';

export default function Assistant() {
  const { language, currentLanguage, t } = useLanguage();

  const makeWelcomeMessage = useCallback(
    () => ({
      id: 'welcome',
      sender: 'assistant',
      text: t(
        'assistant.welcome',
        'Namaste! I am Yoj-Setu Scheme Sathi, your AI Government Schemes Assistant. Ask me about eligibility, benefits, required documents, application steps, or compare schemes in Hindi or English.'
      ),
      sources: [],
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    }),
    [t]
  );

  const [conversations, setConversations] = useState([]);
  const [activeConversationId, setActiveConversationId] = useState(null);
  const [showHistory, setShowHistory] = useState(false);
  const [messages, setMessages] = useState([makeWelcomeMessage()]);
  const [inputText, setInputText] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const messagesEndRef = useRef(null);

  const loadConversations = useCallback(async () => {
    try {
      const list = await getConversations();
      setConversations(list);
    } catch {
      // Conversation history table may not be migrated yet; keep stateless UI working
    }
  }, []);

  useEffect(() => {
    loadConversations();
  }, [loadConversations]);

  // If conversation has not started yet, update welcome greeting when language changes
  useEffect(() => {
    setMessages((prev) => {
      if (prev.length === 1 && prev[0].id === 'welcome') {
        return [makeWelcomeMessage()];
      }
      return prev;
    });
  }, [language, makeWelcomeMessage]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isLoading]);

  const handleNewChat = () => {
    setActiveConversationId(null);
    setMessages([makeWelcomeMessage()]);
    setShowHistory(false);
  };

  const handleSelectConversation = async (convId) => {
    try {
      const detail = await getConversationDetail(convId);
      setActiveConversationId(convId);
      const restored = (detail.messages || []).map((m) => ({
        id: `db_${m.id}`,
        sender: m.role === 'user' ? 'user' : 'assistant',
        text: m.content,
        sources: Array.isArray(m.sources) ? m.sources : [],
        timestamp: m.created_at
          ? new Date(m.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
          : '',
      }));
      setMessages(restored.length ? restored : [makeWelcomeMessage()]);
      setShowHistory(false);
    } catch {
      // Ignore transient error
    }
  };

  const handleDeleteConversation = async (e, convId) => {
    e.stopPropagation();
    try {
      await deleteConversation(convId);
      setConversations((prev) => prev.filter((c) => c.conversation_id !== convId));
      if (activeConversationId === convId) {
        handleNewChat();
      }
    } catch {
      // Ignore error
    }
  };

  const handleSend = async (textToSend) => {
    const text = (textToSend || inputText).trim();
    if (!text || isLoading) return;

    const userMessage = {
      id: `user_${Date.now()}`,
      sender: 'user',
      text,
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    };

    const history = messages
      .filter((m) => m.id !== 'welcome' && !m.isError)
      .slice(-10);

    setMessages((prev) => [...prev, userMessage]);
    setInputText('');
    setIsLoading(true);

    try {
      const data = await sendChatMessage(text, language, {
        conversationId: activeConversationId,
        history,
      });
      if (data.conversation_id && data.conversation_id !== activeConversationId) {
        setActiveConversationId(data.conversation_id);
        loadConversations();
      }
      const assistantMessage = {
        id: `assistant_${Date.now()}`,
        sender: 'assistant',
        text: data.reply,
        sources: Array.isArray(data.matched_schemes) ? data.matched_schemes : [],
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      };
      setMessages((prev) => [...prev, assistantMessage]);
    } catch (err) {
      const errorText =
        err?.message ||
        t('assistant.error', 'Sorry, I encountered an issue processing your query. Please try asking again.');
      setMessages((prev) => [
        ...prev,
        {
          id: `err_${Date.now()}`,
          sender: 'assistant',
          isError: true,
          text: errorText,
          sources: [],
          timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        },
      ]);
    } finally {
      setIsLoading(false);
    }
  };

  const suggestedQuestions = getSuggestedQuestions(language);

  return (
    <div className="max-w-6xl mx-auto flex h-[calc(100vh-140px)] bg-white dark:bg-slate-900 rounded-2xl border border-gray-100 dark:border-slate-800 shadow-sm overflow-hidden font-sans">
      {/* Persistent Conversations Sidebar */}
      <aside
        className={`${
          showHistory ? 'flex' : 'hidden'
        } md:flex flex-col w-64 border-r border-gray-100 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 flex-shrink-0`}
      >
        <div className="p-3 border-b border-gray-100 dark:border-slate-800 flex items-center justify-between gap-2">
          <span className="text-xs font-bold uppercase tracking-wider text-gray-500 dark:text-slate-400">
            {t('assistant.history', 'Conversations')}
          </span>
          <button
            onClick={handleNewChat}
            className="text-xs bg-blue-600 hover:bg-blue-700 text-white px-2.5 py-1 rounded-lg font-medium transition-colors cursor-pointer"
          >
            + {t('assistant.newChat', 'New')}
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          {conversations.length === 0 ? (
            <p className="text-xs text-gray-400 dark:text-slate-500 p-2">
              {t('assistant.noHistory', 'Your saved conversations will appear here.')}
            </p>
          ) : (
            conversations.map((c) => (
              <div
                key={c.conversation_id}
                onClick={() => handleSelectConversation(c.conversation_id)}
                className={`group flex items-center justify-between gap-2 px-3 py-2 rounded-xl text-xs cursor-pointer transition-colors ${
                  activeConversationId === c.conversation_id
                    ? 'bg-blue-50 text-blue-700 dark:bg-blue-900/30 dark:text-blue-300 font-semibold'
                    : 'text-gray-700 dark:text-slate-300 hover:bg-gray-100 dark:hover:bg-slate-800'
                }`}
              >
                <span className="truncate">{c.title || 'Conversation'}</span>
                <button
                  type="button"
                  title="Delete conversation"
                  onClick={(e) => handleDeleteConversation(e, c.conversation_id)}
                  className="opacity-0 group-hover:opacity-100 text-gray-400 hover:text-rose-600 transition-opacity cursor-pointer"
                >
                  ✕
                </button>
              </div>
            ))
          )}
        </div>
      </aside>

      {/* Main Chat Container */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Header */}
        <div className="p-4 border-b border-gray-100 dark:border-slate-800 bg-slate-900 text-white flex items-center justify-between">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setShowHistory((s) => !s)}
              className="md:hidden text-xs px-2 py-1 rounded-lg border border-slate-700 text-slate-300 hover:text-white cursor-pointer"
            >
              ☰
            </button>
            <div className="w-10 h-10 rounded-xl bg-blue-600 flex items-center justify-center text-white flex-shrink-0">
              <BotIcon className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-base font-bold flex items-center gap-2">
                <span>{t('assistant.title', 'Yojsetu Scheme Sathi')}</span>
                <span className="px-2 py-0.5 text-[10px] bg-blue-500/20 text-blue-300 font-semibold rounded-full border border-blue-500/30">
                  AI + RAG
                </span>
                <span className="hidden sm:inline-flex items-center gap-1 px-2 py-0.5 text-[10px] bg-blue-500/20 text-blue-300 font-medium rounded-full border border-blue-500/30">
                  <GlobeIcon className="w-3 h-3" />
                  <span>{currentLanguage.nativeName}</span>
                </span>
              </h2>
              <p className="text-xs text-slate-300">
                {t('assistant.subtitle', 'Grounded answers from verified Indian government schemes')}
              </p>
            </div>
          </div>

          <button
            onClick={handleNewChat}
            className="text-xs text-slate-400 hover:text-white px-2.5 py-1 rounded-lg border border-slate-700 hover:border-slate-500 transition-colors cursor-pointer"
          >
            {t('assistant.resetChat', 'Reset Chat')}
          </button>
        </div>

        {/* Suggested Questions Pills */}
        <div className="p-3 bg-slate-50 dark:bg-slate-950 border-b border-gray-100 dark:border-slate-800 overflow-x-auto flex gap-2">
          <span className="text-xs font-semibold text-gray-500 dark:text-slate-400 flex items-center gap-1.5 flex-shrink-0">
            <LightbulbIcon className="w-3.5 h-3.5 text-amber-500" />
            <span>{t('assistant.tryAsking', 'Try asking:')}</span>
          </span>
          {suggestedQuestions.map((q, idx) => (
            <button
              key={idx}
              onClick={() => handleSend(q)}
              className="text-xs bg-white dark:bg-slate-800 text-gray-700 dark:text-slate-200 hover:text-blue-600 hover:border-blue-300 border border-gray-200 dark:border-slate-700 px-3 py-1 rounded-full whitespace-nowrap transition-colors cursor-pointer"
            >
              {q}
            </button>
          ))}
        </div>

        {/* Messages Scroll Area */}
        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          {messages.map((m) => {
            const isUser = m.sender === 'user';
            return (
              <div
                key={m.id}
                className={`flex items-end gap-2.5 ${isUser ? 'justify-end' : 'justify-start'}`}
              >
                {!isUser && (
                  <div className="w-8 h-8 rounded-full bg-blue-100 text-blue-700 flex items-center justify-center flex-shrink-0 mb-1">
                    <BotIcon className="w-4 h-4" />
                  </div>
                )}

                <div
                  role={m.isError ? 'alert' : undefined}
                  className={`max-w-[82%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                    isUser
                      ? 'bg-blue-600 text-white rounded-br-none'
                      : m.isError
                        ? 'bg-rose-50 text-rose-800 border border-rose-200 rounded-bl-none'
                        : 'bg-slate-100 dark:bg-slate-800 text-gray-900 dark:text-slate-100 rounded-bl-none'
                  }`}
                >
                  <p className="whitespace-pre-wrap">{m.text}</p>

                  {/* Official Source Links from RAG */}
                  {!isUser && Array.isArray(m.sources) && m.sources.length > 0 && (
                    <div className="mt-2.5 pt-2 border-t border-gray-200/70 dark:border-slate-700 flex flex-wrap gap-1.5">
                      {m.sources.map((src, i) => {
                        const url = src.application_url || src.source_url;
                        if (!url) return null;
                        return (
                          <a
                            key={`${src.external_scheme_id || i}`}
                            href={url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-1 text-[11px] bg-white dark:bg-slate-900 text-blue-700 dark:text-blue-300 border border-blue-200 dark:border-blue-800 px-2 py-0.5 rounded-md hover:underline"
                          >
                            🔗 {src.name || 'Official Portal'}
                          </a>
                        );
                      })}
                    </div>
                  )}

                  <span
                    className={`block text-[10px] mt-1.5 ${
                      isUser ? 'text-blue-200 text-right' : 'text-gray-400 dark:text-slate-400'
                    }`}
                  >
                    {m.timestamp}
                  </span>
                </div>

                {isUser && (
                  <div className="w-8 h-8 rounded-full bg-blue-600 text-white flex items-center justify-center text-xs font-bold flex-shrink-0 mb-1">
                    You
                  </div>
                )}
              </div>
            );
          })}

          {isLoading && (
            <div className="flex items-end gap-2.5">
              <div className="w-8 h-8 rounded-full bg-blue-100 text-blue-700 flex items-center justify-center flex-shrink-0 mb-1">
                <BotIcon className="w-4 h-4" />
              </div>
              <div className="bg-slate-100 dark:bg-slate-800 rounded-2xl rounded-bl-none px-4 py-3 text-sm text-gray-500 flex items-center gap-2">
                <span className="w-2 h-2 rounded-full bg-blue-500 animate-pulse" />
                <span className="w-2 h-2 rounded-full bg-blue-500 animate-pulse delay-150" />
                <span className="w-2 h-2 rounded-full bg-blue-500 animate-pulse delay-300" />
                <span className="text-xs text-gray-400 ml-1">
                  {t('assistant.searching', 'Searching verified schemes...')}
                </span>
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        {/* Input Bar */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            handleSend();
          }}
          className="p-3 border-t border-gray-100 dark:border-slate-800 bg-white dark:bg-slate-900 flex items-center gap-2"
        >
          <input
            type="text"
            value={inputText}
            onChange={(e) => setInputText(e.target.value)}
            placeholder={t('assistant.placeholder', "Ask in Hindi or English (e.g. 'Compare PM-KISAN and Ayushman Bharat')...")}
            className="flex-1 bg-gray-50 dark:bg-slate-800 border border-gray-200 dark:border-slate-700 rounded-xl px-4 py-2.5 text-sm text-gray-900 dark:text-white placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:bg-white dark:focus:bg-slate-800 transition-all"
            disabled={isLoading}
          />
          <button
            type="submit"
            disabled={!inputText.trim() || isLoading}
            className="bg-blue-600 hover:bg-blue-700 disabled:bg-blue-300 disabled:text-blue-950 dark:disabled:bg-blue-800 dark:disabled:text-blue-100 text-white font-semibold px-5 py-2.5 rounded-xl text-sm transition-colors cursor-pointer flex items-center gap-1.5"
          >
            <span>{t('assistant.send', 'Send')}</span>
            <ArrowRightIcon className="w-4 h-4" />
          </button>
        </form>
      </div>
    </div>
  );
}
