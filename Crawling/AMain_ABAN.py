import asyncio
from playwright.async_api import async_playwright
from playwright.async_api import TimeoutError as PlaywrightTimeoutError
import time
from bs4 import BeautifulSoup
from urllib.parse import urljoin
import re
from pathlib import Path

from AFAQ_ABAN import FAQ_crawl
from APriority_data_ABAN import priority_data_crawl
from ASolveCaptcha_ABAN import extract_math_expression
from ALogin_step_ABAN import fill_login_and_captcha
from ACrawling_thesis_data_aban_no_OCR import crawl_theses
from OCR_thesis_document import ocr_and_text_processing
from AStatusManager import status


STATUS_PATH = Path(
    "/root/safavi/Crawling/data/status.json"
)

# --------------------------------------------------------------------------

page_url = "https://rim.msc.ir"

# --------------------------------------------------------------------------

# ================= FIX START: RETRY PAGE NAVIGATION =================

async def goto_with_retry(
    page,
    url,
    max_retries=4,
    timeout=60000,
    wait_seconds=5
):
    """
    باز کردن صفحه با تلاش مجدد در صورت خطای موقت سایت.
    """

    for attempt in range(1, max_retries + 1):

        try:
            print(
                f"Opening {url} - "
                f"Attempt {attempt}/{max_retries}"
            )

            response = await page.goto(
                url,
                wait_until="domcontentloaded",
                timeout=timeout
            )

            if response is not None and response.status >= 500:
                raise RuntimeError(
                    f"Server error: HTTP {response.status}"
                )

            print(f"Page loaded successfully: {page.url}")

            return response

        except Exception as e:

            print(
                f"Navigation failed "
                f"({attempt}/{max_retries}): {e}"
            )

            if attempt == max_retries:
                print("All navigation attempts failed.")
                raise

            delay = wait_seconds * attempt

            print(f"Retrying after {delay} seconds...")

            await asyncio.sleep(delay)

# ================= FIX END: RETRY PAGE NAVIGATION =================


# ---------------------- اجرای کامل کراول به صورت ناهمزمان ----------------------
async def crawling(status):

    # ================= THESIS PATH HANDOFF =================
    thesis_csv_path = None
    # ================= THESIS PATH HANDOFF =================

    async with async_playwright() as p:

        # -------------------- تعریف اولیه متغیرها --------------------
        # این کار باعث می‌شود در finally بتوانیم با اطمینان بررسی کنیم
        # که هر resource ساخته شده است یا خیر.
        browser = None
        context = None
        page = None
        new_tab_priority = None
        new_tab_all_thesis = None

        try:

            # -------------------- اجرای مرورگر --------------------
            browser = await p.chromium.launch(
                channel="chrome",
                headless=True,
                args=["--no-default-browser-check"]
            )

            context = await browser.new_context(
                ignore_https_errors=True
            )

            page = await context.new_page()

            # ==========================================================
            # مرحله اول: ورود به سایت
            # ==========================================================

            print("مرحله 1: ورود به سایت .....")

            await page.goto(
                "https://rim.msc.ir",
                wait_until="domcontentloaded",
                timeout=120000
            )

            print(f"صفحه باز شد: {page.url}")

            await page.wait_for_load_state("networkidle")

            print("Current URL:", page.url)
            print("Page title:", await page.title())

            # ==========================================================
            # بخش اول: سوالات متداول
            # ==========================================================

            await page.get_by_text("سوالات متداول").click()

            print("Clicked on 'سوالات متداول'")

            await page.wait_for_selector(
                "div.toggle.mb-0",
                timeout=20000
            )

            status.set_stage("faq")

            await FAQ_crawl(
                page,
                status
            )

            print("Current URL:", page.url)
            print("Page title:", await page.title())

            # ================= VERIFY FAQ STATUS =================
            if status.data["faq"]["status"] not in ("Success", "PartialSuccess"):
                raise RuntimeError("مرحله FAQ بدون ثبت نتیجه معتبر پایان یافت.")
            # ================= VERIFY FAQ STATUS =================

            print("FAQ saved successfully.....")

            # ==========================================================
            # بخش دوم: فراخوان اولویت‌های پژوهشی
            # ==========================================================

            # ================= ROBUST HOME NAVIGATION =================
            priority_menu = page.get_by_text(
                "فراخوان اولویت های پژوهشی", exact=True
            )
            try:
                print("در حال بازگشت به صفحه اصلی سایت ...")
                await page.goto(
                    "https://rim.msc.ir/",
                    wait_until="domcontentloaded",
                    timeout=60000
                )
            except PlaywrightTimeoutError as e:
                print("Timeout هنگام بازگشت به صفحه اصلی:", e)
                
                # A timeout is recoverable only if the actual menu is visible.
                await priority_menu.wait_for(state="visible", timeout=15000)
            
            print("Current URL:", page.url)
            # ================= ROBUST HOME NAVIGATION =================

            # ================= OPEN PRIORITY MENU =================
            await priority_menu.wait_for(state="visible", timeout=20000)
            await priority_menu.click(timeout=20000)
            priority_bank_link = page.get_by_text(
                "بانک فراخوان اولویت های پژوهشی", exact=True
            ).first
            await priority_bank_link.wait_for(state="visible", timeout=20000)
            # ================= OPEN PRIORITY MENU =================

            # باز شدن بانک فراخوان در تب جدید
            async with context.expect_page() as new_page_info:

                await priority_bank_link.click(timeout=20000)

            new_tab_priority = await new_page_info.value

            await new_tab_priority.wait_for_load_state(
                "domcontentloaded"
            )

            await new_tab_priority.wait_for_selector(
                "#home_tarh tbody tr",
                timeout=30000
            )

            status.set_stage("priority")

            await priority_data_crawl(
                new_tab_priority,
                status
            )

            # ================= FIX START: VERIFY PRIORITY STATUS =================
            if status.data["priority_bank"]["status"] not in ("Success", "PartialSuccess"):
                raise RuntimeError("مرحله Priority بدون ثبت نتیجه معتبر پایان یافت.")
            # ================= FIX END: VERIFY PRIORITY STATUS =================
            print("Priority Data Saved successfully...")
            
            
            # ==========================================================
            # بخش سوم: فرم ورود
            # ==========================================================

            print("صبر کنید تا کاربر لاگین کند ....")

            await page.click(
                "a.kt_signin_toggle"
            )

            await page.wait_for_selector(
                "#username",
                timeout=10000
            )

            # CAPTCHA PATH 
            captcha_screenshot_path = (
                Path(__file__).resolve().parent
                / "captcha_images"
                / "captcha.png"
            )

            await fill_login_and_captcha(
                page=page,

                # بهتر است بعداً username/password
                # از Environment Variable خوانده شوند.
                username="1293083704",
                password="Zz@148844",

                selectors={
                    "username": "#username",
                    "password": "input[name='password']",
                    "captcha_img": "#captcha_image",
                    "captcha_input": "#captcha_code",
                    "submit_btn": "#kt_login_sigin_submit"
                },

                ocr_func=extract_math_expression,

                # screenshot_path="C:/Users/apa2/Desktop/MSTID_Project_Safavi/MSTID_Project_Safavi/latifi/final_crawling_codes/AMain_ABAN.py/captcha.png"
                screenshot_path=str(captcha_screenshot_path)
            )

            print("Login Successfully ......")

            # ==========================================================
            # بخش چهارم: همه پایان‌نامه‌ها
            # ==========================================================

            print("Clicked on 'همه پایان نامه ها'")

            # انتظار برای باز شدن تب جدید
            async with context.expect_page(
                timeout=80000
            ) as new_page_info:

                await page.get_by_role(
                    "link",
                    name="همه پایان نامه ها"
                ).click()

            new_tab_all_thesis = await new_page_info.value

            await new_tab_all_thesis.wait_for_load_state(
                "networkidle",
                timeout=60000
            )

            print(
                f"Loaded page: "
                f"{new_tab_all_thesis.url}"
            )

            # ==========================================================
            # کراول پایان‌نامه‌ها
            # ==========================================================

            status.set_stage("thesis")

            # ================= FIX START: CAPTURE THESIS CSV =================
            thesis_csv_path = await crawl_theses(
                new_tab_all_thesis,
                browser,
                context,
                status
            )
            if thesis_csv_path is None or not Path(thesis_csv_path).is_file():
                raise FileNotFoundError(
                    f"فایل خروجی Thesis برای OCR آماده نیست: {thesis_csv_path}"
                )
            print(f"Thesis CSV for OCR: {thesis_csv_path}")
            # ================= FIX END: CAPTURE THESIS CSV =================

            print("Crawl thesis finished....")

            # کمی صبر قبل از cleanup
            await asyncio.sleep(2)

        # ==============================================================
        # مدیریت خطاهای Crawling
        # ==============================================================

        except Exception as e:

            print(
                "Error occurred: ",
                str(e)
            )

            status.log(
                message=f"خطا در بخش crawling: {e}",
                level="Error",
                step="crawler"
            )

            # اگر تب پایان‌نامه ساخته شده باشد،
            # در صورت خطا از آن screenshot می‌گیریم.
            if new_tab_all_thesis is not None:

                try:

                    if not new_tab_all_thesis.is_closed():

                        await new_tab_all_thesis.screenshot(
                            path="error_screenshot.png"
                        )

                except Exception as screenshot_error:

                    print(
                        "Could not save error screenshot:",
                        screenshot_error
                    )

            # خطا باید به main منتقل شود تا status.fail اجرا شود.
            raise

        # ==============================================================
        # Cleanup
        # این قسمت چه Crawling موفق باشد و چه خطا بدهد اجرا می‌شود.
        # ==============================================================

        finally:

            print("Entering Finally block.....")
            print("Closing Playwright resources .....")

            # ---------------- بستن تب پایان‌نامه ----------------
            if new_tab_all_thesis is not None:

                try:

                    if not new_tab_all_thesis.is_closed():

                        await new_tab_all_thesis.close()

                except Exception as close_error:

                    print(
                        "Error closing thesis tab:",
                        close_error
                    )

            # ---------------- بستن تب Priority ----------------
            if new_tab_priority is not None:

                try:

                    if not new_tab_priority.is_closed():

                        await new_tab_priority.close()

                except Exception as close_error:

                    print(
                        "Error closing priority tab:",
                        close_error
                    )

            # ---------------- بستن Context ----------------
            if context is not None:

                try:

                    await context.close()

                except Exception as close_error:

                    print(
                        "Error closing browser context:",
                        close_error
                    )

            # ---------------- بستن Browser ----------------
            if browser is not None:

                try:

                    await browser.close()

                except Exception as close_error:

                    print(
                        "Error closing browser:",
                        close_error
                    )

            print("Playwright resources closed.")


    # ================= FIX START: RETURN CSV AFTER CLEANUP =================
    return thesis_csv_path
    # ================= FIX END: RETURN CSV AFTER CLEANUP =================

# ======================================================================
# MAIN
# ======================================================================

async def main():

    start_time = time.time()

    print(
        f"Start time is: {start_time}"
    )

    # ================= FIX START: ONE STATUS JSON PATH =================
    # این مسیر باید با مسیر خوانده‌شده توسط سایت یکسان باشد.
    status.status_path = STATUS_PATH
    status.start()
    # ================= FIX END: ONE STATUS JSON PATH =================

    print(
        "Crawling part is starting .... "
    )

    try:

        # ==============================================================
        # Crawling
        # ==============================================================

        status.set_step(
            "crawler",
            "شروع استخراج اطلاعات از سامانه",
            progress=5
        )

        # ================= FIX START: RECEIVE THESIS OUTPUT =================
        thesis_csv_path = await crawling(status)
        if thesis_csv_path is None or not Path(thesis_csv_path).is_file():
            raise FileNotFoundError(
                f"فایل خروجی Thesis برای OCR موجود نیست: {thesis_csv_path}"
            )
        # ================= FIX END: RECEIVE THESIS OUTPUT =================

        print(
            "Crawling Done Successfully .... "
        )

        # ==============================================================
        # OCR
        # ==============================================================

        print(
            "OCR Part is starting .... "
        )

        status.set_step(
            "ocr",
            "شروع پردازش فایل ها و OCR",
            progress=80
        )

        # ================= FIX START: PASS EXACT CSV TO OCR =================
        final_ocr_path = await ocr_and_text_processing(
            status,
            source_csv=thesis_csv_path
        )
        if final_ocr_path is None or not Path(final_ocr_path).is_file():
            raise FileNotFoundError(
                f"فایل نهایی OCR ساخته نشده است: {final_ocr_path}"
            )
        print(f"Final OCR CSV: {final_ocr_path}")
        # ================= FIX END: PASS EXACT CSV TO OCR =================

        print(
            "OCR and text evaluation part Done successfully .... "
        )

        # ==============================================================
        # Finished
        # ==============================================================

        status.finish()

    # ==================================================================
    # اگر Crawling یا OCR خطا بدهد
    # ==================================================================

    except Exception as e:

        status.fail(
            error=e,
            step=status.data.get(
                "current_step"
            )
        )

        # خطا را مخفی نمی‌کنیم
        raise

    # ==================================================================
    # محاسبه زمان اجرا
    # ==================================================================

    finally:

        end_time = time.time()

        print(
            f"End time is: {end_time}"
        )

        duration_time = (
            end_time - start_time
        )

        print(
            f"Duration time is: "
            f"{int(duration_time // 60)} min,"
            f"and {int(duration_time % 60)} sec."
        )


# ======================================================================
# RUN
# ======================================================================

if __name__ == "__main__":

    asyncio.run(
        main()
    )
