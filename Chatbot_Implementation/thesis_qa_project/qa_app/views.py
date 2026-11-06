import json
from django.shortcuts import render
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
import pandas as pd
import sys
from pathlib import Path
parent_dir = str(Path(__file__).resolve().parent.parent)
if parent_dir not in sys.path:
    sys.path.append(parent_dir)
from Final_Codes.extract_question_data_phase import extract_query_info
from Final_Codes.retrieve_documents_phase import doc_retrieve
from Final_Codes.retrieve_chunk_phase import chunk_retrieve
from Final_Codes.generate_llm_answer_phase import generate_final_answer
from django.http import StreamingHttpResponse, JsonResponse
import asyncio
import json
import threading
from pathlib import Path
from django.http import JsonResponse
from django.views.decorators.http import require_POST, require_GET
from Crawling.AMain_ABAN import main as run_crawler_main, STATUS_PATH

_crawl_lock = threading.Lock()
_is_crawling = False


def _background_crawl_worker():
    """Runs the async main() function inside its own event loop in a background thread."""
    global _is_crawling
    try:
        asyncio.run(run_crawler_main())
    except Exception as e:
        print(f"Background crawler failed: {e}")
    finally:
        _is_crawling = False
        _crawl_lock.release()


@require_POST
def start_crawl_view(request):
    global _is_crawling

    if not _crawl_lock.acquire(blocking=False):
        return JsonResponse({
            'status': 'already_running',
            'message': 'عملیات کرالینگ در حال حاضر در حال اجراست.'
        }, status=409)

    _is_crawling = True
    thread = threading.Thread(target=_background_crawl_worker, daemon=True)
    thread.start()

    return JsonResponse({
        'status': 'started',
        'message': 'عملیات کرالینگ آغاز شد.'
    })


@require_GET
def crawl_status_view(request):
    status_file = Path(STATUS_PATH)
    if not status_file.is_file():
        return JsonResponse({
            'is_running': _is_crawling,
            'progress': 0,
            'message': 'در انتظار شروع...'
        })

    try:
        with open(status_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return JsonResponse({'is_running': _is_crawling, 'retry': True})

    data['is_running'] = _is_crawling
    return JsonResponse(data)

BASE_DIR = Path(__file__).resolve().parent.parent

DATASET_DIR = BASE_DIR / "Datasets"

merged_df = pd.read_csv(DATASET_DIR / "final_data_merged.csv")
faq_df = pd.read_csv(DATASET_DIR / "2025-10-12_faq_data_cleaned.csv")
priority_df = pd.read_csv(DATASET_DIR / "2025-10-12_priority_data.csv")

merged_df['کد رهگیری'] = merged_df['کد رهگیری'].astype(str)
priority_df['کد رهگیری'] = priority_df['کد رهگیری'].astype(str)


def enrich_retrieved_docs(retrieved_docs):
    
    for doc in retrieved_docs:
        
        doc_score = doc.get('score', 0) 
        
        for chunk in doc.get('chunks', []):
            chunk['score'] = doc_score
            doc_type = chunk.get('type')
            if doc_type in ["thesis", "Research_Priority"]:
                if doc_type == "thesis":
                    tracking_code = str(chunk.get('tracking_code')).replace('.0', '')
                    matched_row = merged_df[merged_df['کد رهگیری'].astype(str).str.replace('.0', '', regex=False) == str(tracking_code)]

                elif doc_type == "Research_Priority":
                    tracking_code = str(chunk.get('tracking_code'))
                    matched_row = priority_df[priority_df['کد رهگیری'].astype(str) == tracking_code]                
                
                if not matched_row.empty:
                    full_info = matched_row.iloc[0].to_dict()
                    cleaned_full_info = {k: ("" if pd.isna(v) else v) for k, v in full_info.items()}
                    chunk['full_content'] = cleaned_full_info
                else:
                    chunk['full_content'] = "اطلاعاتی در فایل CSV یافت نشد."
                    
                chunk['full_content']["کد رهگیری"] = int(float(chunk['full_content']["کد رهگیری"]))
            elif doc_type == "faq":
                semantic_field = chunk.get('semantic_field')
                chunk_text = chunk.get('semantic_text', '')
                
                if semantic_field == "پرسش":
                    matched_row = faq_df[faq_df['پرسش'] == chunk_text]
                    if not matched_row.empty:
                        chunk['full_content'] = {
                            "پرسش": chunk_text,
                            "پاسخ": matched_row.iloc[0]['پاسخ']
                        }
                                                
                elif semantic_field == "پاسخ":
                    matched_row = faq_df[faq_df['پاسخ'] == chunk_text]
                    if not matched_row.empty:
                         chunk['full_content'] = {
                            "پرسش": matched_row.iloc[0]['پرسش'],
                            "پاسخ": chunk_text
                        }
                                                  
            yield chunk
            
def get_full_content_docs(retrieved_docs):
    
    docs = []
    doc_names = []
    for doc in retrieved_docs:
        
        doc_score = doc.get('score', 0) 
        
        for chunk in doc.get('chunks', []):
            
            tc = chunk.get('tracking_code')
            if tc not in doc_names:
                chunk['score'] = doc_score
                doc_type = chunk.get('type')
                if doc_type in ["thesis", "Research_Priority"]:
                    if doc_type == "thesis":
                        tracking_code = str(chunk.get('tracking_code')).replace('.0', '')
                        matched_row = merged_df[merged_df['کد رهگیری'].astype(str).str.replace('.0', '', regex=False) == str(tracking_code)]

                    elif doc_type == "Research_Priority":
                        tracking_code = str(chunk.get('tracking_code'))
                        matched_row = priority_df[priority_df['کد رهگیری'].astype(str) == tracking_code]                
                    
                    if not matched_row.empty:
                        full_info = matched_row.iloc[0].to_dict()
                        cleaned_full_info = {k: ("" if pd.isna(v) else v) for k, v in full_info.items()}
                        chunk['full_content'] = cleaned_full_info
                    else:
                        chunk['full_content'] = "اطلاعاتی در فایل CSV یافت نشد."
                        
                    chunk['full_content']["کد رهگیری"] = int(float(chunk['full_content']["کد رهگیری"]))
                elif doc_type == "faq":
                    semantic_field = chunk.get('semantic_field')
                    chunk_text = chunk.get('semantic_text', '')
                    
                    if semantic_field == "پرسش":
                        matched_row = faq_df[faq_df['پرسش'] == chunk_text]
                        if not matched_row.empty:
                            chunk['full_content'] = {
                                "پرسش": chunk_text,
                                "پاسخ": matched_row.iloc[0]['پاسخ']
                            }
                                                    
                    elif semantic_field == "پاسخ":
                        matched_row = faq_df[faq_df['پاسخ'] == chunk_text]
                        if not matched_row.empty:
                            chunk['full_content'] = {
                                "پرسش": matched_row.iloc[0]['پرسش'],
                                "پاسخ": chunk_text
                            }
                docs.append(chunk)
                doc_names.append(tc)
                                                  
    return docs


def start(question: str, need_final_response):
    extracted_data = extract_query_info(question)
    retrieved_docs = doc_retrieve(extracted_data)
    retrieved_chunks = chunk_retrieve(retrieved_docs, extracted_data)
    
    if need_final_response:
        final_answer = generate_final_answer(question, retrieved_chunks)
    else:
        final_answer = "شما تعیین کردید که به پاسخ نهایی نیاز ندارید/nاسناد بازیابی شده برای شما ارسال شد."
    
    enriched_docs = list(enrich_retrieved_docs(retrieved_docs)) 
    return final_answer, enriched_docs


def home(request):
    """Renders the main HTML page."""
    return render(request, 'qa_app/index.html')


@csrf_exempt 
def ask_question(request):
    if request.method == 'POST':
        data = json.loads(request.body)
        query = data.get('query', '')
        need_final_response = data.get('need_final_response', True)
        
        if not query:
            return JsonResponse({'error': 'Query cannot be empty.'}, status=400)

        def event_stream():
            extracted_data = extract_query_info(query)
            if extracted_data["metadata"] == None and extracted_data["semantic"] == None:
                final_answer = generate_final_answer(query, [])
                for chunk in final_answer:
                        yield json.dumps({"type": "answer", "data": chunk}, ensure_ascii=False) + "\n"
                
            else:
                retrieved_docs = doc_retrieve(extracted_data)                
                enriched_count = 0
                for enriched_chunk in enrich_retrieved_docs(retrieved_docs):
                    enriched_count += 1
                    yield json.dumps({"type": "doc", "data": enriched_chunk}, ensure_ascii=False) + "\n"
                
                if enriched_count == 0:
                    yield json.dumps({"type": "no_docs"}, ensure_ascii=False) + "\n"

                if need_final_response:
                    try:
                        retrieved_docs_with_full_content = get_full_content_docs(retrieved_docs)
                        retrieved_chunks = chunk_retrieve(retrieved_docs_with_full_content, extracted_data, query)
                        if enriched_count != 0:
                            final_answer = generate_final_answer(query, retrieved_chunks)
                        else:
                            final_answer = "برای پرسش مطرح شده، اطلاعاتی در دسترس نیست"
                        for chunk in final_answer:
                            yield json.dumps({"type": "answer", "data": chunk}, ensure_ascii=False) + "\n"
                            
                    except Exception as e:
                        yield json.dumps({"type": "answer", "data": f"\nError: {str(e)}"}, ensure_ascii=False) + "\n"
                else:
                    yield json.dumps({"type": "answer", "data": "شما تعیین کردید که به پاسخ نهایی نیاز ندارید.\nاسناد بازیابی شده برای شما ارسال شد."}, ensure_ascii=False) + "\n"

        return StreamingHttpResponse(event_stream(), content_type="application/x-ndjson")
        
    return JsonResponse({'error': 'Only POST method is allowed.'}, status=405)



import os
import glob
from django.http import FileResponse, Http404
from django.conf import settings

from django.shortcuts import render
import os
import glob
from django.http import FileResponse

def download_pdf(request):
    prefix = request.GET.get('prefix')
    raw_code = request.GET.get('code')

    if not prefix or not raw_code:
        return JsonResponse({'error': 'پارامترهای جستجو ارسال نشده‌اند.'}, status=400)

    try:
        code = str(int(float(raw_code)))
    except ValueError:
        return JsonResponse({'error': 'فرمت کد رهگیری نامعتبر است.'}, status=400)

    # مسیر فایل‌ها (بر اساس تنظیمات پروژه شما)
    pdfs_folder = os.path.join(settings.BASE_DIR, 'pdfs')
    search_pattern = os.path.join(pdfs_folder, f"{prefix}_{code}_*.*")
    files = glob.glob(search_pattern)

    if not files:
        return JsonResponse({'error': 'فایلی با این مشخصات در سرور یافت نشد.'}, status=404)

    file_path = files[0]
    return FileResponse(open(file_path, 'rb'), as_attachment=True)


from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login
from django.contrib.auth.decorators import login_required

def custom_login_view(request):
    error = None
    if request.method == 'POST':
        u = request.POST.get('username')
        p = request.POST.get('password')
        user = authenticate(request, username=u, password=p)
        if user is not None and user.is_superuser:
            login(request, user)
            return redirect('panel_dashboard')
        else:
            error = "نام کاربری یا رمز عبور اشتباه است."
            
    return render(request, 'qa_app/custom_login.html', {'error': error})

@login_required(login_url='panel_login')
def custom_admin_view(request):
    # Ensure only admins can access this page
    if not request.user.is_superuser:
        return redirect('panel_login')
    return render(request, 'qa_app/custom_admin.html')
