"""User-facing server message translations for the bilingual demo."""

DESIGN_ERRORS = {
    "Choose a different price that covers the costs and your work.": "اختر سعراً آخر يغطي التكاليف وأجر العمل.",
    "Enter the carrier and tracking reference from the shipment receipt.": "أدخل شركة الشحن ورقم التتبع من إيصال الشحنة.",
    "Check the delivery details and contact number.": "تحقّق من بيانات التوصيل ورقم التواصل.",
    "Resolve the fulfilment issue before continuing.": "يجب حل مشكلة التسليم قبل المتابعة.",
    "Too many attempts. Please try again in a few minutes.": "محاولات كثيرة. حاول مجدداً بعد بضع دقائق.",
    "Choose a textile design.": "اختر تصميماً للنسيج.",
    "Choose an available textile.": "اختر منتجاً نسيجياً متاحاً.",
    "This product version is unavailable.": "إصدار هذا المنتج غير متاح.",
    "Studio rules changed. Apply the current rules and try again.": "تغيّرت قواعد الاستوديو. طبّق القواعد الحالية ثم حاول مجدداً.",
    "Choose distinct yarns from the current palette.": "اختر ألوان خيوط مختلفة من لوحة الألوان الحالية.",
    "Enter a short name, initials or date.": "أدخل اسماً أو أحرفاً أولى أو تاريخاً قصيراً.",
    "Inscriptions are paused in the current rules.": "التخصيص بالحروف متوقف وفق القواعد الحالية.",
    "Use Arabic or Latin letters, digits, spaces and simple date separators.": "استخدم الحروف العربية أو اللاتينية والأرقام والمسافات وفواصل التاريخ البسيطة فقط.",
    "Choose an existing band for the lettering.": "اختر شريطاً موجوداً للكتابة.",
    "Shorten the inscription to fit the woven band.": "اختصر العبارة لتناسب الشريط المنسوج.",
    "Complete the previous design steps first.": "أكمل خطوات التصميم السابقة أولاً.",
    "Add lettering or choose to continue without it.": "أضف نصاً أو اختر المتابعة من دونه.",
    "Review all three design steps before requesting a commission.": "راجع خطوات التصميم الثلاث قبل إرسال طلب النسج.",
    "Choose a fulfilment route.": "اختر طريقة الاستلام أو التوصيل.",
    "Enter a capacity between 0 and 160 hours.": "أدخل سعة بين 0 و160 ساعة.",
    "Keep capacity at or above committed hours, or pause new offers.": "أبقِ السعة عند عدد الساعات الملتزم بها أو أعلى منه، أو أوقف العروض الجديدة مؤقتاً.",
    "Enter valid studio limits.": "أدخل حدوداً صالحة للاستوديو.",
    "Bands and repeats must be 1–8, and yarns 2–4.": "يجب أن يكون عدد الأشرطة والتكرارات بين 1 و8، وعدد ألوان الخيوط بين 2 و4.",
    "Keep at least one motif available.": "أبقِ زخرفة واحدة متاحة على الأقل.",
    "Enter a whole AED amount between 0 and 100,000.": "أدخل مبلغاً صحيحاً بالدرهم بين 0 و100,000.",
    "Enter a short reason of up to 300 characters.": "أدخل سبباً موجزاً لا يتجاوز 300 حرف.",
    "Confirm that the woven inscription proof was reviewed.": "أكّد مراجعة نموذج الحروف المنسوجة.",
    "The item price must cover the modeled maker payout, materials and packaging.": "يجب أن يغطي سعر القطعة أجر الحرفية والمواد والتغليف وفق تقديرات النموذج.",
    "Set delivery to zero for pickup.": "اجعل رسوم التوصيل صفراً عند الاستلام.",
    "Confirm the inspection before issuing provenance.": "أكّد الفحص قبل إصدار سجل المصدر.",
}

HTTP_ERRORS = {
    "Sign in to save designs and manage commissions.": "سجّل الدخول لحفظ التصاميم وإدارة الطلبات.",
    "A more recent draft is already saved.": "حُفظت مسودة أحدث بالفعل.",
    "This commission is not waiting for design changes.": "هذا الطلب لا ينتظر تعديلات على التصميم.",
    "A newer design revision exists. Reopen the saved design to continue.": "توجد نسخة أحدث من التصميم. أعد فتح التصميم المحفوظ للمتابعة.",
    "Use a valid commission submission key.": "استخدم مفتاحاً صالحاً لإرسال طلب التكليف.",
    "The commission is not awaiting this revision.": "هذا الطلب لا ينتظر هذه النسخة من التصميم.",
    "This action is unavailable at the current commission stage. Refresh to see its status.": "هذا الإجراء غير متاح في مرحلة الطلب الحالية. حدّث الصفحة للاطلاع على حالته.",
    "The offer changed or expired.": "تغيّر العرض أو انتهت صلاحيته.",
    "Confirm the current design, quote and commission terms.": "أكّد التصميم الحالي وعرض السعر وشروط الطلب.",
}

HTTP_STATUS = {
    400: ("طلب غير صالح", "تعذر معالجة الطلب. تحقق من البيانات ثم حاول مجدداً."),
    401: ("يلزم تسجيل الدخول", "سجّل الدخول للمتابعة."),
    403: ("غير مسموح", "ليست لديك صلاحية لتنفيذ هذا الإجراء."),
    404: ("الصفحة غير موجودة", "لم نعثر على الصفحة أو العنصر المطلوب."),
    405: ("طريقة الطلب غير مدعومة", "هذه الطريقة غير متاحة لهذا المسار."),
    409: ("تعارض في الحالة", "تغيرت الحالة. حدّث الصفحة ثم حاول مجدداً."),
    413: ("الطلب أكبر من المسموح", "تجاوز حجم الطلب الحد المسموح."),
    415: ("نوع المحتوى غير مدعوم", "نوع البيانات المرسلة غير مدعوم."),
    422: ("تعذر التحقق من الطلب", "تعذر التحقق من البيانات. راجع التفاصيل وحاول مجدداً."),
    429: ("طلبات كثيرة", "أرسل الطلبات بوتيرة أبطأ ثم حاول مجدداً."),
    500: ("حدث خطأ", "حدث خطأ غير متوقع. حاول مجدداً لاحقاً."),
    503: ("الخدمة غير متاحة مؤقتاً", "الخدمة غير متاحة حالياً. حاول مجدداً لاحقاً."),
}


def _dynamic_design_error(message):
    if message.startswith("Use 1 to ") and message.endswith(" bands."):
        maximum = message[len("Use 1 to "):-len(" bands.")]
        if maximum.isdigit():
            return f"استخدم من 1 إلى {maximum} أشرطة."
    if message.startswith("Band "):
        parts = message.split(" ", 2)
        if len(parts) == 3 and parts[1].isdigit():
            band, reason = parts[1], parts[2]
            translations = {
                "is invalid.": f"الشريط {band} غير صالح.",
                "uses an unavailable motif.": f"يستخدم الشريط {band} زخرفة غير متاحة.",
                "has too many repeats.": f"تجاوز الشريط {band} الحد المسموح للتكرار.",
                "needs a contrast yarn.": f"يحتاج الشريط {band} إلى خيط بلون متباين.",
                "cannot use that transformation.": f"لا يمكن تطبيق هذا التحويل على الشريط {band}.",
            }
            return translations.get(reason)
    return None


def translate_error(message, locale="en", status_code=None):
    """Translate known server errors; use a localized status fallback for unknown HTTP text."""
    message = str(message)
    if locale != "ar":
        return message
    translated = DESIGN_ERRORS.get(message) or HTTP_ERRORS.get(message) or _dynamic_design_error(message)
    if translated:
        return translated
    if status_code in HTTP_STATUS:
        return HTTP_STATUS[status_code][1]
    return "حدث خطأ في البيانات المدخلة. تحقق من التفاصيل وحاول مرة أخرى."


def translate_http_title(name, locale="en", status_code=None):
    if locale != "ar":
        return name
    if status_code in HTTP_STATUS:
        return HTTP_STATUS[status_code][0]
    return "حدث خطأ"
