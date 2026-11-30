import json
import re
from pathlib import Path
from datetime import date

import pandas as pd
import streamlit as st

from ai_engine import similarity_scores
from data_manager import load_scholarships
from matching_engine import evaluate

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
SCHOLARSHIPS_PATH = DATA_DIR / "masar_scholarships_demo.csv"
PROFILE_PATH = DATA_DIR / "my_profile.json"

st.set_page_config(page_title="MASAR AI | مسار", page_icon="🎓", layout="wide")

st.markdown(r"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Cairo:wght@400;500;600;700;800&display=swap');
:root { --plum:#34204f; --purple:#65438a; --violet:#8666a8; --gold:#c5a45b; --cream:#f7f3eb; --ink:#292536; }
html, body, [class*="css"] { font-family:'Cairo',sans-serif; }
.stApp { background:linear-gradient(180deg,#fbf9f5 0%,#f5f1e9 100%); color:var(--ink); }
[data-testid="stSidebar"] { background:linear-gradient(180deg,#302044,#49335f); }
[data-testid="stSidebar"] * { color:#fff !important; }
[data-testid="stSidebar"] [data-testid="stRadio"] label { padding:7px 9px; border-radius:9px; }
.hero { padding:30px 34px; border-radius:22px; background:linear-gradient(115deg,#302044 0%,#5a3d78 62%,#8a6c9d 100%); color:#fff; margin:0 0 22px; box-shadow:0 12px 32px #30204420; position:relative; overflow:hidden; }
.hero:after { content:'✦'; position:absolute; right:34px; top:8px; font-size:100px; color:#d5bd7b33; }
.hero h1 { font-size:38px; font-weight:800; margin:0; letter-spacing:.5px; }
.hero p { color:#eee7f3; margin:7px 0 0; font-size:15px; }
.eyebrow { color:#d9c48d; font-size:12px; letter-spacing:2px; font-weight:700; }
.section-card { background:#fff; border:1px solid #e9e1d4; border-radius:16px; padding:18px 20px; box-shadow:0 5px 18px #39244d0a; }
.metric-card { background:#fff; border:1px solid #e9e1d4; border-radius:15px; padding:14px 16px; }
.metric-label { color:#786d82; font-size:13px; }
.metric-value { color:#39264e; font-size:27px; font-weight:800; }
.pill { display:inline-block; border-radius:99px; padding:4px 11px; background:#f1ebf6; color:#60447a; font-size:12px; font-weight:700; }
div.stButton > button[kind="primary"], .stDownloadButton button { background:linear-gradient(100deg,#60427c,#8a6ba1); border:0; color:white; border-radius:10px; font-weight:700; }
.stProgress > div > div > div > div { background:linear-gradient(90deg,#8c70a5,#c5a45b); }
hr { border-color:#e8dfd1; }
.small-note { color:#82788a; font-size:12px; }
.roadmap-node { border:1px solid #e6deed; border-radius:13px; padding:13px 16px; background:#fff; margin:6px 0; }
.chat-hint { background:#f1ebf6; padding:12px 15px; border-radius:12px; color:#513b68; font-size:13px; }
</style>
""", unsafe_allow_html=True)

st.markdown('<div class="hero"><div class="eyebrow">INTELLIGENT SCHOLARSHIP DISCOVERY & GUIDANCE</div><h1>MASAR AI | مَسَار</h1><p>اكتشف فرصتك، افهم أهليتك، وخُطُ خطواتك نحو التقديم بثقة.</p></div>', unsafe_allow_html=True)

REQUIRED_COLUMNS = {
    "scholarship_id", "scholarship_name", "university", "country",
    "study_level", "eligible_degrees", "eligible_majors", "min_gpa",
    "gpa_scale", "english_test", "min_english_score", "funding_type",
    "deadline", "description", "application_url"
}

@st.cache_data
def get_scholarships():
    return load_scholarships(SCHOLARSHIPS_PATH)

try:
    scholarships = get_scholarships()
except Exception as exc:
    st.error(f"تعذر تحميل ملف المنح: {exc}")
    st.stop()

missing_columns = REQUIRED_COLUMNS - set(scholarships.columns)
if missing_columns:
    st.error("ملف المنح لا يحتوي على الأعمدة المطلوبة: " + ", ".join(sorted(missing_columns)))
    st.stop()


def load_profile():
    if not PROFILE_PATH.exists():
        return None
    try:
        return json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def save_profile(profile):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    PROFILE_PATH.write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")


def profile_form(existing):
    old = existing or {}
    with st.form("profile_form"):
        st.subheader("بياناتك الأكاديمية")
        name = st.text_input("الاسم", value=old.get("full_name", ""))
        major = st.text_input("التخصص", value=old.get("major", ""), placeholder="مثال: Artificial Intelligence")
        degree_options = ["High School", "Diploma", "Bachelor", "Master", "PhD"]
        degree = st.selectbox("المؤهل الدراسي الحالي", degree_options, index=degree_options.index(old.get("degree_level")) if old.get("degree_level") in degree_options else 2)
        study_options = ["Bachelor", "Master", "PhD"]
        target_level = st.selectbox("المرحلة التي تريد التقديم لها", study_options, index=study_options.index(old.get("preferred_study_level")) if old.get("preferred_study_level") in study_options else 1)
        scale_options = ["4.0", "5.0", "100"]
        scale = st.selectbox("مقياس المعدل", scale_options, index=scale_options.index(str(old.get("gpa_scale", "4.0"))) if str(old.get("gpa_scale", "4.0")) in scale_options else 0)
        max_gpa = {"4.0": 4.0, "5.0": 5.0, "100": 100.0}[scale]
        gpa = st.number_input("المعدل الدراسي", min_value=0.0, max_value=max_gpa, value=min(float(old.get("gpa", 0.0) or 0.0), max_gpa), step=0.05 if scale != "100" else 1.0)
        countries = ["Any"] + sorted(scholarships["country"].dropna().astype(str).unique().tolist())
        prev_country = old.get("target_country", "Any")
        country = st.selectbox("الدولة المفضلة (اختياري)", countries, index=countries.index(prev_country) if prev_country in countries else 0)
        english_options = ["Beginner", "Intermediate", "Advanced"]
        english_level = st.selectbox("مستوى اللغة الإنجليزية", english_options, index=english_options.index(old.get("english_level")) if old.get("english_level") in english_options else 1)
        test_options = ["لا يوجد", "IELTS", "TOEFL"]
        prev_test = old.get("english_test") or "لا يوجد"
        test = st.selectbox("اختبار اللغة (إن وجد)", test_options, index=test_options.index(prev_test) if prev_test in test_options else 0)
        score = st.number_input("درجة اختبار اللغة (اتركها صفرًا إذا لم تختبر)", min_value=0.0, max_value=120.0, value=float(old.get("english_score") or 0.0), step=0.5)
        submitted = st.form_submit_button("حفظ الملف الأكاديمي", type="primary", use_container_width=True)
    if submitted:
        errors = []
        if not name.strip(): errors.append("الاسم مطلوب.")
        if not major.strip(): errors.append("التخصص مطلوب.")
        if errors:
            for err in errors: st.error(err)
        else:
            profile = {"full_name":name.strip(),"major":major.strip(),"degree_level":degree,"preferred_study_level":target_level,"gpa":float(gpa),"gpa_scale":scale,"target_country":country,"english_level":english_level,"english_test":"" if test == "لا يوجد" else test,"english_score":float(score) if test != "لا يوجد" and score > 0 else None}
            save_profile(profile)
            st.session_state["masar_profile"] = profile
            st.success("تم حفظ ملفك الأكاديمي. يمكنك الآن اكتشاف المنح المطابقة.")
            st.rerun()


def build_results(profile):
    records = scholarships.to_dict(orient="records")
    similarities = similarity_scores(profile, records)
    results = []
    for item, similarity in zip(records, similarities):
        result = evaluate(profile, item)
        preferred = profile.get("target_country", "Any") in ("Any", item.get("country"))
        results.append({**item, **result, "ai_similarity": similarity, "country_preference": preferred})
    status_order = {"Eligible": 0, "Needs Information": 1, "Not Eligible": 2}
    results.sort(key=lambda x:(status_order[x["status"]], -x["rule_score"], not x["country_preference"], -x["ai_similarity"]))
    return results


def status_ar(status):
    return {"Eligible":"مستوفٍ للشروط المسجلة مبدئيًا", "Needs Information":"تحتاج معلومات إضافية", "Not Eligible":"لا تستوفي شرطًا أو أكثر"}.get(status, status)


def render_scholarship(item, show_match=False):
    st.markdown(f"#### {item.get('scholarship_name','منحة بدون اسم')}")
    st.caption(f"{item.get('university','جامعة غير محددة')} · {item.get('country','دولة غير محددة')} · {item.get('study_level','مرحلة غير محددة')}")
    a,b,c = st.columns(3)
    a.write(f"**التمويل:** {item.get('funding_type') or 'غير موضح'}")
    b.write(f"**آخر موعد:** {item.get('deadline') or 'غير محدد'}")
    c.write(f"**الرسوم:** {item.get('application_fee') if item.get('application_fee') not in (None,'') else 'غير موضحة'}")
    if show_match:
        st.write(f"**الحالة:** {status_ar(item['status'])}")
        st.write(f"**مؤشر استيفاء الشروط المعروفة:** {item['rule_score']}%")
        st.write(f"**التشابه النصي المساعد:** {item['ai_similarity']}% (ليس احتمال قبول)")
        if item["reasons"]: st.success("متوافق: " + "؛ ".join(item["reasons"]))
        if item["missing"]: st.warning("يحتاج تحققًا: " + "؛ ".join(item["missing"]))
        if item["failed"]: st.error("غير مستوفى: " + "؛ ".join(item["failed"]))
    if item.get("description"): st.write(item["description"])
    docs = item.get("required_documents") or []
    if isinstance(docs, list) and docs: st.write("**المستندات المسجلة:** " + "، ".join(map(str,docs)))
    url = str(item.get("application_url") or "").strip()
    if url:
        if "example.org" in url: st.caption("رابط توضيحي تجريبي، وليس رابط تقديم حقيقي.")
        st.markdown(f"[زيارة صفحة المنحة / المصدر الرسمي]({url})")


def find_scholarships_in_text(message, records):
    msg = message.casefold()
    hits = []
    for item in records:
        name = str(item.get("scholarship_name") or "")
        university = str(item.get("university") or "")
        if (name and name.casefold() in msg) or (university and university.casefold() in msg):
            hits.append(item)
    if hits: return hits[:3]
    terms = [t for t in re.findall(r"[\w\u0600-\u06ff]+", msg) if len(t) > 2]
    scored = []
    for item in records:
        haystack = " ".join(str(item.get(k) or "") for k in ["scholarship_name","university","country","study_level","eligible_majors","description","funding_type"]).casefold()
        score = sum(1 for term in terms if term in haystack)
        if score: scored.append((score,item))
    return [x[1] for x in sorted(scored,key=lambda x:x[0],reverse=True)[:3]]


def assistant_reply(message, profile, records, results):
    text = message.casefold()
    if any(k in text for k in ["مطابقة", "مناسبة لي", "يناسبني", "نتائجي", "اهليتي", "أهليتي"]):
        if not profile: return "حتى أراجع المنح بالنسبة لك، أنشئ ملفك الأكاديمي أولًا من صفحة «ملفي الأكاديمي». لا أحتاج أي بيانات غير الحقول المطلوبة للمطابقة."
        eligible = [x for x in results if x["status"] == "Eligible"]
        need = [x for x in results if x["status"] == "Needs Information"]
        return f"حللت ملفك مقابل {len(records)} منحة. يوجد {len(eligible)} منحة تستوفي الشروط المسجلة مبدئيًا، و{len(need)} تحتاج معلومات إضافية. هذه نتيجة أولية مبنية على البيانات المتاحة وليست ضمان قبول. افتح صفحة «المنح المناسبة لي» لمراجعة أسباب كل نتيجة."
    if any(k in text for k in ["خطتي", "المسار", "ابدأ", "من وين", "كيف أقدم", "كيف اقدم"]):
        return "ابدأ بحفظ ملفك الأكاديمي، ثم افتح «المنح المناسبة لي» واختر منحة. بعدها انتقل إلى «خريطة مساري» وحدد المنحة لتظهر لك مراحل الاستعداد والمهام المطلوبة."
    if any(k in text for k in ["معدل", "gpa", "المقياس"]):
        return "أقارن المعدل فقط عندما يكون مقياسك مطابقًا للمقياس المسجل للمنحة. إذا اختلف المقياس، أضع النتيجة ضمن «تحتاج معلومات» بدل إجراء تحويل تخميني قد يغيّر الحكم."
    if any(k in text for k in ["تشابه", "نسبة", "الذكاء الاصطناعي", "ai"]):
        return "يستخدم MASAR فحص أهلية قائمًا على الشروط الصريحة، إلى جانب تشابه نصي TF‑IDF يساعد في ترتيب النتائج. درجة التشابه ليست احتمال قبول، ولا يمكنها تجاوز شرط أهلية غير مستوفى."
    matched = find_scholarships_in_text(message, records)
    if matched:
        item = matched[0]
        if any(k in text for k in ["مستند", "وثائق", "اوراق", "أوراق", "متطلبات", "شروط"]):
            docs = item.get("required_documents") or []
            docs_text = "، ".join(map(str,docs)) if isinstance(docs,list) and docs else "لم تُسجل مستندات محددة في قاعدة البيانات."
            return f"بالنسبة إلى {item.get('scholarship_name')}:\nالمؤهل: {', '.join(map(str,item.get('eligible_degrees') or [])) or 'غير موضح'}\nالتخصصات: {', '.join(map(str,item.get('eligible_majors') or [])) or 'غير موضحة'}\nالمعدل الأدنى: {item.get('min_gpa') or 'غير موضح'} / {item.get('gpa_scale') or 'مقياس غير موضح'}\nاللغة: {item.get('english_test') or 'غير محدد'} {item.get('min_english_score') or ''}\nالمستندات: {docs_text}\nتحقق من المصدر الرسمي لأن قاعدة البيانات قد تكون تجريبية أو غير مكتملة."
        if any(k in text for k in ["موعد", "متى", "deadline", "اخر", "آخر"]):
            return f"الموعد المسجل لمنحة {item.get('scholarship_name')} هو: {item.get('deadline') or 'غير محدد في قاعدة البيانات'}. تأكد من التاريخ من المصدر الرسمي قبل الاعتماد عليه."
        return f"وجدت المنحة {item.get('scholarship_name')} في قاعدة البيانات. الدولة: {item.get('country')}. الجامعة: {item.get('university')}. التمويل: {item.get('funding_type')}. الوصف: {item.get('description') or 'غير متوفر'}. اسألني عن شروطها أو مستنداتها أو موعدها."
    return "أستطيع مساعدتك في ملفك الأكاديمي، شروط المنح الموجودة في قاعدة MASAR، نتائج المطابقة، المعدل، المستندات، المواعيد، وخريطة التقديم. لم أجد في قاعدة البيانات الحالية معلومة موثوقة تجيب عن هذا السؤال، لذلك لن أخمّن."


# Session state
if "masar_profile" not in st.session_state: st.session_state["masar_profile"] = load_profile()
if "masar_chat" not in st.session_state: st.session_state["masar_chat"] = []
if "roadmap_done" not in st.session_state: st.session_state["roadmap_done"] = {}
if "roadmap_scholarship" not in st.session_state: st.session_state["roadmap_scholarship"] = ""

pages = ["الرئيسية", "ملفي الأكاديمي", "استكشاف المنح", "المنح المناسبة لي", "خريطة مساري", "مقارنة المنح", "مساعد MASAR"]
page = st.sidebar.radio("القائمة الرئيسية", pages)
st.sidebar.divider()
st.sidebar.markdown("**MASAR AI · الإصدار المطوّر**")
st.sidebar.caption(f"{len(scholarships)} منحة في قاعدة البيانات")
st.sidebar.caption("بيانات تجريبية: تحقق من المصادر الرسمية")

profile = st.session_state["masar_profile"]
records = scholarships.to_dict(orient="records")
results = build_results(profile) if profile else []

if page == "الرئيسية":
    st.subheader("مساحة الطالب")
    st.write("من اكتشاف الفرص إلى تجهيز طلبك، في مسار واحد واضح.")
    c1,c2,c3,c4 = st.columns(4)
    for col,label,value in [(c1,"المنح المسجلة",len(scholarships)),(c2,"الدول",scholarships["country"].nunique()),(c3,"أنواع التمويل",scholarships["funding_type"].nunique()),(c4,"ملف الطالب","جاهز" if profile else "غير مكتمل")]:
        with col:
            st.markdown(f'<div class="metric-card"><div class="metric-label">{label}</div><div class="metric-value">{value}</div></div>',unsafe_allow_html=True)
    st.write("")
    left,right = st.columns([1.2,1])
    with left:
        st.markdown("### رحلتك مع MASAR")
        st.markdown('<div class="section-card">① أنشئ ملفك الأكاديمي<br><br>② اكتشف المنح المناسبة<br><br>③ افهم شروطك ونواقصك<br><br>④ تابع تجهيز طلبك عبر خريطة المسار</div>',unsafe_allow_html=True)
    with right:
        st.markdown("### نقطة البداية")
        if profile:
            st.success(f"مرحبًا {profile['full_name']}، ملفك الأكاديمي محفوظ.")
            st.metric("منح تستوفي شروطها المسجلة مبدئيًا",sum(x["status"]=="Eligible" for x in results))
        else:
            st.info("ابدأ بإنشاء ملفك الأكاديمي حتى نحلل المنح بدقة أكبر.")
            st.caption("استخدم القائمة الجانبية لفتح صفحة «ملفي الأكاديمي».")
    st.warning("قاعدة المنح الحالية تجريبية. لا ترسل طلبًا أو تدفع رسومًا اعتمادًا على بيانات غير متحققة.")

elif page == "ملفي الأكاديمي":
    st.subheader("ملفي الأكاديمي")
    st.write("أدخل بياناتك مرة واحدة. تُستخدم لمقارنة ملفك بشروط المنح، ولا نستخدم قاعدة بيانات طلاب لتدريب النموذج.")
    profile_form(profile)
    if profile:
        with st.expander("عرض بيانات الملف الحالي"): st.json(profile)
        if st.button("حذف الملف المحفوظ على بيئة التشغيل"):
            if PROFILE_PATH.exists(): PROFILE_PATH.unlink()
            st.session_state["masar_profile"] = None
            st.success("تم حذف الملف من بيئة التشغيل الحالية.")
            st.rerun()
        st.caption("تنبيه خصوصية: الحفظ المحلي مناسب للتجربة على جهازك. عند النشر على استضافة مشتركة، لا تدخلي بيانات حساسة ولا تعتبري ملفات الخادم مساحة خاصة دائمة.")

elif page == "استكشاف المنح":
    st.subheader("استكشاف قاعدة المنح")
    q = st.text_input("ابحث باسم المنحة أو الجامعة أو التخصص")
    countries = ["الكل"] + sorted(scholarships["country"].dropna().astype(str).unique().tolist())
    country = st.selectbox("الدولة",countries)
    funds = ["الكل"] + sorted(scholarships["funding_type"].dropna().astype(str).unique().tolist())
    funding = st.selectbox("نوع التمويل",funds)
    view = scholarships.copy()
    if q:
        mask = view.astype(str).agg(" ".join,axis=1).str.contains(q,case=False,na=False)
        view = view[mask]
    if country != "الكل": view = view[view["country"]==country]
    if funding != "الكل": view = view[view["funding_type"]==funding]
    st.caption(f"عدد النتائج: {len(view)}")
    for _,row in view.iterrows():
        with st.expander(f"{row['scholarship_name']} · {row['country']}"): render_scholarship(row.to_dict())

elif page == "المنح المناسبة لي":
    st.subheader("نتائج المطابقة الذكية")
    if not profile:
        st.warning("أنشئ ملفك الأكاديمي أولًا.")
    else:
        eligible_count = sum(x["status"]=="Eligible" for x in results)
        missing_count = sum(x["status"]=="Needs Information" for x in results)
        failed_count = sum(x["status"]=="Not Eligible" for x in results)
        a,b,c = st.columns(3)
        a.metric("مستوفٍ مبدئيًا",eligible_count); b.metric("تحتاج معلومات",missing_count); c.metric("غير مستوفٍ",failed_count)
        st.caption("الأهلية تعتمد على الشروط الصريحة. التشابه النصي يساعد في ترتيب النتائج فقط ولا يغيّر قرار الأهلية.")
        filter_choice = st.selectbox("تصفية النتائج",["الكل","مستوفٍ للشروط المسجلة مبدئيًا","تحتاج معلومات إضافية","لا تستوفي شرطًا أو أكثر"])
        for item in results:
            if filter_choice != "الكل" and status_ar(item["status"]) != filter_choice: continue
            with st.expander(f"{status_ar(item['status'])} · {item['scholarship_name']} · {item['country']}"):
                render_scholarship(item,show_match=True)
                if st.button("أضف هذه المنحة إلى خريطة مساري",key=f"road_{item['scholarship_id']}"):
                    st.session_state["roadmap_scholarship"] = item["scholarship_id"]
                    st.success("تم اختيار المنحة. افتح صفحة «خريطة مساري».")
        export = pd.DataFrame([{"scholarship_id":x.get("scholarship_id"),"scholarship_name":x.get("scholarship_name"),"country":x.get("country"),"status":status_ar(x["status"]),"rule_score":x["rule_score"],"text_similarity":x["ai_similarity"],"deadline":x.get("deadline")} for x in results])
        st.download_button("تنزيل نتائج المطابقة CSV",export.to_csv(index=False).encode("utf-8-sig"),"masar_matching_results.csv","text/csv")

elif page == "خريطة مساري":
    st.subheader("خريطة رحلتك نحو التقديم")
    st.write("اختر منحة لتتحول رحلتك إلى مراحل ومهام قابلة للمتابعة.")
    if not profile:
        st.info("أنشئ ملفك الأكاديمي أولًا لتخصيص المسار.")
    else:
        options = {f"{x['scholarship_name']} · {x['country']}":x for x in records}
        labels = list(options)
        current_id = st.session_state.get("roadmap_scholarship")
        default_index = next((i for i,label in enumerate(labels) if options[label].get("scholarship_id")==current_id),0)
        chosen_label = st.selectbox("المنحة المستهدفة",labels,index=default_index)
        chosen = options[chosen_label]
        st.session_state["roadmap_scholarship"] = chosen.get("scholarship_id")
        match = next((x for x in results if x.get("scholarship_id")==chosen.get("scholarship_id")),None)
        if match:
            st.markdown(f'<div class="section-card"><b>{chosen["scholarship_name"]}</b><br><span class="small-note">{status_ar(match["status"])} · الموعد المسجل: {chosen.get("deadline") or "غير محدد"}</span></div>',unsafe_allow_html=True)
        docs = chosen.get("required_documents") or []
        if not isinstance(docs,list): docs=[]
        tasks = [
            ("01 · تأكيد الأهلية",["راجع شروط المؤهل والمرحلة والتخصص","تأكد من مطابقة المعدل ومقياسه","تحقق من متطلبات اللغة من المصدر الرسمي"]),
            ("02 · التحقق من المنحة",["افتح الموقع الرسمي للجامعة أو الجهة المانحة","تأكد من أن المنحة مفتوحة لهذا العام","تحقق من الموعد النهائي والرسوم والتمويل"]),
            ("03 · تجهيز المستندات",[f"جهّز: {doc}" for doc in docs] or ["راجع قائمة المستندات المطلوبة في الموقع الرسمي","جهّز نسخًا واضحة من الوثائق المطلوبة"]),
            ("04 · تجهيز الطلب",["اكتب أو حدّث السيرة الذاتية","جهّز رسالة الدافع أو خطاب الغرض إذا طُلب","اطلب خطابات التوصية عند الحاجة","راجع الطلب والملفات قبل الإرسال"]),
            ("05 · الإرسال والمتابعة",["أرسل الطلب عبر القناة الرسمية بنفسك","احتفظ برقم الطلب أو رسالة التأكيد","سجّل حالة الطلب وتابع بريدك الإلكتروني"]),
        ]
        all_tasks = [(stage,task) for stage,items in tasks for task in items]
        key = str(chosen.get("scholarship_id"))
        done = st.session_state["roadmap_done"].setdefault(key,{})
        completed = sum(bool(done.get(task)) for _,task in all_tasks)
        progress = completed/len(all_tasks) if all_tasks else 0
        st.progress(progress,text=f"إنجاز المسار: {completed} من {len(all_tasks)} مهمة")
        st.markdown("### محطات رحلتك")
        for stage,items in tasks:
            stage_done = sum(bool(done.get(task)) for task in items)
            with st.container():
                st.markdown(f"**{stage}** <span class='pill'>{stage_done}/{len(items)} مكتملة</span>",unsafe_allow_html=True)
                for task in items:
                    checked = st.checkbox(task,value=bool(done.get(task)),key=f"task_{key}_{task}")
                    done[task] = checked
        st.session_state["roadmap_done"][key] = done
        st.caption("تُحفظ حالة المهام خلال جلسة الاستخدام الحالية. نزّل نسخة من خطتك للاحتفاظ بها خارج الجلسة.")
        plan = {"student":profile.get("full_name"),"scholarship":chosen.get("scholarship_name"),"country":chosen.get("country"),"completed":completed,"total":len(all_tasks),"tasks":[{"task":task,"done":bool(done.get(task))} for _,task in all_tasks]}
        st.download_button("تنزيل خريطة مساري JSON",json.dumps(plan,ensure_ascii=False,indent=2),"masar_my_roadmap.json","application/json")
        url = str(chosen.get("application_url") or "").strip()
        if url: st.markdown(f"[فتح صفحة المنحة]({url})")

elif page == "مقارنة المنح":
    st.subheader("مقارنة المنح")
    choices = scholarships["scholarship_name"].astype(str).tolist()
    selected = st.multiselect("اختر منحتين أو أكثر",choices,default=choices[:2])
    if len(selected)>=2:
        subset = scholarships[scholarships["scholarship_name"].isin(selected)].set_index("scholarship_name")
        fields = [x for x in ["country","university","study_level","eligible_degrees","eligible_majors","min_gpa","gpa_scale","english_test","min_english_score","funding_type","tuition_coverage","living_allowance","application_fee","deadline"] if x in subset.columns]
        st.dataframe(subset[fields].T,use_container_width=True)
    else: st.info("اختر منحتين على الأقل لعرض المقارنة.")

elif page == "مساعد MASAR":
    st.subheader("مساعد MASAR الذكي")
    st.markdown('<div class="chat-hint">اسأل عن شروط المنح المسجلة، المستندات، المواعيد، نتيجة المطابقة أو الخطوة التالية في مسارك. المساعد يستند إلى قاعدة بيانات المنح وملفك الحالي، ولا يخترع المعلومات الناقصة.</div>',unsafe_allow_html=True)
    for entry in st.session_state["masar_chat"]:
        with st.chat_message(entry["role"]): st.markdown(entry["content"])
    prompt = st.chat_input("اكتب سؤالك عن المنح أو ملفك أو خطوات التقديم...")
    if prompt:
        st.session_state["masar_chat"].append({"role":"user","content":prompt})
        reply = assistant_reply(prompt,profile,records,results)
        st.session_state["masar_chat"].append({"role":"assistant","content":reply})
        st.rerun()
    if st.button("مسح المحادثة"):
        st.session_state["masar_chat"]=[]
        st.rerun()
    st.caption("هذه نسخة أولية من مساعد مبني على استرجاع المعلومات المحلية (RAG مبسط/قواعد بحث)، وليست نموذج محادثة خارجيًا عامًا. الإجابات محدودة بالمعلومات الموجودة في قاعدة MASAR.")

st.divider()
st.markdown('<p class="small-note">MASAR AI Prototype · تحقق دائمًا من المصدر الرسمي قبل إرسال أي طلب أو دفع أي رسوم.</p>',unsafe_allow_html=True)
