from Final_Codes.utils import METADATA_FIELDS
from Final_Codes.config import llm

def format_chunks_to_xml(chunks):
    xml_output = ""
    for index, chunk in enumerate(chunks, start=1):
        text = chunk.get('text', '').strip()
        metadata = chunk.get('metadata', {})
        
        file_name = metadata.pop('file_name', f'Unknown_File_{index}')
        
        meta_xml = ""
        for key, value in metadata.items():
            persian_key = METADATA_FIELDS.get(key, key) 
            meta_xml += f"{key}: {value}\n"
            
        chunk_xml = f"""  
<chunk_file_name file_name="{file_name}"> 
<metadata>
    {meta_xml}    
</metadata>
<text>
    {text}
</text>
</chunk_file_name>\n"""
        xml_output += chunk_xml
        
    return xml_output

def build_prompt(question, formatted_chunks_xml):

    prompt = f"""
<system_instructions>
    شما یک دستیار هوش مصنوعی متخصص، دقیق و رسمی هستید. وظیفه شما پاسخ به سوالات کاربر بر اساس اطلاعات استخراج‌شده (Chunks) است.

    قوانین الزامی و سخت‌گیرانه:
    ۱. اتکای مطلق به متن: فقط و فقط از اطلاعات موجود در تگ <context> استفاده کنید. به هیچ وجه از دانش قبلی خود برای پاسخ دادن استفاده نکنید.
    ۲. ارجاع‌دهی دقیق (Citation): برای هر ادعا، جمله یا بخش از پاسخ خود، باید حتماً به فایل منبع ارجاع دهید. 
    - ارجاع باید با استفاده از تگ <کد رهگیری> در قسمت metadata چانک مربوطه مربوط به آن بخش انجام شود.
    - فرمت ارجاع باید به صورت کروشه در انتهای جمله باشد. مثال: "این یک جمله تستی است [6752]." یا "برای حل مشکل پیامک به مخابرات مراجعه کنید [FAQ]."
    ۳. عدم وجود پاسخ: اگر پاسخ سوال کاربر در متن‌های ارائه شده وجود نداشت، صراحتاً بگویید: "بر اساس اطلاعات موجود، پاسخی برای این پرسش یافت نشد."
    ۴. استفاده از فراداده‌ها (Metadata): اطلاعات فراداده با کلیدهای فارسی در اختیار شماست. در صورت مرتبط بودن با سوال کاربر، می‌توانید از آن‌ها در پاسخ خود استفاده کرده و به همان <file_name> ارجاع دهید.
    5.به زبان فارسی، کاملا روان، آرام  و مأدبانه پاسخ کاربر را ارائه کن
    6. اطلاعات کامل و با جزئیات پاسخ ارائه شده به کاربر در قسمت "منابع بازیابی شده" قرار دارد. این مورد را هم در انتهای پاسخ به کاربر اطلاع رسانی کن.
    7. توجه کن اگر هیچ chunk به تو داده نشد و پیام کاربر حالت چت عمومی داشت به صورت زیر پاسخ بده:
        "من فقط یک دستیار پرسش و پاسخ هوشمند مبتنی بر داده های MSTID هستم و امکان گفت و گوی خارج از داده ها را ندارم."
</system_instructions>

<context>
    {formatted_chunks_xml}
</context>

<user_question>
    {question}
</user_question>
"""
    return prompt.strip()

def generate_final_answer(question: str, chunks):
    print("Generating Final Answer...")
    formatted_chunks_xml = format_chunks_to_xml(chunks)
    prompt = build_prompt(question, formatted_chunks_xml)
    with open("prompt.txt", "w", encoding="utf-8") as f:
        f.write(prompt)
    answer = llm.generate(prompt)
    return answer

