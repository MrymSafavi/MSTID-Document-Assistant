import pandas as pd
import json
import re
import asyncio
import ast
import random
from pathlib import Path
from datetime import datetime
import time
import copy

# ----------------------- تنظیمات اولیه ------------------------------
DATA_DIR = Path(r"/root/safavi/Crawling/data/crawled_data")
documents_dir = Path(r"/root/safavi/Crawling/data/crawled_download_docs")

# ------------ مسیر فایل کلمات معتبر فارسی برای کیفیت سنجی
VALID_WORDS_PATH = r"/root/safavi/Crawling/valid_words.txt"

# ستون‌هایی که فایل دارند
FILE_COLUMNS = ['مستندات', 'پیوست‌ها']

# ستون‌های اصلی نگهداری می‌شوند تا بدون تغییر باقی بمانند
OCR_TEMP_COLUMNS = {
    'مستندات': '_ocr_temp_مستندات',
    'پیوست‌ها': '_ocr_temp_پیوست‌ها'
}

# نگاشت ستون اصلی به ستون نهایی متن
FINAL_TEXT_COLUMNS = {
    'مستندات': 'متن_مستندات',
    'پیوست‌ها': 'متن_پیوست‌ها'
}

# ------------------------- بارگذاری کلمات معتبر --------------------
def load_valid_words(path: str) -> set:
    
    """
    فایل حاوی کلمات معتبر فارسی برای بررسی درست بودن فرایند OCR
    فایل بارگذاری می‌شود و در صورت نبود فایل خروجی خالی خواهد بود
    """

    try:
        with open(path, encoding='utf-8') as f:
            words = {line.strip() for line in f if line.strip()}
        print(f"{len(words): }کلمه معتبر فارسی بارگذاری شده است")
        return words
    except Exception as e:
        print(f"فایل valid_words پیدا نشد: {e}")
        return set()

# ------------------------ بررسی کیفیت متن تبدیل شده ---------------
def _clean_text(text: str) -> str:
    
    """ پاکسازی متن markdown از تگ‌های اضافی """

    if not isinstance(text, str):
        return ""
    text = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    text = re.sub(r"^#+\s.*", "", text, flags=re.MULTILINE)
    text = re.sub(r"\[.*?\]\(.*?\)", "", text)
    # text = re.sub(r"\s+", " ", text)   # حذف همه \n و فاصله‌های اضافی
    return text.strip()

def _tokenize(text) -> list:

    """ تبدیل متن به لیست کلمات """

    if not text:
        return []
    text = text.replace("\u200c", " ")
    text = re.sub(r"\s+", " ", text)
    return [w for w in text.split(" ") if w.strip()]

# با 50 تا پنجره به طول 20 و 30 پنجره به طور 100 تست شده است
# در نهایت 100 پنجره 20 تایی بهترین انتخاب بوده است
def _random_windows(words: list, window_size: int = 100, num_windows: int = 20) -> list:

    """
    انتخاب پنجره‌های تصادفی از کلمات برای بررسی نمونه گیری
    در این بررسی header و footer متن را skip کرده و فقط از 30 تا 60 درصد میانی متن بررسی می‌شوند
    """

    total = len(words)
    if total < window_size or num_windows <= 0:
        # return [words] * num_windows
        return []
    
    # starts = random.sample(range(total - window_size), min(num_windows, total - window_size))
    # start_limit = int(total * 0.20) or 0.30
    # end_limit = int(total * 0.80) or 0.60

    start_limit = int(total * 0.10)
    end_limit = int(total * 0.90)

    max_start_index = end_limit - window_size
    if max_start_index < start_limit:
        if total - window_size < 0:
            # return [words] * num_windows
            return[]
        starts = random.sample(range(total - window_size), min(num_windows, total - window_size))
    else:
        starts = random.sample(
                range(start_limit, max_start_index + 1), 
                min(num_windows, max_start_index - start_limit + 1))

    windows = [words[s:s+window_size] for s in starts]

    # print windows 
    for i , window in enumerate(windows):
        print(f"پنجره {i+1}: {window}")

    return windows

def _has_garbage(w: str) -> bool:

    """ تشخیص کلمات garbage شامل بررسی کلمات عربی تنها و یا تکرار بیش از حد یک حرف """
    
    if len(w) == 1 and w in 'ًٍَُِّْ':
        return True
    if re.search(r'(.)\1{3,}', w):
        return True
    return False

def _analyze_window(window: list, valid_words: set) -> dict:

    """ آنالیز یک پنجره و برگرداندن معیارهای کیفی """

    total = len(window)
    if total == 0:
        return {"valid_ratio": 0, "single_letter_ratio": 0, "avg_word_length": 0,
                 "persian_ratio": 0, "garbage_ratio": 1.0}

    garbage_ratio = sum(_has_garbage(w) for w in window) / total
    valid_ratio = sum(1 for w in window if w in valid_words) / total
    single_ratio = sum(1 for w in window if len(w) == 1) / total
    avg_len = sum(len(w) for w in window) / total
    total_chars = sum(len(w) for w in window)
    persian_ratio = (
        sum(1 for w in window for ch in w if '\u0600' <= ch <= '\u06FF') /total_chars if total_chars else 0
    )

    return {
        "valid_ratio": round(valid_ratio, 3),
        "single_letter_ratio": round(single_ratio, 3),
        "avg_word_length": round(avg_len, 2),
        "persian_ratio": round(persian_ratio, 3),
        "garbage_ratio": round(garbage_ratio, 3)
    }

def _window_score(metrics):

    """ بررسی کیفیت متن تبدیل شده """
    score = 0

    garbage_ratio = metrics["garbage_ratio"]
    single_letter_ratio = metrics["single_letter_ratio"]
    valid_ratio = metrics['valid_ratio']
    avg_word_length = metrics['avg_word_length']
    persian_ratio = metrics['persian_ratio']

    if garbage_ratio > 0.15:
        score += 2
    if single_letter_ratio > 0.20:
        score += 1
    if valid_ratio < 0.25:
        score += 1
    if avg_word_length < 3:
        score += 1
    if persian_ratio < 0.65:
        score += 2
    
    return score

    # return (metrics["garbage_ratio"] > 0.15 or
    #         metrics["single_letter_ratio"] > 0.20 or
    #         metrics["valid_ratio"] < 0.25 or
    #         metrics["avg_word_length"] < 4 or
    #         metrics["persian_ratio"] < 0.78 
    #         # metrics["single_letter_ratio"] > 0.30 or
    #         # metrics["valid_ratio"] < 0.48 or
    #         # metrics["avg_word_length"] < 3.1 or
    #         # metrics["repeated_words_ratio"] > 0.15 or
    #         # metrics["non_persian_chars_ratio"] > 0.05
    #         )

def _is_bad_window(metrics):
    return _window_score(metrics) >= 3

def validate_ocr_quality_text(text: str, valid_words: set, filename: str = "") -> dict:
    
    """
    کیفیت متن OCR شده رو بررسی میکنه. 
    خروجی:
        {
            'سالم': True/False,
            'مشکلات': list[str],
            'جزئیات': dict  (معیارهای آماری)
        }
    """
    issues = []
    details = {}
    window_scores = []
 
    # بررسی متن خالی یا خیلی کوتاه
    cleaned = _clean_text(text)
    if len(cleaned) < 120:
        issues.append(f'متن خیلی کوتاه ({len(cleaned)} کاراکتر)')
        return {'سالم': False, 'مشکلات': issues, 'جزئیات': details}
 
    # کلمه‌سازی و فیلتر فارسی
    words = _tokenize(cleaned)
    persian_words = [w for w in words if any('\u0600' <= ch <= '\u06FF' for ch in w)]
 
    if len(persian_words) < 40:
        issues.append(f'تعداد کلمات فارسی کم ({len(persian_words)} کلمه)')
        return {'سالم': False, 'مشکلات': issues, 'جزئیات': details}
 
    # بررسی با پنجره‌های تصادفی
    windows = _random_windows(persian_words, window_size=100, num_windows=20)
    total_windows = len(windows)
    
    for w in windows:
        metrics = _analyze_window(w, valid_words)
        score = _window_score(metrics)
        window_scores.append(score)

    if total_windows == 0:
        # متن خیلی کوتاه بود که پنجره نگرفت — ولی بالای 120 کاراکتر بود
        # چک ساده درصد فارسی انجام میدیم
        total_chars = sum(len(w) for w in words)
        persian_chars = sum(1 for w in words for ch in w if '\u0600' <= ch <= '\u06FF')
        ratio = persian_chars / total_chars if total_chars else 0
        if ratio < 0.20:
            issues.append(f'درصد فارسی پایین ({ratio:.0%})')
            return {'سالم': False, 'مشکلات': issues, 'جزئیات': {'persian_ratio': ratio}}
        return {'سالم': True, 'مشکلات': [], 'جزئیات': {'persian_ratio': ratio,
                                                        'note': 'متن کوتاه، پنجره‌بندی انجام نشد'}}
 
    bad_windows = [w for w in windows if _is_bad_window(_analyze_window(w, valid_words))]
    bad_count = len(bad_windows)
    bad_ratio = bad_count / total_windows
 
    all_metrics = [_analyze_window(w, valid_words) for w in windows]

    details = {
        'تعداد_پنجره': total_windows,
        'پنجره_بد': bad_count,
        'درصد_بد': round(bad_ratio, 3),
        'کلمات_فارسی': len(persian_words),
        'میانگین امتیاز': round(sum(window_scores) / len(window_scores), 2),
        'بیشترین امتیاز': max(window_scores),

        'avg_valid_ratio':
            round(sum(m['valid_ratio'] for m in all_metrics) / len(all_metrics), 3),

        'avg_persian_ratio':
            round(sum(m['persian_ratio'] for m in all_metrics) / len(all_metrics), 3),

        'avg_garbage_ratio':
            round(sum(m['garbage_ratio'] for m in all_metrics) / len(all_metrics), 3),
    }
 
    print(f"کیفیت‌سنجی '{filename}': {bad_count}/{total_windows} پنجره بد ({bad_ratio:.0%})")
 
    # اگه بیش از 30% پنجره‌ها بد بودن → متن مشکل داره
    if bad_ratio > 0.30:
        issues.append(f'کیفیت پایین OCR: {bad_ratio:.0%} پنجره‌های بد')
        return {'سالم': False, 'مشکلات': issues, 'جزئیات': details}
 
    return {'سالم': True, 'مشکلات': [], 'جزئیات': details}
 
# ================================ مرحله 2: خواندن فایل و انتخاب بهترین فایل دانلود شده برای تبدیل ===========

# ------------------------- خواندن آخرین فایل ذخیره شده ------------
def load_existing_thesis_df(df_dir):
    
    """
    بررسی و خواندن آخرین فایل ذخیره شده در قسمت پایان نامه‌ها
   
    Args: Path -- مسیر پوشه‌ای که فایل‌ها در آن ذخیره شده است
    Returns: dataframe یا اگر دیتافریم وجود نداشت None
    """

    thesis_files = list(df_dir.glob("*full_thesis_data.csv"))

    if not thesis_files:
        print("مجموعه داده‌ای برای بررسی وجود ندارد.")
        return None
    
    latest_file = max(thesis_files, key = lambda f: f.name)
    print(latest_file)
    thesis_df = pd.read_csv(latest_file)

    return thesis_df, latest_file

# ------------------------- انتخاب بهترین فایل از بین فایل‌های دانلود شده برای OCR ------------
def get_base_name(filename: str) -> str:

    """  نام فایل پایه بدون شماره نسخه و پسوند """

    stem = Path(filename).stem.strip().lower()

    # حذف علائم انتهایی
    stem = re.sub(r'[,\-_.،\s]+$', '', stem)

    # حذف نسخه‌ها
    base = re.sub(
        r'[\s-_]*(v?\d+|final|copy|نسخه\s*\d*)$',
        '', stem, 
        flags = re.IGNORECASE
    ).strip()

    return base

# -------------------------
def select_best_file_for_ocr(files: list) -> list:
    """
    از لیست فایل‌های یک ردیف، بهترین فایل برای OCR رو انتخاب میکنه.
    
    اگه ماژول Filter_downloaded_files_to_convert در دسترس بود، از اون استفاده کن.
    این تابع fallback است برای وقتی که ماژول import نمیشه.
 
    قانون ۱: اگه همون اسم هم docx داشت هم pdf → فقط docx
    قانون ۲: اگه چند فایل با اسم مشابه (شماره‌دار) بود → فقط آخرین
    """

    try:
        from Filter_downloaded_files_to_convert import filter_files_for_conversion
        
        # تبدیل فرمت: filter_files_for_conversion انتظار لیستی با کلید 'نام فایل' و 'مسیر' داره
        
        result = filter_files_for_conversion(downloaded_files_list=files, tracking_code="ocr_select")
        print(f" انتخاب فایل از Filter_downloaded_files_to_convert: {len(result)} فایل")
        return result
    except ImportError:
        print("  ماژول Filter_downloaded_files_to_convert پیدا نشد، از منطق داخلی استفاده میشه")
    except Exception as e:
        print(f" خطا در filter_files_for_conversion: {e}، از منطق داخلی استفاده میشه")
 
    if not files:
        return []
 
    groups = {}
    for f in files:
        filename = f.get('نام فایل', '')
        base = get_base_name(filename)
        if base not in groups:
            groups[base] = []
        groups[base].append(f)
 
    selected = []
    for base_name, group in groups.items():
        print(f"  گروه '{base_name}': {len(group)} فایل")
 
        if len(group) == 1:
            selected.append(group[0])
            continue
 
        docx_files = [f for f in group if Path(f.get('نام فایل', '')).suffix.lower() == '.docx']
        if docx_files:
            best = sorted(docx_files, key=lambda f: f.get('نام فایل', ''))[-1]
            skipped = [f['نام فایل'] for f in group if f is not best]
            selected.append(best)
            print(f" docx انتخاب شد: {best['نام فایل']}")
            print(f" رد شد (تکراری/pdf همنام): {skipped}")
            continue
 
        pdf_files = [f for f in group if Path(f.get('نام فایل', '')).suffix.lower() == '.pdf']
        if pdf_files:
            best = sorted(pdf_files, key=lambda f: f.get('نام فایل', ''))[-1]
            skipped = [f['نام فایل'] for f in group if f is not best]
            selected.append(best)
            print(f"آخرین pdf انتخاب شد: {best['نام فایل']}")
            if skipped:
                print(f"رد شد: {skipped}")
            continue
 
        best = sorted(group, key=lambda f: f.get('نام فایل', ''))[-1]
        selected.append(best)
        print(f"انتخاب شد:  {best['نام فایل']}")
 
    return selected

# --------------------------------- مرحله 3: یک فایل OCR ---------------------------
async def process_single_file(file_path: str, skip_scanned: bool = True) -> dict:

    """
    یک فایل رو OCR میکنه و نتیجه خام رو برمیگردونه (بدون کیفیت‌ سنجی).
    کیفیت‌سنجی در مرحله بعد انجام میشه.
 
    خروجی:
        {
            'وضعیت': 'موفق' | 'اسکن_شده' | 'متن_خالی' | 'فایل_پیدا_نشد' | 'خطا: ...',
            'متن': str,
            'طول': int
        }
    """
    from check_attachments_files import convert_doc2text

    path = Path(file_path)
    if not path.exists():
        print(f"فایل پیدا نشد: {file_path}")
        return {'طول':'0', 'متن':'', 'وضعیت': 'فایل پیدا نشد'}
    
    try:
        print(f"OCR: {path.name}")
        doc_text = await convert_doc2text(path, skip_scanned=skip_scanned)

        if doc_text == "[Scanned_PDF_Skipped]":
            print(f" فایل اسکن شده است: {path.name}")
            return {'طول': '0', 'متن': '', 'وضعیت': 'اسکن_شده'}
        
        elif doc_text and len(doc_text) > 50:
            print(f"  OCR موفق: {len(doc_text):,} کاراکتر")
            return {'وضعیت': 'موفق_خام', 'متن': doc_text, 'طول': len(doc_text)}
            
            # وضعیت 'موفق_خام' یعنی OCR شد ولی هنوز کیفیت‌سنجی نشده
            # بعد از validate_ocr_quality_text وضعیت به 'موفق' یا 'کیفیت_پایین' تغییر میکنه
 
        else:
            print(f" متن خالی یا خیلی کوتاه: {path.name}")
            return {'وضعیت': 'متن_خالی', 'متن': '', 'طول': 0}
 
    except Exception as e:
        print(f" خطا در OCR: {e}")
        return {'وضعیت': f'خطا: {str(e)}', 'متن': '', 'طول': 0}
 

 # ==================== مرحله ۳: کیفیت‌سنجی ترکیبی ====================
 
def check_and_finalize_ocr(file_info: dict, ocr_result: dict, valid_words: set) -> dict:
    """
    نتیجه OCR رو کیفیت‌سنجی میکنه و فیلدهای file_info رو آپدیت میکنه.
    
    این تابع validate_ocr_result قبلی رو جایگزین میکنه — الان علاوه بر چک‌های ساده،
    از آنالیز پنجره‌ای (کد چهارم) هم استفاده میکنه.
 
    خروجی:
        همون file_info آپدیت‌شده + لیست مشکلات
    """
    filename = file_info.get('نام فایل', '')
    issues = []
 
    ocr_status = ocr_result['وضعیت']
 
    # --- حالت‌هایی که اصلاً متن نداریم ---
    if ocr_status == 'فایل_پیدا_نشد':
        issues.append('فایل پیدا نشد')
        file_info['وضعیت_ocr'] = 'فایل_پیدا_نشد'
        file_info['متن فایل'] = ''
        file_info['طول متن'] = 0
 
    elif ocr_status == 'اسکن_شده':
        issues.append('فایل اسکن است — نیاز به OCR پیشرفته')
        file_info['وضعیت_ocr'] = 'اسکن_شده'
        file_info['متن فایل'] = 'فایل اسکن شده است.'
        file_info['طول متن'] = 0
 
    elif ocr_status == 'متن_خالی':
        issues.append('متن استخراج نشد یا خیلی کوتاه است')
        file_info['وضعیت_ocr'] = 'متن_خالی'
        file_info['متن فایل'] = 'فایل درست تبدیل نشده است.'
        file_info['طول متن'] = 0
 
    elif ocr_status.startswith('خطا'):
        issues.append(ocr_status)
        file_info['وضعیت_ocr'] = ocr_status
        file_info['متن فایل'] = 'فایل درست تبدیل نشده است.'
        file_info['طول متن'] = 0
 
    elif ocr_status == 'موفق_خام':
        # --- متن داریم: کیفیت‌سنجی پیشرفته با آنالیز پنجره‌ای ---
        raw_text = ocr_result['متن']
        quality = validate_ocr_quality_text(raw_text, valid_words, filename=filename)
 
        if quality['سالم']:
            # متن خوبه — ذخیره میکنیم
            cleaned_text = _clean_text(raw_text)
            file_info['وضعیت_ocr'] = 'موفق'
            file_info['متن فایل'] = cleaned_text
            file_info['طول متن'] = len(cleaned_text)
            file_info['جزئیات_کیفیت'] = json.dumps(quality['جزئیات'], ensure_ascii=False)
            print(f"   کیفیت تایید شد: {filename}")
        else:
            # متن OCR شد ولی کیفیتش پایینه
            issues.extend(quality['مشکلات'])
            file_info['وضعیت_ocr'] = 'کیفیت_پایین'
            file_info['متن فایل'] = 'فایل درست تبدیل نشده است.'
            file_info['طول متن'] = 0
            file_info['جزئیات_کیفیت'] = json.dumps(quality['جزئیات'], ensure_ascii=False)
            print(f" کیفیت پایین: {filename} — {' | '.join(quality['مشکلات'])}")
 
    file_info['مشکلات_ocr'] = ' | '.join(issues) if issues else ''
    file_info['تاریخ_ocr'] = datetime.today().strftime('%Y-%m-%d %H:%M')
 
    return file_info, issues
 
# ==================== مرحله ۴: اجرای OCR روی کل CSV ====================
 
async def run_ocr_on_csv(csv_path: Path, valid_words: set) -> Path:
    """
    فایل CSV رو میخونه، فایل‌های مناسب رو انتخاب میکنه،
    OCR میکنه، کیفیت رو چک میکنه و CSV رو آپدیت میکنه.
 
    تغییر نسبت به قبل:
        - valid_words به عنوان پارامتر میگیره (یه‌بار بارگذاری)
        - کیفیت‌سنجی پیشرفته جایگزین validate_ocr_result ساده شده
        - وضعیت 'کیفیت_پایین' اضافه شده (قبلاً نبود)
 
    """
    print(f"\n{'='*70}")
    print(f"شروع پردازش OCR")
    print(f"فایل: {csv_path.name}")
    print(f"{'='*70}")
 
    df = pd.read_csv(csv_path)
    print(f"تعداد کل ردیف‌ها: {len(df)}")
 
    for col in FILE_COLUMNS:
        temp_col = OCR_TEMP_COLUMNS[col]
        if temp_col not in df.columns:
            df[temp_col] = "[]"

    total_selected = 0
    total_ocr_done = 0
    total_issues = 0
    total_quality_fail = 0   # تعداد فایلهایی که ocr شده ولی کیفیت مناسبی ندارند

    for i, row in df.iterrows():
        tracking_code = str(row.get('کد رهگیری', '')).strip()
        print(f"\n{'─'*70}")
        print(f"[{i+1}/{len(df)}] کد رهگیری: {tracking_code}")
 
        for col in FILE_COLUMNS:
            temp_col = OCR_TEMP_COLUMNS[col]
            raw = row.get(col, '[]')
 
            try:
                original_files = json.loads(raw) if isinstance(raw, str) and raw.strip() else []
            except Exception:
                # بعضی وقتا با ast.literal_eval هم میشه parse کرد
                try:
                    original_files = ast.literal_eval(raw) if isinstance(raw, str) else []
                except Exception:
                    original_files = []
 
            if not original_files:
                continue
 
            print(f"\n  ستون '{col}': {len(original_files)} فایل")
 
            # ---- مرحله ۱: انتخاب بهترین فایل ----
            # از select_best_file_for_ocr استفاده میکنیم که اول سعی میکنه
            # از Filter_downloaded_files_to_convert بگیره (جلوگیری از تداخل)
            files = copy.deepcopy(original_files)

            files_to_ocr = select_best_file_for_ocr(files)
            total_selected += len(files_to_ocr)
            print(f"  {len(files_to_ocr)} فایل برای OCR انتخاب شد")
 
            selected_names = {f.get('نام فایل') for f in files_to_ocr}
            raw_temp = row.get(temp_col, '[]')
            
            try:
                previous_ocr_files = json.loads(raw_temp) if isinstance(raw_temp, str) and raw_temp.strip() else []
            except Exception:
                previous_ocr_files = []
            previous_ocr_map = {f.get('نام فایل'): f for f in previous_ocr_files}

            changed = False
 
            for file_info in files:
                filename = file_info.get('نام فایل', '')
 
                # فایل‌هایی که انتخاب نشدن رو علامت بزن
                if filename not in selected_names:
                    file_info['وضعیت_ocr'] = 'انتخاب_نشده'
                    file_info['متن فایل'] = ''
                    file_info['طول متن'] = 0
                    changed = True
                    continue
 
                # اگه قبلاً موفق OCR شده و کیفیتش خوب بوده، رد کن
                prev = previous_ocr_map.get(filename)

                # if file_info.get('وضعیت_ocr') == 'موفق':
                if prev and prev.get('وضعیت_ocr') == 'موفق':
                    print(f"  قبلاً OCR موفق شده: {filename}")
                    file_info.update(prev)
                    continue
 
                file_path = file_info.get('مسیر', '')
                if not file_path:
                    file_info['وضعیت_ocr'] = 'مسیر_خالی'
                    changed = True
                    continue
 
                # ---- مرحله ۲: OCR خام ----
                ocr_result = await process_single_file(file_path)
                total_ocr_done += 1
 
                # ---- مرحله ۳: کیفیت‌سنجی ترکیبی ----
                # این مرحله OCR رو + آنالیز پنجره‌ای (کد چهارم) رو با هم انجام میده
                file_info, issues = check_and_finalize_ocr(file_info, ocr_result, valid_words)
                changed = True
 
                if issues:
                    total_issues += 1
                    if file_info.get('وضعیت_ocr') == 'کیفیت_پایین':
                        total_quality_fail += 1
                        print(f"     کیفیت پایین: {' | '.join(issues)}")
                    else:
                        print(f"     مشکل: {' | '.join(issues)}")
                else:
                    print(f"     OCR و کیفیت هر دو تایید شد")
 
            if changed:
                df.at[i, temp_col] = json.dumps(files, ensure_ascii=False)
 
    # ---- ذخیره CSV آپدیت‌شده ----
    output_path = csv_path.parent / csv_path.name.replace('.csv', '_ocr.csv')
    df.to_csv(output_path, index=False, encoding='utf-8-sig')
 
    print(f"\n{'='*70}")
    print(f" OCR تمام شد")
    print(f"  فایل‌های انتخاب‌شده:      {total_selected}")
    print(f"  OCR انجام شده:            {total_ocr_done}")
    print(f"  فایل‌های مشکل‌دار:         {total_issues}")
    print(f"  کیفیت پایین (OCR اما بد): {total_quality_fail}")
    print(f"  فایل ذخیره شد: {output_path}")
    print(f"{'='*70}")
 
    return output_path
 
# ==================== مرحله ۵: گزارش نهایی کیفیت ====================
 
def generate_summary_dataframe(csv_path: Path) -> pd.DataFrame:
    """
    اصلاح مشکل ۲: دیتافریم خلاصه‌ای میسازه که فقط ردیف‌های موفق رو داره.
 
    ساختار خروجی:
        کد رهگیری | متن پیوست‌ها | متن مستندات
 
    هر سلول متن به این فرمت است:
        [
            {
                'نام فایل': '...',
                'مسیر': '...',
                'تاریخ': '...',
                'متن فایل': '...'
            },
            ...
        ]
 
    یعنی فقط فایل‌هایی که وضعیت_ocr == 'موفق' دارن وارد این دیتافریم میشن.
    """
    df = pd.read_csv(csv_path)
 
    # ستون‌های خروجی
    col_attach = 'متن پیوست‌ها'
    col_docs = 'متن مستندات'
 
    rows = []
 
    for _, row in df.iterrows():
        tracking_code = str(row.get('کد رهگیری', '')).strip()
 
        row_result = {
            'کد رهگیری': tracking_code,
            col_attach: [],   # لیست دیکشنری‌های فایل موفق
            col_docs: []
        }
 
        col_map = {
            'پیوست‌ها': col_attach,
            'مستندات': col_docs
        }
 
        has_any_success = False
 
        for col, output_col in col_map.items():
            temp_col = OCR_TEMP_COLUMNS[col]
            raw = row.get(temp_col, '[]')
            try:
                files = json.loads(raw)
            except Exception:
                try:
                    files = ast.literal_eval(raw) if isinstance(raw, str) else []
                except Exception:
                    files = []
 
            for f in files:
                # فقط فایل‌هایی که موفق OCR شدن
                if f.get('وضعیت_ocr') != 'موفق':
                    continue
 
                # ساختار خواسته شده: نام فایل + مسیر + تاریخ + متن فایل
                entry = {
                    'نام فایل': f.get('نام فایل', ''),
                    'مسیر': f.get('مسیر', ''),
                    'تاریخ': f.get('تاریخ', ''),
                    'متن فایل': f.get('متن فایل', '')
                }
                row_result[output_col].append(entry)
                has_any_success = True
 
        # فقط ردیف‌هایی که حداقل یه فایل موفق دارن رو اضافه کن
        if has_any_success:
            # تبدیل لیست‌ها به JSON string برای ذخیره در CSV
            row_result[col_attach] = json.dumps(row_result[col_attach], ensure_ascii=False)
            row_result[col_docs] = json.dumps(row_result[col_docs], ensure_ascii=False)
            rows.append(row_result)
 
    if not rows:
        print("هیچ فایل موفقی پیدا نشد.")
        return pd.DataFrame()
 
    summary_df = pd.DataFrame(rows, columns=['کد رهگیری', col_attach, col_docs])
 
    # ذخیره
    summary_path = csv_path.parent / csv_path.name.replace('.csv', '_summary.csv')
    summary_df.to_csv(summary_path, index=False, encoding='utf-8-sig')
 
    print(f"\n{'='*70}")
    print(f"دیتافریم خلاصه ساخته شد")
    print(f"  تعداد ردیف‌های موفق: {len(summary_df)}")
    print(f"  فایل ذخیره شد: {summary_path}")
    print(f"{'='*70}")
 
    return summary_df
 

def generate_quality_report(csv_path: Path) -> pd.DataFrame:
    """
    یه گزارش کامل از وضعیت OCR همه فایل‌ها میسازه.
 
    وضعیت‌های ممکن الان:
        موفق          — OCR شد و کیفیت تایید شد
        کیفیت_پایین   — OCR شد ولی کیفیت پایین بود (جدید)
        اسکن_شده      — PDF اسکن‌شده بود
        متن_خالی      — متن استخراج نشد
        فایل_پیدا_نشد — فایل روی دیسک نیست
        انتخاب_نشده   — فایل تکراری بود، انتخاب نشد
        خطا: ...      — خطای پردازش
    """
    df = pd.read_csv(csv_path)
    report_rows = []
 
    for _, row in df.iterrows():
        tracking_code = str(row.get('کد رهگیری', '')).strip()
 
        for col in FILE_COLUMNS:
            temp_col = OCR_TEMP_COLUMNS[col]
            try:
                raw = row.get(temp_col, '[]')
                try:
                    files = json.loads(raw)
                except Exception:
                    files = ast.literal_eval(raw) if isinstance(raw, str) else []
            except Exception:
                continue
 
            for f in files:
                report_rows.append({
                    'کد_رهگیری': tracking_code,
                    'ستون': col,
                    'نام_فایل': f.get('نام فایل', ''),
                    'وضعیت_ocr': f.get('وضعیت_ocr', 'ocr_نشده'),
                    'طول_متن': f.get('طول متن', 0),
                    'تاریخ_ocr': f.get('تاریخ_ocr', ''),
                    'مشکلات': f.get('مشکلات_ocr', ''),
                    'جزئیات_کیفیت': f.get('جزئیات_کیفیت', '')
                })
 
    if not report_rows:
        print("هیچ فایلی برای گزارش وجود ندارد.")
        return pd.DataFrame()
 
    report_df = pd.DataFrame(report_rows)
 
    print(f"\n{'='*70}")
    print("گزارش کیفیت OCR")
    print(f"{'='*70}")
    print("\nتوزیع وضعیت‌ها:")
    print(report_df['وضعیت_ocr'].value_counts().to_string())
 
    successful = report_df[report_df['وضعیت_ocr'] == 'موفق']['طول_متن']
    if not successful.empty:
        print(f"\nمیانگین طول متن (فایل‌های موفق): {successful.mean():.0f} کاراکتر")
 
    print(f"فایل‌های مشکل‌دار: {(report_df['مشکلات'] != '').sum()}")
 
    # وضعیت‌هایی که نیاز به retry دارن
    # 'کیفیت_پایین' هم اضافه شده — اگه بخوای retry کنی اینجا باهاشون کار میکنی
    retry_statuses = ['فایل_پیدا_نشد', 'متن_خالی', 'اسکن_شده', 'کیفیت_پایین']
    retry_df = report_df[report_df['وضعیت_ocr'].isin(retry_statuses)]
 
    report_path = csv_path.parent / "ocr_quality_report.csv"
    report_df.to_csv(report_path, index=False, encoding='utf-8-sig')
    print(f"\nگزارش ذخیره شد: {report_path}")
 
    if not retry_df.empty:
        retry_path = csv_path.parent / "ocr_needs_retry.csv"
        retry_df.to_csv(retry_path, index=False, encoding='utf-8-sig')
        print(f"فایل‌های نیاز به retry: {retry_path} ({len(retry_df)} فایل)")
 
        # نمایش تفکیک retry بر اساس نوع مشکل
        print("\nتفکیک فایل‌های نیاز به retry:")
        print(retry_df['وضعیت_ocr'].value_counts().to_string())
 
    return report_df
 
def build_text_column(files: list) -> str:
    
    """ تبدیل لیست فایل‌ها به فرمت نهایی ستون متن پیوست‌ها/ متن مستندات """

    results = []
    for f in files:
        status = f.get("وضعیت_ocr", "")

        if status == "موفق":
            text_value = f.get("متن فایل", "")
        
        else:
            text_value = f"[{status}]"
        
        results.append({
            "نام فایل": f.get("نام فایل", ""),
            "مسیر": f.get("مسیر", ""),
            "تاریخ": f.get("تاریخ", ""),
            "وضعیت_ocr": status,
            "متن فایل": text_value
        })
    
    return json.dumps(results, ensure_ascii=False)
 
def update_thesis_dataframe(csv_path: Path) -> pd.DataFrame:

    df = pd.read_csv(csv_path)

    for col in FILE_COLUMNS:
        temp_col = OCR_TEMP_COLUMNS[col]
        final_col = FINAL_TEXT_COLUMNS[col]

        if temp_col not in df.columns:
            df[final_col] = ""
            continue

        df[final_col] = ""

        for idx, row in df.iterrows():

            # پیوست‌ها Attachments
            raw_temp = row.get(temp_col, "[]")

            try:
                # attach_files = json.loads(raw_attach)
                ocr_files = json.loads(raw_temp)
            except Exception:
                try:
                    # attach_files = ast.literal_eval(raw_attach)
                    ocr_files = ast.literal_eval(raw_temp) if isinstance(raw_temp, str) else []
                except Exception:
                    # attach_files = []
                    ocr_files = []
        
            # df.at[idx, "متن پیوست‌ها"] = build_text_column(attach_files)
            df.at[idx, final_col] = build_text_column(ocr_files)

    # مستندات Docs
    # raw_docs = row.get("مستندات", "[]")
    temp_cols_to_drop = [c for c in OCR_TEMP_COLUMNS.values() if c in df.columns]
    df = df.drop(columns=temp_cols_to_drop)

    #     try:
    #         doc_files = json.loads(raw_docs)
    #     except:
    #         try:
    #             doc_files = ast.literal_eval(raw_docs)
    #         except:
    #             doc_files = []
        
    #     df.at[idx, 'متن مستندات'] = build_text_column(doc_files)
    
    # temp_cols_to_drop = [c for c in OCR_TEMP_COLUMNS.values() if c in df.columns]
    # df = df.drop(columns=temp_cols_to_drop)

    output_path = csv_path.parent / csv_path.name.replace(
        ".csv",
        "_final_processing.csv"
    )

    df.to_csv(
        output_path, 
        index = False,
        encoding="utf-8-sig"
    )

    print(f"فایل نهایی ذخیره شد... ")
    print(output_path)
    print(f"ستون‌های مستندات و پیوست‌ها بدون تغییر باقی ماندند")
    print(f"دو ستون متن مستندات و متن پیوست‌ها به ساختار فایل نهایی اضافه شدند")

    return df

# ====================================== تابع اصلی =====================================

async def ocr_and_text_processing(status, source_csv):
    """Run OCR only on the CSV returned by the current Thesis crawl.

    Returns the path to the final processed CSV after a verified save.
    Errors are recorded for OCR and propagated to Main.
    """
    # ================= FIX START: EXPLICIT THESIS INPUT AND OCR STATUS =================
    status.set_stage("ocr", message="شروع پردازش OCR")
    try:
        if source_csv is None:
            raise ValueError("مسیر فایل Thesis برای OCR ارسال نشده است.")

        source_csv = Path(source_csv)
        if not source_csv.is_file():
            raise FileNotFoundError(f"فایل ورودی OCR پیدا نشد: {source_csv}")
        if not source_csv.name.endswith("full_thesis_data.csv"):
            raise ValueError(f"نام فایل ورودی با خروجی Thesis مطابقت ندارد: {source_csv.name}")

        print(f"OCR and Processing step... Input: {source_csv.name}")
        valid_words = load_valid_words(VALID_WORDS_PATH)

        # Keep the existing OCR, quality reporting and postprocessing pipeline.
        output_csv = await run_ocr_on_csv(source_csv, valid_words)
        output_csv = Path(output_csv)
        if not output_csv.is_file():
            raise FileNotFoundError(f"فایل میانی OCR ذخیره نشده است: {output_csv}")

        report_df = generate_quality_report(output_csv)
        generate_summary_dataframe(output_csv)
        update_thesis_dataframe(output_csv)

        # update_thesis_dataframe writes this path but currently returns a DataFrame.
        final_ocr_path = output_csv.parent / output_csv.name.replace(
            ".csv", "_final_processing.csv"
        )
        if not final_ocr_path.is_file():
            raise FileNotFoundError(f"فایل نهایی OCR ذخیره نشده است: {final_ocr_path}")

        if report_df is not None and not report_df.empty:
            
            status_column = "وضعیت_ocr"
            
            if status_column not in report_df.columns:
                raise KeyError(
                    f"ستون {status_column} در گزارش OCR وجود ندارد."
                    f"ستون های موجود: {list(report_df.columns)}"
                )
            
            ocr_states = (
                report_df[status_column]
                .fillna("نامشخص")
                .astype(str).str.strip()
            )
            
            successful_count = int(ocr_states.eq("موفق").sum())
            # Count unexpected/non-success statuses as non-success too.
            error_count = int((~ocr_states.eq("موفق")).sum())
        
        else:
            successful_count = 0
            error_count = 0

        # Record OCR output only after the final CSV has been saved.
        status.ocr_result(
            processed_count=successful_count,
            error_count=error_count,
            filename=final_ocr_path.name,
            success=(error_count == 0 and report_df is not None and not report_df.empty)
        )
        print(f"OCR final output saved: {final_ocr_path}")
        return final_ocr_path
    except Exception as e:
        status.stage_error(step="ocr", error=e, fatal=True)
        raise
    # ================= FIX END: EXPLICIT THESIS INPUT AND OCR STATUS =================
