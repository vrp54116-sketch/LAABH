"""Adaptive, context-aware clarification questions across all LAABH scheme domains.

Complements structured-rule ranking when schemes lack granular rule predicates
so users are progressively guided through domain intent, conditions, domicile,
and income one question at a time without repeating known information.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.catalogue import Question, QuestionOption, SchemeRecord
from app.guided_search.selector import CONTROLS

MAX_ADAPTIVE_ANSWERS = 3


@dataclass(frozen=True)
class AdaptiveQuestionSpec:
    """Definition of a multilingual adaptive clarification question."""

    id: str
    field: str
    labels: dict[str, str]
    why_map: dict[str, str]
    options: tuple[QuestionOption, ...]

    def to_question(self) -> Question:
        return Question(
            id=self.id,
            field=self.field,
            labels=self.labels,
            why=self.why_map,
            options=tuple(self.options) + CONTROLS,
        )


ADAPTIVE_QUESTIONS: dict[str, AdaptiveQuestionSpec] = {
    "education_stage": AdaptiveQuestionSpec(
        id="ADAPT-EDU-STAGE",
        field="education_stage",
        labels={
            "en": "What level of education are you pursuing?",
            "hi": "आप किस स्तर की शिक्षा प्राप्त कर रहे हैं?",
            "hi-Latn": "Aap kis level ki padhai kar rahe hain?",
        },
        why_map={
            "en": "Scholarships and fee-reimbursement schemes differ for school, college, and vocational/ITI courses.",
            "hi": "स्कूल, कॉलेज और व्यावसायिक/आईटीआई पाठ्यक्रमों के लिए छात्रवृत्ति और शुल्क योजनाएँ अलग-अलग होती हैं।",
            "hi-Latn": "School, college aur vocational/ITI courses ke liye scholarships aur fee schemes alag hoti hain.",
        },
        options=(
            QuestionOption(
                "school",
                {
                    "en": "School (Class 1–12 / Pre-matric)",
                    "hi": "स्कूल (कक्षा 1–12 / प्री-मैट्रिक)",
                    "hi-Latn": "School (Class 1–12 / Pre-matric)",
                },
            ),
            QuestionOption(
                "college",
                {
                    "en": "College / University (UG, PG, Professional)",
                    "hi": "कॉलेज / विश्वविद्यालय (स्नातक, स्नातकोत्तर, व्यावसायिक)",
                    "hi-Latn": "College / University (UG, PG, Degree)",
                },
            ),
            QuestionOption(
                "vocational",
                {
                    "en": "Vocational / ITI / Polytechnic / Diploma",
                    "hi": "व्यावसायिक / आईटीआई / पॉलिटेक्निक / डिप्लोमा",
                    "hi-Latn": "Vocational / ITI / Polytechnic / Diploma",
                },
            ),
        ),
    ),
    "admission_status": AdaptiveQuestionSpec(
        id="ADAPT-EDU-ADMISSION",
        field="admission_status",
        labels={
            "en": "What is your current admission or course status?",
            "hi": "आपकी वर्तमान प्रवेश या पाठ्यक्रम स्थिति क्या है?",
            "hi-Latn": "Aapka current admission ya course status kya hai?",
        },
        why_map={
            "en": "Many scholarships require proof of current enrollment, while some support entrance or upcoming admissions.",
            "hi": "कई छात्रवृत्तियों के लिए वर्तमान नामांकन का प्रमाण आवश्यक होता है, जबकि कुछ आगामी प्रवेश के लिए सहायता देती हैं।",
            "hi-Latn": "Kayi scholarships ke liye current admission proof zaroori hota hai, aur kuch upcoming admission mein madad karti hain.",
        },
        options=(
            QuestionOption(
                "admitted",
                {
                    "en": "Already admitted / currently enrolled",
                    "hi": "प्रवेश मिल चुका है / वर्तमान में अध्ययनरत",
                    "hi-Latn": "Admission ho chuka hai / padhai chal rahi hai",
                },
            ),
            QuestionOption(
                "applying",
                {
                    "en": "Applying for admission this year",
                    "hi": "इस वर्ष प्रवेश के लिए आवेदन कर रहे हैं",
                    "hi-Latn": "Is saal admission ke liye apply kar rahe hain",
                },
            ),
            QuestionOption(
                "entrance_prep",
                {
                    "en": "Preparing for entrance / competitive exams",
                    "hi": "प्रवेश / प्रतियोगी परीक्षा की तैयारी कर रहे हैं",
                    "hi-Latn": "Entrance / competitive exam ki taiyari kar rahe hain",
                },
            ),
        ),
    ),
    "farmer_support_need": AdaptiveQuestionSpec(
        id="ADAPT-AGRI-NEED",
        field="farmer_support_need",
        labels={
            "en": "What type of farming or agricultural support do you need?",
            "hi": "आपको किस प्रकार की कृषि या किसान सहायता चाहिए?",
            "hi-Latn": "Aapko kis tarah ki kheti ya kisan sahayata chahiye?",
        },
        why_map={
            "en": "Different central and state schemes cover direct income support, farmer pensions, and crop/input assistance.",
            "hi": "केंद्र और राज्य की अलग-अलग योजनाएँ प्रत्यक्ष आय सहायता, किसान पेंशन और फसल सहायता प्रदान करती हैं।",
            "hi-Latn": "Alag-alag schemes direct income support, kisan pension, aur fasal/input madad deti hain.",
        },
        options=(
            QuestionOption(
                "income_support",
                {
                    "en": "Direct annual income support",
                    "hi": "प्रत्यक्ष वार्षिक आय सहायता",
                    "hi-Latn": "Direct annual income support",
                },
            ),
            QuestionOption(
                "pension_security",
                {
                    "en": "Farmer pension / old-age security",
                    "hi": "किसान पेंशन / वृद्धावस्था सुरक्षा",
                    "hi-Latn": "Kisan pension / old-age security",
                },
            ),
            QuestionOption(
                "crop_input",
                {
                    "en": "Crop, equipment, or livelihood credit",
                    "hi": "फसल, उपकरण या आजीविका ऋण सहायता",
                    "hi-Latn": "Fasal, upkaran ya loan sahayata",
                },
            ),
        ),
    ),
    "landholding_status": AdaptiveQuestionSpec(
        id="ADAPT-AGRI-LAND",
        field="landholding_status",
        labels={
            "en": "What is your agricultural landholding status?",
            "hi": "आपकी कृषि भूमि की स्थिति क्या है?",
            "hi-Latn": "Aapki kheti ki zameen ki sthiti kya hai?",
        },
        why_map={
            "en": "Schemes like PM-KISAN and PM-KMY check whether the applicant is a small/marginal landholding farmer.",
            "hi": "पीएम-किसान और पीएम-केएमवाई जैसी योजनाएँ छोटे/सीमांत भूमिधारक किसानों की पात्रता देखती हैं।",
            "hi-Latn": "PM-KISAN aur PM-KMY jaisi schemes small/marginal landholding status check karti hain.",
        },
        options=(
            QuestionOption(
                "small_marginal",
                {
                    "en": "Small / marginal farmer (own cultivable land)",
                    "hi": "छोटे / सीमांत किसान (स्वयं की कृषि भूमि)",
                    "hi-Latn": "Small / marginal farmer (apni zameen hai)",
                },
            ),
            QuestionOption(
                "tenant_worker",
                {
                    "en": "Tenant farmer / agricultural labourer",
                    "hi": "बटाईदार / कृषि मजदूर",
                    "hi-Latn": "Tenant / bataidar / khet mazdoor",
                },
            ),
            QuestionOption(
                "other_farmer",
                {
                    "en": "Other farmer / cooperative member",
                    "hi": "अन्य किसान / सहकारी सदस्य",
                    "hi-Latn": "Anya kisan / cooperative member",
                },
            ),
        ),
    ),
    "health_support_need": AdaptiveQuestionSpec(
        id="ADAPT-HEALTH-NEED",
        field="health_support_need",
        labels={
            "en": "What kind of healthcare or medical support are you looking for?",
            "hi": "आपको किस प्रकार की स्वास्थ्य या चिकित्सा सहायता चाहिए?",
            "hi-Latn": "Aapko kis tarah ki health ya medical madad chahiye?",
        },
        why_map={
            "en": "Medical treatment, worker health/accident insurance, and disability/pension benefits fall under separate schemes.",
            "hi": "चिकित्सा उपचार, श्रमिक स्वास्थ्य/दुर्घटना बीमा और दिव्यांग/पेंशन लाभ अलग-अलग योजनाओं में आते हैं।",
            "hi-Latn": "Medical ilaj, worker insurance, aur disability/pension benefits alag-alag schemes mein aate hain.",
        },
        options=(
            QuestionOption(
                "medical_treatment",
                {
                    "en": "Hospitalization / medical treatment costs",
                    "hi": "अस्पताल में भर्ती / चिकित्सा उपचार खर्च",
                    "hi-Latn": "Hospital / medical treatment kharch",
                },
            ),
            QuestionOption(
                "insurance_cover",
                {
                    "en": "Health / accident / social security insurance",
                    "hi": "स्वास्थ्य / दुर्घटना / सामाजिक सुरक्षा बीमा",
                    "hi-Latn": "Health / accident / social security bima",
                },
            ),
            QuestionOption(
                "disability_pension",
                {
                    "en": "Disability, maternity, or senior care support",
                    "hi": "दिव्यांग, मातृत्व या वरिष्ठ देखभाल सहायता",
                    "hi-Latn": "Disability, maternity ya senior care madad",
                },
            ),
        ),
    ),
    "employment_need": AdaptiveQuestionSpec(
        id="ADAPT-EMP-NEED",
        field="employment_need",
        labels={
            "en": "What kind of employment or livelihood support do you need?",
            "hi": "आपको किस प्रकार के रोजगार या आजीविका सहायता की आवश्यकता है?",
            "hi-Latn": "Aapko kis tarah ke rozgar ya livelihood support ki zaroorat hai?",
        },
        why_map={
            "en": "Schemes differ for micro-business loans (Mudra), unorganized worker security, and transport/skill incentives.",
            "hi": "सूक्ष्म व्यवसाय ऋण (मुद्रा), असंगठित श्रमिक सुरक्षा और कौशल/परिवहन सहायता के लिए अलग योजनाएँ हैं।",
            "hi-Latn": "Business loan (Mudra), unorganized worker security, aur skill/transport support ki alag schemes hain.",
        },
        options=(
            QuestionOption(
                "business_credit",
                {
                    "en": "Business / self-employment loan & credit",
                    "hi": "व्यवसाय / स्वरोजगार ऋण और क्रेडिट",
                    "hi-Latn": "Business / self-employment loan",
                },
            ),
            QuestionOption(
                "skill_livelihood",
                {
                    "en": "Skill training / livelihood / transport support",
                    "hi": "कौशल प्रशिक्षण / आजीविका / परिवहन सहायता",
                    "hi-Latn": "Skill training / livelihood / transport support",
                },
            ),
            QuestionOption(
                "worker_security",
                {
                    "en": "Unorganized / daily-wage worker social security",
                    "hi": "असंगठित / दैनिक वेतन श्रमिक सामाजिक सुरक्षा",
                    "hi-Latn": "Unorganized / daily-wage worker social security",
                },
            ),
        ),
    ),
    "housing_need": AdaptiveQuestionSpec(
        id="ADAPT-HOUSING-NEED",
        field="housing_need",
        labels={
            "en": "What type of housing assistance are you looking for?",
            "hi": "आपको किस प्रकार की आवास सहायता चाहिए?",
            "hi-Latn": "Aapko kis tarah ki housing ya ghar ki madad chahiye?",
        },
        why_map={
            "en": "Housing schemes separate new pucca house construction from rural repair/upgrade and student hostel support.",
            "hi": "आवास योजनाएँ नए पक्के मकान निर्माण, ग्रामीण मरम्मत सहायता और छात्र छात्रावास सहायता को अलग रखती हैं।",
            "hi-Latn": "Housing schemes naye ghar ke nirman, rural repair aur hostel support ko alag rakhti hain.",
        },
        options=(
            QuestionOption(
                "new_house",
                {
                    "en": "New house construction / pucca house",
                    "hi": "नया पक्का मकान निर्माण",
                    "hi-Latn": "Naya ghar / pucca house nirman",
                },
            ),
            QuestionOption(
                "repair_upgrade",
                {
                    "en": "Rural housing assistance / upgrade",
                    "hi": "ग्रामीण आवास सहायता / सुधार",
                    "hi-Latn": "Rural housing assistance / upgrade",
                },
            ),
            QuestionOption(
                "hostel_rent",
                {
                    "en": "Student hostel / rental accommodation",
                    "hi": "छात्र छात्रावास / किराए का आवास",
                    "hi-Latn": "Student hostel / rent accommodation",
                },
            ),
        ),
    ),
    "welfare_need": AdaptiveQuestionSpec(
        id="ADAPT-WELFARE-NEED",
        field="welfare_need",
        labels={
            "en": "Which type of welfare or pension support fits your situation?",
            "hi": "आपकी स्थिति के अनुसार किस प्रकार की कल्याण या पेंशन सहायता उपयुक्त है?",
            "hi-Latn": "Aapki sthiti ke hisaab se kaunsi welfare ya pension madad chahiye?",
        },
        why_map={
            "en": "Welfare schemes target monthly women/household support, old-age/widow pensions, or SC/ST community welfare.",
            "hi": "कल्याणकारी योजनाएँ मासिक महिला/परिवार सहायता, वृद्धावस्था/विधवा पेंशन या अनुसूचित जाति/जनजाति सहायता पर केंद्रित हैं।",
            "hi-Latn": "Welfare schemes monthly women/household madad, old-age/widow pension, ya SC/ST welfare par focus karti hain.",
        },
        options=(
            QuestionOption(
                "monthly_support",
                {
                    "en": "Monthly household / women financial assistance",
                    "hi": "मासिक परिवार / महिला आर्थिक सहायता",
                    "hi-Latn": "Monthly family / mahila financial support",
                },
            ),
            QuestionOption(
                "pension_support",
                {
                    "en": "Old-age, widow, or disability pension",
                    "hi": "वृद्धावस्था, विधवा या दिव्यांग पेंशन",
                    "hi-Latn": "Old-age, widow ya disability pension",
                },
            ),
            QuestionOption(
                "targeted_welfare",
                {
                    "en": "SC / ST / backward-class welfare support",
                    "hi": "अनुसूचित जाति / जनजाति / पिछड़ा वर्ग सहायता",
                    "hi-Latn": "SC / ST / backward-class welfare support",
                },
            ),
        ),
    ),
}

DOMAIN_QUESTION_ORDER: dict[str, tuple[str, ...]] = {
    "education": (
        "expense_type",
        "education_stage",
        "admission_status",
        "permanent_residence",
        "family_annual_income",
        "social_category",
    ),
    "agriculture": (
        "farmer_support_need",
        "landholding_status",
        "permanent_residence",
        "family_annual_income",
    ),
    "health": (
        "health_support_need",
        "permanent_residence",
        "family_annual_income",
    ),
    "employment": (
        "employment_need",
        "permanent_residence",
        "social_category",
        "family_annual_income",
    ),
    "housing": (
        "housing_need",
        "permanent_residence",
        "family_annual_income",
        "social_category",
    ),
    "social_welfare": (
        "welfare_need",
        "applicant_gender",
        "permanent_residence",
        "family_annual_income",
    ),
}


def detect_domain(query: str, schemes: Sequence[SchemeRecord]) -> str:
    """Deterministically infer the primary scheme domain from candidates and query."""
    lowered = query.lower()
    counts = {
        "education": 0,
        "agriculture": 0,
        "health": 0,
        "employment": 0,
        "housing": 0,
        "social_welfare": 0,
    }
    for scheme in schemes:
        tags = {t.lower() for t in (*scheme.categories, *scheme.needs)}
        if tags & {"education", "scholarship", "tuition", "living", "hostel", "accommodation"}:
            counts["education"] += 1
        if tags & {"agriculture", "farmer_support", "small_farmers", "farmers"}:
            counts["agriculture"] += 1
        if tags & {"health", "medical", "insurance", "disability", "disability_support"}:
            counts["health"] += 1
        if tags & {"livelihoods", "livelihood", "labour", "worker_assistance", "workers", "business_startup", "credit", "transport"}:
            counts["employment"] += 1
        if tags & {"rural_development", "housing"} or "housing" in (scheme.name or "").lower():
            counts["housing"] += 1
        if tags & {"women", "benefits_for_women", "women_support", "pension", "older_residents", "social_protection", "social_welfare", "household_benefit"}:
            counts["social_welfare"] += 1

    # Query-level tie-breakers so explicit domain intent wins over broad tags
    if any(w in lowered for w in ("house", "housing", "ghar", "makan", "awas", "आवास", "घर", "मकान")):
        counts["housing"] += 5
    if any(w in lowered for w in ("health", "medical", "hospital", "treatment", "ilaj", "dawai", "bima", "स्वास्थ्य", "इलाज", "अस्पताल")):
        counts["health"] += 5
    if any(w in lowered for w in ("farm", "farmer", "kisan", "kheti", "krishi", "किसान", "कृषि", "खेती")):
        counts["agriculture"] += 5
    if any(w in lowered for w in ("job", "skill", "training", "employment", "business", "loan", "mudra", "rojgar", "rozgar", "naukri", "नौकरी", "रोजगार")):
        counts["employment"] += 5
    if any(w in lowered for w in ("college", "school", "study", "student", "scholarship", "tuition", "hostel", "padhai", "कॉलेज", "पढ़ाई", "छात्रवृत्ति")):
        counts["education"] += 5

    best = max(counts.items(), key=lambda item: item[1])
    return best[0] if best[1] > 0 else "social_welfare"


def adaptive_score_boost(scheme: SchemeRecord, answers: Mapping[str, str]) -> float:
    """Compute a deterministic relevance boost from adaptive domain answers."""
    if not answers:
        return 0.0
    tags = {t.lower() for t in (*scheme.categories, *scheme.needs)}
    text = f"{scheme.name or ''} {scheme.summary or ''} {scheme.eligibility_text or ''}".lower()
    boost = 0.0

    stage = answers.get("education_stage")
    if stage == "college" and ({"college", "postmatric", "undergraduate", "higher"} & set(text.split()) or "post-matric" in text or "college" in text):
        boost += 0.25
    elif stage == "school" and ("pre-matric" in text or "school" in text or "class" in text):
        boost += 0.25
    elif stage == "vocational" and any(k in text for k in ("iti", "polytechnic", "vocational", "diploma", "technical")):
        boost += 0.25

    farmer_need = answers.get("farmer_support_need")
    if farmer_need == "income_support" and ("income_support" in tags or "kisan samman" in text):
        boost += 0.3
    elif farmer_need == "pension_security" and ("pension" in tags or "mandhan" in text or "pension" in text):
        boost += 0.3

    emp_need = answers.get("employment_need")
    if emp_need == "business_credit" and ("credit" in tags or "business_startup" in tags or "mudra" in text):
        boost += 0.3
    elif emp_need == "worker_security" and ("workers" in tags or "labour" in tags or "unorganized_sector" in tags):
        boost += 0.3
    elif emp_need == "skill_livelihood" and ("livelihood" in tags or "livelihoods" in tags or "transport" in tags):
        boost += 0.3

    housing_need = answers.get("housing_need")
    if housing_need in ("new_house", "repair_upgrade") and ("housing" in text or "rural_development" in tags):
        boost += 0.3
    elif housing_need == "hostel_rent" and ("hostel" in tags or "accommodation" in tags or "hostel" in text):
        boost += 0.3

    welfare_need = answers.get("welfare_need")
    if welfare_need == "monthly_support" and ("cash_transfer" in tags or "women" in tags or "household_benefit" in tags):
        boost += 0.25
    elif welfare_need == "pension_support" and ("pension" in tags or "older_residents" in tags):
        boost += 0.3
    elif welfare_need == "targeted_welfare" and ("sc_st_welfare" in tags or "tribal_welfare" in tags):
        boost += 0.3

    social_cat = answers.get("social_category")
    if social_cat and social_cat.lower() in text:
        boost += 0.15

    gender = answers.get("applicant_gender")
    if gender == "female" and (tags & {"women", "benefits_for_women", "women_support"} or "women" in text or "girl" in text):
        boost += 0.15

    return boost
