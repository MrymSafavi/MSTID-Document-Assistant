import asyncio
from playwright.async_api import Page, Browser, BrowserContext, TimeoutError
import pandas as pd
from datetime import datetime
from bs4 import BeautifulSoup
import re
import os
from pathlib import Path
import requests
from uuid import uuid4

from check_attachments_files import download_latest_file_from_table, extract_latest_attachment_from_print_page, extract_docs_from_modal, convert_doc2text
from Playwright_download_mstid_files_fixed_edit import download_file

from APreProcessing_crawled_THESIS_DATA import extract_meeting_minutes, load_iran_cities, processing_data

# ------------------ برای نمایش لاگ اجرا در سایت ------------------------------------
from AStatusManager import status
# ------------------------------------------------------------------------------------

thesis_columns_head = ['جزییات', 'کد رهگیری', 'نشان‌ها', 'عملیات', 'عنوان',
                       'نام دانشجو', 'نام خانوادگی دانشجو', 'استاد', 'جایگاه',
                       'موقعیت', 'تاریخ تغییر موقعیت', 'تاریخ ارسال', 'دانشگاه/ موسسه',
                       'مقطع پایان نامه', 'کد سامانه قدیم', 'هزینه آزمایشگاهی دارد؟', 'دارای تاییدیه',
                       'مرکز هدف', 'ارسال کننده', 'استاد راهنما اول', 'استاد راهنما دوم',
                       'استاد مشاور اول', 'استاد مشاور دوم', 'عنوان انگلیسی', 'تخصص',
                       'تاریخ ثبت اولیه', 'زمان مورد نیاز',
                       'مرتبط با کدام محور تخصصی صنعت فولاد',
                       'چکیده', 'نوآوری طرح', 'توضیحات', 
                       'پست الکترونیک استاد راهنمای اول',
                       'پست الکترونیک استاد راهنمای دوم', 
                       'پست الکترونیک استاد مشاور اول',
                       'پست الکترونیک استاد مشاور دوم',
                       'پیوست‌ها',
                       'مستندات',
                       'جزییات صورتجلسات']

download_path = "/root/safavi/Crawling/data/crawled_download_docs"

# برای تفکیک شهر و استان به نسبت نام دانشگاه
# university_to_city, province and city list
cities_json_path=r"/root/safavi/Crawling/iran_cities.json"
cities_clean, provinces, university_to_city = load_iran_cities(cities_json_path)

ENABLE_FILE_DOWNLOAD = False  # False = دانلود غیرفعال، فقط جمع‌آوری metadata
ENABLE_DOCS_DOWNLOAD = False  # دانلود مستندات
ENABLE_ATTACHMENTS_DOWNLOAD = False  # دانلود ضمائم

# برای تست این متغیر در نظر گرفته شده است
# برای اجرای نهایی لازم است مقدار max_test_pages = None در نظر گرفته شود.

MAX_TEST_PAGES = 2    #this is for testing step
# MAX_TEST_PAGES = None

# ------------------------- خواندن فایل قبلی کراول شده و استخراج کدهای رهگیری ------------
def load_existing_thesis_tracking_codes():
    
    """
    آخرین مجموعه داده مرتبط ذخیره شده را خوانده
    و کدهای رهگیری آن را استخراج میکند تا در اجراهای آینده ردیف های تکراری مجدد بررسی نشوند.
    """

    # مسیر ذخیره دیتاست کراول شده
    data_dir = Path(r"/root/safavi/Crawling/data/crawled_data")

    thesis_files = list(data_dir.glob("*full_thesis_data.csv"))

    if not thesis_files:
        print("هیچ فایل قبلی برای priority وجود ندارد و تمام اطلاعات کراول خواهد شد.")
        return set(), None
    

    latest_file = max(thesis_files, key = lambda f: f.name)
    print(latest_file)
    old_full_thesis_df = pd.read_csv(latest_file)

    old_tracking_codes = set(old_full_thesis_df['کد رهگیری'].fillna("").astype(str)
                             .str.strip().str.replace(".0", "", regex=False))

    print(f"تعداد کدهای موجود و تعداد ردیف های موجود: {len(old_tracking_codes)}")
    print(old_tracking_codes)

    return old_tracking_codes, old_full_thesis_df


def extract_supervisor_emails(soup):

    """استخراج آدرس پست الکترونیک اساتید راهنما"""

    emails = {
        "پست الکترونیک استاد راهنما اول": "",
        "پست الکترونیک استاد راهنما دوم": "",
        "پست الکترونیک استاد مشاور اول": "",
        "پست الکترونیک استاد مشاور دوم": ""
    }

    tables = soup.find_all("table", class_=lambda x: x and "table-bordered" in x)
    for table in tables:
        headers = [th.get_text(strip=True) for th in table.find_all("th")]
        if "پست الکترونیک" not in "".join(headers):
            continue
        for row in table.find_all("tr"):
            cols = [td.get_text(strip=True) for td in row.find_all("td")]
            if len(cols) < 5:
                continue
            role = cols[2]
            email = cols[-1]
            if "راهنمای اول" in role:
                emails["پست الکترونیک استاد راهنما اول"] = email
            elif "راهنمای دوم" in role:
                emails["پست الکترونیک استاد راهنما دوم"] = email
            elif "مشاور اول" in role:
                emails["پست الکترونیک استاد مشاور اول"] = email
            elif "مشاور دوم" in role:
                emails["پست الکترونیک استاد مشاور دوم"] = email
    return emails

def extract_field(pattern, html):
    m = re.search(pattern, html, re.DOTALL)
    return m.group(1).strip() if m else ""

def extract_field_by_label(soup, label_text):
    tag = soup.find(lambda t: t.name in ['p', 'b'] and label_text in t.get_text())
    if not tag:
        return ""
    next_div = tag.find_next("div", class_="text text-justify")
    if next_div and next_div.get_text(strip=True):
        return next_div.get_text(strip=True)
    sibling_text = ""
    for sib in tag.next_siblings:
        if getattr(sib, "name", None) == "p" and "چکیده" in sib.get_text():
            break
        if hasattr(sib, "get_text"):
            sibling_text += sib.get_text(separator=" ", strip=True)
        elif isinstance(sib, str):
            sibling_text += sib.strip()
        if sibling_text:
            break
    return sibling_text.strip()

def extract_description(soup):
    desc_tag = soup.find("p", string=lambda x: x and "توضیحات" in x)
    if desc_tag:
        next_div = desc_tag.find_next("div", class_="text text-justify")
        if next_div:
            return next_div.get_text(" ", strip=True)
    return None

def extract_field_value(soup, label_text):
    col_divs = soup.find_all("div", class_="col-12")
    for div in col_divs:
        p = div.find("p")
        if p and label_text in p.get_text(strip=True):
            value_div = div.find("div", class_="text text-justify")
            if value_div:
                return value_div.get_text(strip=True)
    return ""

# helper: robustly close active bootstrap modal
async def close_active_modal(page):
    try:
        
        # صبر تا مودال فعال دیده شود
        await page.wait_for_selector(".modal.show", state="visible", timeout=40000)
        
        # گرفتن مودال فعال فعلی
        modal = page.locator(".modal.show")
        close_button = modal.locator("button:has-text('بستن')")
        
        # اطمینان از دیده شدن دکمه
        await close_button.wait_for(state="visible", timeout=5000)
        await close_button.scroll_into_view_if_needed()
        await page.wait_for_timeout(500)  # کمی صبر برای fade
        
        await close_button.click()
        print(" مودال فعال با موفقیت بسته شد.")
        
        # صبر تا مودال کاملاً بسته شود
        await page.wait_for_selector(".modal.show", state="hidden", timeout=10000)
        
    except Exception as e:

        print(f" close_active_modal failed: {e}")
        # در صورت شکست، تلاش مجدد با فورس کلیک

        try:
            close_button = page.locator(".modal.show button:has-text('بستن')")
            await close_button.click(force=True)
            print(" کلیک اجباری انجام شد.")

        except Exception as e2:
            print(f" close_active_modal fallback failed: {e2}")

# extract thesis detail page (unchanged logic, but safe closing)
async def extract_thesis_details(page, href, tracking_code):
    """
    استخراج جزئیات پایان‌نامه + دانلود فایل‌های ضمیمه
    """
    thesis_data = {}
    base_url = "https://rim.msc.ir/"
    
    if not href:
        print("href تعریف نشده است.")
        return thesis_data
    
    url = href if href.startswith("http") else base_url + href.lstrip("/")
    new_page = None
    
    try:
        print(f"\n{'=' * 70}")
        print(f"\n باز کردن صفحه چاپ پایان‌نامه ... {tracking_code}")
        print(f"\n{'=' * 70}")

        new_page = await page.context.new_page()
        
        await new_page.goto(url, timeout=30000)
        await new_page.wait_for_load_state("networkidle", timeout=60000)
        await new_page.evaluate("() => window.scrollTo(0, document.body.scrollHeight)")
        await asyncio.sleep(1)
        
        html = await new_page.content()
        soup = BeautifulSoup(html, 'html.parser')

        #  استخراج اطلاعات پایه
        title_p = soup.find("p", class_="subject_t sbold")
        thesis_data['عنوان انگلیسی'] = title_p.get_text(strip=True) if title_p else ""
        thesis_data['تخصص'] = extract_field(r"تخصص[:\s]*([^\n\r]+)", soup.get_text())
        thesis_data['تاریخ ثبت اولیه'] = extract_field(r"تاریخ ثبت اولیه[:\s]*([^\n\r]+)", soup.get_text())
        thesis_data["زمان مورد نیاز"] = extract_field_value(soup, "زمان مورد نیاز")
        thesis_data['مرتبط با کدام محور تخصصی صنعت فولاد'] = extract_field_value(soup, 'طرح پیشنهادی با کدامیک از محورهای تخصصی صنعت فولاد مرتبط است؟')
        thesis_data["چکیده"] = extract_field_by_label(soup, 'چکیده')
        thesis_data["نوآوری طرح"] = extract_field_by_label(soup, 'نوآوری طرح در چیست؟')
        thesis_data["توضیحات"] = extract_field_by_label(soup, "توضیحات")
        
        # ذخیره آدرس پست الکترونیک اساتید راهنما و مشاور 
        email_data = extract_supervisor_emails(soup)
        for k, v in email_data.items():
            thesis_data[k] = v
        
        print(f"\n{'-' * 70}")
        print(f"پردازش ضمائم صفحه چاپ و نمایش پایان نامه ها... ")
        print(f"\n{'-' * 70}")

        # استخراج لیست ضمائم 
        attachment_list = await extract_latest_attachment_from_print_page(new_page, tracking_code)
        
        # بررسی وجود ضمائم 
        if not attachment_list or len(attachment_list)==0:
            print("جدول ضمائم خالی است یا فایلی یافت نشد...")
            thesis_data['پیوست‌ها'] = []
        else:
            print(f" {len(attachment_list)} فایل PDF/DOCX در جدول ضمائم وجود دارد.  ")

            # فلگ دانلود را تنظیم میکنیم. 
            ENABLE_ATTACHMENTS_DOWNLOAD = True
            if ENABLE_ATTACHMENTS_DOWNLOAD:
                print(f"\n{'='*60}")
                print(f"شروع دانلود و تبدیل ضمائم - کد: {tracking_code}")
                print(f"{'='*60}")

                # مرحله 1: دانلود فایل ها 
                downloaded_docs =[]
                for idx, doc in enumerate(attachment_list, 1):
                    print(f"\n [{idx}/{len(attachment_list)} دانلود: [{doc['name']}")
                    
                    try:
                        attachment_downloaded = await download_file(
                            page=new_page,
                            href=doc['href'],
                            part_name="ATTACHMENTS",
                            code_rahgiri=tracking_code,
                            file_name=doc['name']
                        )

                        if attachment_downloaded:
                            downloaded_docs.append({
                                'نام فایل':doc['name'],
                                'مسیر':attachment_downloaded,
                                'تاریخ':doc.get('date', 'نامشخص')
                            })
                            print(f"---- دانلود موفق")
                        else:
                            print(f"---- دانلود ناموفق")
  
                    except Exception as e:
                        print(f"---- خطا در دانلود: {e}")
                        continue
                
                print(f"\n تعداد فایل‌های دانلود شده: {len(downloaded_docs)}")

                if not downloaded_docs:
                    print("هیچ فایلی دانلود نشد. ")
                    thesis_data['پیوست‌ها'] = []
                
                else:

                    # ----------------------- از این جا باید بررسی انجام شود و بخش مربوط به انتخاب فایل های دانلود شده و تبدیل آن ها به متن حذف شود ------
                    # مرحله 2: فیلتر فایل های دانلود شده 
                    from Filter_downloaded_files_to_convert import filter_files_for_conversion

                    selected_files = filter_files_for_conversion(downloaded_files_list=downloaded_docs,
                                                                 tracking_code=tracking_code)
                    
                    if not selected_files:
                        print("هیچ فایلی برای تبدیل انتخاب نشده است. ")
                        thesis_data['پیوست‌ها'] = []
                    else:
                        print(f"\n {len(selected_files)} فایل انتخاب شد. ")

                        # مرحله 3: تبدیل فایل های انتخاب شده
                        # ذخیره اطلاعات مرتبط با اسناد پیوست ها و مستندات بدون ocr فایل ها

                        thesis_data['پیوست‌ها'] = [
                            {
                                'نام فایل':doc['نام فایل'],
                                'مسیر': doc['مسیر'],
                                'تاریخ': doc['تاریخ'],
                            }
                            for doc in selected_files
                        ]
                    
                        for idx, doc in enumerate(thesis_data['پیوست‌ها'], 1):
                            print(f" [{idx} {doc['نام فایل']}]")

                    #     final_docs = []
                    #     for idx, doc_info in enumerate(selected_files, 1):
                    #         # print(f"\n{'-'*60}")
                    #         print(f"[{idx}/{len(selected_files)}] تبدیل: {doc_info['نام فایل']}")
                    #         # print(f"\n{'-'*60}")

                    #         try:
                    #             # تبدیل به متن 
                    #             doc_text = await convert_doc2text(Path(doc_info['مسیر']), skip_scanned=True)
                    #             print(doc_text)
                    #             # print("--------------------------------")
                                
                    #             if doc_text == "[Scanned_PDF_Skipped]":
                    #                 print("تمام فایل اسکن شده بود ....")
                    #                 final_docs.append({
                    #                                 'نام فایل': doc_info['نام فایل'],
                    #                                 'مسیر':doc_info["مسیر"],
                    #                                 'تاریخ':doc_info["تاریخ"],
                    #                                 'طول متن': 0,
                    #                                 'متن فایل':'[فایل اسکن شده - نیاز به OCR]',
                    #                                 'نوع':'اسکن شده'
                    #                 })
                    #             elif doc_text and len(doc_text) > 0:
                    #                 final_docs.append({
                    #                     'نام فایل': doc_info['نام فایل'],
                    #                     'مسیر': doc_info['مسیر'],
                    #                     'تاریخ': doc_info['تاریخ'],
                    #                     'طول متن': len(doc_text),
                    #                     'متن فایل': doc_text,
                    #                     'نوع': 'متنی'
                    #                 })
                    #                 print(f"---- تبدیل موفق - {len(doc_text):,} کاراکتر")
                    #             else:
                    #                 final_docs.append({
                    #                     'نام فایل': doc_info['نام فایل'],
                    #                     'مسیر': doc_info['مسیر'],
                    #                     'تاریخ': doc_info['تاریخ'],
                    #                     'طول متن': 0,
                    #                     'متن فایل': '[تبدیل ناموفق یا متن خالی است.]',
                    #                     'نوع': 'خطا'
                    #                 })
                    #                 print(f"---- تبدیل ناموفق")

                    #         except Exception as e:
                    #             print(f"---- خطا: {e}")
                    #             final_docs.append({
                    #                 'نام فایل': doc_info['نام فایل'],
                    #                 'مسیر': doc_info['مسیر'],
                    #                 'تاریخ': doc_info['تاریخ'],
                    #                 'طول متن': 0,
                    #                 'متن فایل': f'[خطا: {str(e)}]',
                    #                 'نوع': 'خطا'
                    #             })

                    # # خلاصه
                    # # ذخیره نتیجه نهایی، مرحله 4 
                    # print(f"\n{'='*60}")
                    # print(f" پایان تبدیل - نتیجه نهایی:")
                    # print(f"{'='*60}")
                    # print(f" تعداد کل فایل‌های دانلود شده: {len(downloaded_docs)}")
                    # print(f" تعداد فایل‌های انتخاب شده: {len(selected_files)}")
                    # print(f" تعداد فایل‌های تبدیل شده: {len(final_docs)}")
                                
                    # #  مهم: ذخیره final_docs نه downloaded_docs
                    # thesis_data['پیوست‌ها'] = final_docs
                                
                    # # چاپ خلاصه
                    # for idx, doc in enumerate(final_docs, 1):
                    #     status = '✅' if doc['طول متن'] > 0 else '❌'
                    #     print(f"   [{idx}] {status} {doc['نام فایل']} ({doc['طول متن']:,} کاراکتر)")
                    #     # print(f"\n   [{idx}] {doc['نام فایل']}")
                    #     # print(f" طول متن: {doc['طول متن']:} کاراکتر,")
                    #     # print(f" وضعیت: {'✅ دارای متن' if doc['طول متن'] > 0 else '❌ بدون متن'}")

                    # thesis_data['پیوست‌ها'] = [{
                    #     'نام فایل': selected_files['نام فایل'],
                    #     'مسیر': selected_files['مسیر'],
                    #     'تاریخ': selected_files['تاریخ']
                    # }]    
            else:
                # دانلود غیر فعال 
                print(" دانلود غیر فعال است - ذخیره metadata")
                thesis_data['پیوست‌ها'] = [{
                                            'نام فایل': doc['name'],
                                            'لینک': doc['href'],
                                            'تاریخ': doc.get('date', 'نامشخص'),
                                            'وضعیت': 'دانلود غیر فعال'
                                            }
                                            for doc in attachment_list
                                            ]
        print(f"\n{'=' * 70}")
        print(f"پردازش صفحه چاپ تمام شد.")
        print(f"\n{'=' * 70}")

    except Exception as e:
        print(f" خطا در extract_thesis: {e}")
        import traceback
        print(traceback.format_exc())
        
    finally:
        if new_page and not new_page.is_closed():
            await new_page.close()
            print(f"    صفحه چاپ بسته شد")
    
    return thesis_data


async def extract_meeting_page(page, within_locator = None, max_retries = 4):
    """
    استخراج تمام اطلاعات صفحه صورتجلسات با قابلیت retry
    خروجی: متن کامل صفحه صورتجلسه
    
    Args:
        page: Playwright page object
        within_locator: محدوده جستجو (اختیاری)
        max_retries: تعداد دفعات تلاش مجدد
    """
    meeting_text = ""
    
    print("\n استخراج صورتجلسات ... ")
        
    try:
        #  صبر برای باز شدن مودال
        try:
            await page.wait_for_selector(".modal.show", state="visible", timeout=8000)
            print("    مودال صورتجلسات باز است")
        except Exception as e:
            print(f"   مودال باز نشد، تلاش مجدد... ({e})")
            return ""
            
        #  پیدا کردن لینک پرینت با استراتژی‌های مختلف
        print("    جستجوی لینک پرینت...")
            
        print_element = None
        strategies = [
                (".modal.show i.flaticon2-printer ~ a", "i.flaticon2-printer"),
                (".modal.show i.fa-print ~ a", "i.fa-print"),
                (".modal.show a:has-text('چاپ')", "a:has-text('چاپ')"),
                (".modal.show a:has-text('پرینت')", "a:has-text('پرینت')"),
                (".modal.show a[target='_blank']", "a[target='_blank']")
            ]
            
        for selector, name in strategies:
            print_element = await page.query_selector(selector)
            if print_element:
                print(f"    پیدا شد: {name}")
                break
            
        #  اگر لینک پیدا نشد، جستجو در تمام لینک‌ها
        if not print_element:
            print("  بررسی تمام لینک‌های مودال...")
            all_links = await page.query_selector_all(".modal.show a")
            # print(f"  تعداد لینک‌ها: {len(all_links)}")
                
            for idx, link in enumerate(all_links, 1):
                href = await link.get_attribute("href")
                text = await link.inner_text()
                    
                if href and ('print' in href.lower() or 'council' in href.lower()):
                    print_element = link
                    print(f"    لینک {idx} انتخاب شد: {text[:30]}")
                    break
            
        #  اگر هنوز پیدا نشد
        if not print_element:
            print(f"  لینک پرینت پیدا نشد، تلاش مجدد...")
                
            # دیباگ: چاپ HTML مودال
            modal_html = await page.query_selector(".modal.show .modal-content")
            if modal_html:
                    html_content = await modal_html.inner_html()
                    print(f"   HTML مودال (500 کاراکتر اول):")
                    print("   " + "─"*76)
                    print(f"   {html_content[:500]}")
                    print("   " + "─"*76)
            return ""
            
        #  گرفتن href
        href = await print_element.get_attribute("href")
        if not href:
            print(f"    href خالی است، تلاش مجدد...")
            return ""
            
        #  ساخت URL کامل
        base_url = "https://rim.msc.ir"
        if href.startswith("http"):
            full_url = href
        elif href.startswith("/"):
            full_url = base_url + href
        else:
            full_url = base_url + "/" + href

        print(f"    URL کامل: {full_url}")
            
        #  باز کردن صفحه جدید
        print("    باز کردن صفحه صورتجلسه...")
        meeting_page = await page.context.new_page()
            
        try:
            await meeting_page.goto(full_url, timeout=30000)
            await meeting_page.wait_for_load_state("networkidle", timeout=30000)
            print("    صفحه بارگذاری شد")
                
            #  صبر برای رندر کامل محتوا
            # await meeting_page.wait_for_timeout(3000)
                
            #  اسکرول برای اطمینان از بارگذاری کامل
            await meeting_page.evaluate("() => window.scrollTo(0, document.body.scrollHeight)")
            await meeting_page.wait_for_timeout(5000)
                
            #  استخراج HTML کامل
            meeting_html = await meeting_page.content()
            soup = BeautifulSoup(meeting_html, 'html.parser')
            
            # حذف script و style tags
            for script in soup(["script", "style"]):
                script.decompose()
                
            # استخراج متن تمیز
            meeting_text = soup.get_text(separator="\n", strip=True)
                
            # پاکسازی خطوط خالی اضافی
            lines = [line.strip() for line in meeting_text.split('\n') if line.strip()]
            meeting_text = '\n'.join(lines)
                
            #  بررسی موفقیت
            if meeting_text and len(meeting_text) > 100:
                    print(f"    متن استخراج شد (طول: {len(meeting_text):,} کاراکتر)")
                    print(f"    تعداد خطوط: {len(lines)}")
                    print(f"    نمونه متن (200 کاراکتر اول):")
                    print("   " + "─"*76)
                    print(f"   {meeting_text[:200]}...")
                    print("   " + "─"*76)

            else:
                print(f"    متن استخراج شده خالی یا کوتاه است، تلاش مجدد...")
                
        finally:
            await meeting_page.close()
            print(" تب صورتجلسه بسته شد")
            
    except Exception as e:
        print(f"    خطا: {e}")
        import traceback
        print(traceback.format_exc())
    
    #  بستن مودال اصلی (صورتجلسات)
    print("    بستن مودال صورتجلسات...")
    try:
        close_btn = await page.query_selector(".modal.show button.close, .modal.show button:has-text('بستن')")
        if close_btn:
            await close_btn.click()
            await page.wait_for_timeout(5000)
            print("    مودال بسته شد")
    except Exception as e:
        print(f" خطا در بستن مودال: {e}")
    
    '''
    از این تابع استفاده می‌شود تا به جای متن اولیه متن پردازش شده
    و آماده از بخش صورتجلسات در دیتافریم ذخیره شود
    '''
    # return meeting_text
    new_meeting_text = extract_meeting_minutes(meeting_text)
    return new_meeting_text

async def process_buttons_in_row(page, clickable_buttons, next_row_locator, tracking_code):
    """
    پردازش دکمه‌های داخل ردیف باز شده با کلیک واقعی روی element‌ها
    """
    results = {}
    
    try:
        print(f"\n شروع پردازش دکمه‌ها برای tracking_code: {tracking_code}")
        print(f" تعداد دکمه‌های یافت شده: {len(clickable_buttons)}")
        
        for idx, btn in enumerate(clickable_buttons):
            text = btn.get('text', '').strip()
            href = btn.get('href')
            onclick = btn.get('onclick')
            
            print(f"\n دکمه {idx + 1}: {text[:50]}...")
            print(f"   href: {href is not None}")
            print(f"   onclick: {onclick is not None}")
            
            #  1. نمایش و چاپ پایان نامه (فقط href)
            if href and 'نمایش و چاپ پایان نامه' in text:
                print("  باز کردن صفحه چاپ پایان نامه...")
                try:
                    tinfo = await extract_thesis_details(page, href, tracking_code)
                    if tinfo:
                        results.update(tinfo)
                        print(" اطلاعات پایان نامه استخراج شد")
                    else:
                        print("اطلاعات پایان نامه خالی است. ")
                except Exception as e:
                    print(f" خطا در استخراج پایان نامه ها..., {e}")

            # 2. نمایش فایل مستندات (onclick + کلیک واقعی)
            elif 'نمایش فایل مستندات' in text and onclick and 'doc_view' in onclick:
                print("  کلیک روی دکمه مستندات...")

                try:
                    # پیدا کردن element واقعی داخل next_row
                    doc_button = next_row_locator.locator(f"a:has-text('{text}')")
                    
                    # چک کردن وجود element
                    if await doc_button.count() == 0:
                        print(" دکمه مستندات پیدا نشد!")
                        continue
                    
                    # اسکرول و کلیک
                    await doc_button.scroll_into_view_if_needed()
                    await page.wait_for_timeout(500)
                    
                    # کلیک روی دکمه
                    await doc_button.click()
                    print(" کلیک روی دکمه مستندات انجام شد")
                    
                    # صبر برای باز شدن مودال
                    await page.wait_for_timeout(1000)
                    
                    # استخراج لیست مستندات 
                    docs_list = await extract_docs_from_modal(page, tracking_code)
                    
                    if docs_list:

                        print(f"{len(docs_list)} فایل PDF/DOC/DOCX یافت شد")

                        if len(docs_list) == 0:
                            ENABLE_DOCS_DOWNLOAD = False

                        else:
                            ENABLE_DOCS_DOWNLOAD = True

                        if ENABLE_DOCS_DOWNLOAD:

                            print(f"\n{'='*60}")
                            print(f"شروع دانلود و تبدیل مستندات - کد رهگیری: {tracking_code}")
                            print(f"{'='*60}")
            
                            # دانلود همه فایل‌ها- مرحله 1 
                            downloaded_docs = []
                            for idx, doc in enumerate(docs_list, 1):
                                
                                print(f"\n[{idx}/{len(docs_list)}] دانلود: {doc['name']}")
                                # print(f"دانلود: {doc['name']}")

                                downloaded = await download_file(
                                    page = page,
                                    href = doc['href'],
                                    part_name = "Docs",
                                    code_rahgiri = tracking_code,
                                    file_name = doc['name']
                                )

                                if downloaded:
                                    downloaded_docs.append({
                                        'نام فایل': doc['name'],
                                        'مسیر': downloaded,
                                        'تاریخ': doc.get('date', 'نامشخص')
                                    })
                                    print(f" دانلود موفق: {downloaded}")
                                else:
                                    print(f" دانلود ناموفق ")
                            
                            print(f"\n تعداد فایل های دانلود شده : {len(downloaded_docs)}")

                            if not downloaded_docs:
                                print("هیچ فایلی دانلود نشد. ")
                                results['مستندات'] = []
                            else:

                                # # فیلتر فایل های دانلود شده: مرحله 2 
                                from Filter_downloaded_files_to_convert import filter_files_for_conversion

                                selected_files = filter_files_for_conversion(downloaded_files_list= downloaded_docs,
                                                                             tracking_code=tracking_code)
                                
                                print(f"\n فایل های انتخاب شده برای تبدیل: {len(selected_files)}")

                                if not selected_files:
                                    print("هیچ فایلی برای تبدیل انتخاب نشده است. ")
                                    results['مستندات'] = []
                                else:

                                    print(f"\n {len(selected_files)} فایل انتخاب شده است.")

                                    # تبدیل فایل‌های انتخاب شده: مرحله 3 
                                    results['مستندات'] = [
                                        {
                                            'نام فایل': doc['نام فایل'],
                                            'مسیر': doc['مسیر'],
                                            'تاریخ': doc['تاریخ'],
                                        }
                                        for doc in selected_files
                                    ]

                                #     final_docs = []
                                #     for idx, doc_info in enumerate(selected_files, 1):
                                #         print(f"\n{'─'*60}")
                                #         print(f"[{idx}/{len(selected_files)}] 🔄 تبدیل: {doc_info['نام فایل']}")
                                #         print(f"{'─'*60}")
                                
                                #         # print(f"\n تبدیل {doc_info['نام فایل']}")

                                #         try:
                                #             # تبدیل به متن 
                                #             doc_text = await convert_doc2text(Path(doc_info['مسیر']), 
                                #                                               skip_scanned=True)
                                #             # print(doc_text)
                                #             # print("--------------------------------")
                                
                                #             if doc_text == "[Scanned_PDF_Skipped]":
                                #                 print("تمام فایل اسکن شده بود ....")
                                #                 final_docs.append({
                                #                     'نام فایل': doc_info['نام فایل'],
                                #                     'مسیر':doc_info["مسیر"],
                                #                     'تاریخ':doc_info["تاریخ"],
                                #                     'طول متن': 0,
                                #                     'متن فایل':'[تمام فایل اسکن شده است، برای بازخوانی به ocr نیاز داریم.]',
                                #                     'نوع':'اسکن شده'
                                #                 })
                                #                 continue

                                #             # تبدیل موفق 
                                #             if doc_text and len(doc_text) > 0:
                                #                 # اضافه کردن متن به دیکشنری 
                                #                 final_docs.append({
                                #                     'نام فایل': doc_info['نام فایل'],
                                #                     'مسیر': doc_info['مسیر'],
                                #                     'تاریخ': doc_info['تاریخ'],
                                #                     'طول متن': len(doc_text),
                                #                     'متن فایل': doc_text,
                                #                     'نوع':'متنی'
                                #                 })
                                #                 print(f"✅ تبدیل موفق - {len(doc_text):,} کاراکتر")
                                #                 print(f"📝 نمونه متن (200 کاراکتر اول):")
                                #                 print(f"   {doc_text[:200]}...")
                                            
                                #             else:
                                #                 # ناموفق یا خیلی کوتاه 
                                #                 final_docs.append({
                                #                                     'نام فایل': doc_info['نام فایل'],
                                #                                     'مسیر': doc_info['مسیر'],
                                #                                     'تاریخ': doc_info['تاریخ'],
                                #                                     'طول متن': '0',
                                #                                     'متن فایل': '[تبدیل ناموفق، متن خالی یا خیلی کوتاه]',
                                #                                     'نوع':'خطا'
                                #                                   })
                                #                 print(f"تبدیل ناموفق .... ")
                                
                                #                 # results['مستندات'] = final_docs
                                #         except Exception as e:
                                #             print(f"❌ خطا در تبدیل: {e}")
                                #             final_docs.append({
                                #                             'نام فایل': doc_info['نام فایل'],
                                #                             'مسیر': doc_info['مسیر'],
                                #                             'تاریخ': doc_info['تاریخ'],
                                #                             'طول متن': 0,
                                #                             'متن فایل': f'[خطا: {str(e)}]',
                                #                             'نوع':'خطا'
                                #                              })
                                            
                                # # ذخیره نتیجه نهایی، مرحله 4 
                                # print(f"\n{'='*60}")
                                # print(f"✅ پایان تبدیل - نتیجه نهایی:")
                                # print(f"{'='*60}")
                                # print(f"📊 تعداد کل فایل‌های دانلود شده: {len(downloaded_docs)}")
                                # print(f"🎯 تعداد فایل‌های انتخاب شده: {len(selected_files)}")
                                # print(f"✅ تعداد فایل‌های تبدیل شده: {len(final_docs)}")
                                
                                # #  مهم: ذخیره final_docs نه downloaded_docs
                                # results['مستندات'] = final_docs

                                # # چاپ خلاصه
                                # for idx, doc in enumerate(final_docs, 1):
                                #     print(f"\n   [{idx}] {doc['نام فایل']}")
                                #     print(f" طول متن: {doc['طول متن']:} کاراکتر,")
                                #     print(f" وضعیت: {'✅ دارای متن' if doc['طول متن'] > 0 else '❌ بدون متن'}")
                                
                                # results['مستندات'] = [{
                                #     'نام فایل': selected_files['نام فایل'],
                                #     'مسیر': selected_files['مسیر'],
                                #     'تاریخ': selected_files['تاریخ']
                                # }]

                        else:
                            # دانلود غیر فعال 
                            results['مستندات'] = [{
                                                    'نام فایل': doc['name'],
                                                    'لینک': doc['href'],
                                                    'تاریخ': doc.get('date', 'نامشخص'),
                                                    'وضعیت': 'دانلود غیر فعال'
                                                  }
                                                  for doc in docs_list
                                                  ]
                            
                    else:
                        print("هیچ فایل PDF/DOC/DOCX قابل دانلودی یافت نشد")
                        results['مستندات'] = []
                            
                    # بستن مودال
                    await close_active_modal(page)

                except Exception as e:
                    print(f" خطا در پردازش مستندات: {e}")
                    import traceback
                    print(traceback.format_exc())
                    await close_active_modal(page) 
            
            # 3. صورتجلسات (onclick + کلیک واقعی) - بهبود یافته حالت قبلی 
            elif 'صورتجلسات' in text and onclick:
                print("  کلیک روی دکمه صورتجلسات...")
                
                max_click_retries = 5
                click_success = False
                
                for click_attempt in range(max_click_retries):
                    try:
                        print(f" تلاش کلیک {click_attempt + 1}/{max_click_retries}")

                        # پیدا کردن element واقعی
                        meeting_button = next_row_locator.locator(f"a:has-text('{text}')")
                        
                        button_count = await meeting_button.count()
                        print(f"تعداد دکمه‌های یافت شده برای صورتجلسات: {button_count}")

                        if button_count == 0:
                            print(" دکمه صورتجلسات پیدا نشد!")
                            break
                        
                        await meeting_button.wait_for(state = "visible", timeout = 5000)
                        print("دکمه قابل نمایش است. ")

                        await meeting_button.wait_for(state = "attached", timeout = 3000)
                        print("دکمه attached است. ")

                        # حذف overlayهای اضافی
                        await page.evaluate("""() => {
                                            document.querySelectorAll('.blockUI, .blockOverlay, .modal-backdrop').forEach(el => el.remove())
                                            }""")
                        await page.wait_for_timeout(3000)


                        # اسکرول و کلیک
                        await meeting_button.scroll_into_view_if_needed()
                        await page.wait_for_timeout(2000)

                        # بررسی اینکه کلید قابل کلیک کردن است یا نه....
                        is_enabled = await meeting_button.is_enabled()
                        is_visible = await meeting_button.is_visible()

                        print(f"وضعیت دکمه: enabled = {is_enabled}, visible is : {is_visible}")
                        
                        if not (is_enabled and is_visible):
                            print(f" دکمه قابل کلیک کردن نیست ... دوباره تلاش شود. ")
                            await page.wait_for_timeout(2000)
                            continue

                        # تلاش برای کلیک عادی
                        try:
                            await meeting_button.click(timeout = 5000)
                            click_success = True
                            print(" کلیک عادی روی دکمه صورتجلسات انجام شد")
                        except Exception as click_err:
                            # print(f" کلیک ناموفق: {click_err}")

                            # تلاش با force_click
                            try:
                                await meeting_button.click(force = True, timeout = 5000)
                                click_success = True
                                print(" کلیک اجباری انجام می‌شود. ")
                            except Exception as force_err:
                                # print(f"کلیک اجباری هم ناموفق: {force_err}")
                            
                                # آخرین تلاش برای کلیک
                                try:
                                    await meeting_button.evaluate("el => el.click()")
                                    print("کلیک انجام شد. ")
                                    click_success = True
                                except Exception as js_err:
                                    print(f" کلیک با این روش هم ناموفق: {js_err}")
                    
                        if click_success:
                            # wait more to open popup page
                            await page.wait_for_timeout(8000)

                            # چک کردن باز شدن مودال 
                            try:
                                await page.wait_for_selector('.modal.show', state = "visible", timeout = 10000)
                                print(" مودال صورتجلسات باز شد. ")
                                break
                            except Exception as modal_err:
                                click_success = False                                    
                                # print(f"مودال باز نشد. {modal_err}")

                                if click_attempt < max_click_retries - 1:
                                    print(" تلاش مجدد")
                                    await page.wait_for_timeout(2000)
                        # else:
                        #     if click_attempt<max_click_retries - 1:
                        #         print(" کلیک ناموفق، تلاش مجدد ")
                        #         await page.wait_for_timeout(2000)
                
                    except Exception as e:
                        print(f"خطا در تلاش برای کلیک {click_attempt + 1}: {e}")
                        if click_attempt < max_click_retries - 1:
                            await page.wait_for_timeout(5000)
                
                # بررسی نهایی موفقیت 
                if not click_success:
                    print(" کلیک ناموفق این دکمه رد می شود...")
                elif click_success:
                    try:

                        # استخراج اطلاعات صورتجلسه
                        meeting_text = await extract_meeting_page(page)
                        
                        if meeting_text:
                            results['جزییات صورتجلسات'] = meeting_text
                            print(f" صورتجلسات استخراج شد( {len(meeting_text)} کاراکتر)")
                        else:
                            print(" متن صورتجلسات خالی است")
                        
                        await close_active_modal(page)

                    except Exception as e:
                        print(f" خطا در پردازش صورتجلسات: {e}")
                        # import traceback
                        # print(traceback.format_exc())
                        try:
                            await close_active_modal(page)
                        except:
                            pass
                    
            #  4. سایر دکمه‌ها
            else:
                print(f"دکمه نادیده گرفته شد")
        
        print(f"\n پایان پردازش دکمه‌ها. نتایج: {list(results.keys())}")
        return results
        
    except Exception as e:
        print(f"\n{'='*70}")
        print(f" خطا در process_buttons_in_row")
        print(f"{'='*70}")
        print(f"خطا: {e}")
        import traceback
        print(traceback.format_exc())
        return results


async def extract_row_full_details(page, row, row_data):
    """
    استخراج با مدیریت بهتر خطا
    """
    target_center = ""
    sender_name = ""
    first_supervisor_name = ""
    second_supervisor_name = ""
    first_advisor_name = ""
    second_advisor_name = ""
    
    try:
        print("\n" + "="*80)
        print(f" شروع پردازش ردیف")
        print("="*80)
        
        # حذف overlay
        await page.evaluate("""() => {
            document.querySelectorAll('.blockUI, .blockOverlay').forEach(el => el.remove());
        }""")
        await page.wait_for_timeout(300)

        detail_button = row.locator('td.row-details').first
        # if not detail_button:
        #     print(" دکمه جزئیات یافت نشد")
        #     return "", "", "", "", "", "", {}

        if await detail_button.count() == 0:
            print("دکمه جزییات یافت نشد...")
            return "", "", "", "", "", "", {}

        await detail_button.scroll_into_view_if_needed()
        await detail_button.click()
        await page.wait_for_timeout(1500)  # صبر بیشتر

        next_row_locator = row.locator("xpath=following-sibling::tr[1]")
        
        #  صبر برای باز شدن
        max_retries = 3
        detail_html = ""
        
        for attempt in range(max_retries):
            try:
                await next_row_locator.locator("td[colspan]").wait_for(state="attached", timeout=5000)
                await page.wait_for_timeout(1000)
                
                detail_html = await next_row_locator.locator("td[colspan]").inner_html()
                
                if detail_html and len(detail_html) > 100:
                    print(f" HTML دریافت شد ({len(detail_html)} کاراکتر)")
                    break
                else:
                    print(f" تلاش {attempt + 1}: HTML خالی، صبر می‌کنیم...")
                    await page.wait_for_timeout(2000)
                    
            except Exception as e:
                print(f" تلاش {attempt + 1} ناموفق: {e}")
                if attempt < max_retries - 1:
                    await page.wait_for_timeout(2000)
        
        # چک نهایی
        if not detail_html or len(detail_html) < 100:
            print(f" HTML بعد از {max_retries} تلاش خالی است")
            
            # بستن ردیف
            try:
                await detail_button.click()
            except:
                pass
            
            # برگرداندن مقادیر خالی ولی بدون خطا
            # این باعث میشه کراولر متوقف نشه
            return "", "", "", "", "", "", {}

        # ادامه پردازش عادی
        soup = BeautifulSoup(detail_html, "html.parser")
        text = soup.get_text(separator="\n").strip()

        target_center = extract_field(r"مرکز هدف[:\s]*([^\n\r]+)", text)
        sender_name = extract_field(r"ارسال کننده[:\s]*([^\n\r]+)", text)
        first_supervisor_name = extract_field(r"استاد راهنمای اول[:\s]*([^\n\r]+)", text)
        second_supervisor_name = extract_field(r"استاد راهنمای دوم[:\s]*([^\n\r]+)", text)
        first_advisor_name = extract_field(r"استاد مشاور اول[:\s]*([^\n\r]+)", text)
        second_advisor_name = extract_field(r"استاد مشاور دوم[:\s]*([^\n\r]+)", text)

        tracking_code = row_data[1] if len(row_data) > 1 else ""
        print(f" کد: {tracking_code}")

        # استخراج دکمه‌ها
        clickable_buttons = []
        for a in soup.find_all(["a", "button"]):
            href = a.get("href")
            onclick = a.get("onclick")
            btn_text = a.get_text(strip=True)

            if href:
                clickable_buttons.append({'type': 'a', 'href': href, 'text': btn_text})
            elif onclick:
                clickable_buttons.append({'type': 'button', 'onclick': onclick, 'text': btn_text})

        print(f" دکمه‌ها: {len(clickable_buttons)}")

        # پردازش دکمه‌ها با مدیریت خطا
        clickable_info = {}
        try:
            clickable_info = await process_buttons_in_row(page, clickable_buttons, next_row_locator, tracking_code)
        except Exception as e:
            print(f"  خطا در پردازش دکمه‌ها (ادامه می‌دهیم): {e}")
            # حتی اگر دکمه‌ها خطا داد، اطلاعات پایه رو داریم

        # بستن ردیف
        try:
            await detail_button.click()
            await page.wait_for_timeout(300)
        except:
            pass

        return (target_center, sender_name, first_supervisor_name, second_supervisor_name, 
                first_advisor_name, second_advisor_name, clickable_info)

    except Exception as e:
        print(f"\n خطا: {e}")
        # برگرداندن مقادیر خالی بدون raise
        return "", "", "", "", "", "", {}

# -------------------- تابع اصلی کراول با چک تکراری نبودن داده های کراول شده ------------
async def crawl_theses(page: Page, browser: Browser, context: BrowserContext, status):

    """
    تابع اصلی کراول داده‌های ذخیره شده در بخش پایان نامه‌های حمایت شده
    """

    # بارگذاری کدهای رهگیری موجود در فایل قبلی 
    existing_tracking_codes, old_full_thesis_df = load_existing_thesis_tracking_codes()
    
    thesis_data = []
    error_thesis_data = []
    
    # جلوگیری از تکرار در همین اجرا
    seen_this_run = set()

    new_df_thesis = pd.DataFrame(columns=thesis_columns_head)
    
    final_thesis_df = (old_full_thesis_df.copy()
                        if old_full_thesis_df is not None
                        else pd.DataFrame()
                        )

    file_name = None

    try:
        await page.wait_for_load_state("networkidle", timeout=60000)
        print(f"Loaded page: {page.url}")

        page_count = 0

        # wait for table rows
        table_wait_attempt = 0
        MAX_TABLE_WAIT_ATTEMPTS = 100

        while True:
            # wait for table rows
            while True:
                result = await page.evaluate(
                    """
                    () => {
                        const rows = document.querySelectorAll('#admin_list_wrapper #admin_list tbody tr');
                        return rows.length > 0;
                    }
                    """
                )

                if result:
                    break

                # for check does table has any row or not
                table_wait_attempt += 1

                if table_wait_attempt >= MAX_TABLE_WAIT_ATTEMPTS:
                    raise TimeoutError(
                        "جدول پایان نامه  ها بعد از 100 ثانیه بارگذاری نشد. "
                    )

                print("Waiting for table to load...")
                await asyncio.sleep(1)

            print("Table loaded successfully.")

            page_count += 1
            print(f"Processing page {page_count}...")

            # if page_count > 1:
            #     print("Reached page limit for testing (2 pages) processing only... ")
            #     break

            if MAX_TEST_PAGES is not None and page_count > MAX_TEST_PAGES:
                print(f"Reached page limit for testing .... {MAX_TEST_PAGES}")
                break

            rows = await page.locator("#admin_list_wrapper #admin_list tbody tr").all()
            print(f"Found {len(rows)} rows.")

            # ========================================================================
            # قسمت اصلی: پردازش هر ردیف
            # ========================================================================
            for row in rows:
                try:
                    columns = await row.locator("td").all()
                    row_data = [await col.inner_text() for col in columns]
                    row_data = [text.strip() for text in row_data]
                    print("Row data: ", row_data)

                    # کد رهگیری از ستون با ایندکس 1
                    tracking_code = row_data[1].strip() if len(row_data) > 1 else ""

                    # if not tracking_code:
                    #     print("کد رهگیری خالی است")
                    #     continue

                    # بررسی اینکه در همین اجرا یک ردیف دوبار چک نشود
                    if tracking_code in seen_this_run:
                        print(f"این کد رهگیری در این اجرا تکراری است. {tracking_code}")
                        continue

                    # سطرهایی که در اجرای قبلی بررسی شده اند مجدد کراول نشوند.
                    if tracking_code in existing_tracking_codes:
                        print(f"این کد رهگیری قبلا ذخیره شده است: {tracking_code}")
                        continue

                    # ردیف جدید است و باید کراول شود.
                    print(f"{tracking_code} داده جدید است و باید کراول شود.")

                    # استخراج جزئیات کامل
                    details = await extract_row_full_details(page, row, row_data)
                    if not details:
                        details = ("", "", "", "", "", "", {})
                    
                    target_center, sender_name, first_supervisor_name, second_supervisor_name, \
                    first_advisor_name, second_advisor_name, clickable_buttons_info = details

                    # استخراج فیلدهای اصلی
                    english_title = clickable_buttons_info.get('عنوان انگلیسی', '') if isinstance(clickable_buttons_info, dict) else ''
                    expertise = clickable_buttons_info.get('تخصص', '') if isinstance(clickable_buttons_info, dict) else ''
                    first_registration_date = clickable_buttons_info.get('تاریخ ثبت اولیه', '') if isinstance(clickable_buttons_info, dict) else ''
                    time_needed = clickable_buttons_info.get('زمان مورد نیاز', '') if isinstance(clickable_buttons_info, dict) else ''
                    relevant_steel_specialization_field = clickable_buttons_info.get('مرتبط با کدام محور تخصصی صنعت فولاد', '') if isinstance(clickable_buttons_info, dict) else ''
                    abstract_text = clickable_buttons_info.get('چکیده', '') if isinstance(clickable_buttons_info, dict) else ''
                    thesis_innovation = clickable_buttons_info.get('نوآوری طرح', '') if isinstance(clickable_buttons_info, dict) else ''
                    thesis_description = clickable_buttons_info.get('توضیحات', '') if isinstance(clickable_buttons_info, dict) else ''
                    first_supervisor_mail = clickable_buttons_info.get('پست الکترونیک استاد راهنما اول', '') if isinstance(clickable_buttons_info, dict) else ''
                    second_supervisor_mail = clickable_buttons_info.get('پست الکترونیک استاد راهنما دوم', '') if isinstance(clickable_buttons_info, dict) else ''
                    first_advisor_mail = clickable_buttons_info.get('پست الکترونیک استاد مشاور اول', '') if isinstance(clickable_buttons_info, dict) else ''
                    second_advisor_mail = clickable_buttons_info.get('پست الکترونیک استاد مشاور دوم', '') if isinstance(clickable_buttons_info, dict) else ''
                    thesis_attachments = clickable_buttons_info.get('پیوست‌ها', []) if isinstance(clickable_buttons_info, dict) else []

                    import json
                    if thesis_attachments and isinstance(thesis_attachments, list):
                        # تبدیل به JSON برای ذخیره در CSV
                        thesis_attachments_json = json.dumps(thesis_attachments, ensure_ascii=False)
                        print(f" پیوست‌ها: {len(thesis_attachments)} فایل")
                    else:
                        thesis_attachments_json = "[]"  # لیست خالی
                        print(f" پیوست‌ها: هیچ فایلی")

                    # استخراج مستندات (لیست دیکشنری‌ها)
                    attachment_info = clickable_buttons_info.get('مستندات', []) if isinstance(clickable_buttons_info, dict) else []
                    
                    # تبدیل به فرمت مناسب برای CSV
                    if attachment_info and isinstance(attachment_info, list):
                        # تبدیل به JSON برای ذخیره در CSV
                        attachment_json = json.dumps(attachment_info, ensure_ascii=False)
                        print(f"   مستندات: {len(attachment_info)} فایل")

                        # آمار
                        total_chars = sum(doc.get('طول متن', 0) for doc in attachment_info if isinstance(doc.get('طول متن'), int))
                        # print(f" مستندات: {len(attachment_info)}فایل ")
                        print(f" مجموع کاراکترها: {total_chars:,}")
                    else:
                        attachment_json = "[]"  # لیست خالی
                        print(f"   مستندات: هیچ فایلی")
                    
                    # استخراج صورتجلسات (متن ساده)
                    meetings_info = clickable_buttons_info.get('جزییات صورتجلسات', '') if isinstance(clickable_buttons_info, dict) else ''
                    
                    if meetings_info:
                        print(f" صورتجلسات: {len(meetings_info):,} کاراکتر")
                    else:
                        print(f" صورتجلسات: اطلاعاتی یافت نشد")
                    
                    # ساخت ردیف نهایی با تمام اطلاعات
                    row_extended = row_data + [
                        target_center,
                        sender_name,
                        first_supervisor_name,
                        second_supervisor_name,
                        first_advisor_name,
                        second_advisor_name,
                        english_title,
                        expertise,
                        first_registration_date,
                        time_needed,
                        relevant_steel_specialization_field,
                        abstract_text,
                        thesis_innovation,
                        thesis_description,
                        first_supervisor_mail,
                        second_supervisor_mail,
                        first_advisor_mail,
                        second_advisor_mail,
                        thesis_attachments_json, # لیست json برای ذخیره پیوست ها
                        attachment_json,  #  مستندات: لیست JSON
                        meetings_info     #  جزییات صورتجلسات: متن کامل
                    ]

                    # تکمیل با None اگر ستون کم باشد
                    if len(row_extended) < len(thesis_columns_head):
                        row_extended += [None] * (len(thesis_columns_head) - len(row_extended))

                    thesis_data.append(row_extended)
                    seen_this_run.add(tracking_code)
                    print(f"{tracking_code} ذخیره شد.")

                    if not sender_name:
                        error_thesis_data.append(tracking_code)
                    
                    print(f"\n ردیف ذخیره شد. کد رهگیری: {row_extended[1] if len(row_extended) > 1 else 'Unknown'}")
                    print(f"   - مستندات: {'دارد' if attachment_info else 'ندارد'}")
                    print(f"   - صورتجلسات: {'دارد' if meetings_info else 'ندارد'}")

                    # چک کردن ارسال‌کننده برای error_list
                    if not sender_name:
                        error_thesis_data.append(row_extended[1] if len(row_extended) > 1 else 'Unknown')
                        print(f" ارسال‌کننده خالی است!")
                        
                except Exception as e:
                    print(f" خطا در پردازش یک ردیف: {e}")
                    import traceback
                    print(traceback.format_exc())
                    continue

            # ========================================================================
            #  رفتن به صفحه بعدی
            # ========================================================================
            try:
                # پیدا کردن دکمه next (هم برای <a> و هم <button>)
                next_btn = await page.query_selector("li.dt-paging-button:not(.disabled) a.page-link.next, "
                                                     "li.dt-paging-button:not(.disabled) button.page-link.next")

                if not next_btn:
                    print("پایان صفحات، دکمه بعدی غیرفعال است یا پیدا نشد.")
                    break

                print("کلیک روی دکمه صفحه بعد...")
                await next_btn.scroll_into_view_if_needed()
                await next_btn.click()
                await page.wait_for_timeout(4000)  # کمی صبر برای بارگذاری جدول جدید

                # صبر برای تغییر داده‌های جدول (تا ردیف‌های جدید بیایند)
                await page.wait_for_function(
                    """
                    () => {
                        const rows = document.querySelectorAll('#admin_list_wrapper #admin_list tbody tr');
                        return rows.length > 0 && !Array.from(rows).some(r => r.innerText.includes('در حال بارگذاری'));
                    }
                    """,
                    timeout=30000
                )

                print("صفحه بعدی بارگذاری شد.\n")

            except Exception as e:
                print(f" خطا در کلیک روی صفحه بعد: {e}")
                break


    except Exception as e:
        print(f"Error in crawl_thesis: {str(e)}")
        import traceback
        print(traceback.format_exc())
        try:
            await page.screenshot(path="error_screenshot.png")
        except Exception:
            pass


        raise
    # ========================================================================
    # ذخیره فایل CSV
    # ========================================================================
    today_value = datetime.today().strftime('%Y-%m-%d')
    print(today_value)

    if thesis_data:

        # df_thesis = pd.DataFrame(thesis_data, columns=thesis_columns_head)
        new_df_thesis = pd.DataFrame(thesis_data, columns=thesis_columns_head)
        print(f"\n تعداد رکوردهای جدید: {len(new_df_thesis)}")
        
        # بعد از ایجاد دیتافریم اولیه ستون های اضافی که مانند ستون جزییات داده ای ندارد حذف کنید.
        # df_thesis['نام و نام خانوادگی دانشجو'] = df_thesis['نام دانشجو'].fillna("") + " " + df_thesis['نام خانوادگی دانشجو'].fillna("")
        new_df_thesis_processed = processing_data(new_df_thesis, cities_clean, provinces, university_to_city)
        
        final_columns = ['کد رهگیری', 'عنوان', 'نام و نام خانوادگی دانشجو', 
                         'استاد', 'جایگاه', 'موقعیت', 'تاریخ تغییر موقعیت',
                        'تاریخ ارسال', 'دانشگاه/ موسسه', 'مقطع پایان نامه', 
                        'کد سامانه قدیم', 'هزینه آزمایشگاهی دارد؟', 
                        'دارای تاییدیه', 'مرکز هدف', 'ارسال کننده', 
                        'استاد راهنما اول', 'استاد راهنما دوم',
                        'استاد مشاور اول', 'استاد مشاور دوم', 
                        'عنوان انگلیسی', 'تخصص', 'تاریخ ثبت اولیه', 
                        'زمان مورد نیاز', 'مرتبط با کدام محور تخصصی صنعت فولاد',
                        'چکیده', 'نوآوری طرح', 'توضیحات', 
                        'پست الکترونیک استاد راهنمای اول',
                        'پست الکترونیک استاد راهنمای دوم', 
                        'پست الکترونیک استاد مشاور اول',
                        'پست الکترونیک استاد مشاور دوم',
                        'پیوست‌ها',
                        'مستندات',
                        'جزییات صورتجلسات', 'شهر', 'استان']
        
        # ذخیره ستون هایی که وجود دارند.
        print(">>> DEBUG: قبل از انتخاب ستون‌ها")
        available_columns = [c for c in final_columns if c in new_df_thesis_processed.columns]
        new_df_thesis_processed_final = new_df_thesis_processed[available_columns]
        print(">>> DEBUG: بعد از انتخاب ستون‌ها، قبل از concat")

        # concat two dataframes
        if old_full_thesis_df is not None:
            print(f">>> DEBUG: old_full_thesis_df shape = {old_full_thesis_df.shape}")
            final_thesis_df = pd.concat([old_full_thesis_df, new_df_thesis_processed_final], ignore_index=True)
            print(f" در تاریخ {today_value} پایان نامه‌ها بررسی و به روز رسانی با موفقیت انجام شد.")
            print(f"تعداد {len(new_df_thesis_processed_final)} سطر جدید در پایان نامه‌ها ثبت شده بود که با موفقیت ذخیره شدند.")
            print(">>> DEBUG: بعد از concat، قبل از drop_duplicates")
            final_thesis_df = final_thesis_df.drop_duplicates(subset = ['کد رهگیری'], keep='first')
            print(">>> DEBUG: بعد از drop_duplicates")

        else:
            final_thesis_df = new_df_thesis_processed_final
            print("داده جدیدی در پایان نامه‌ها ثبت نشده بود.")
        print(">>> DEBUG: final_thesis_df آماده شد")

        
        # This filename is for processed data so we add process to name of that
        file_name = f"{today_value}_full_thesis_data.csv"

        # out_dir = Path(r"E:\MSTID_Project\Finall_MSTID_Crawling_DownloadFiles\Data")
        out_dir = Path(r"/root/safavi/Crawling/data/crawled_data")
        out_dir.mkdir(parents=True, exist_ok=True)

        # This dataframe has processed data to save it 
        print(">>> DEBUG: قبل از to_csv")
        final_thesis_df.to_csv(out_dir / file_name, index=False, encoding="utf-8-sig")
        print(">>> DEBUG: بعد از to_csv - فایل با موفقیت روی دیسک نوشته شد")
        print(f" فایل ذخیره شد: {out_dir / file_name}")
        print("OK df_thesis created successfully")
        print(f" تعداد خطاها: {len(error_thesis_data)}")

        if error_thesis_data:
            print(f"   کدهای رهگیری با خطا: {error_thesis_data}")
            
    else:
        # ================= FIX START: NO NEW THESIS DATA =================
        # اگر داده جدیدی نیست ولی دیتاست قبلی وجود دارد، نسخه امروز واقعاً ذخیره شود.
        if old_full_thesis_df is not None and not old_full_thesis_df.empty:
            out_dir = Path(r"/root/safavi/Crawling/data/crawled_data")
            out_dir.mkdir(parents=True, exist_ok=True)
            file_name = f"{today_value}_full_thesis_data.csv"
            final_thesis_df.to_csv(out_dir / file_name, index=False, encoding="utf-8-sig")
            print(f"رکورد جدیدی نبود؛ نسخه کامل قبلی در {out_dir / file_name} ذخیره شد.")
        else:
            error = RuntimeError("نه داده جدیدی از پایان‌نامه‌ها استخراج شد و نه دیتاست قبلی موجود است.")
            status.stage_error(step="thesis", error=error, fatal=True)
            raise error
        # ================= FIX END: NO NEW THESIS DATA =================

    # ================= FIX START: REGISTER SAVED THESIS FILE =================
    # فقط پس از ذخیره موفق فایل، نتیجه Thesis ثبت می‌شود.
    # OCR باید از مسیر برگشتی این تابع استفاده کند، نه آخرین CSV حدس‌زده‌شده.
    saved_path = out_dir / file_name
    if not saved_path.is_file():
        error = FileNotFoundError(f"فایل خروجی پایان‌نامه‌ها ذخیره نشده است: {saved_path}")
        status.stage_error(step="thesis", error=error, fatal=True)
        raise error

    status.thesis_result(
        count=len(final_thesis_df),
        new_count=len(new_df_thesis),
        error_count=len(set(error_thesis_data)),
        filename=file_name,
        success=(len(error_thesis_data) == 0 and MAX_TEST_PAGES is None)
    )
    # ================= FIX END: REGISTER SAVED THESIS FILE =================

    try:
        if not page.is_closed():
            await page.close()
            print(">>> DEBUG: صفحه با موفقیت بسته شد")
        else:
            print(">>> DEBUG: صفحه از قبل بسته بود")
    except Exception as e:
        print(f">>> DEBUG: خطا در بستن صفحه: {e}")

    print(">>> DEBUG: درست قبل از return نهایی تابع crawl_theses")
    # ================= FIX START: RETURN THESIS CSV PATH =================
    return saved_path
    # ================= FIX END: RETURN THESIS CSV PATH =================