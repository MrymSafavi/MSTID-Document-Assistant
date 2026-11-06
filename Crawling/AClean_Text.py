# -*- coding: utf-8 -*-

from bs4 import BeautifulSoup
import html
import re
from hazm import Normalizer

normalizer = Normalizer()

def clean_text_robust(text: str) -> str:

    """
    Remove html tags 
    ------------------------
    inputs:
    raw text: str

    output:
    clean_text: str
    ------------------------
    """

    if not text:
        return ""

    # 1. Decode HTML entities
    text = html.unescape(text)

    # 2. Remove HTML tags (even broken ones)
    soup = BeautifulSoup(text, "html.parser")
    text = soup.get_text(" ")

    # 3. Remove leftover broken tags manually
    text = re.sub(r'<[^>]*', '', text)   # removes "<span dir=LTR"
    text = re.sub(r'</[^>]*', '', text)

    text = re.sub(r'[\u200c\u200f\u202a-\u202e]', '', text)

    # 4. Remove HTML noise characters
    text = re.sub(r'[›‹»«]', '', text)
    text = text.replace('ß', '')

    # 5. Normalize Persian text
    text = normalizer.normalize(text)

    # 6. Clean extra spaces and line breaks
    text = re.sub(r'\s+', ' ', text).strip()

    return text

def structure_text(text: str) -> str:

    """
    This function make text better performance
    -------------------------------------------

    input:
    text:str

    output:
    text:str
    ----------------------------------------------
    """

    text = re.sub(r'(فرم تعریف موضوعات تحقیقاتی)', r'\1\n', text)

    text = re.sub(r'(\d+\s*-\s*عنوان موضوع\s*:)', r'\n\n\1\n', text)
    text = re.sub(r'(\d+\s*-\s*مسیر دریافت پروژه\s*:)', r'\n\n\1\n', text)
    text = re.sub(r'(\d+\s*-\s*نوع پروژه\s*:)', r'\n\n\1\n', text)
    text = re.sub(r'(\d+\s*-\s*شرح و بیان موضوع)', r'\n\n\1\n', text)
    text = re.sub(r'(\d+\s*-\s*شرح خدمات مورد انتظار\s*:)', r'\n\n\1\n', text)
    text = re.sub(r'(\d+\s*-\s*اهداف انجام موضوع)', r'\n\n\1\n', text)
    text = re.sub(r'(\d+\s*-\s*ملاحظات خاص)', r'\n\n\1\n', text)
    text = re.sub(r'(\d+\s*-\s*شناسایی ریسک‌ها)', r'\n\n\1\n', text)

    # لیست‌های عددی
    text = re.sub(r'\s*(\d+)\s*[-ـ]\s*', r'\n\1- ', text)

    # بولت‌های ساده
    text = re.sub(r'\s*-\s*', r'\n- ', text)

    # فاصله‌های اضافی
    text = re.sub(r'\n{3,}', '\n\n', text)

    return text.strip()

def fix_broken_words(text: str) -> str:
    # اتصال شکست‌های وسط کلمه
    text = re.sub(
        r'([اآبپتثجچحخدذرزژسشصضطظعغفقکگلمنوهی])\s*\n\s*([اآبپتثجچحخدذرزژسشصضطظعغفقکگلمنوهی])',
        r'\1\2',
        text
    )
    return text