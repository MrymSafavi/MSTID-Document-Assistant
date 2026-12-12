# سامانه هوشمند پرسش‌وپاسخ و جستجوی معنایی اسناد پژوهشی (Thesis & Research QA System)

یک سامانه مبتنی بر **Django** و معماری **Advanced RAG (Retrieval-Augmented Generation)** برای جستجوی ترکیبی (Hybrid Search)، بازیابی اسناد و پاسخ‌گویی هوشمند به پرسش‌ها بر بستر پایان‌نامه‌ها، فراخوان‌های اولویت‌های پژوهشی و سوالات متداول (FAQ). این سامانه همچنین شامل ماژول خزش خودکار (Crawling)، پردازش OCR اسناد و سیستم کنترل دسترسی دو سطحی (عمومی و سازمانی) است.

## ویژگی‌های کلیدی

* **جستجوی ترکیبی دو مرحله‌ای (Two-Stage Hybrid Retrieval):**

  * **مرحله اول (Document-Level):** بازیابی اسناد مرتبط از پایگاه داده برداری **Qdrant** با ترکیب بردارهای متراکم (Dense) و پراکنده (Sparse) همراه با الگوریتم **RRF (Reciprocal Rank Fusion)** و فیلترهای فراداده‌ای (Metadata Filtering).

  * **مرحله دوم (Chunk-Level):** ایجاد پایگاه دانش موقت در حافظه با ترکیب **BM25** و جستجوی معنایی (Ensemble Retriever) برای استخراج دقیق‌ترین بخش‌های متن جهت تولید پاسخ نهایی.

* **پاسخ‌گویی جریانی (Streaming Response):** ارسال هم‌زمان مدارک بازیابی‌شده و تولید توکن‌به‌توکن پاسخ مدل زبانی با استفاده از `StreamingHttpResponse` و قالب `NDJSON`.

* **مدیریت دسترسی دو سطحی (Role-Based Access Control):**

  * **کاربران مهمان (سطح عمومی):** دسترسی به جستجو و دریافت پاسخ نهایی صرفاً بر پایه «فراخوان اولویت‌های پژوهشی» و «سوالات متداول» همراه با قفل شدن جزئیات کامل و فایل‌های پیوست پایان‌نامه‌ها.

  * **کاربران احراز هویت‌شده (سطح کامل):** دسترسی کامل به تمام اسناد، متن پایان‌نامه‌ها و دانلود مستندات و پیوست‌ها.

* **پنل مدیریت و خزش خودکار (Admin Crawling & OCR Pipeline):** اجرای غیرمسدودکننده (Asynchronous Background Thread) فرآیند استخراج اطلاعات از سامانه و پردازش OCR همراه با گزارش‌گیری لحظه‌ای پیشرفت عملیات در رابط کاربری.

## معماری و ساختار پوشه‌های پروژه

```
project_root/
├── Crawling/                       # ماژول مستقل خزش وب و پردازش OCR
│   ├── AMain_ABAN.py               # نقطه ورود اصلی فرآیند Crawling و OCR
│   └── ...
├── thesis_qa_project/              # پروژه اصلی Django
│   ├── manage.py
│   ├── thesis_qa_project/
│   │   ├── settings.py             # تنظیمات پروژه و اتصال مسیر ماژول Crawling
│   │   └── urls.py                 # مسیریابی اصلی
│   ├── qa_app/                     # اپلیکیشن اصلی پرسش‌وپاسخ و پنل مدیریت
│   │   ├── models.py               # مدل سطوح دسترسی کاربران (UserAccessProfile)
│   │   ├── admin.py                # تنظیمات پنل ادمین جنگو
│   │   ├── views.py                # اندپوینت‌های جستجو، دانلود، لاگین و وضعیت کرالینگ
│   │   ├── urls.py                 # مسیرهای داخلی اپلیکیشن
│   │   ├── templates/              # قالب‌های HTML (صفحه اصلی، ورود و داشبورد)
│   │   └── static/                 # فایل‌های استاتیک (CSS و JS)
│   └── Advance_RAG/                # هسته موتور بازیابی و پردازش زبان طبیعی
│       ├── config.py               # پیکربندی مدل‌های Embedding، Reranker و اتصال Qdrant
│       ├── retriever.py            # توابع جستجو در Qdrant و بازیابی چانک‌ها
│       └── utils.py                # نگاشت فیلدهای فراداده‌ای و معنایی
└── requirements.txt                # وابستگی‌های پایتون

```

## پیش‌نیازهای سیستم

پیش از شروع نصب، از وجود ابزارها و سرویس‌های زیر بر روی سیستم مقصد اطمینان حاصل کنید:

* **سیستم‌عامل:** لینوکس (توصیه‌شده: Ubuntu 22.04+) یا ویندوز (WSL2)

* **نسخه پایتون:** Python 3.11 یا 3.12

* **پایگاه داده برداری:** Qdrant (به صورت محلی یا از طریق Docker)

* **سرویس مدل زبانی (LLM):** Ollama (به همراه مدل‌های مورد نیاز مانند `gemma4:latest` یا مدل جایگزین تنظیم‌شده در `config.py`)

* **سخت‌افزار پیشنهادی:** حداقل 16 گیگابایت RAM (در صورت اجرای محلی مدل‌های Embedding و Reranker، وجود GPU با حداقل 8 گیگابایت VRAM توصیه می‌شود).

## راهنمای نصب و راه‌اندازی محلی (Local Deployment)

### ۱. دریافت کد منبع و ایجاد محیط مجازی

```
git clone <repository-url>
cd <project-folder>

python3 -m venv venv
source venv/bin/activate  # در ویندوز: venv\Scripts\activate

```

### ۲. نصب کتابخانه‌های مورد نیاز

```
pip install --upgrade pip
pip install -r requirements.txt

```

### ۳. راه‌اندازی سرویس‌های جانبی (Qdrant و Ollama)

* **اجرای Qdrant با داکر:**

```
docker run -d -p 6333:6333 -p 6334:6334 \
    -v $(pwd)/qdrant_storage:/qdrant/storage:z \
    qdrant/qdrant

```

* **بررسی سرویس Ollama و دریافت مدل:**

```
ollama pull gemma4:latest
curl http://127.0.0.1:11434/api/tags

```

### ۴. پیکربندی مسیرها و متغیرهای محیطی

1. در فایل `thesis_qa_project/thesis_qa_project/settings.py`، بررسی کنید که مسیر پوشه خارجی `Crawling` به درستی به `sys.path` اضافه شده باشد:

```
EXTERNAL_ROOT = BASE_DIR.parent.parent
CRAWLING_DIR = EXTERNAL_ROOT / "Crawling"
for path_str in (str(EXTERNAL_ROOT), str(CRAWLING_DIR)):
    if path_str not in sys.path:
        sys.path.insert(0, path_str)

```

2. در فایل `Advance_RAG/config.py`، آدرس اتصال به **Qdrant**، نام کالکشن (`COLLECTION`)، مسیر فایل `FAQ` و آدرس سرور **LLM/Ollama** را متناسب با محیط جدید تنظیم کنید.

3. در فایل `Crawling/AMain_ABAN.py`، اطمینان حاصل کنید که مسیر فایل وضعیت (`STATUS_PATH`) و مسیرهای ذخیره‌سازی خروجی‌ها به صورت مسیر مطلق (Absolute Path) تعریف شده‌اند.

### ۵. ایجاد جداول پایگاه داده و ساخت کاربر مدیر

```
cd thesis_qa_project
python manage.py makemigrations
python manage.py migrate
python manage.py createsuperuser

```

### ۶. اجرای سرور توسعه

```
python manage.py runserver 0.0.0.0:8000

```

پس از اجرا، بخش‌های مختلف سامانه از طریق آدرس‌های زیر در دسترس خواهند بود:

* **رابط کاربری جستجو و پرسش‌وپاسخ:** `http://127.0.0.1:8000/`

* **پنل مدیریت جنگو (مدیریت کاربران و سطوح دسترسی):** `http://127.0.0.1:8000/admin/`

* **ورود و داشبورد مدیریت خزش (Crawling):** `http://127.0.0.1:8000/panel-login/` و `http://127.0.0.1:8000/panel-dashboard/`

## چالش‌ها و نکات فنی استقرار (Challenges & Troubleshooting)

### ۱. بسته شدن ناگهانی برنامه (Silent Termination / Segfault) هنگام استفاده از ChromaDB

**شرح مشکل:**
در زمان استقرار سامانه بر روی سیستم کلاینت، هنگام اجرای تابع `chunk_retrieve` و فراخوانی `Chroma.from_documents(...)` برای ساخت مخزن برداری موقت در حافظه، فرآیند پایتون بدون نمایش هیچ‌گونه خطا یا Traceback در کنسول، به صورت ناگهانی متوقف (Terminated / Exit Code 139 یا 132) می‌شد.

**علت ریشه‌ای (Root Cause):**
کتابخانه `chromadb` در لایه‌های زیرین خود از باینری‌های کامپایل‌شده C/C++ (مانند `hnswlib` و `onnxruntime` یا `sqlite3`) استفاده می‌کند که به مجموعه دستورالعمل‌های پردازنده (CPU Instruction Sets مانند `AVX2` / `AVX-512`) و نسخه کتابخانه‌های سیستمی حساس هستند. زمانی که پردازنده سرور کلاینت (یا ماشین مجازی) فاقد برخی دستورالعمل‌های مورد انتظار باینری از پیش کامپایل‌شده `hnswlib` باشد، کرنل سیستم‌عامل با ارسال سیگنال `SIGILL` (Illegal Instruction) یا `SIGSEGV` (Segmentation Fault) فرآیند پایتون را پیش از آنکه مفسر بتواند استثنایی (Exception) تولید کند، متوقف می‌کند.

**راهکارهای رفع مشکل:**

1. **کامپایل محلی `chroma-hnswlib` روی سیستم مقصد:**
   حذف نسخه باینری آماده و کامپایل مجدد آن متناسب با معماری CPU سیستم کلاینت:

```
pip uninstall -y chroma-hnswlib
pip install --no-binary :all: chroma-hnswlib

```
