export interface Language { code: string; name: string; native: string; bcp47: string }

export const LANGUAGES: Language[] = [
  { code: "hi", name: "Hindi", native: "हिन्दी", bcp47: "hi-IN" },
  { code: "bn", name: "Bengali", native: "বাংলা", bcp47: "bn-IN" },
  { code: "mr", name: "Marathi", native: "मराठी", bcp47: "mr-IN" },
  { code: "ta", name: "Tamil", native: "தமிழ்", bcp47: "ta-IN" },
  { code: "te", name: "Telugu", native: "తెలుగు", bcp47: "te-IN" },
  { code: "kn", name: "Kannada", native: "ಕನ್ನಡ", bcp47: "kn-IN" },
  { code: "ml", name: "Malayalam", native: "മലയാളം", bcp47: "ml-IN" },
  { code: "pa", name: "Punjabi", native: "ਪੰਜਾਬੀ", bcp47: "pa-IN" },
  { code: "gu", name: "Gujarati", native: "ગુજરાતી", bcp47: "gu-IN" },
  { code: "or", name: "Odia", native: "ଓଡ଼ିଆ", bcp47: "or-IN" },
  { code: "en", name: "English", native: "English", bcp47: "en-IN" },
];

export const langName = (code: string) => LANGUAGES.find((l) => l.code === code)?.name ?? code;
export const langNative = (code: string) => LANGUAGES.find((l) => l.code === code)?.native ?? code;
export const langBcp47 = (code: string) => LANGUAGES.find((l) => l.code === code)?.bcp47 ?? code;

// Must match backend app/services/lexicon.py NOT_KNOWN_PHRASE (native-speaker review pending).
export const NOT_KNOWN_PHRASE: Record<string, string> = {
  en: "not known to me", hi: "मुझे ज्ञात नहीं है", mr: "मला माहित नाही", gu: "મને ખબર નથી",
  bn: "আমার জানা নেই", ta: "எனக்குத் தெரியாது", te: "నాకు తెలియదు", kn: "ನನಗೆ ತಿಳಿದಿಲ್ಲ",
  ml: "എനിക്ക് അറിയില്ല", pa: "ਮੈਨੂੰ ਪਤਾ ਨਹੀਂ", or: "ମୁଁ ଜାଣେ ନାହିଁ",
};

export const INCIDENT_CATEGORIES = [
  { value: "", label: "Not selected" },
  { value: "vehicle_theft", label: "Vehicle theft" },
  { value: "theft_other", label: "Theft (other property)" },
  { value: "cyber_fraud", label: "Cyber / online fraud" },
  { value: "missing_person", label: "Missing person" },
  { value: "lost_article", label: "Lost article / document" },
  { value: "hurt", label: "Physical hurt / quarrel" },
  { value: "other", label: "Other" },
];

/** Relation of the person a complaint is made for (or a person involved) to the complainant. Same keys as the server. */
export const RELATIONS: { value: string; label: string }[] = [
  { value: "son", label: "Son" }, { value: "daughter", label: "Daughter" }, { value: "wife", label: "Wife" },
  { value: "husband", label: "Husband" }, { value: "father", label: "Father" }, { value: "mother", label: "Mother" },
  { value: "brother", label: "Brother" }, { value: "sister", label: "Sister" },
  { value: "grandparent", label: "Grandparent" }, { value: "grandchild", label: "Grandchild" },
  { value: "other_relative", label: "Other relative" }, { value: "friend", label: "Friend" },
  { value: "neighbour", label: "Neighbour" }, { value: "employer", label: "Employer" },
  { value: "employee", label: "Employee / worker" }, { value: "colleague", label: "Colleague" },
  { value: "other", label: "Other" },
];
export const relationLabel = (v: string) => RELATIONS.find((r) => r.value === v)?.label ?? v;
