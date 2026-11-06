import pandas as pd
import os
import glob
import re
import json
from pathlib import Path
import sys
import ast
import numpy as np

# تنظیم encoding برای ویندوز
if sys.platform.startswith('win'):
    import codecs
    sys.stdout = codecs.getwriter('utf-8')(sys.stdout.buffer, 'strict')
    sys.stderr = codecs.getwriter('utf-8')(sys.stderr.buffer, 'strict')

# ------------------- پیدا کردن آخرین فایل -------------------
def get_latest_file(directory):
    files = glob.glob(os.path.join(directory, "*.csv"))
    if not files:
        print("هیچ فایل CSV در پوشه پیدا نشد!")
        return None
    latest_file = max(files, key=os.path.getctime)
    print(f"آخرین فایل پیدا شد: {latest_file}")
    return latest_file

# ------------------- بارگذاری شهرها و استان‌ها -------------------
def load_iran_cities(json_path):
    with open(json_path, "r", encoding='utf-8') as f:
        data = json.load(f)
    
    cities = [city.replace('\u200c', ' ').strip() for city in data["cities"]]
    
    provinces = data["provinces"]
    
    university_to_city = data['university_to_city']
    
    return cities, provinces, university_to_city

# ------------------- تبدیل اعداد فارسی به انگلیسی -------------------
def convert_persian_to_english_numbers(text):
    if not isinstance(text, str):
        return text
    persian_numbers = '۰۱۲۳۴۵۶۷۸۹'
    english_numbers = '0123456789'
    trans_table = str.maketrans(persian_numbers, english_numbers)
    return text.translate(trans_table)

# ------------------- پردازش صورتجلسه -------------------
def extract_meeting_minutes(raw_text):
    if pd.isna(raw_text) or not isinstance(raw_text, str) or raw_text.strip() == "":
        return "صورتجلسه ثبت نشده است."

    try:
        text = convert_persian_to_english_numbers(raw_text)
    except:
        text = raw_text

    result = []
    
    # هدر
    try:
        council_title = re.search(r'عنوان شورا\s*:\s*([^\n]+)', text)
        council_title = council_title.group(1).strip() if council_title else ""
        result.append(f"نمایش و چاپ صورتجلسه {council_title}\n\n")
    except:
        result.append("نمایش و چاپ صورتجلسه\n\n")

    # کد رهگیری صورتجلسه
    tracking_code = re.search(r'کد رهگیری صورتجلسه\s*(\d+)', text)
    tracking_code = tracking_code.group(1) if tracking_code else ""

    # سایر فیلدهای هدر (کوتاه شده برای سرعت)
    description = re.search(r'توضیحات\s*:\s*(.*?)(?=عنوان\s*:|$)', text, re.DOTALL)
    description = re.sub(r'\s+', ' ', description.group(1).strip()) if description and len(description.group(1).strip()) > 10 else ""

    council_type = re.search(r'نوع شورا\s*:\s*([^\n]+)', text)
    council_type = council_type.group(1).strip() if council_type else ""

    title = re.search(r'عنوان\s*:\s*([^\n]+)', text)
    title = title.group(1).strip() if title else ""

    location = re.search(r'جایگاه شورا\s*:\s*([^\n]+)', text)
    location = location.group(1).strip() if location else ""

    organizer = re.search(r'تنظیم کننده\s*:\s*([^\n]+)', text)
    organizer = organizer.group(1).strip() if organizer else ""

    date = re.search(r'تاریخ\s*:\s*([0-9/]+)', text)
    date = date.group(1) if date else ""

    result.append(f"کد رهگیری صورتجلسه {tracking_code}، عنوان شورا: {council_title}، "
                  f"توضیحات: {description}، نوع شورا: {council_type}، عنوان: {title}، "
                  f"جایگاه شورا: {location}، تنظیم کننده: {organizer}، تاریخ: {date}،\n")

    # جدول طرح‌ها (فقط یک ردیف اصلی در نظر گرفته می‌شود)
    try:
        table_section = re.search(r'وضعیت پروپوزال طرح منتج از پایان نامه(.*?)مصوبه\s*:', text, re.DOTALL)
        if table_section:
            lines = [l.strip() for l in table_section.group(1).split('\n') if l.strip()]
            if lines and lines[0].isdigit():
                idx = 0
                row_num = lines[idx]; idx += 1
                project_code = lines[idx]; idx += 1
                old_system_num = lines[idx]; idx += 1
                system = lines[idx]; idx += 1
                project_title = lines[idx]; idx += 1

                center = lines[idx] if idx < len(lines) and 'مرکز نوآوری' in lines[idx] else ""; idx += int('مرکز نوآوری' in lines[idx])
                researcher = ""; result_status = ""
                if idx < len(lines) and lines[idx] not in ['مصوب', 'غیرمصوب']:
                    researcher = lines[idx]; idx += 1
                if idx < len(lines) and lines[idx] in ['مصوب', 'غیرمصوب']:
                    result_status = lines[idx]; idx += 1

                reg_date = lines[idx].split()[0] if idx < len(lines) and re.match(r'\d{4}/\d{2}/\d{2}', lines[idx]) else ""; idx += int(bool(reg_date))
                amount = lines[idx] if idx < len(lines) and re.match(r'[\d,]+', lines[idx]) else ""; idx += int(bool(amount))
                total_cost = lines[idx] if idx < len(lines) and lines[idx].replace(',', '').isdigit() else ""; idx += int(bool(total_cost))
                credit = lines[idx] if idx < len(lines) and lines[idx].replace(',', '').isdigit() else ""; idx += int(bool(credit))
                priority = lines[idx] if idx < len(lines) and lines[idx].isdigit() else ""; idx += int(bool(priority))
                status = lines[idx] if idx < len(lines) and lines[idx].isdigit() else ""

                row_line = f"ردیف: {row_num}، کد رهگیری: {project_code}، شماره سامانه قدیم: {old_system_num}، " \
                           f"سیستم: {system}، عنوان: {project_title}، مرکز: {center}، پژوهشگر: {researcher}، " \
                           f"خلاصه نتیجه: {result_status}، تاریخ ثبت: {reg_date}، مبلغ مصوب {amount}، " \
                           f"مجموع کل هزینه ها: {total_cost}، مبلغ تامین اعتبار: {credit}، رتبه(اولویت):{priority}، " \
                           f"وضعیت پروپوزال طرح منتج از پایان نامه:{status}\n"
                result.append(row_line)
    except:
        pass

    # مصوبه و مجموع
    resolution = re.search(r'مصوبه\s*:\s*([^\n]+)', text)
    resolution_text = resolution.group(1).strip() if resolution else ""
    result.append(f"مصوبه: {resolution_text}\n")

    total_amount = re.search(r'مجموع \(ریال\)\s*:\s*([0-9,]+)', text)
    total_amount = total_amount.group(1) if total_amount else "0"
    result.append(f"مجموع (ریال): {total_amount} ریال\n")

    # اعضای شورا
    result.append("اعضای شورا:\n")
    try:
        members_section = re.search(r'اعضای شورا\s*:(.*?)(?:چاپ صورتجلسه|$)', text, re.DOTALL)
        if members_section:
            lines = members_section.group(1).split('\n')
            members = []
            i = 0
            while i < len(lines):
                line = lines[i].strip()
                if line and not line.startswith('-') and 'حاضر' not in line and 'غایب' not in line:
                    name = line
                    if i+1 < len(lines):
                        next_l = lines[i+1].strip().lstrip('-').strip()
                        role = next_l.split('-')[0].strip() if '-' in next_l else next_l.replace('حاضر', '').replace('غایب', '').strip()
                        status = 'حاضر' if 'حاضر' in next_l else 'غایب' if 'غایب' in next_l else ''
                        members.append(f"{name}: {role}. {status}")
                        i += 2
                    else:
                        i += 1
                else:
                    i += 1
            if members:
                result.append("، ".join(members))
    except:
        pass

    return "".join(result)

# ------------------- استخراج ستون‌ها از متن پردازش شده -------------------
def extract_columns_from_clean_text(text):
    if not isinstance(text, str) or "صورتجلسه ثبت نشده" in text:
        return {k: "" for k in ["تاریخ ثبت", "خلاصه نتیجه", "مجموع کل هزینه ها", "مبلغ تامین اعتبار",
                                "رتبه", "وضعیت پروپوزال", "مصوبه", "مجموع ریال", "اعضای شورا"]}
    
    def find(pattern, text=text):
        m = re.search(pattern, text)
        return m.group(1).strip() if m else ""
    
    return {
        "تاریخ ثبت": find(r"تاریخ ثبت:\s*([0-9/]+)"),
        "خلاصه نتیجه": find(r"خلاصه نتیجه:\s*([^،\n]+)"),
        "مجموع کل هزینه ها": find(r"مجموع کل هزینه ها:\s*([\d,]+)"),
        "مبلغ تامین اعتبار": find(r"مبلغ تامین اعتبار:\s*([\d,]+)"),
        "رتبه": find(r"رتبه\(اولویت\):\s*([\d,]+)"),
        "وضعیت پروپوزال": find(r"وضعیت پروپوزال طرح منتج از پایان نامه:\s*([\d,]+)"),
        "مصوبه": find(r"مصوبه:\s*([^\n]+)"),
        "مجموع ریال": find(r"مجموع \(ریال\):\s*([\d,]+)"),
        "اعضای شورا": find(r"اعضای شورا:\s*([\s\S]*)"),
    }

# ------------------- استخراج شهر -------------------
def extract_city(text, cities_clean, university_to_city):
    if not text or pd.isna(text):
        return None
    
    text = str(text).replace('\u200c', ' ')
    text_lower = text.lower()

    # 1. اول از دیکشنری دانشگاه به شهر استفاده شود. 
    for keyword, city in university_to_city.items():
        if keyword.lower() in text_lower:
            
            print("...............................")
            print(text)
            print(text_lower)
            print("------------------------------")
            print(keyword)
            print(keyword.lower())
            print("*****************************")
            print(city)

            return city
        
    text = re.sub(r'\(.*?\)', '', text)
    text = re.sub(r'[^آ-ی\s]', '', text)
    text = re.sub(r'\s+', ' ', text).strip()
    
    if not text:
        return None
    
    words = text.split()
    for city in cities_clean:
        city_words = city.split()
        if len(city_words) > len(words):
            continue
        for i in range(len(words) - len(city_words) + 1):
            if words[i:i+len(city_words)] == city_words:
                return city
    return None

# ------------------- پاک کردن مقادیر تکراری و فایل های تکراری فایل های ذخیره شده و تبدیل شده برای یک پایان نامه ثبت شده -----
def remove_duplicate_files(file_list):
    if not isinstance(file_list, list):
        print("ورودی یک لیست نیست، نمی‌توان فایل‌های تکراری را چک کرد.")
        return file_list

    seen = set()
    result = []
    for index, file in enumerate(file_list):
        if not isinstance(file, dict):
            print(f"[خطا] فایل شماره {index + 1} فرمت اشتباهی دارد: {file}")
            continue

        name = file.get("نام فایل", "").strip()
        path = file.get("مسیر", "").strip()

        if not name or not path:
            print(f"[هشدار] فایل شماره {index + 1} نام یا مسیر خالی دارد: {file}")
            continue

        key = (name, path)

        if key in seen:
            print(f"[حذف شد] فایل شماره {index + 1}: '{name}' با مسیر '{path}' تکراری است.")
        else:
            seen.add(key)
            result.append(file)
            print(f"[نگه داشته شد] فایل شماره {index + 1}: '{name}' با مسیر '{path}'")

    return result

# -------------------
def safe_remove_duplicates(file_list):
    if not isinstance(file_list, list):
        return file_list
    return remove_duplicate_files(file_list)

# ------------------- پردازش کامل دیتافریم -------------------
def processing_data(df, cities_clean, provinces, university_to_city):
    print(f"شروع پردازش {len(df)} سطر...")

    # 1. انتخاب ستون‌های مورد نیاز
    required_cols = ['کد رهگیری', 'عنوان', 'نام دانشجو', 'نام خانوادگی دانشجو', 'استاد', 'جایگاه', 'موقعیت',
                     'تاریخ تغییر موقعیت', 'تاریخ ارسال', 'دانشگاه/ موسسه', 'مقطع پایان نامه', 'کد سامانه قدیم',
                     'هزینه آزمایشگاهی دارد؟', 'دارای تاییدیه', 'مرکز هدف', 'ارسال کننده', 'استاد راهنما اول',
                     'استاد راهنما دوم', 'استاد مشاور اول', 'استاد مشاور دوم', 'عنوان انگلیسی', 'تخصص',
                     'تاریخ ثبت اولیه', 'زمان مورد نیاز', 'مرتبط با کدام محور تخصصی صنعت فولاد', 'چکیده',
                     'نوآوری طرح', 'توضیحات', 'پست الکترونیک استاد راهنمای اول', 'پست الکترونیک استاد راهنمای دوم',
                     'پست الکترونیک استاد مشاور اول', 'پست الکترونیک استاد مشاور دوم', 'مستندات', 'پیوست‌ها','جزییات صورتجلسات']
    
    available_cols = [col for col in required_cols if col in df.columns]
    missing = set(required_cols) - set(available_cols)
    if missing:
        print(f"ستون‌های غایب: {missing}")
    df = df[available_cols]

    # 2. تبدیل نوع داده
    df['کد رهگیری'] = pd.to_numeric(df['کد رهگیری'], errors='coerce').astype('Int64')

    # 3. ترکیب نام دانشجو
    df['نام و نام خانوادگی دانشجو'] = df['نام دانشجو'].fillna("") + " " + df['نام خانوادگی دانشجو'].fillna("")

    # 4. پردازش صورتجلسات
    print("پردازش صورتجلسات...")
    df['جزییات صورتجلسات_پردازش شده'] = df['جزییات صورتجلسات'].apply(extract_meeting_minutes)

    # 5. استخراج ستون‌ها
    # print("استخراج فیلدهای صورتجلسه...")
    # extracted = df['جزییات صورتجلسات_پردازش شده'].apply(extract_columns_from_clean_text).apply(pd.Series)
    # df = pd.concat([df, extracted], axis=1)

    # 6. استخراج شهر و استان
    print("استخراج شهر و استان...")
    cities = []
    for idx in df.index:
        # city1 = extract_city(df.loc[idx, "دانشگاه/ موسسه"], cities_clean)
        # city2 = extract_city(df.loc[idx, "مرکز هدف"], cities_clean)
        city1 = extract_city(df.loc[idx, "دانشگاه/ موسسه"], cities_clean, university_to_city)
        city2 = extract_city(df.loc[idx, "مرکز هدف"], cities_clean, university_to_city)
        cities.append(city1 or city2 or "نامشخص")
    
    df['شهر'] = cities
    
    # 7. بررسی ستون های پیوست ها و مستندات برای حذف مقدارهای تکراری
    print("بررسی ستون های مستندات و پیوست ها ... ")
    df['پیوست‌ها'] = df['پیوست‌ها'].replace({np.nan: None})
    df['مستندات'] = df['مستندات'].replace({np.nan: None})

    df['پیوست‌ها'] = df['پیوست‌ها'].apply(lambda x: ast.literal_eval(x) if isinstance(x, str) else x)
    df['مستندات'] = df['مستندات'].apply(lambda x: ast.literal_eval(x) if isinstance(x, str) else x)

    df['پیوست‌ها'] = df['پیوست‌ها'].apply(safe_remove_duplicates)
    df['مستندات'] = df['مستندات'].apply(safe_remove_duplicates)

    def get_province(city):
        if city == "نامشخص":
            return "استان مشخص نیست"
        for prov, city_list in provinces.items():
            if city in city_list:
                return prov
        return "استان مشخص نیست"
    
    df['استان'] = df['شهر'].apply(get_province)

    print("پردازش کامل شد!")
    return df
