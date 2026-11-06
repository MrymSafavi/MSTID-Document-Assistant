from playwright.async_api import Page
from bs4 import BeautifulSoup
from datetime import datetime
import re
from typing import Optional, Dict, List, Tuple
from pathlib import Path
from docling.document_converter import DocumentConverter
import re
import os
from pathlib import Path
import asyncio
from docling.document_converter import DocumentConverter
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.backend.pypdfium2_backend import PyPdfiumDocumentBackend
from docling.document_converter import DocumentConverter, PdfFormatOption
from PyPDF2 import PdfReader

from Filter_downloaded_files_to_convert import (extract_tracking_code, 
                                                normalize_filename, group_similar_files, 
                                                select_largest_file, filter_files_for_conversion
                                                )
converter = DocumentConverter()

# ------------ تبدیل فایل به رشته متنی -----------
async def is_scanned_pdf(file_path: Path, sample_pages=10, text_threshold=50) -> bool:
    """
    تشخیص سریع اینکه PDF اسکن شده است یا نه
    
    Args:
        file_path: مسیر فایل PDF
        sample_pages: تعداد صفحات برای بررسی
        text_threshold: حداقل کاراکتر متن در هر صفحه
    
    Returns:
        True: اگر فایل اسکن شده باشد
        False: اگر فایل متنی باشد
    """
    try:

        print(f"      بررسی نوع PDF (اسکن یا متنی)...")
        
        reader = PdfReader(str(file_path))
        total_pages = len(reader.pages)
        pages_to_check = min(sample_pages, total_pages)
        
        scanned_pages = 0
        text_pages = 0
        
        for i in range(pages_to_check):
            page = reader.pages[i]
            text = page.extract_text()
            text_length = len(text.strip()) if text else 0
            
            if text_length < text_threshold:
                scanned_pages += 1
            else:
                text_pages += 1
            
            print(f"  صفحه {i+1}: {text_length} کاراکتر")
        
        # اگر بیش از نیمی از صفحات متن کم داشتند
        if scanned_pages > text_pages:
            print(f"   فایل اسکن شده است ({scanned_pages}/{pages_to_check} صفحه بدون متن کافی)")
            return True
        else:
            print(f"   فایل متنی است ({text_pages}/{pages_to_check} صفحه دارای متن)")
            return False
            
    except Exception as e:
        print(f"   خطا در تشخیص نوع PDF: {e}")
        # در صورت خطا، فرض می‌کنیم متنی است
        return False

async def convert_doc2text(file_path: Path, skip_scanned=True, markdown_output_dir=None) -> str:
    """
    تبدیل فایل /DOCX/PDF به متن با استفاده از docling
    
    Args:
        file_path: مسیر فایل
        skip_scanned: اگر True باشد، فایل‌های PDF اسکن شده را skip می‌کند
    
    Returns:
        str: متن استخراج شده
        "[SCANNED_PDF_SKIPPED]": اگر فایل اسکن شده بود و skip شد
        "": اگر تبدیل ناموفق بود
    """
    try:
        file_path = Path(file_path)
        print("------1")
        if not file_path.exists():
            print(f"   فایل یافت نشد: {file_path}")
            return ""
        
        file_ext = file_path.suffix.lower()
        print(f"   شروع تبدیل با docling: {file_path.name}")
        print("--------2")

        if file_ext not in {'.pdf', '.docx'}:
            print(f" فرمت پشتیبانی نمی‌شود: {file_ext}")
            return ""

        print(f"شروع تبدیل: {file_path.name}")

        #  فقط برای PDF: چک می‌کنیم اسکن شده است یا نه
        if file_ext == '.pdf' and skip_scanned:
            # is_scanned = await is_scanned_pdf(file_path, sample_pages=3, text_threshold=50)
            is_scanned = await is_scanned_pdf(file_path)
            
            if is_scanned:
                print("    فایل PDF اسکن شده است، skip می‌شود")
                return "[SCANNED_PDF_SKIPPED]"

        pdf_options = PdfFormatOption(do_ocr = False,
                                      do_table_structure = True)

        # # ایجاد converter با پشتیبانی از همه فرمت‌ها
        # converter = DocumentConverter(
        #     format_options={
        #         InputFormat.PDF: pdf_options
        #     }
        # )

        # # ایجاد converter با پشتیبانی از همه فرمت‌ها
        # converter = DocumentConverter(
        #     format_options={
        #         InputFormat.PDF: pdf_options
        #         # InputFormat.DOCX و سایر فرمت‌ها خودکار پشتیبانی می‌شوند
        #     }
        # )

        print(f"  اجرای docling برای {file_ext}...")
        
        # تبدیل فایل (docling خودش فرمت را تشخیص می‌دهد)
        result = converter.convert(str(file_path))
        print("--------4")

        if not result.document:
            print("خروجی docling خالی است...")
            return ""

        # استخراج متن به صورت Markdown
        doc_text = result.document.export_to_markdown()
        print("--------5")
        
        if doc_text and len(doc_text.strip()) > 50:
            try:
                file_name = os.path.basename(str(file_path))
                print(str(file_name))

                name_without_ext = os.path.splitext(file_name)[0]
                print(name_without_ext)

                # ذخیره فایل markdown در همان پوشه دیگری
                converted_file_path = "/root/safavi/Crawling/data/crawled_docs_markdown"
                converted_file = converted_file_path  +'/'+ f"{name_without_ext}.md"
                with open(converted_file, 'w', encoding='utf-8') as f:
                    f.write(doc_text)
                print(f"Markdown saved in : {converted_file}")
            except Exception as e:
                print(f" خطا در ذخیره فایل markdown: {e}")
        
        return doc_text

    except Exception as e:
        print(f"    خطا در docling: {e}")
        import traceback
        print(traceback.format_exc())
        return ""

# ============================================================
# تابع 1: استخراج پیشرفته ضمائم از صفحه چاپ
# ============================================================

async def extract_latest_attachment_from_print_page(
    page: Page, 
    tracking_code: str
) -> List[Dict[str, str]]:
    """
    نسخه بهبود یافته استخراج ضمائم با debugging کامل
    
    Returns:
        list: [{'name': '...', 'href': '...', 'date': '...', 'valid': True/False}, ...]
    """
    try:
        print(f"\n{'='*70}")
        print(f" استخراج ضمائم برای {tracking_code}")
        print(f"{'='*70}")
        
        # صبر برای بارگذاری کامل
        await page.wait_for_load_state("networkidle", timeout=30000)
        await page.wait_for_timeout(2000)
        
        # دریافت HTML
        html = await page.content()
        soup = BeautifulSoup(html, 'html.parser')
        
        # ============================================================
        # مرحله 1: پیدا کردن جدول ضمائم
        # ============================================================
        print("\n جستجوی جدول ضمائم...")
        
        table = None
        strategies = [
            ("table.table-bordered.table-striped", "table-bordered table-striped"),
            ("table.table-bordered", "table-bordered"),
            ("table[class*='table']", "کلاس table")
        ]
        
        for selector, desc in strategies:
            tables = soup.select(selector)
            print(f"   استراتژی '{desc}': {len(tables)} جدول")
            
            for idx, tbl in enumerate(tables):
                text = tbl.get_text()
                keywords = ["دانلود", "نوع فایل", "زمان آپلود", "ضمیمه", "پیوست"]
                
                if any(kw in text for kw in keywords):
                    table = tbl
                    matched = [k for k in keywords if k in text]
                    print(f"    جدول {idx} انتخاب شد (دارای: {matched})")
                    break
            
            if table:
                break
        
        if not table:
            print("    جدول ضمائم پیدا نشد")
            return []
        
        # ============================================================
        # مرحله 2: استخراج ردیف‌ها
        # ============================================================
        rows = table.find_all("tr")
        print(f"\n تعداد ردیف‌ها: {len(rows)}")
        
        if len(rows) <= 1:
            print("    جدول خالی است")
            return []
        
        attachments = []
        ALLOWED_EXTENSIONS = ['.pdf', '.docx']
        
        # ============================================================
        # مرحله 3: پردازش هر ردیف با debugging کامل
        # ============================================================
        for idx, row in enumerate(rows[1:], 1):
            print(f"\n   {'─'*60}")
            print(f"    ردیف {idx}")
            print(f"   {'─'*60}")
            
            cols = row.find_all("td")
            print(f"      تعداد ستون‌ها: {len(cols)}")
            
            if len(cols) < 2:
                print("       ردیف کوتاه، skip")
                continue
            
            file_name = None
            download_href = None
            date_str = None
            
            # بررسی هر ستون
            for col_idx, col in enumerate(cols):
                text = col.get_text(strip=True)
                
                #  Debug: چاپ محتوای ستون
                print(f"      ستون {col_idx}: {text[:50]}...")
                
                # ─────────────────────────────────────────────────
                # 1. استخراج نام فایل
                # ─────────────────────────────────────────────────
                if not file_name and text and "." in text:
                    file_ext = text[text.rfind('.'):].lower()
                    if file_ext in ALLOWED_EXTENSIONS:
                        file_name = text
                        print(f"          نام فایل: {file_name}")
                
                # ─────────────────────────────────────────────────
                # 2. استخراج تاریخ
                # ─────────────────────────────────────────────────
                if not date_str:
                    date_match = re.search(r'\d{4}[/-]\d{1,2}[/-]\d{1,2}', text)
                    if date_match:
                        date_str = date_match.group()
                        print(f"          تاریخ: {date_str}")
                
                # ─────────────────────────────────────────────────
                # 3. استخراج لینک (بهبود یافته!)
                # ─────────────────────────────────────────────────
                if not download_href:
                    # جستجوی تگ <a>
                    link = col.find("a")
                    if link:
                        href = link.get("href")
                        onclick = link.get("onclick")
                        
                        print(f"          لینک یافت شد:")
                        print(f"            href: {href}")
                        print(f"            onclick: {onclick}")
                        
                        #  پذیرش انواع href
                        if href:
                            # حذف فضاهای خالی
                            href = href.strip()
                            
                            # پذیرش هر چیزی که خالی نباشد
                            if href and href != '#':
                                download_href = href
                                print(f"          href پذیرفته شد")
                            else:
                                print(f"          href خالی یا #")
                        
                        # اگر href نداشت، onclick چک کن
                        elif onclick:
                            # استخراج URL از onclick
                            url_match = re.search(r"window\.open\(['\"]([^'\"]+)", onclick)
                            if url_match:
                                download_href = url_match.group(1)
                                print(f"          href از onclick استخراج شد: {download_href}")
            
            # ============================================================
            # مرحله 4: اعتبارسنجی و ذخیره
            # ============================================================
            if file_name:
                file_ext = file_name[file_name.rfind('.'):].lower()
                if file_ext in ALLOWED_EXTENSIONS:
                    
                    # بررسی اعتبار href
                    is_valid = bool(download_href and download_href != '' and download_href != '#')
                    
                    attachment_info = {
                        'name': file_name,
                        'href': download_href if download_href else '',
                        'date': date_str,
                        'row_index': idx,
                        'valid': is_valid  #  اضافه کردن فلگ valid
                    }
                    
                    attachments.append(attachment_info)
                    
                    if is_valid:
                        print(f"       [{idx}] {file_name} - لینک معتبر")
                    else:
                        print(f"       [{idx}] {file_name} - لینک نامعتبر یا خالی!")
        
        # ============================================================
        # مرحله 5: گزارش نهایی
        # ============================================================
        print(f"\n{'='*70}")
        print(f" نتیجه استخراج:")
        print(f"{'='*70}")
        print(f"   کل فایل‌ها: {len(attachments)}")
        
        valid_count = sum(1 for a in attachments if a['valid'])
        invalid_count = len(attachments) - valid_count
        
        print(f"    معتبر: {valid_count}")
        print(f"    نامعتبر: {invalid_count}")
        
        if invalid_count > 0:
            print(f"\n    فایل‌های با لینک نامعتبر:")
            for a in attachments:
                if not a['valid']:
                    print(f"      - {a['name']}: href='{a['href']}'")
        
        return attachments
        
    except Exception as e:
        print(f"\n خطا در استخراج ضمائم: {e}")
        import traceback
        print(traceback.format_exc())
        return []


async def extract_docs_from_modal(page: Page, tracking_code: str) -> List[Dict[str, str]]:
    """
    استخراج لینک‌های دانلود فایل‌های PDF/DOC/DOCX از مودال مستندات
    
    Args:
        page: صفحه Playwright (مودال باید باز باشد)
        tracking_code: کد رهگیری پایان‌نامه
    
    Returns:
        list: لیست دیکشنری‌ها با کلیدهای 'name' و 'href'
    """
    try:
        print(f"\n شروع استخراج مستندات برای {tracking_code}")
        
        # انتظار برای مودال
        await page.wait_for_selector(".modal.show", state="visible", timeout=10000)
        await page.wait_for_timeout(1000)
        
        # گرفتن HTML مودال
        modal = await page.query_selector(".modal.show .modal-content")
        if not modal:
            modal = await page.query_selector(".modal.fade.show .modal-content")
        
        if not modal:
            print(f"    مودال پیدا نشد")
            return []
        
        modal_html = await modal.inner_html()
        soup = BeautifulSoup(modal_html, 'html.parser')
        
        # پیدا کردن جدول
        table = soup.find("table")
        if not table:
            print(f"    جدول در مودال پیدا نشد")
            return []
        
        rows = table.find_all("tr")
        if len(rows) <= 1:
            print(f"    جدول خالی است")
            return []
        
        print(f"    تعداد ردیف‌ها: {len(rows) - 1}")
        
        documents = []
        
        # پسوندهای مجاز
        ALLOWED_EXTENSIONS = ['.pdf', '.docx']
        
        # پردازش هر ردیف
        for idx, row in enumerate(rows[1:], 1):
            try:
                cols = row.find_all("td")
                if len(cols) < 2:
                    continue
                
                file_name = None
                download_href = None
                date_str = None
                
                print(f"\n       بررسی ردیف {idx} (تعداد ستون: {len(cols)})")
                
                # استخراج اطلاعات
                for col_idx, col in enumerate(cols):
                    text = col.get_text(strip=True)
                    
                    # پیدا کردن نام فایل با پسوند مجاز
                    if not file_name and text and '.' in text:
                        file_ext = text[text.rfind('.'):].lower()
                        if file_ext in ALLOWED_EXTENSIONS:
                            file_name = text
                            print(f"          نام فایل: {file_name}")
                    
                    # پیدا کردن تاریخ
                    if not date_str:
                        persian_date = re.search(r'\d{4}[/-]\d{1,2}[/-]\d{1,2}', text)
                        if persian_date:
                            date_str = persian_date.group()
                            print(f"          تاریخ: {date_str}")
                        else:
                            gregorian_date = re.search(r'\d{4}-\d{2}-\d{2}', text)
                            if gregorian_date:
                                date_str = gregorian_date.group()
                                print(f"         تاریخ: {date_str}")
                    
                    # پیدا کردن لینک دانلود - نسخه بهبود یافته
                    link = col.find("a")
                    if link and not download_href:
                        href = link.get("href")
                        if href:
                            print(f"      لینک یافت شد: {href[:60]}...")
                            # فیلتر انعطاف‌پذیرتر
                            if href and (
                                'download' in href.lower() or 
                                'file' in href.lower() or
                                'doc' in href.lower() or
                                href.startswith('/') or
                                'http' in href.lower()
                            ):
                                download_href = href
                                print(f"    لینک دانلود پذیرفته شد")
                
                # فقط فایل‌های با پسوند مجاز را اضافه می‌کنیم
                if file_name and download_href:
                    file_ext = file_name[file_name.rfind('.'):].lower()
                    if file_ext in ALLOWED_EXTENSIONS:
                        documents.append({
                            'name': file_name,
                            'href': download_href,
                            'date': date_str,
                            'row_index': idx
                        })
                        print(f"      [{idx}] {file_name} | تاریخ: {date_str or 'نامشخص'}")
                
            except Exception as e2:
                print(f"      خطا در ردیف {idx}: {e2}")
        
        if not documents:
            print(f"   هیچ فایل PDF/DOCX قابل دانلودی پیدا نشد")
            return []
        
        print(f"\n   تعداد فایل‌های یافت شده: {len(documents)}")
        
        # گروه‌بندی فایل‌های یکسان و انتخاب جدیدترین
        grouped = group_similar_files(documents)
        
        return grouped
        
    except Exception as e:
        print(f"    خطا در extract_docs_from_modal: {e}")
        import traceback
        print(traceback.format_exc())
        return []


def select_latest_file(files: List[Dict]) -> Optional[Dict]:
    """
    انتخاب جدیدترین فایل از لیست بر اساس تاریخ
    """
    if not files:
        return None
    
    files_with_date = [f for f in files if f.get('date')]
    
    if not files_with_date:
        print(f"    تاریخی یافت نشد، آخرین ردیف انتخاب می‌شود")
        return max(files, key=lambda x: x.get('row_index', 0))
    
    def parse_date(date_str):
        """تبدیل رشته تاریخ به datetime"""
        try:
            clean_date = date_str.replace('/', '').replace('-', '')
            return datetime.strptime(clean_date, '%Y%m%d')
        except:
            return datetime.min
    
    latest = max(files_with_date, key=lambda x: parse_date(x['date']))
    print(f"       جدیدترین فایل: {latest['name']} ({latest['date']})")
    
    return latest


def group_similar_files(files: List[Dict]) -> List[Dict]:
    """
    گروه‌بندی فایل‌های مشابه و انتخاب جدیدترین از هر گروه
    """
    if not files:
        return []
    
    from collections import defaultdict
    groups = defaultdict(list)
    
    for file in files:
        base_name = re.sub(r'[\d\-_]+', '', file['name'])
        groups[base_name].append(file)
    
    result = []
    for base_name, group in groups.items():
        if len(group) > 1:
            print(f"  {len(group)} فایل مشابه یافت شد: {base_name}")
            latest = select_latest_file(group)
            if latest:
                result.append(latest)
        else:
            result.append(group[0])
    
    return result

async def process_downloaded_files(tracking_code: str, download_path: Path):
    """پردازش و تبدیل فایل‌های دانلود شده"""
    
    # download_dir = Path(f"E:/MSTID_Project/.../Download_file/{tracking_code}")
    download_dir = Path(download_path)
    
    # فیلتر هوشمند
    selected_files = filter_files_for_conversion(download_dir)
    
    converted_docs = []
    for file_path in selected_files:
        print(f"\n تبدیل: {file_path.name}")
        
        # تبدیل به متن
        text = await convert_doc2text(file_path)
        
        if text:
            converted_docs.append({
                'نام فایل': file_path.name,
                'مسیر': str(file_path),
                'حجم (MB)': file_path.stat().st_size / (1024 * 1024),
                'متن فایل': text[:1000] + "..." if len(text) > 1000 else text
            })
            print(f"    موفق ({len(text)} کاراکتر)")
        else:
            print(f"    تبدیل ناموفق")
    
    return converted_docs

# # ==================== توابع کمکی برای ادغام با کد اصلی ====================

async def download_latest_file_from_table(page: Page, tracking_code: str, 
                                         table_selector: str = "table.table-bordered.table-striped") -> Tuple[Optional[str], Optional[str]]:
    """
    تابع wrapper برای استخراج آخرین فایل از جدول در صفحه چاپ
    این تابع را می‌توانید در کد اصلی استفاده کنید
    
    Returns:
        tuple: (نام فایل, href)
    """
    return await extract_latest_attachment_from_print_page(page, tracking_code)