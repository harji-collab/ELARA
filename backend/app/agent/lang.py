"""Language detection, lightweight NLU helpers and localized system messages (English / Tanglish / Tamil)."""
import re
from datetime import date, datetime, timedelta

TAMIL_RE = re.compile(r"[஀-௿]")
TANGLISH_WORDS = set("""irukka irukku iruka iruku irukkaa venum vendum venuma venumaa anna akka enna evlo evvalavu eppo eppadi epdi
illa illai sollu sollunga pannunga pannu panna pannalama pannanum vanakkam nandri la ku kku kulla ulla veedu vaadagai vadagai
vaanga vanga paakanum pakkanum paarkanum pakanum naalaiku nalaiku naalaikku inniku innaiku enaku enakku ungal unga oru romba
konjam seri sari aama aamam theriyuma mudiyuma kidaikuma kedaikuma vilai peru ethana yethana endha entha pesanum kitta mani
kaalai saayangalam vera edhavadhu ungalukku enga namma thevai theva paathu paaka kaatunga anuppunga podhum""".split())
TANGLISH_SUFFIX = re.compile(r"(ngala|vingala|alama|ttuma|anum|irukka|ukku|kkum|ikkum|kuma|dunga|unga)$")
NEUTRAL_RE = re.compile(r"^[\W\d]*$|^(ok|okay|yes|no|hi|hello|thanks|thank you|start|stop)[\W]*$", re.I)


def detect_language(text: str, previous: str | None = None) -> str:
    """Returns 'ta' (Tamil script), 'tanglish' (Tamil in Latin script, incl. mixed) or 'en'."""
    letters = [c for c in text if c.isalpha()]
    if letters and sum(1 for c in letters if TAMIL_RE.match(c)) / len(letters) > 0.25:
        return "ta"
    tokens = re.findall(r"[a-z]+", text.lower())
    hits = {t for t in tokens if t in TANGLISH_WORDS or TANGLISH_SUFFIX.search(t)}
    if hits and (len(hits) >= 2 or len(tokens) <= 6 or hits - {"la", "ku", "oru", "anna"}):
        return "tanglish"
    if previous and (NEUTRAL_RE.match(text.strip()) or len(tokens) <= 2):
        return previous  # "ok", a name or a number carries no language signal
    return "en"


# ------------------------------------------------------------------ slot extraction
TAMIL_PLACES = {
    "சென்னை": "Chennai", "கோயம்புத்தூர்": "Coimbatore", "கோவை": "Coimbatore", "மதுரை": "Madurai", "திருச்சி": "Trichy",
    "சேலம்": "Salem", "வேளச்சேரி": "Velachery", "தாம்பரம்": "Tambaram", "அண்ணா நகர்": "Anna Nagar", "அடையார்": "Adyar",
    "போரூர்": "Porur", "தி நகர்": "T Nagar", "சோழிங்கநல்லூர்": "Sholinganallur", "பல்லாவரம்": "Pallavaram",
    "மேடவாக்கம்": "Medavakkam", "பெரும்பாக்கம்": "Perumbakkam", "குரோம்பேட்டை": "Chromepet", "அம்பத்தூர்": "Ambattur",
    "திருநெல்வேலி": "Tirunelveli", "ஈரோடு": "Erode", "திருப்பூர்": "Tiruppur", "வேலூர்": "Vellore",
}
GAZETTEER = sorted(set(TAMIL_PLACES.values()) | set("""Madurai Coimbatore Trichy Tiruchirappalli Salem Erode Tiruppur Vellore
Tirunelveli Thoothukudi Tuticorin Thanjavur Dindigul Kanchipuram Hosur Nagercoil Karur Cuddalore Kumbakonam Pondicherry Puducherry
Ooty Kodaikanal Chengalpattu Tiruvallur Avadi Guindy Ramapuram Nungambakkam Mylapore Kilpauk Egmore Perambur Thoraipakkam Siruseri Kelambakkam
Navalur Pallikaranai Madipakkam Nanganallur Ambattur Mogappair Vadapalani Saidapet Ashok\u00a0Nagar KK\u00a0Nagar OMR ECR Guduvanchery
Urapakkam Vandalur Perungudi Thiruvanmiyur Besant\u00a0Nagar Kotturpuram Poonamallee""".replace("\u00a0", "\x00").split()))
GAZETTEER = [g.replace("\x00", " ") for g in GAZETTEER]
_NUM = r"(\d+(?:\.\d+)?)"
_LAKH = r"(?:lakhs?|lacs?|laks?|latcham|laksham|lks?|l|லட்சம்)"
_CR = r"(?:crores?|cr|kodi|கோடி)"
_AMOUNT = re.compile(rf"{_NUM}\s*(?:({_LAKH})|({_CR})|(k|thousand|ஆயிரம்))(?![a-z])", re.I)
_RANGE = re.compile(rf"{_NUM}\s*(?:-|to|முதல்)\s*{_NUM}\s*(?:({_LAKH})|({_CR})|(k|thousand))(?![a-z])", re.I)


def _mult(lakh, cr, k) -> float:
    return 1e7 if cr else 1e5 if lakh else 1e3


def parse_budget(text: str) -> tuple[float | None, float | None] | None:
    """'50 lakhs' -> (None, 5000000); '40 to 60 lakhs' -> (4000000, 6000000); '1.2 cr' -> (None, 12000000)."""
    t = text.lower().replace(",", "")
    m = _RANGE.search(t)
    if m:
        mul = _mult(m.group(3), m.group(4), m.group(5))
        return float(m.group(1)) * mul, float(m.group(2)) * mul
    amounts = [float(a.group(1)) * _mult(a.group(2), a.group(3), a.group(4)) for a in _AMOUNT.finditer(t)]
    if not amounts:
        big = [float(x) for x in re.findall(r"(?<![\d.])(\d{5,9})(?![\d.])", t)]
        amounts = [b for b in big if b >= 5000]
    if not amounts:
        return None
    if len(amounts) >= 2 and amounts[0] < amounts[1]:
        return amounts[0], amounts[1]
    return None, amounts[0]


def parse_bhk(text: str) -> int | None:
    m = re.search(r"(\d)\s*-?\s*(?:bhk|bed|bedroom|படுக்கை)", text.lower())
    return int(m.group(1)) if m else None


def parse_listing_type(text: str) -> str | None:
    t = text.lower()
    if re.search(r"\b(rent|rental|lease|vaadagai|vadagai|vaadagaiku)\b|வாடகை", t):
        return "rent"
    if re.search(r"\b(buy|purchase|sale|vaanga|vanga|sondham|own)\b|வாங்க|விற்பனை", t):
        return "sale"
    return None


def find_location(text: str, known: list[str]) -> str | None:
    for ta, en in TAMIL_PLACES.items():
        if ta in text:
            return en
    t = re.sub(r"[^a-z0-9 ]", " ", text.lower())
    for name in sorted({k for k in [*known, *GAZETTEER] if k}, key=len, reverse=True):  # longest first
        if re.search(rf"\b{re.escape(name.lower())}\b", t):
            return name
    m = re.search(r"\b(?:in|at|near)\s+([A-Z][a-z]{3,}(?:\s[A-Z][a-z]+)?)", text)  # unknown place: still respect what was asked
    return m.group(1) if m else None


WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def parse_date(text: str, today: date) -> date | None:
    t = text.lower()
    if re.search(r"day after tomorrow|naalai marunaal|நாளை மறுநாள்", t):
        return today + timedelta(days=2)
    if re.search(r"\b(tomorrow|tmrw|naalaiku|nalaiku|naalaikku|naalai)\b|நாளை", t):
        return today + timedelta(days=1)
    if re.search(r"\b(today|inniku|innaiku|indru)\b|இன்று|இன்னைக்கு", t):
        return today
    for i, wd in enumerate(WEEKDAYS):
        if re.search(rf"\b{wd[:3]}(?:{wd[3:]})?\b", t):
            delta = (i - today.weekday()) % 7
            return today + timedelta(days=delta or 7)
    m = re.search(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?\b", t)
    if m:
        try:
            y = int(m.group(3)) if m.group(3) else today.year
            d = date(y + 2000 if y < 100 else y, int(m.group(2)), int(m.group(1)))
            return d.replace(year=d.year + 1) if d < today and not m.group(3) else d
        except ValueError:
            return None
    return None


def parse_time(text: str) -> tuple[int, int] | None:
    t = text.lower()
    m = re.search(r"\b(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)", t)
    if m:
        h, mi = int(m.group(1)) % 12, int(m.group(2) or 0)
        return (h + 12 if m.group(3).startswith("p") else h), mi
    m = re.search(r"\b(\d{1,2})(?:[:.](\d{2}))?\s*(?:mani|o'?clock|மணி)", t) or re.search(r"\b(\d{1,2}):(\d{2})\b", t)
    if m:
        h, mi = int(m.group(1)), int(m.group(2) or 0)
        if h < 8:  # "4 mani" for a site visit means the afternoon
            h += 12
        return (h, mi) if h < 24 else None
    return None


def parse_ordinal(text: str) -> int | None:
    t = text.lower().strip()
    if re.fullmatch(r"#?\s*(\d)\s*[.)]?", t):
        return int(re.sub(r"\D", "", t))
    words = {"first": 1, "1st": 1, "mudhal": 1, "முதல்": 1, "second": 2, "2nd": 2, "rendavadhu": 2, "இரண்டாவது": 2,
             "third": 3, "3rd": 3, "moonavadhu": 3, "மூன்றாவது": 3, "fourth": 4, "4th": 4, "fifth": 5, "5th": 5}
    for w, n in words.items():
        if re.search(rf"(?<![a-z]){re.escape(w)}(?![a-z])", t):
            return n
    m = (re.search(r"(?:number|no\.?|option|#)\s*(\d)\b", t)
         or re.search(r"\b(\d)\s*(?:details|detail|photos?|images?|vivaram|pathi)", t)
         or re.search(r"(?:details|detail|photos?|images?|about)\D{0,12}\b(\d)\b(?!\s*bhk)", t))
    return int(m.group(1)) if m else None


# ------------------------------------------------------------------ formatting
def fmt_price(price: float, listing_type: str = "sale", lang: str = "en") -> str:
    lakh, crore = ("லட்சம்", "கோடி") if lang == "ta" else ("L", "Cr")
    if price >= 1e7:
        s = f"₹{price / 1e7:.2f}".rstrip("0").rstrip(".") + f" {crore}"
    elif price >= 1e5:
        s = f"₹{price / 1e5:.2f}".rstrip("0").rstrip(".") + f" {lakh}"
    else:
        s = f"₹{price:,.0f}"
    if listing_type == "rent":
        s += "/மாதம்" if lang == "ta" else "/month"
    return s


def fmt_when(dt: datetime) -> str:
    return dt.strftime("%a, %d %b %Y, %I:%M %p").replace(" 0", " ")


def fmt_time(dt: datetime) -> str:
    return dt.strftime("%I:%M %p").lstrip("0")


T = {
    "ask_filters": {
        "en": "Sure! To find the right property, could you tell me the area you prefer, your budget and how many BHK you need?",
        "tanglish": "Kandippa! Ungalukku endha area la venum, budget evlo, ethana BHK venum nu sollunga?",
        "ta": "நிச்சயமாக! எந்தப் பகுதியில் வேண்டும், உங்கள் பட்ஜெட் எவ்வளவு, எத்தனை BHK வேண்டும் என்று சொல்லுங்கள்?"},
    "results_header": {
        "en": "I found {n} available option(s) matching your requirement:",
        "tanglish": "Unga requirement ku {n} property available ah irukku:",
        "ta": "உங்கள் தேவைக்கு ஏற்ற {n} சொத்து(கள்) தற்போது உள்ளன:"},
    "results_footer": {
        "en": "Reply with a number for full details and photos, or tell me if you'd like to book a site visit.",
        "tanglish": "Full details & photos ku number reply pannunga, illa site visit book pannanum na sollunga.",
        "ta": "முழு விவரங்கள் மற்றும் புகைப்படங்களுக்கு எண்ணை அனுப்புங்கள், அல்லது நேரில் பார்க்க விரும்பினால் சொல்லுங்கள்."},
    "no_results": {
        "en": "Sorry, I don't have any available property matching that right now ({criteria}). Would you like to change the area or budget, or shall I ask our team to call you?",
        "tanglish": "Sorry, ippo andha requirement ku ({criteria}) available property illa. Area illa budget maathi paakalama, illa enga team ungala call panna sollattuma?",
        "ta": "மன்னிக்கவும், தற்போது அந்தத் தேவைக்கு ({criteria}) பொருந்தும் சொத்து இல்லை. பகுதி அல்லது பட்ஜெட்டை மாற்றிப் பார்க்கலாமா, அல்லது எங்கள் குழு உங்களை அழைக்கச் சொல்லட்டுமா?"},
    "not_found": {
        "en": "I couldn't find that property in our current available listings.",
        "tanglish": "Andha property enga current available listing la illa.",
        "ta": "அந்தச் சொத்து எங்கள் தற்போதைய பட்டியலில் இல்லை."},
    "details_footer": {
        "en": "Would you like to schedule a site visit?",
        "tanglish": "Site visit ku time fix pannalama?",
        "ta": "நேரில் பார்க்க நேரம் ஒதுக்கலாமா?"},
    "no_images": {
        "en": "Verified photos for this property aren't available yet.",
        "tanglish": "Indha property ku verified photos innum available illa.",
        "ta": "இந்தச் சொத்துக்கான உறுதிப்படுத்தப்பட்ட புகைப்படங்கள் இன்னும் இல்லை."},
    "slots": {
        "en": "Available site-visit slots on {date}:", "tanglish": "{date} ku available slots:",
        "ta": "{date} அன்று கிடைக்கும் நேரங்கள்:"},
    "slots_footer": {
        "en": "Which time works for you?", "tanglish": "Endha time ungalukku okay?", "ta": "எந்த நேரம் உங்களுக்கு வசதி?"},
    "no_slots": {
        "en": "Sorry, there are no free slots on {date}. Would another day work?",
        "tanglish": "Sorry, {date} ku free slot illa. Vera naal paakalama?",
        "ta": "மன்னிக்கவும், {date} அன்று நேரம் இல்லை. வேறு நாள் பார்க்கலாமா?"},
    "confirm_booking": {
        "en": "Shall I book your site visit for {when}{prop}? Reply YES to confirm.",
        "tanglish": "{when} ku{prop} site visit book pannattuma? Confirm panna YES nu reply pannunga.",
        "ta": "{when}{prop} நேரில் பார்வையிட பதிவு செய்யட்டுமா? உறுதிப்படுத்த YES என்று அனுப்புங்கள்."},
    "ask_name": {
        "en": "May I have your name for the booking?", "tanglish": "Booking ku unga peru sollunga?",
        "ta": "பதிவுக்காக உங்கள் பெயரைச் சொல்லுங்கள்?"},
    "anything_else": {
        "en": "Is there anything else I can help you with?", "tanglish": "Vera edhavadhu help venuma?",
        "ta": "வேறு ஏதேனும் உதவி வேண்டுமா?"},
    "booking_confirmed": {
        "en": "✅ Site visit confirmed\n📅 {when}\n{prop}Ref: {ref}\n— {business}",
        "tanglish": "✅ Site visit confirm aagiduchu\n📅 {when}\n{prop}Ref: {ref}\n— {business}",
        "ta": "✅ நேரில் பார்வையிடல் உறுதி செய்யப்பட்டது\n📅 {when}\n{prop}குறிப்பு எண்: {ref}\n— {business}"},
    "booking_pending": {
        "en": "🕒 Your site-visit request for {when} has been received (Ref: {ref}). Our team will confirm it shortly.\n— {business}",
        "tanglish": "🕒 {when} ku unga site visit request receive aagiduchu (Ref: {ref}). Enga team seekiram confirm pannuvanga.\n— {business}",
        "ta": "🕒 {when} நேரத்திற்கான உங்கள் கோரிக்கை பெறப்பட்டது (குறிப்பு எண்: {ref}). எங்கள் குழு விரைவில் உறுதிப்படுத்தும்.\n— {business}"},
    "slot_taken": {
        "en": "Sorry, that time is not available. Please choose another slot.",
        "tanglish": "Sorry, andha time available illa. Vera slot choose pannunga.",
        "ta": "மன்னிக்கவும், அந்த நேரம் கிடைக்கவில்லை. வேறு நேரத்தைத் தேர்ந்தெடுக்கவும்."},
    "booking_cancelled": {
        "en": "No problem — nothing has been booked. Let me know if you'd like a different time.",
        "tanglish": "Paravailla — edhuvum book pannala. Vera time venum na sollunga.",
        "ta": "பரவாயில்லை — எதுவும் பதிவு செய்யப்படவில்லை. வேறு நேரம் வேண்டுமானால் சொல்லுங்கள்."},
    "escalated": {
        "en": "I'm connecting you with our team. A representative will reply here shortly.",
        "tanglish": "Unga request ah enga team kitta forward panniten. Oru representative seekiram reply pannuvanga.",
        "ta": "உங்கள் கோரிக்கையை எங்கள் குழுவிடம் அனுப்பியுள்ளேன். ஒரு பிரதிநிதி விரைவில் பதிலளிப்பார்."},
    "unknown": {
        "en": "I'm sorry, I don't have verified information about that. Would you like me to connect you with our team?",
        "tanglish": "Sorry, adha pathi enkitta verified information illa. Enga team kitta connect pannattuma?",
        "ta": "மன்னிக்கவும், அதைப் பற்றிய உறுதிப்படுத்தப்பட்ட தகவல் என்னிடம் இல்லை. எங்கள் குழுவுடன் இணைக்கட்டுமா?"},
    "thanks": {
        "en": "You're welcome! Message me anytime.", "tanglish": "Nandri! Eppo venumnaalum message pannunga.",
        "ta": "நன்றி! எப்போது வேண்டுமானாலும் தொடர்பு கொள்ளுங்கள்."},
    "error": {
        "en": "Sorry, something went wrong on our side. Our team will get back to you shortly.",
        "tanglish": "Sorry, enga side la oru problem. Enga team seekiram ungala contact pannuvanga.",
        "ta": "மன்னிக்கவும், எங்கள் பக்கத்தில் ஒரு சிக்கல் ஏற்பட்டது. எங்கள் குழு விரைவில் தொடர்பு கொள்ளும்."},
    "temporary_error": {
        "en": "I'm having a temporary issue checking that right now. Please try again in a moment; I don't have verified details yet.",
        "tanglish": "Ippo check panna temporary issue irukku. Konjam neram kazhichu marubadiyum try pannunga; verified details innum kidaikkala.",
        "ta": "இப்போது சரிபார்ப்பதில் தற்காலிக சிக்கல் உள்ளது. சிறிது நேரம் கழித்து மீண்டும் முயற்சிக்கவும்; உறுதிப்படுத்தப்பட்ட விவரம் இன்னும் கிடைக்கவில்லை."},
    "non_text": {
        "en": "Thanks for sharing. I can only read text messages for now — could you type your question?",
        "tanglish": "Share pannadhuku nandri. Ippo text message mattum dhaan padikka mudiyum — unga question ah type pannunga?",
        "ta": "பகிர்ந்தமைக்கு நன்றி. தற்போது உரைச் செய்திகளை மட்டுமே படிக்க முடியும் — உங்கள் கேள்வியைத் தட்டச்சு செய்யுங்கள்?"},
    "feature_off": {
        "en": "I can't do that from here, but our team can help you. Shall I connect you?",
        "tanglish": "Adha naan inga panna mudiyadhu, aana enga team help pannuvanga. Connect pannattuma?",
        "ta": "அதை என்னால் இங்கு செய்ய இயலாது, ஆனால் எங்கள் குழு உதவும். இணைக்கட்டுமா?"},
    "opt_out": {
        "en": "You've been unsubscribed and won't receive further messages. Reply START to resume.",
        "tanglish": "Unsubscribe aagiduchu. Inime message varadhu. Thirumba start panna START nu reply pannunga.",
        "ta": "நீங்கள் விலகிவிட்டீர்கள். இனி செய்திகள் வராது. மீண்டும் தொடங்க START என்று அனுப்புங்கள்."},
    "labels": {
        "en": {"loc": "Location", "price": "Price", "size": "Size", "amen": "Amenities", "contact": "Contact", "source": "Source"},
        "tanglish": {"loc": "Location", "price": "Price", "size": "Size", "amen": "Amenities", "contact": "Contact", "source": "Source"},
        "ta": {"loc": "இடம்", "price": "விலை", "size": "அளவு", "amen": "வசதிகள்", "contact": "தொடர்பு", "source": "ஆதாரம்"}},
}


def t(key: str, lang: str, **kw) -> str:
    entry = T[key]
    s = entry.get(lang) or entry["en"]
    return s.format(**kw) if kw else s
