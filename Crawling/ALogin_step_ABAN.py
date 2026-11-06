import pandas as pd
import numpy as np
from playwright.async_api import async_playwright, TimeoutError as PWTimeout
import os
import asyncio
from bs4 import BeautifulSoup
from urllib.parse import urljoin
from ASolveCaptcha_ABAN import extract_math_expression

# --------------- Get Default Path ------------------
from pathlib import Path

DEFAULT_CAPTCHA_PATH = (
    Path(__file__).resolve().parent / "captcha.png"
)
# ---------------------------------------------------

async def solve_and_submit_captcha(page, extract_math_expression, 
                                   out_path = None):
    
    # os.makedirs(os.path.dirname(out_path), exist_ok=True)
    
    # ==================== PATH VALIDATION ====================
    if out_path is None:
        out_path = DEFAULT_CAPTCHA_PATH

    out_path = Path(out_path).expanduser().resolve()

    if out_path.exists() and out_path.is_dir():
        raise ValueError(
            f"Captcha path must be a file, not a directory: {out_path}"
        )

    if out_path.suffix.lower() != ".png":
        raise ValueError(
            f"Captcha screenshot must have a .png extension: {out_path}"
        )

    out_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    out_path = str(out_path)
    
    attempt = 0

    while True:
        attempt += 1
        print(f"\nSolving Captcha (attempt {attempt})")

        if os.path.exists(out_path):
            try:
                os.remove(out_path)
                print("Previous captcha image removed.")
            except Exception as e:
                print(f"Warning: could not delete old Captcha ({e})")

        # Get new captcha image
        try:
            captcha_el = await page.query_selector("#captcha_image")
            if not captcha_el:
                raise RuntimeError("CAPTCHA image not found on the page.")
            await captcha_el.screenshot(path=out_path)
            print(f"CAPTCHA image saved to {out_path}")
        except Exception as e:
            print(f"Error taking CAPTCHA screenshot: {e}")
            continue

        # OCR Captcha with SmolVLM
        captcha_result = await extract_math_expression(image_path=out_path)
        print(f"Extracted CAPTCHA: {captcha_result}")

        if captcha_result and any(ch.isdigit() for ch in str(captcha_result)):
            # پر کردن فیلد کپچا
            await page.fill("#captcha_code", str(captcha_result))
            
            # ارسال فرم لاگین
            await page.click("#kt_login_signin_submit")
            print("CAPTCHA filled and login attempted.")

            # منتظر popup خطا (اگر ظاهر شد، یعنی اشتباه)
            try:
                await page.wait_for_selector(".swal2-modal", timeout=5000)  
                print("Error popup detected. Closing it and retrying...")
                
                # کلیک روی دکمه "تایید" برای بستن popup
                await page.click("button.swal2-confirm")  # یا button.btn.btn-success
                await asyncio.sleep(2)  # صبر بیشتر برای بسته شدن popup و رفرش کپچا
                
                # ادامه لوپ برای تلاش بعدی
                continue
            
            except PWTimeout:
                # اگر popup ظاهر نشد، یعنی لاگین موفق
                print("No error popup - assuming login successful.")
                return True
        
        else:
            print("Invalid CAPTCHA result. Retrying...")
            await asyncio.sleep(2)  # صبر کوتاه قبل از retry
    
    # ==================== FIX START: RETRY FAILURE ====================
    # raise RuntimeError(
    #     f"CAPTCHA solving failed after {max_attempts} attempts."
    # )

async def fill_login_and_captcha(page,
                                username, 
                                password, 
                                selectors,
                                ocr_func=None,
                                screenshot_path=None,
                                wait_for_form_timeout=5000):

    # 1. wait for open login form to fill username and password
    try:
        await page.wait_for_selector(selectors['username'], timeout=wait_for_form_timeout)
    except PWTimeout:
        raise RuntimeError("login form can not be open correctly....")

    # 2. fill username and password        
    username_value = "1293083704"
    await page.fill("#username", username_value)

    password_value = "Zz@148844"
    await page.fill("input[name='password']", password_value)

    # 3. Save captcha image and screenshot image of the captcha that loaded on the login form
    await page.wait_for_selector("#captcha_image", timeout=5000)
        
    await solve_and_submit_captcha(page, extract_math_expression, out_path=screenshot_path)

    print("Login successfully....")