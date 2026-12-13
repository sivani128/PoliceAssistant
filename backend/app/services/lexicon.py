"""Language resources used by the deterministic Fact Guard and the UI.

IMPORTANT: These lists are a starting point written by engineers. Before pilot,
every list must be reviewed and extended by native speakers of each language
(see docs/ARCHITECTURE.md §10 "Language QA"). They are deliberately kept in one
file so linguists can review them without reading code.
"""
from __future__ import annotations

SUPPORTED_NARRATION_LANGUAGES: dict[str, str] = {
    "hi": "Hindi",
    "bn": "Bengali",
    "mr": "Marathi",
    "ta": "Tamil",
    "te": "Telugu",
    "kn": "Kannada",
    "ml": "Malayalam",
    "pa": "Punjabi",
    "gu": "Gujarati",
    "or": "Odia",
    "en": "English",
}

TRANSLATION_TARGETS = ("hi", "en")

# Words/phrases that express uncertainty. If a source segment contains one, the
# drafted block that cites it must also contain one (any language list matches,
# because code-mixed speech is common).
HEDGES: dict[str, list[str]] = {
    "en": ["i think", "i believe", "maybe", "perhaps", "probably", "possibly", "around",
           "approximately", "roughly", "not sure", "might", "may have", "i guess",
           "seems", "not known", "do not know", "don't know", "unsure", "likely"],
    "hi": ["शायद", "लगभग", "करीब", "क़रीब", "मुझे लगता", "लगता है", "संभवतः", "संभवत",
           "अंदाज़न", "अंदाजन", "पता नहीं", "यकीन नहीं", "यक़ीन नहीं", "मेरा मानना", "हो सकता",
           "ज्ञात नहीं", "निश्चित नहीं"],
    "mr": ["कदाचित", "बहुतेक", "सुमारे", "अंदाजे", "मला वाटतं", "मला वाटते", "वाटतं", "असावा",
           "असावी", "असेल", "खात्री नाही", "माहित नाही", "माहीत नाही"],
    "gu": ["કદાચ", "લગભગ", "આશરે", "મને લાગે", "લાગે છે", "ખાતરી નથી", "હશે", "ખબર નથી"],
    "bn": ["হয়তো", "প্রায়", "আনুমানিক", "মনে হয়", "সম্ভবত", "নিশ্চিত নই", "জানা নেই", "জানি না"],
    "ta": ["ஒருவேளை", "சுமார்", "கிட்டத்தட்ட", "நினைக்கிறேன்", "இருக்கலாம்", "தோராயமாக", "தெரியாது"],
    "te": ["బహుశా", "సుమారు", "దాదాపు", "అనుకుంటున్నాను", "ఉండవచ్చు", "తెలియదు"],
    "kn": ["ಬಹುಶಃ", "ಸುಮಾರು", "ಅಂದಾಜು", "ಅನಿಸುತ್ತದೆ", "ಇರಬಹುದು", "ತಿಳಿದಿಲ್ಲ", "ಗೊತ್ತಿಲ್ಲ"],
    "ml": ["ഒരുപക്ഷേ", "ഏകദേശം", "തോന്നുന്നു", "ആയിരിക്കാം", "ഉറപ്പില്ല", "അറിയില്ല"],
    "pa": ["ਸ਼ਾਇਦ", "ਲਗਭਗ", "ਤਕਰੀਬਨ", "ਮੈਨੂੰ ਲੱਗਦਾ", "ਹੋ ਸਕਦਾ", "ਪਤਾ ਨਹੀਂ"],
    "or": ["ବୋଧହୁଏ", "ପ୍ରାୟ", "ମୋତେ ଲାଗୁଛି", "ହୋଇପାରେ", "ଜାଣେ ନାହିଁ"],
}

# Legal vocabulary the AI must not introduce. Flagged only when the complainant
# did not say it themselves. Ambiguous everyday words are intentionally excluded.
LEGAL_TERMS: list[str] = [
    # English / transliterated
    "section", "u/s", "ipc", "bns", "bnss", "crpc", "cognizable", "cognisable",
    "non-cognizable", "bailable", "non-bailable", "offence under", "punishable",
    "accused", "culprit", "prima facie", "abetment",
    # Hindi
    "धारा", "भारतीय न्याय संहिता", "संज्ञेय", "असंज्ञेय", "अभियुक्त", "दंडनीय", "जमानती",
    # Marathi
    "कलम", "दखलपात्र",
    # Gujarati
    "કલમ", "ધારા",
    # Bengali
    "ধারা",
    # Tamil / Telugu / Kannada / Malayalam (transliterated "section")
    "செக்ஷன்", "సెక్షన్", "ಸೆಕ್ಷನ್", "ಕಲಂ", "സെക്ഷൻ",
    # Punjabi
    "ਧਾਰਾ",
    # Odia
    "ଧାରା",
]

# Placeholder keys the drafting model may emit as [[UNKNOWN:KEY]].
UNKNOWN_KEYS: dict[str, str] = {
    "DATE": "Date of incident",
    "TIME": "Time of incident",
    "PLACE": "Place of incident",
    "AMOUNT": "Amount / value",
    "SUSPECT_IDENTITY": "Suspect identity / description",
    "VEHICLE_NUMBER": "Vehicle registration number",
    "PROPERTY_DESCRIPTION": "Description of property",
    "WITNESS": "Witness details",
    "TRANSACTION_ID": "Transaction / reference ID",
    "PHONE_NUMBER": "Phone number involved",
    "PERSON_DESCRIPTION": "Description of the missing / affected person",
    "OTHER": "Other missing detail",
}

# Quick-insert phrase for "the complainant does not know". Must be reviewed by
# native speakers; officer can always type their own wording instead.
NOT_KNOWN_PHRASE: dict[str, str] = {
    "en": "not known to me",
    "hi": "मुझे ज्ञात नहीं है",
    "mr": "मला माहित नाही",
    "gu": "મને ખબર નથી",
    "bn": "আমার জানা নেই",
    "ta": "எனக்குத் தெரியாது",
    "te": "నాకు తెలియదు",
    "kn": "ನನಗೆ ತಿಳಿದಿಲ್ಲ",
    "ml": "എനിക്ക് അറിയില്ല",
    "pa": "ਮੈਨੂੰ ਪਤਾ ਨਹੀਂ",
    "or": "ମୁଁ ଜାଣେ ନାହିଁ",
}

# Words that usually start a question. Used to keep questions out of the complaint statement.
# (Sentences ending in "?" are always caught; these catch questions transcribed without "?".)
QUESTION_STARTERS: dict[str, list[str]] = {
    "en": ["what", "when", "where", "who", "whom", "whose", "why", "how", "did", "do", "does", "was", "were",
           "is", "are", "can", "could", "have", "has", "will", "would"],
    "hi": ["क्या", "कब", "कहाँ", "कहां", "कैसे", "कौन", "किसने", "किसका", "किसकी", "कितने", "कितना", "कितनी", "क्यों"],
    "mr": ["काय", "कधी", "कुठे", "कोण", "कसे", "कसा", "किती", "का"],
    "gu": ["શું", "ક્યારે", "ક્યાં", "કોણ", "કેવી", "કેવો", "કેટલા", "કેટલું", "કેમ"],
    "bn": ["কি", "কী", "কখন", "কোথায়", "কে", "কেন", "কিভাবে", "কত"],
    "ta": ["என்ன", "எப்போது", "எங்கே", "யார்", "ஏன்", "எப்படி", "எத்தனை"],
    "te": ["ఏమి", "ఎప్పుడు", "ఎక్కడ", "ఎవరు", "ఎందుకు", "ఎలా", "ఎన్ని"],
    "kn": ["ಏನು", "ಯಾವಾಗ", "ಎಲ್ಲಿ", "ಯಾರು", "ಏಕೆ", "ಹೇಗೆ", "ಎಷ್ಟು"],
    "ml": ["എന്ത്", "എപ്പോൾ", "എവിടെ", "ആര്", "എന്തുകൊണ്ട്", "എങ്ങനെ", "എത്ര"],
    "pa": ["ਕੀ", "ਕਦੋਂ", "ਕਿੱਥੇ", "ਕੌਣ", "ਕਿਉਂ", "ਕਿਵੇਂ", "ਕਿੰਨੇ"],
    "or": ["କଣ", "କେବେ", "କେଉଁଠି", "କିଏ", "କାହିଁକି", "କିପରି", "କେତେ"],
}



# Relation of the person affected to the complainant (when the complaint is made on someone else's behalf),
# and of people involved. Canonical English values; the UI shows labels, the statement keeps the spoken words.
RELATION_TYPES: dict[str, str] = {
    "son": "Son", "daughter": "Daughter", "wife": "Wife", "husband": "Husband", "father": "Father",
    "mother": "Mother", "brother": "Brother", "sister": "Sister", "grandparent": "Grandparent",
    "grandchild": "Grandchild", "other_relative": "Other relative", "friend": "Friend", "neighbour": "Neighbour",
    "employer": "Employer", "employee": "Employee / worker", "colleague": "Colleague", "stranger": "Stranger",
    "unknown": "Not known", "other": "Other",
}

# Which missing details matter most for each type of matter (the officer's own reference label).
# Anything else the AI reports as missing is shown as "useful", not "essential".
ESSENTIAL_KEYS: dict[str, list[str]] = {
    "": ["DATE", "TIME", "PLACE"],
    "vehicle_theft": ["DATE", "TIME", "PLACE", "VEHICLE_NUMBER", "PROPERTY_DESCRIPTION"],
    "theft_other": ["DATE", "TIME", "PLACE", "PROPERTY_DESCRIPTION", "AMOUNT"],
    "cyber_fraud": ["DATE", "AMOUNT", "TRANSACTION_ID", "PHONE_NUMBER"],
    "missing_person": ["DATE", "TIME", "PLACE", "PERSON_DESCRIPTION"],
    "lost_article": ["DATE", "PLACE", "PROPERTY_DESCRIPTION"],
    "hurt": ["DATE", "TIME", "PLACE", "SUSPECT_IDENTITY"],
    "other": ["DATE", "TIME", "PLACE"],
}

INCIDENT_CATEGORY_LABELS: dict[str, str] = {
    "vehicle_theft": "Vehicle theft", "theft_other": "Theft (other property)", "cyber_fraud": "Cyber / online fraud",
    "missing_person": "Missing person", "lost_article": "Lost article / document",
    "hurt": "Physical hurt / quarrel", "other": "Other",
}
