/**
 * Scheme assistant service backed by FastAPI `/api/assistant/chat`.
 */
import api from './api.js';

/**
 * Sends a user message to the backend assistant endpoint and returns the full structured payload.
 */
export async function sendChatMessage(text, language = 'en', options = {}) {
  const query = String(text || '').trim();
  if (!query) {
    return { reply: 'Enter a question about a scheme in the catalogue.', matched_schemes: [], conversation_id: null };
  }

  try {
    const payload = { message: query, language };
    if (options.conversationId) {
      payload.conversation_id = options.conversationId;
    }
    if (Array.isArray(options.history) && options.history.length > 0) {
      payload.history = options.history.slice(-10).map((m) => ({
        role: m.sender === 'user' ? 'user' : 'assistant',
        text: m.text,
      }));
    }
    const res = await api.post('/api/assistant/chat', payload);
    if (res?.data?.reply) {
      return res.data;
    }
  } catch (err) {
    const detail = err?.response?.data?.detail;
    throw new Error(
      detail || 'Unable to reach the scheme assistant right now. Please check your connection and try again.'
    );
  }

  throw new Error('The scheme assistant returned an empty response. Please try again.');
}

/**
 * Backward-compatible wrapper returning only the assistant reply string.
 */
export async function sendMessage(text, language = 'en', history = undefined) {
  const data = await sendChatMessage(text, language, { history });
  return data.reply;
}

export async function getConversations() {
  const res = await api.get('/api/assistant/conversations');
  return Array.isArray(res?.data) ? res.data : [];
}

export async function getConversationDetail(conversationId) {
  const res = await api.get(`/api/assistant/conversations/${encodeURIComponent(conversationId)}`);
  return res.data;
}

export async function deleteConversation(conversationId) {
  const res = await api.delete(`/api/assistant/conversations/${encodeURIComponent(conversationId)}`);
  return res.data;
}

export const MULTILINGUAL_SUGGESTIONS = {
  en: [
    'What farming schemes am I eligible for?',
    'How do I apply for Ayushman Bharat?',
    'What is PM Awas Yojana subsidy?',
    'How does MGNREGA support rural employment?',
    'How to track my application status?',
  ],
  hi: [
    'मैं किन कृषि योजनाओं के लिए पात्र हूँ?',
    'आयुष्मान भारत कार्ड के लिए आवेदन कैसे करें?',
    'पीएम आवास योजना की सब्सिडी क्या है?',
    'मनरेगा ग्रामीण रोजगार को कैसे समर्थन देता है?',
    'आवेदन की स्थिति कैसे ट्रैक करें?',
  ],
  pa: [
    'ਮੈਂ ਕਿਹੜੀਆਂ ਖੇਤੀਬਾੜੀ ਸਕੀਮਾਂ ਲਈ ਯੋਗ ਹਾਂ?',
    'ਆਯੁਸ਼ਮਾਨ ਭਾਰਤ ਲਈ ਅਰਜ਼ੀ ਕਿਵੇਂ ਦੇਣੀ ਹੈ?',
    'ਪੀਐਮ ਆਵਾਸ ਯੋਜਨਾ ਸਬਸਿਡੀ ਕੀ ਹੈ?',
    'ਮਨਰੇਗਾ ਪੇਂਡੂ ਰੁਜ਼ਗਾਰ ਵਿੱਚ ਕਿਵੇਂ ਮਦਦ ਕਰਦਾ ਹੈ?',
  ],
  bn: [
    'আমি কোন কোন কৃষি প্রকল্পের জন্য যোগ্য?',
    'আয়ুষ্মান ভারতের জন্য কীভাবে আবেদন করব?',
    'পিএম আবাস যোজনার ভর্তুকি কত?',
    'মনরেগা কীভাবে গ্রামীণ কর্মসংস্থানে সহায়তা করে?',
  ],
  mr: [
    'मी कोणत्या कृषी योजनांसाठी पात्र आहे?',
    'आयुष्मान भारतसाठी अर्ज कसा करावा?',
    'पीएम आवास योजना अनुदान काय आहे?',
    'मनरेगा ग्रामीण रोजगाराला कशी मदत करते?',
  ],
  ta: [
    'நான் எந்த விவசாயத் திட்டங்களுக்கு தகுதியானவன்?',
    'ஆயுஷ்மான் பாரத்திற்கு எவ்வாறு விண்ணப்பிப்பது?',
    'பிரதம மந்திரி அவாஸ் யோஜனா மானியம் என்ன?',
    'மகாத்மா காந்தி தேசிய ஊரக வேலை உறுதித் திட்டம் கிராமப்புற வேலைவாய்ப்புக்கு எவ்வாறு உதவுகிறது?',
  ],
  te: [
    'నేను ఏ వ్యవసాయ పథకాలకు అర్హుడిని?',
    'ఆయుష్మాన్ భారత్ కోసం ఎలా దరఖాస్తు చేయాలి?',
    'పీఎం ఆవాస్ యోజన రాయితీ ఎంత?',
    'ఎంజీఎన్ఆర్ఈజీఏ గ్రామీణ ఉపాధికి ఎలా తోడ్పడుతుంది?',
  ],
  gu: [
    'હું કઈ કૃષિ યોજનાઓ માટે પાત્ર છું?',
    'આયુષ્માન ભારત માટે કેવી રીતે અરજી કરવી?',
    'પીએમ આવાસ યોજના સબસિડી શું છે?',
    'મનરેગા ગ્રામ્ય રોજગારમાં કેવી રીતે મદદ કરે છે?',
  ],
  kn: [
    'ನಾನು ಯಾವ ಕೃಷಿ ಯೋಜನೆಗಳಿಗೆ ಅರ್ಹನಾಗಿದ್ದೇನೆ?',
    'ಆಯುಷ್ಮಾನ್ ಭಾರತ್‌ಗೆ ಅರ್ಜಿ ಸಲ್ಲಿಸುವುದು ಹೇಗೆ?',
    'ಪಿಎಂ ಆವಾಸ್ ಯೋಜನೆ ಸಬ್ಸಿಡಿ ಏನು?',
    'ಮನರೇಗಾ ಗ್ರಾಮೀಣ ಉದ್ಯೋಗಕ್ಕೆ ಹೇಗೆ ಸಹಾಯ ಮಾಡುತ್ತದೆ?',
  ],
  ml: [
    'ഏതൊക്കെ കാർഷിക പദ്ധതികൾക്കാണ് എനിക്ക് അർഹതയുള്ളത്?',
    'ആയുഷ്മാൻ ഭാരതിന് എങ്ങനെ അപേക്ഷിക്കാം?',
    'പിഎം ആവാസ് യോജന സബ്‌സിഡി എത്രയാണ്?',
    'മന്രേഗ ഗ്രാമീണ തൊഴിലിനെ എങ്ങനെ സഹായിക്കുന്നു?',
  ],
};

export function getSuggestedQuestions(language = 'en') {
  return MULTILINGUAL_SUGGESTIONS[language] || MULTILINGUAL_SUGGESTIONS.en;
}

export const SUGGESTED_QUESTIONS = MULTILINGUAL_SUGGESTIONS.en;
