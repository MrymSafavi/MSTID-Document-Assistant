import asyncio
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError
import pandas as pd
import time
from datetime import datetime

# To read previous dataset file --------------
from pathlib import Path
import os
# ---------------------------------------------

from AClean_Text import clean_text_robust, fix_broken_words, structure_text

priority_columns = [
    "کد رهگیری", "شماره", "عنوان", "وضعیت", "دپارتمان", "تاریخ اعتبار", "کارشناس",
    "جزئیات پاپ‌آپ"
]
priority_data = []
error_priority_data = []

today_value = datetime.today().strftime('%Y-%m-%d')
print(today_value)

# ------------------ برای نمایش لاگ اجرا در سایت ------------------------------------
from AStatusManager import status
# ------------------------------------------------------------------------------------

# ---------------------- خواندن فایل قبلی کراول شده برای جلوگیری از کراول ردیف های تکراری ---------------
def load_existing_tracking_codes():

    """
    خواندن فایل کراول شده ذخیره شده برای جلوگیری از کراول داده‌های تکراری
    
    Returns:
        مجموعه داده ذخیره شده قبلی و لیست تمامی کدهای رهگیری ذخیره شده
    """

    data_dir = Path(r"/root/safavi/Crawling/data/crawled_data")

    priority_files = list(data_dir.glob("*priority_data.csv")) + list(data_dir.glob("*priority_data_partial.csv"))

    if not priority_files:
        print("هیچ فایل قبلی برای priority وجود ندارد و تمام اطلاعات کراول خواهد شد.")
        return set(), None
    

    latest_file = max(priority_files, key=lambda f: f.name)
    print(latest_file)
    old_priority_df = pd.read_csv(latest_file, dtype={"کد رهگیری": str})

    old_tracking_codes = set(old_priority_df['کد رهگیری'].fillna("").astype(str).str.strip().str.replace(".0", "", regex=False))

    print(f"تعداد کدهای موجود و تعداد ردیف های موجود: {len(old_tracking_codes)}")
    print(old_tracking_codes)

    return old_tracking_codes, old_priority_df

# ---------------------- پردازش متن استخراج شده از محتوای پاپ آپ ------------------------------------------
async def post_processed_content(text):

    """
    پردازش متن استخراج شده از جزییات پاپ آپ

    Args:
        text: متن خانم اولیه
    Returns:
        str: متن پردازش شده
    """

    step1 = clean_text_robust(text)
    step2 = fix_broken_words(step1)
    final_clean_text = structure_text(step2)
    
    return final_clean_text

# ---------------------- استخراج اطلاعات از پاپ‌آپ اولویت پژوهشی به صورت ناهمزمان ----------------------
async def extract_popup_fields(page):

    """
    استخراج محتوای پاپ آپ مربوط به هر فراخوان
    
    Args:
        page: object of playwright page
    Returns:
        str: متن خام اطلاعات درج شده در هر پاپ آپ
    """
    
    try:
        await page.wait_for_selector(".modal-content", state="visible", timeout=20000)
        modal = await page.query_selector(".modal-content")
        if not modal:
            print("پاپ‌آپ پیدا نشد.")
            return ""

        # content مقدار اولیه- بدون هیچ پردازشی
        content = await modal.inner_text()
        # print(f"محتوای پاپ‌آپ: {content}")

        # نیاز داریم تا متن خاصل از آن پردازش شده و یک متن بدون تگ های اضافی ذخیره شود.
        processed_content_text = await post_processed_content(content)

        close_btn = await modal.query_selector(".modal-header button, .modal-header span.close")
        if close_btn:
            await close_btn.click()
        else:
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await page.wait_for_timeout(2000)
            close_btn_bottom = await page.query_selector("button:has-text('بستن')")
            if close_btn_bottom:
                await close_btn_bottom.click()
            else:
                print("هیچ دکمه بستنی پیدا نشد")
                await page.keyboard.press("Escape")
        await page.wait_for_selector(".modal-content", state="hidden", timeout=5000)
        await page.wait_for_timeout(5000)  # زمان بیشتر برای پایداری

        # return content if content else ""
        return processed_content_text if processed_content_text else ""
    
    except Exception as e:
        print(f"خطا در استخراج اطلاعات پاپ‌آپ: {e}")
        try:
            await page.keyboard.press("Escape")
            await page.wait_for_timeout(5000)
        except:
            print("ناتوانی در بستن پاپ‌آپ")
        return ""

# ---------------------------- کراول اصلی -----------------------------
async def priority_data_crawl(page, status):
    """استخراج Priority، ذخیره CSV و ثبت وضعیت پس از ذخیره موفق."""
    # ================= FIX START: INITIALIZE RUN =================
    print("شروع فرایند استخراج داده ها .... ")
    priority_data.clear()
    error_priority_data.clear()
    seen_rows = set()
    old_priority_df = None
    existing_tracking_codes = set()
    completed_pagination = False
    data_dir = Path(r"/root/safavi/Crawling/data/crawled_data")
    data_dir.mkdir(parents=True, exist_ok=True)
    # ================= FIX END: INITIALIZE RUN =================

    # ================= FIX START: PRIORITY NETWORK DIAGNOSTICS =================
    def _priority_request_failed(request):
        print(f'[PRIORITY NETWORK FAILED] {request.method} {request.url} failure={request.failure}')

    def _priority_http_error(response):
        if response.status >= 400:
            print(f'[PRIORITY HTTP ERROR] {response.status} {response.url}')

    page.on('requestfailed', _priority_request_failed)
    page.on('response', _priority_http_error)
    # ================= FIX END: PRIORITY NETWORK DIAGNOSTICS =================

    try:
        existing_tracking_codes, old_priority_df = load_existing_tracking_codes()

        while True:
            print("انتظار برای بارگذاری داده‌های جدول")
            # ================= FIX START: DO NOT HIDE TABLE ERRORS =================
            try:
                await page.wait_for_selector(
                    "#home_tarh tbody tr td:nth-child(2)", timeout=15000
                )
            except Exception as e:
                raise RuntimeError("جدول Priority بارگذاری نشد یا قابل خواندن نبود.") from e

            rows = await page.query_selector_all("#home_tarh tbody tr")
            # ================= FIX END: DO NOT HIDE TABLE ERRORS =================

            for i, row in enumerate(rows):
                cells = await row.query_selector_all("td")
                if len(cells) < 7:
                    continue
                base_data = [await cell.inner_text() for cell in cells[:7]]
                if not base_data[1].strip() or not base_data[2].strip():
                    print(f"ردیف {i + 1} ناقص رد شد: {base_data}")
                    continue
                try:
                    int(base_data[0].strip())
                except ValueError:
                    print(f"ردیف {i + 1} با شماره نامعتبر رد شد: {base_data}")
                    continue

                # کد رهگیری مطابق منطق فایل اصلی حفظ شده است؛
                # تطابق با ستون واقعی سایت باید در تست بررسی شود.
                tracking_code = base_data[0].strip()
                if tracking_code in seen_rows:
                    print(f"ردیف {i + 1} با کد تکراری رد شد: {tracking_code}")
                    continue
                if tracking_code in existing_tracking_codes:
                    print(f"قبلا ذخیره شده است: {tracking_code}")
                    continue

                original_data = base_data.copy()
                view_btn = await row.query_selector(
                    ":scope :is(button, a, span):has-text('مشاهده')"
                )
                popup_content = ""
                # ================= FIX START: COUNT POPUP ERRORS =================
                if view_btn:
                    print(f"ردیف {i + 1} - مشاهده برای کد: {tracking_code}")
                    try:
                        await view_btn.click(timeout=15000)
                        popup_content = await extract_popup_fields(page)
                        if not popup_content:
                            error_priority_data.append(tracking_code)
                    except Exception as e:
                        print(f"ردیف {i + 1} - خطا در مشاهده: {e}")
                        error_priority_data.append(tracking_code)
                else:
                    print(f"دکمه مشاهده یافت نشد برای کد: {tracking_code}")
                    error_priority_data.append(tracking_code)
                # ================= FIX END: COUNT POPUP ERRORS =================

                full_row = original_data + [popup_content.strip() if popup_content else ""]
                if len(full_row) >= 7:
                    clean_row = [d.strip() if d is not None else "" for d in full_row[:8]]
                    priority_data.append(clean_row)
                    seen_rows.add(tracking_code)
                    print(f"ردیف {i + 1} با کد {tracking_code} اضافه شد: {clean_row}")

            # ================= FIX START: ROBUST PRIORITY PAGINATION =================
            # تشخیص وضعیت دکمه Next از خود دکمه و والد آن
            next_btn = page.locator('button.page-link.next, a.page-link.next').first
            if await next_btn.count() == 0:
                completed_pagination = True
                print("دکمه صفحه بعد وجود ندارد؛ پایان صفحات.")
                break

            next_disabled = await next_btn.evaluate("""el =>
                el.disabled || el.getAttribute('aria-disabled') === 'true' ||
                el.classList.contains('disabled') ||
                !!el.closest('li.disabled, li[aria-disabled="true"]')
            """)
            if next_disabled:
                completed_pagination = True
                print("صفحه آخر Priority پردازش شد.")
                break

            # فقط بعد از تغییر واقعی جدول، پردازش صفحه بعد آغاز می‌شود.
            current_signature = await page.locator('#home_tarh tbody').inner_text()

            async def wait_for_overlay_clear(timeout=20000):
                # ================= FIX START: CHECK ALL OVERLAYS =================
                await page.wait_for_function("""() =>
                    Array.from(document.querySelectorAll('.blockUI.blockOverlay')).every(el => {
                        const style = getComputedStyle(el);
                        return style.display === 'none' ||
                               style.visibility === 'hidden' ||
                               el.getClientRects().length === 0;
                    })
                """, timeout=timeout)
                # ================= FIX END: CHECK ALL OVERLAYS =================

            # هیچ‌وقت بدون اطمینان از نتیجه، دوباره روی Next کلیک نکن.
            try:
                await wait_for_overlay_clear(timeout=20000)
                await next_btn.click(timeout=15000)
                await page.wait_for_function("""previous => {
                    const body = document.querySelector('#home_tarh tbody');
                    return body && body.innerText.trim() !== previous.trim();
                }""", arg=current_signature, timeout=30000)
                await wait_for_overlay_clear(timeout=20000)
                print('Priority: صفحه بعد بارگذاری و تأیید شد.')
            except PlaywrightTimeoutError as exc:
                # تشخیص اینکه جدول تغییر کرده ولی Overlay باقی مانده یا نه
                current_text = await page.locator('#home_tarh tbody').inner_text()
                overlay_count = await page.locator('.blockUI.blockOverlay:visible').count()
                print(f'Priority pagination timeout; table_changed={current_text.strip() != current_signature.strip()}, visible_overlays={overlay_count}')
                data_dir.mkdir(parents=True, exist_ok=True)
                try:
                    await page.screenshot(path=str(data_dir / 'priority_overlay_timeout.png'), full_page=True)
                except Exception as screenshot_error:
                    print(f'Screenshot failed: {screenshot_error}')
                # ادامه با Overlay فعال ممکن است باعث استخراج اشتباه شود.
                raise RuntimeError(
                    'Priority pagination stalled; saved partial records and stopped safely. '
                    'Check priority_overlay_timeout.png and network logs.'
                ) from exc
            # ================= FIX END: ROBUST PRIORITY PAGINATION =================

        # ================= FIX START: SAVE BEFORE STATUS =================
        data_dir.mkdir(parents=True, exist_ok=True)
        today = datetime.today().strftime("%Y-%m-%d")
        new_count = len(priority_data)

        if priority_data:
            new_df_priority = pd.DataFrame(priority_data, columns=priority_columns)
            if old_priority_df is not None:
                final_priority_df = pd.concat(
                    [old_priority_df, new_df_priority], ignore_index=True
                ).drop_duplicates(subset=["کد رهگیری"], keep="first")
            else:
                final_priority_df = new_df_priority

            file_name = f"{today}_priority_data.csv"
            file_path = data_dir / file_name
            final_priority_df.to_csv(file_path, index=False, encoding="utf-8-sig")
            print(f"فایل Priority ذخیره شد: {file_path}")
        elif old_priority_df is not None:
            # بدون رکورد جدید، همان فایل معتبر قبلی گزارش می‌شود.
            existing_files = list(data_dir.glob("*priority_data.csv"))
            if not existing_files:
                raise FileNotFoundError("فایل قبلی Priority یافت نشد.")
            file_path = max(existing_files, key=lambda f: f.name)
            file_name = file_path.name
            final_priority_df = old_priority_df
            print(f"رکورد جدیدی نبود؛ فایل قبلی حفظ شد: {file_name}")
        else:
            raise RuntimeError("هیچ رکوردی استخراج نشد و فایل قبلی نیز وجود ندارد.")

        if not file_path.is_file():
            raise FileNotFoundError(f"فایل Priority پس از ذخیره پیدا نشد: {file_path}")

        # ثبت موفقیت فقط بعد از ذخیره یا تایید فایل قبلی
        status.priority_result(
            count=len(final_priority_df),
            new_count=new_count,
            error_count=len(error_priority_data),
            filename=file_name,
            success=completed_pagination and len(error_priority_data) == 0,
        )
        print(f"تعداد کل رکوردها: {len(final_priority_df)}")
        print(f"تعداد رکوردهای جدید: {new_count}")
        print(f"تعداد خطاهای جزئی: {len(error_priority_data)}")
        return final_priority_df
        # ================= FIX END: SAVE BEFORE STATUS =================

    except Exception as e:
        # ================= FIX START: SAVE PARTIAL PRIORITY DATA =================
        if priority_data:
            try:
                data_dir.mkdir(parents=True, exist_ok=True)
                partial_df = pd.DataFrame(priority_data, columns=priority_columns)
                if old_priority_df is not None:
                    partial_df = pd.concat([old_priority_df, partial_df], ignore_index=True)
                partial_df = partial_df.drop_duplicates(subset=['کد رهگیری'], keep='first')
                partial_path = data_dir / f"{datetime.today():%Y-%m-%d}_priority_data_partial.csv"
                partial_df.to_csv(partial_path, index=False, encoding='utf-8-sig')
                print(f"Partial Priority data saved: {partial_path}")
            except Exception as save_error:
                print(f"Could not save partial Priority data: {save_error}")
        # ================= FIX END: SAVE PARTIAL PRIORITY DATA =================
        # ================= FIX START: PROPAGATE FAILURE =================
        print("خطا در بخش اولویت پژوهشی:", e)
        status.stage_error(step="priority", error=e, fatal=True)
        raise
        # ================= FIX END: PROPAGATE FAILURE =================
    finally:
        # ================= FIX START: SAFE TAB CLEANUP =================
        try:
            if not page.is_closed():
                await page.close()
                print("تب اولویت های پژوهشی بسته شد.")
        except Exception as close_error:
            print("خطا هنگام بستن تب Priority:", close_error)
        # ================= FIX END: SAFE TAB CLEANUP =================


# import asyncio
# from playwright.async_api import async_playwright
# import pandas as pd
# import time
# from datetime import datetime

# # To read previous dataset file --------------
# from pathlib import Path
# import os
# # ---------------------------------------------

# from AClean_Text import clean_text_robust, fix_broken_words, structure_text

# priority_columns = [
#     "کد رهگیری", "شماره", "عنوان", "وضعیت", "دپارتمان", "تاریخ اعتبار", "کارشناس",
#     "جزئیات پاپ‌آپ"
# ]
# priority_data = []
# error_priority_data = []

# today_value = datetime.today().strftime('%Y-%m-%d')
# print(today_value)

# # ------------------ برای نمایش لاگ اجرا در سایت ------------------------------------
# from AStatusManager import status
# # ------------------------------------------------------------------------------------

# # ---------------------- خواندن فایل قبلی کراول شده برای جلوگیری از کراول ردیف های تکراری ---------------
# def load_existing_tracking_codes():

#     """
#     خواندن فایل کراول شده ذخیره شده برای جلوگیری از کراول داده‌های تکراری
    
#     Returns:
#         مجموعه داده ذخیره شده قبلی و لیست تمامی کدهای رهگیری ذخیره شده
#     """

#     data_dir = Path(r"/root/safavi/Crawling/data/crawled_data")

#     priority_files = list(data_dir.glob("*priority_data.csv"))

#     if not priority_files:
#         print("هیچ فایل قبلی برای priority وجود ندارد و تمام اطلاعات کراول خواهد شد.")
#         return set(), None
    

#     latest_file = max(priority_files, key=lambda f: f.name)
#     print(latest_file)
#     old_priority_df = pd.read_csv(latest_file, dtype={"کد رهگیری": str})

#     old_tracking_codes = set(old_priority_df['کد رهگیری'].fillna("").astype(str).str.strip().str.replace(".0", "", regex=False))

#     print(f"تعداد کدهای موجود و تعداد ردیف های موجود: {len(old_tracking_codes)}")
#     print(old_tracking_codes)

#     return old_tracking_codes, old_priority_df

# # ---------------------- پردازش متن استخراج شده از محتوای پاپ آپ ------------------------------------------
# async def post_processed_content(text):

#     """
#     پردازش متن استخراج شده از جزییات پاپ آپ

#     Args:
#         text: متن خانم اولیه
#     Returns:
#         str: متن پردازش شده
#     """

#     step1 = clean_text_robust(text)
#     step2 = fix_broken_words(step1)
#     final_clean_text = structure_text(step2)
    
#     return final_clean_text

# # ---------------------- استخراج اطلاعات از پاپ‌آپ اولویت پژوهشی به صورت ناهمزمان ----------------------
# async def extract_popup_fields(page):

#     """
#     استخراج محتوای پاپ آپ مربوط به هر فراخوان
    
#     Args:
#         page: object of playwright page
#     Returns:
#         str: متن خام اطلاعات درج شده در هر پاپ آپ
#     """
    
#     try:
#         await page.wait_for_selector(".modal-content", state="visible", timeout=20000)
#         modal = await page.query_selector(".modal-content")
#         if not modal:
#             print("پاپ‌آپ پیدا نشد.")
#             return ""

#         # content مقدار اولیه- بدون هیچ پردازشی
#         content = await modal.inner_text()
#         # print(f"محتوای پاپ‌آپ: {content}")

#         # نیاز داریم تا متن خاصل از آن پردازش شده و یک متن بدون تگ های اضافی ذخیره شود.
#         processed_content_text = await post_processed_content(content)

#         close_btn = await modal.query_selector(".modal-header button, .modal-header span.close")
#         if close_btn:
#             await close_btn.click()
#         else:
#             await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
#             await page.wait_for_timeout(2000)
#             close_btn_bottom = await page.query_selector("button:has-text('بستن')")
#             if close_btn_bottom:
#                 await close_btn_bottom.click()
#             else:
#                 print("هیچ دکمه بستنی پیدا نشد")
#                 await page.keyboard.press("Escape")
#         await page.wait_for_selector(".modal-content", state="hidden", timeout=5000)
#         await page.wait_for_timeout(5000)  # زمان بیشتر برای پایداری

#         # return content if content else ""
#         return processed_content_text if processed_content_text else ""
    
#     except Exception as e:
#         print(f"خطا در استخراج اطلاعات پاپ‌آپ: {e}")
#         try:
#             await page.keyboard.press("Escape")
#             await page.wait_for_timeout(5000)
#         except:
#             print("ناتوانی در بستن پاپ‌آپ")
#         return ""

# # ---------------------------- کراول اصلی -----------------------------
# async def priority_data_crawl(page, status):
#     """استخراج Priority، ذخیره CSV و ثبت وضعیت پس از ذخیره موفق."""
#     # ================= FIX START: INITIALIZE RUN =================
#     print("شروع فرایند استخراج داده ها .... ")
#     priority_data.clear()
#     error_priority_data.clear()
#     seen_rows = set()
#     old_priority_df = None
#     existing_tracking_codes = set()
#     completed_pagination = False
#     data_dir = Path(r"/root/safavi/Crawling/data/crawled_data")
#     # ================= FIX END: INITIALIZE RUN =================

#     try:
#         existing_tracking_codes, old_priority_df = load_existing_tracking_codes()

#         while True:
#             print("انتظار برای بارگذاری داده‌های جدول")
#             # ================= FIX START: DO NOT HIDE TABLE ERRORS =================
#             try:
#                 await page.wait_for_selector(
#                     "#home_tarh tbody tr td:nth-child(2)", timeout=15000
#                 )
#             except Exception as e:
#                 raise RuntimeError("جدول Priority بارگذاری نشد یا قابل خواندن نبود.") from e

#             rows = await page.query_selector_all("#home_tarh tbody tr")
#             # ================= FIX END: DO NOT HIDE TABLE ERRORS =================

#             for i, row in enumerate(rows):
#                 cells = await row.query_selector_all("td")
#                 if len(cells) < 7:
#                     continue
#                 base_data = [await cell.inner_text() for cell in cells[:7]]
#                 if not base_data[1].strip() or not base_data[2].strip():
#                     print(f"ردیف {i + 1} ناقص رد شد: {base_data}")
#                     continue
#                 try:
#                     int(base_data[0].strip())
#                 except ValueError:
#                     print(f"ردیف {i + 1} با شماره نامعتبر رد شد: {base_data}")
#                     continue

#                 # کد رهگیری مطابق منطق فایل اصلی حفظ شده است؛
#                 # تطابق با ستون واقعی سایت باید در تست بررسی شود.
#                 tracking_code = base_data[0].strip()
#                 if tracking_code in seen_rows:
#                     print(f"ردیف {i + 1} با کد تکراری رد شد: {tracking_code}")
#                     continue
#                 if tracking_code in existing_tracking_codes:
#                     print(f"قبلا ذخیره شده است: {tracking_code}")
#                     continue

#                 original_data = base_data.copy()
#                 view_btn = await row.query_selector(
#                     ":scope :is(button, a, span):has-text('مشاهده')"
#                 )
#                 popup_content = ""
#                 # ================= FIX START: COUNT POPUP ERRORS =================
#                 if view_btn:
#                     print(f"ردیف {i + 1} - مشاهده برای کد: {tracking_code}")
#                     try:
#                         await view_btn.click(timeout=15000)
#                         popup_content = await extract_popup_fields(page)
#                         if not popup_content:
#                             error_priority_data.append(tracking_code)
#                     except Exception as e:
#                         print(f"ردیف {i + 1} - خطا در مشاهده: {e}")
#                         error_priority_data.append(tracking_code)
#                 else:
#                     print(f"دکمه مشاهده یافت نشد برای کد: {tracking_code}")
#                     error_priority_data.append(tracking_code)
#                 # ================= FIX END: COUNT POPUP ERRORS =================

#                 full_row = original_data + [popup_content.strip() if popup_content else ""]
#                 if len(full_row) >= 7:
#                     clean_row = [d.strip() if d is not None else "" for d in full_row[:8]]
#                     priority_data.append(clean_row)
#                     seen_rows.add(tracking_code)
#                     print(f"ردیف {i + 1} با کد {tracking_code} اضافه شد: {clean_row}")

#             # ================= FIX START: PAGINATION =================
#             next_btn = page.locator("button.page-link.next")
#             if await next_btn.count() == 0:
#                 completed_pagination = True
#                 print("هیچ صفحه بعدی وجود ندارد...")
#                 break
#             next_class = (await next_btn.first.get_attribute("class") or "").split()
#             if "disabled" in next_class or not await next_btn.first.is_enabled():
#                 completed_pagination = True
#                 print("صفحه آخر Priority پردازش شد.")
#                 break
            
#             # await next_btn.first.click()
            
#             # ================= FIX START: WAIT FOR PRIORITY OVERLAY =================

#             # صبر برای پایان پردازش AJAX و برداشته شدن لایه مسدودکننده
#             await page.locator(".blockUI.blockOverlay").wait_for(
#                 state="hidden",
#                 timeout=60000
#             )

#             # کلیک فقط پس از آزاد شدن صفحه
#             await next_btn.first.click(timeout=20000)

#             # صبر برای پایان بارگذاری احتمالی صفحه بعد
#             await page.locator(".blockUI.blockOverlay").wait_for(
#                 state="hidden",
#                 timeout=60000
#             )

#             # ================= FIX END: WAIT FOR PRIORITY OVERLAY =================
            
#             await page.wait_for_timeout(3000)
#             # ================= FIX END: PAGINATION =================

#         # ================= FIX START: SAVE BEFORE STATUS =================
#         data_dir.mkdir(parents=True, exist_ok=True)
#         today = datetime.today().strftime("%Y-%m-%d")
#         new_count = len(priority_data)

#         if priority_data:
#             new_df_priority = pd.DataFrame(priority_data, columns=priority_columns)
#             if old_priority_df is not None:
#                 final_priority_df = pd.concat(
#                     [old_priority_df, new_df_priority], ignore_index=True
#                 ).drop_duplicates(subset=["کد رهگیری"], keep="first")
#             else:
#                 final_priority_df = new_df_priority

#             file_name = f"{today}_priority_data.csv"
#             file_path = data_dir / file_name
#             final_priority_df.to_csv(file_path, index=False, encoding="utf-8-sig")
#             print(f"فایل Priority ذخیره شد: {file_path}")
#         elif old_priority_df is not None:
#             # بدون رکورد جدید، همان فایل معتبر قبلی گزارش می‌شود.
#             existing_files = list(data_dir.glob("*priority_data.csv"))
#             if not existing_files:
#                 raise FileNotFoundError("فایل قبلی Priority یافت نشد.")
#             file_path = max(existing_files, key=lambda f: f.name)
#             file_name = file_path.name
#             final_priority_df = old_priority_df
#             print(f"رکورد جدیدی نبود؛ فایل قبلی حفظ شد: {file_name}")
#         else:
#             raise RuntimeError("هیچ رکوردی استخراج نشد و فایل قبلی نیز وجود ندارد.")

#         if not file_path.is_file():
#             raise FileNotFoundError(f"فایل Priority پس از ذخیره پیدا نشد: {file_path}")

#         # ثبت موفقیت فقط بعد از ذخیره یا تایید فایل قبلی
#         status.priority_result(
#             count=len(final_priority_df),
#             new_count=new_count,
#             error_count=len(error_priority_data),
#             filename=file_name,
#             success=completed_pagination and len(error_priority_data) == 0,
#         )
#         print(f"تعداد کل رکوردها: {len(final_priority_df)}")
#         print(f"تعداد رکوردهای جدید: {new_count}")
#         print(f"تعداد خطاهای جزئی: {len(error_priority_data)}")
#         return final_priority_df
#         # ================= FIX END: SAVE BEFORE STATUS =================

#     except Exception as e:
#         # ================= FIX START: PROPAGATE FAILURE =================
#         print("خطا در بخش اولویت پژوهشی:", e)
#         status.stage_error(step="priority", error=e, fatal=True)
#         raise
#         # ================= FIX END: PROPAGATE FAILURE =================
#     finally:
#         # ================= FIX START: SAFE TAB CLEANUP =================
#         try:
#             if not page.is_closed():
#                 await page.close()
#                 print("تب اولویت های پژوهشی بسته شد.")
#         except Exception as close_error:
#             print("خطا هنگام بستن تب Priority:", close_error)
#         # ================= FIX END: SAFE TAB CLEANUP =================