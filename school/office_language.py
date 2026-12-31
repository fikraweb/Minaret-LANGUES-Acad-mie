from django.conf import settings
from django.utils.functional import lazy
from django.utils.translation import get_language, override


def admin_language(get_response):
    def middleware(request):
        if not request.path_info.startswith("/admin/"):
            return get_response(request)
        lang = request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME)
        request.LANGUAGE_CODE = "ar" if lang == "ar" else "fr"
        with override(request.LANGUAGE_CODE):
            response = get_response(request)
            response.setdefault("Content-Language", request.LANGUAGE_CODE)
            return response

    return middleware


def label(text):
    if get_language() == "ar":
        return AR.get(text, text)
    return text


translated = lazy(label, str)

AR = {
    "Statut": "الحالة", "Actions": "الإجراءات",
    "Rechercher…": "بحث…", "Rechercher un élève…": "البحث عن تلميذ…",
    "Demandes familiales": "طلبات الأسر",
    "Identité à vérifier": "الهوية في انتظار التحقق",
    "Identité vérifiée": "الهوية مؤكدة",
    "Dossier antérieur": "ملف سابق",
    "Dossiers familiaux": "ملفات الأسر",
    "Suivi des élèves": "شؤون التلاميذ",
    "Nouvelles inscriptions": "التسجيلات الجديدة",
    "Répertoire": "دليل التلاميذ",
    "Enseignants actifs": "الأساتذة النشطون",
    "Boîte de réception": "صندوق الوارد",
    "Changer mon mot de passe": "تغيير كلمة المرور",

    "Enseignant": "الأستاذ", "Programme": "المادة", "Fuseau horaire": "المنطقة الزمنية",
    "Élèves officiels": "التلاميذ الرسميون",
    "Admission": "القبول",
    "Accepter": "قبول",
    "Refuser": "رفض",
    "Élève": "التلميذ",
    "Cours confirmés": "الحصص المؤكدة",
    "Notes de suivi": "ملاحظات المتابعة",
    "Jour": "اليوم",
    "Heure locale": "التوقيت المحلي",
    "Lundi": "الاثنين", "Mardi": "الثلاثاء", "Mercredi": "الأربعاء",
    "Jeudi": "الخميس", "Vendredi": "الجمعة", "Samedi": "السبت", "Dimanche": "الأحد",
    "Décision": "القرار",
    "Dossier de l’élève": "ملف التلميذ",
    "Matières demandées": "المواد المطلوبة",
    "Horaire confirmé": "التوقيت المؤكد",
    "Date d’admission": "تاريخ القبول",

    "Chiffres de l’académie":"الأكاديمية بالأرقام",
    "Apprenants inscrits":"المتعلمون المسجلون",
    "Pays représentés":"الدول",
    "Cours dispensés":"الحصص المنجزة",
    "Vide : calcul automatique (inscriptions acceptées ou terminées, pays, enseignants actifs et cours d’essai effectués). Zéro : masquer. Saisissez un total vérifié pour remplacer le calcul.":"اتركوا الخانة فارغة للعدّ التلقائي للتسجيلات المقبولة أو المكتملة ودولها والأساتذة النشطين والحصص التجريبية المنجزة. أدخلوا صفرًا لإخفاء العداد أو مجموعًا موثّقًا لتعويض الحساب التلقائي.",

    "Supprimer": "حذف",
    "Suppression": "الحذف",
    "Supprimer l’inscription": "حذف طلب التسجيل",
    "Nouveau message": "رسالة جديدة",
    "Nom, e-mail ou WhatsApp": "الاسم أو البريد الإلكتروني أو واتساب",
    "Programmée": "مبرمجة",
    "Âge": "العمر",
    "Matières choisies": "المواد المختارة",
    "Langue de communication": "لغة التواصل",
    "Date": "التاريخ",
    "Heure du cours": "توقيت الحصة",
    "Date d’inscription": "تاريخ التسجيل",
    "Voir la fiche": "عرض الملف",
    "Essais programmés": "الحصص المبرمجة",
    "Programmer le cours d’essai": "برمجة الحصة التجريبية",
    "Choisissez un horaire futur.": "اختر موعداً في المستقبل.",
    "Cours programmé.": "تمت برمجة الحصة.",
    "Horaire déjà modifié.": "تغيّر الموعد من قبل. راجع اللائحة.",
    "Demande d’envoi traitée.": "تمت معالجة طلب الإرسال.",
    "Toutes les séances": "جميع الحصص",
    "Classement": "تصنيف السؤال",
    "Coordonnées": "معلومات التواصل",
    "Résidence et langue": "الإقامة واللغة",
    "Identité de l’enfant": "بيانات الطفل",
    "Suivi pédagogique": "المتابعة التربوية",
    "Identité du site": "هوية الموقع",
    "Réseaux sociaux": "شبكات التواصل الاجتماعي",
    "Dossier": "بيانات التسجيل",
    "Profil de l’enfant": "معلومات الطفل",
    "Participants": "المشاركون",
    "Rendez-vous": "موعد الحصة",
    "Accès au cours": "الدخول إلى الحصة",
    "Suivi de la demande": "متابعة الطلب",
    "integrations": "خدمات الإرسال",
    "family": "الأسرة",
    "families": "الأسر",
    "eligibility": "الحصة التجريبية",
    "dossiers": "الملفات",
    "recipient": "المستلم",
    "local": "التوقيت المحلي",
    "source": "المصدر",
    "programmes": "المواد",
    "Tableau de bord": "لوحة التحكم",
    "Gestion": "الإدارة",
    "Inscriptions": "التسجيلات",
    "Élèves": "الأطفال",
    "Cours d’essai": "الحصص التجريبية",
    "Notifications": "الإشعارات",
    "Familles": "الأسر",
    "Parents": "أولياء الأمور",
    "Parcours": "المسارات الدراسية",
    "Messages archivés": "الرسائل المؤرشفة",
    "Académie": "الأكاديمية",
    "Programmes": "المواد الدراسية",
    "Enseignants": "الأساتذة",
    "Candidatures": "طلبات الترشيح",
    "Réclamations et remarques": "الشكايات والملاحظات",
    "Réclamation": "شكاية",
    "Remarque": "ملاحظة",
    "kind": "نوع الرسالة",
    "Contenu du site": "محتوى الموقع",
    "Questions fréquentes": "الأسئلة الشائعة",
    "Paramètres": "الإعدادات",
    "Accès et sécurité": "الحسابات والأمان",
    "Utilisateurs": "المستخدمون",
    "Groupes": "المجموعات",
    "Tentatives": "محاولات الدخول",
    "Connexions": "سجل الدخول",
    "Échecs de connexion": "محاولات الدخول الفاشلة",
    "Demandes": "طلبات التسجيل",
    "Non lues": "إشعارات غير مقروءة",
    "Nouvelle": "جديدة",
    "En attente": "قيد الانتظار",
    "Contactée": "تم التواصل",
    "Acceptée": "مقبولة",
    "Refusée": "مرفوضة",
    "Terminée": "مكتملة",
    "Non planifié": "غير مبرمجة",
    "À confirmer": "مبرمجة",
    "Confirmé": "مؤكدة",
    "Effectué": "تمت",
    "Annulé": "ملغاة",
    "Matière": "المادة الدراسية",
    "Profil": "الملف الشخصي",
    "Activez la matière pour la publier. Les trois niveaux sont automatiques : Débutant, Intermédiaire et Avancé. Dans les descriptions, commencez chaque point du programme par « - » suivi d’une espace.": "فعّل المادة لنشرها. تُضاف مستويات مبتدئ ومتوسط ومتقدم تلقائياً. في الوصف، ابدأ كل نقطة بشرطة ثم مسافة.",
    "Saisissez le nom et la biographie dans chaque langue. Ajoutez les diplômes, spécialités, langues et expériences ci-dessous.": "أدخل الاسم والنبذة بكل لغة، ثم أضف الشهادات والتخصصات واللغات والخبرات أدناه.",
    "Exporter la sélection (CSV)": "تصدير العناصر المحددة (CSV)",
    "Envoyer le lien aux parents vérifiés par e-mail": "إرسال الرابط بالبريد إلى أولياء الأمور المؤكدة هويتهم",
    "Envoyer le lien à l’enseignant affecté": "إرسال الرابط إلى الأستاذ المعيّن",
    "created": "تاريخ الإنشاء",
    "updated": "آخر تحديث",
    "key": "المعرّف",
    "active": "مفعّل",
    "Rubrique": "القسم",
    "Ordre": "الترتيب",
    "icon": "الرمز",
    "image": "الصورة",
    "minimum age": "السن الأدنى",
    "program": "المادة",
    "specialties": "التخصصات",
    "E-mail professionnel vérifié (privé)": "البريد المهني المؤكد (خاص)",
    "brand": "اسم الأكاديمية",
    "logo": "الشعار",
    "hero": "الصورة الرئيسية",
    "email": "البريد الإلكتروني",
    "default language": "اللغة الافتراضية",
    "notify email": "إشعارات البريد الإلكتروني",
    "Alertes des inscriptions": "إشعارات التسجيلات الجديدة",
    "Numéro privé des alertes": "رقم خاص لاستقبال الإشعارات",
    "Connexion WhatsApp": "حالة الربط بواتساب",
    "Sans numéro privé, les alertes vont au WhatsApp public. Utilisez un destinataire distinct du numéro expéditeur Meta.": "إذا تركتم الرقم الخاص فارغًا، ستصل الإشعارات إلى رقم واتساب العام. يجب أن يختلف رقم الاستقبال عن رقم الإرسال في Meta.",
    "notify whatsapp": "إشعارات واتساب",
    "confirm parents": "تأكيد أولياء الأمور",
    "name": "الاسم",
    "message": "الرسالة",
    "country": "البلد",
    "Pays": "البلد",
    "timezone": "المنطقة الزمنية",
    "language": "اللغة",
    "reference": "المرجع",
    "parent": "ولي الأمر",
    "days": "الأيام",
    "hours": "الساعات",
    "schedule notes": "ملاحظات المواعيد",
    "consent at": "تاريخ الموافقة",
    "status": "الحالة",
    "notes": "ملاحظات",
    "birth": "تاريخ الميلاد",
    "student": "الطفل",
    "request": "طلب التسجيل",
    "gender": "الجنس",
    "information": "معلومات",
    "enrollment": "التسجيل",
    "level": "المستوى",
    "experience": "الخبرة",
    "goals": "الأهداف",
    "Identité et e-mail du parent vérifiés": "تم التحقق من هوية ولي الأمر وبريده الإلكتروني",
    "teacher": "الأستاذ",
    "Début UTC": "البداية UTC",
    "Fin UTC": "النهاية UTC",
    "meet": "رابط Google Meet",
    "trial": "الحصة التجريبية",
    "start": "البداية",
    "end": "النهاية",
    "contact": "رسالة",
    "channel": "قناة التواصل",
    "state": "الحالة",
    "read": "مقروء",
    "category": "الفئة",
    "Déroulement des cours": "طريقة الدراسة",
    "Enseignants et langues": "الأساتذة واللغات",
    "Horaires": "المواعيد",
    "Tarifs et formules": "الأسعار والعروض",
    "Essai et inscription": "التجربة والتسجيل",
    "Paiement": "الدفع",
    "Absences": "الغياب",
    "Suivi": "المتابعة",
    "Diplômes": "الشهادات",
    "Expérience": "الخبرة",
    "Langues": "اللغات",
    "Spécialité": "التخصص",
}

NAMES = {
    "admission": ("تلميذ رسمي", "التلاميذ الرسميون"),
    "lessonslot": ("حصة مؤكدة", "الحصص المؤكدة"),
    "candidate": ("طلب ترشيح", "طلبات الترشيح"),
    "program": ("مادة دراسية", "المواد الدراسية"),
    "level": ("مستوى", "المستويات"),
    "content": ("محتوى", "محتوى الموقع"),
    "faq": ("سؤال", "الأسئلة الشائعة"),
    "teacher": ("أستاذ", "الأساتذة"),
    "settings": ("إعداد", "الإعدادات"),
    "parent": ("ولي أمر", "أولياء الأمور"),
    "student": ("طفل", "الأطفال"),
    "contact": ("رسالة", "الشكايات والملاحظات"),
    "registration": ("طلب تسجيل", "طلبات التسجيل"),
    "enrollment": ("مسار", "المسارات الدراسية"),
    "choice": ("مادة مختارة", "المواد المختارة"),
    "trial": ("حصة تجريبية", "الحصص التجريبية"),
    "history": ("تغيير", "سجل التغييرات"),
    "notification": ("إشعار", "الإشعارات"),
    "credential": ("بيان", "بيانات الأستاذ"),
}


def bilingual(fr, ar):
    return ar if get_language() == "ar" else fr


def localize_models(app):
    # Lazy labels are evaluated in the current request, never frozen to a user's locale.
    local_name = lazy(bilingual, str)
    for model in app.get_models():
        meta = model._meta
        if meta.model_name not in NAMES:
            continue
        singular, plural = NAMES[meta.model_name]
        meta.verbose_name = local_name(str(meta.verbose_name), singular)
        meta.verbose_name_plural = local_name(str(meta.verbose_name_plural), plural)
        for field in (*meta.fields, *meta.many_to_many):
            if field.verbose_name in AR:
                field.verbose_name = translated(field.verbose_name)
            if field.choices:
                field.choices = [
                    (key, translated(value) if value in AR else value)
                    for key, value in field.choices
                ]
