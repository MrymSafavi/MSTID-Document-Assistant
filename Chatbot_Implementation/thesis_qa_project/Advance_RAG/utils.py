import re
import json
import ast

def parse_extra_data(x):
    try:
        return json.loads(x) 
    except:
        return ast.literal_eval(x) 
    
def preprocess_fa(text: str) -> str:
    replacements = {
        "ي": "ی", "ك": "ک", "ة": "ه",
        "أ": "ا", "إ": "ا", "ؤ": "و", "ئ": "ی",
    }
    for k, v in replacements.items():
        text = text.replace(k, v)

    text = text.replace("\u200c", " ")
    text = re.sub(r"\s+", " ", text)

    fa_to_en = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
    text = text.translate(fa_to_en)

    return text.strip()

def extract_no_metadata_field(extra_raw):
    try:
        data = ast.literal_eval(extra_raw)
        return data.get("semantic", "")
    except:
        return None
    
METADATA_FIELDS = {
    "نوع": "type",
    "کد رهگیری": "tracking_code",
    "نام دانشجو": "student_name",
    "نام خانوادگی دانشجو": "student_lastname",
    "استاد": "supervisor",
    "جایگاه": "position",
    "موقعیت": "status",
    "تاریخ تغییر موقعیت": "status_change_date",
    "تاریخ ارسال": "submit_date",
    "دانشگاه/ موسسه": "university",
    "مقطع پایان نامه": "degree",
    "کد سامانه قدیم": "old_system_code",
    "دارای تاییدیه": "approved",
    "مرکز هدف": "target_center",
    "ارسال کننده": "sender",
    "استاد راهنما اول": "advisor_1",
    "استاد راهنما دوم": "advisor_2",
    "استاد مشاور اول": "consultant_1",
    "استاد مشاور دوم": "consultant_2",
    'پست الکترونیک استاد راهنمای اول': "advisor_1_email",
    'پست الکترونیک استاد راهنمای دوم': "advisor_2_email",
    'پست الکترونیک استاد مشاور اول': "consultant_1_email",
    'پست الکترونیک استاد مشاور دوم': "consultant_2_email",
    "تخصص": "specialty",
    "تاریخ ثبت اولیه": "initial_register_date",
    "زمان مورد نیاز": "duration",
    "مرتبط با کدام محور تخصصی صنعت فولاد": "steel_axis",
    "شهر": "city",
    "استان": "province",
    "هزینه آزمایشگاهی دارد؟": "have_lab_price",
    "شماره": 'number',
    "دپارتمان": 'department',
    "تاریخ اعتبار": 'validity Date',
    "کارشناس": 'expert'
}

SEMANTIC_FIELDS = [
    "عنوان",
    "عنوان انگلیسی",
    "چکیده",
    'مستندات_ویرایش شده',
    "نوآوری طرح",
    "توضیحات",
    "جزییات صورتجلسات_پردازش شده",
    "عنوان انگلیسی",
    "پیوست‌ها_ویرایش شده",
    'جزئیات پاپ‌آپ',
    'پرسش',
    'پاسخ'
]