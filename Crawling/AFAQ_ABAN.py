import pandas as pd
from datetime import datetime
import asyncio
from playwright.async_api import async_playwright

# ------------------ برای نمایش لاگ اجرا در سایت ------------------------------------
from AStatusManager import status
# ------------------------------------------------------------------------------------

faq_columns = ["پرسش", "پاسخ"]
faq_data = []
error_faq_data = []

# define today value
today_value = datetime.today().strftime('%Y-%m-%d')
print(today_value)

# --------------------- استخراج اطلاعات از بخش سوالات متداول به صورت ناهمزمان ----------------------------
async def extract_faq_questions(page, status):

    # صبر برای لود سوالات
    # await page.wait_for_selector("div.toggle.mb-0", timeout=20000)
        
    faq_list = []
    error_faq = []
        
    try:
        await page.wait_for_selector(
            "div.toggle.mb-0",
            timeout = 20000
        )
        question_blocks = await page.query_selector_all("div.toggle.mb-0")

        for i, question_block in enumerate(question_blocks):
            try:
                # Extract question text
                question_text = await question_block.inner_text()

                # click to open the answer
                await question_block.click()
                await page.wait_for_timeout(500)

                # find 'div' tag to read the answer of the question
                next_sibling = await question_block.evaluate_handle(
                    "(node) => node.nextElementSibling"
                )
                if next_sibling:
                    answer_text = await next_sibling.inner_text()
                else:
                    answer_text = ""

                # this line get question_text that does not have any answer
                if answer_text == "":
                    error_faq.append(question_text)

                faq_list.append({
                    "پرسش": question_text.strip(),
                    "پاسخ": answer_text.strip()
                })
                print(f"سوال {i+1} ثبت شد: {question_text.strip()}")

            except Exception as e:
                print(f"خطا در سوال {i+1}: {e}")

    except Exception as e:
        print(f"خطا در استخراج سوالات متداول: {e}")
    
    return faq_list, error_faq

async def FAQ_crawl(page, status):
    try:
        faq_data, error_faq_data = await extract_faq_questions(page, status)

        # Saving faq_data as csv file
        if faq_data:
            
            df_faq = pd.DataFrame(faq_data)
            
            print(f"تعداد ردیف های جمع آوری شده: {len(faq_data)}")
            
            file_name = f"{today_value}_faq_data.csv"
            
            df_faq.to_csv(f"/root/safavi/Crawling/data/crawled_data/{file_name}", index=False, encoding="utf-8-sig")
            
            print(f"در تاریخ {today_value} بررسی سوالات متداول با موفقیت انجام شد.")
            
            print("OK df_faq created successfully")
            
            print(error_faq_data)

            # ---------------------- انتقال اطلاعات برای نمایش در وضعیت استخراج اطلاعات در سایت -------
            status.faq_result(
                qa_count = len(df_faq),
                error_count = len(error_faq_data),
                filename = file_name
                )
            # -------------------------------------------------------------------------------------------
            
            status.add_file(filename=file_name)

    except Exception as e:
        print("خطا در بخش سوالات: ", e)