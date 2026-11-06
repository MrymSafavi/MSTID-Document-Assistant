"""
 دانلود فایل با استفاده از Playwright
"""

from playwright.async_api import Page
from pathlib import Path
import re
import os
from typing import Optional

# download_directory = r'E:\\MSTID_Project\\Finall_MSTID_Crawling_DownloadFiles\\Download_file'
download_directory = r'/root/safavi/Crawling/data/crawled_download_docs'
os.makedirs(download_directory, exist_ok=True)

async def download_file(
    page: Page,
    href: str,
    part_name: str,
    code_rahgiri: str,
    file_name: str = None,
    download_dir: str = "/root/safavi/Crawling/data/crawled_download_docs"
) -> Optional[str]:
    """
    دانلود فایل با استفاده از session فعال Playwright
    
    Args:
        page: صفحه Playwright فعال (با session لاگین شده)
        href: آدرس نسبی فایل (مثل /download?xyz=...)
        part_name: نام بخش (Thesis, Docs, etc.)
        code_rahgiri: کد رهگیری پایان‌نامه
        file_name: نام فایل (اگر None باشه، از href استخراج می‌شه)
        download_dir: مسیر ذخیره فایل
        
    Returns:
        str: مسیر کامل فایل دانلود شده یا None در صورت خطا
    """
    try:
        print(f"\n شروع دانلود فایل...")
        print(f"   href: {href[:80]}...")
        print(f"   نام: {file_name or 'نامشخص'}")
        
        # ساخت URL کامل
        if href.startswith("http"):
            download_url = href
        elif href.startswith("/"):
            download_url = f"https://rim.msc.ir{href}"
        else:
            download_url = f"https://rim.msc.ir/{href}"
        
        print(f"    URL: {download_url[:100]}...")
        
        # ساخت مسیر ذخیره
        download_path = Path(download_dir)
        download_path.mkdir(parents=True, exist_ok=True)
        
        # تعیین نام فایل
        if file_name:
            # پاکسازی نام فایل از کاراکترهای غیرمجاز
            safe_name = re.sub(r'[<>:"/\\|?*]', '_', file_name)
        else:
            # اگر نام نداشتیم، از href استخراج می‌کنیم
            safe_name = "downloaded_file.pdf"
        
        # نام فایل نهایی با prefix
        final_filename = f"{part_name}_{code_rahgiri}_{safe_name}"
        final_path = download_path / final_filename
        
        print(f"    مسیر ذخیره: {final_path}")
        
        # دانلود با استفاده از Playwright Request API
        # این روش از session و کوکی‌های فعلی استفاده می‌کنه
        print(f"    در حال دانلود...")
        
        response = await page.context.request.get(
            download_url,
            timeout=120000  # 120 ثانیه
        )
        
        print(f"    Status: {response.status}")
        
        # بررسی وضعیت
        if response.status != 200:
            print(f"    خطا: HTTP {response.status}")
            
            # ذخیره HTML برای دیباگ
            if response.status == 403:
                body = await response.body()
                debug_path = download_path / f"debug_403_{code_rahgiri}.html"
                debug_path.write_bytes(body)
                print(f"    HTML خطا ذخیره شد: {debug_path}")
            
            return None
        
        # گرفتن محتوای فایل
        file_content = await response.body()
        file_size = len(file_content)
        
        print(f"    حجم: {file_size:,} بایت")
        
        # بررسی اینکه فایل خیلی کوچیک نباشه (احتمالاً خطا)
        if file_size < 1000:
            print(f"     فایل خیلی کوچیک است (کمتر از 1KB)")
            # ذخیره برای بررسی
            debug_path = download_path / f"debug_small_{code_rahgiri}.html"
            debug_path.write_bytes(file_content)
            print(f"    محتوای فایل ذخیره شد: {debug_path}")
            return None
        
        # ذخیره فایل
        final_path.write_bytes(file_content)
        
        # بررسی نوع فایل
        file_type = "Unknown"
        if file_content[:4] == b'%PDF':
            file_type = "PDF"
        elif file_content[:2] == b'PK':
            file_type = "ZIP/DOCX"
        elif file_content[:4] == b'\xD0\xCF\x11\xE0':
            file_type = "DOC"
        
        print(f"    دانلود موفق!")
        print(f"    نوع فایل: {file_type}")
        print(f"    ذخیره شد: {final_path.name}")
        
        return str(final_path)
        
    except Exception as e:
        print(f"    خطا در دانلود: {e}")
        import traceback
        print(traceback.format_exc())
        return None


# ============================================================
# تابع کمکی برای دانلود با مدیریت retry
# ============================================================

async def download_file_with_retry(
    page: Page,
    href: str,
    part_name: str,
    code_rahgiri: str,
    file_name: str = None,
    download_dir: str = "/root/safavi/Crawling/data/crawled_download_docs",
    max_retries: int = 3
) -> Optional[str]:
    """
    دانلود فایل با قابلیت retry در صورت خطا
    """
    for attempt in range(1, max_retries + 1):
        print(f"\n تلاش {attempt}/{max_retries}")
        
        result = await download_file(
            page=page,
            href=href,
            part_name=part_name,
            code_rahgiri=code_rahgiri,
            file_name=file_name,
            download_dir=download_dir
        )
        
        if result:
            return result
        
        if attempt < max_retries:
            print(f"    صبر 3 ثانیه قبل از تلاش مجدد...")
            import asyncio
            await asyncio.sleep(3)
    
    print(f"    دانلود بعد از {max_retries} تلاش ناموفق بود")
    return None