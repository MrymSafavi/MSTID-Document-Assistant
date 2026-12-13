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
from Advance_RAG.extract_question_data_phase import extract_query_info
from Advance_RAG.retrieve_documents_phase import doc_retrieve
from Advance_RAG.retrieve_chunk_phase import chunk_retrieve
from Advance_RAG.generate_llm_answer_phase import generate_final_answer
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


from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login

# def custom_login_view(request):
#     if request.method == "POST":
#         username = request.POST.get("username")
#         password = request.POST.get("password")
#         user = authenticate(request, username=username, password=password)
#         if user is not None:
#             login(request, user)
#             next_url = request.GET.get("next") or request.POST.get("next")
#             if next_url:
#                 return redirect(next_url)
#             if user.is_staff or user.is_superuser:
#                 return redirect("panel_dashboard")
#             return redirect("home")
#         return render(request, "login.html", {"error": "نام کاربری یا رمز عبور اشتباه است."})
#     return render(request, "login.html")

def custom_login_view(request):
    error = None
    next_url = request.GET.get('next') or request.POST.get('next')
    if request.method == 'POST':
        u = request.POST.get('username')
        p = request.POST.get('password')
        user = authenticate(request, username=u, password=p)
        if user is not None:
            login(request, user)
            if next_url:
                return redirect(next_url)
            if user.is_superuser:
                return redirect('panel_dashboard')
            return redirect('home') # Replace 'home' with your index URL name
        else:
            error = "نام کاربری یا رمز عبور اشتباه است."

    return render(request, 'qa_app/custom_login.html', {'error': error, 'next': next_url})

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


# def enrich_retrieved_docs(retrieved_docs):
    
#     for doc in retrieved_docs:
        
#         doc_score = doc.get('score', 0) 
        
#         for chunk in doc.get('chunks', []):
#             chunk['score'] = doc_score
#             doc_type = chunk.get('type')
#             if doc_type in ["thesis", "Research_Priority"]:
#                 if doc_type == "thesis":
#                     tracking_code = str(chunk.get('tracking_code')).replace('.0', '')
#                     matched_row = merged_df[merged_df['کد رهگیری'].astype(str).str.replace('.0', '', regex=False) == str(tracking_code)]

#                 elif doc_type == "Research_Priority":
#                     tracking_code = str(chunk.get('tracking_code'))
#                     matched_row = priority_df[priority_df['کد رهگیری'].astype(str) == tracking_code]                
                
#                 if not matched_row.empty:
#                     full_info = matched_row.iloc[0].to_dict()
#                     cleaned_full_info = {k: ("" if pd.isna(v) else v) for k, v in full_info.items()}
#                     chunk['full_content'] = cleaned_full_info
#                 else:
#                     chunk['full_content'] = "اطلاعاتی در فایل CSV یافت نشد."
                    
#                 chunk['full_content']["کد رهگیری"] = int(float(chunk['full_content']["کد رهگیری"]))
#             elif doc_type == "faq":
#                 semantic_field = chunk.get('semantic_field')
#                 chunk_text = chunk.get('semantic_text', '')
                
#                 if semantic_field == "پرسش":
#                     matched_row = faq_df[faq_df['پرسش'] == chunk_text]
#                     if not matched_row.empty:
#                         chunk['full_content'] = {
#                             "پرسش": chunk_text,
#                             "پاسخ": matched_row.iloc[0]['پاسخ']
#                         }
                                                
#                 elif semantic_field == "پاسخ":
#                     matched_row = faq_df[faq_df['پاسخ'] == chunk_text]
#                     if not matched_row.empty:
#                          chunk['full_content'] = {
#                             "پرسش": matched_row.iloc[0]['پرسش'],
#                             "پاسخ": chunk_text
#                         }
                                                  
#             yield chunk

# THESIS_PREVIEW_FIELDS = {
#     "عنوان",
#     "عنوان انگلیسی",
#     "نام دانشجو",
#     "نام خانوادگی دانشجو",
#     "دانشگاه/ موسسه",
#     "مقطع پایان نامه",
#     "کد رهگیری",
#     "چکیده",
# }


# def enrich_retrieved_docs(retrieved_docs, is_authenticated: bool = False):
#     for doc in retrieved_docs:
#         doc_score = doc.get('score', 0)

#         for chunk in doc.get('chunks', []):
#             chunk['score'] = doc_score
#             doc_type = chunk.get('type')

#             if doc_type in ["thesis", "Research_Priority"]:
#                 if doc_type == "thesis":
#                     tracking_code = str(chunk.get('tracking_code')).replace('.0', '')
#                     matched_row = merged_df[
#                         merged_df['کد رهگیری'].astype(str).str.replace('.0', '', regex=False) == str(tracking_code)
#                     ]
#                 else:
#                     tracking_code = str(chunk.get('tracking_code'))
#                     matched_row = priority_df[priority_df['کد رهگیری'].astype(str) == tracking_code]

#                 if not matched_row.empty:
#                     full_info = matched_row.iloc[0].to_dict()
#                     cleaned_full_info = {k: ("" if pd.isna(v) else v) for k, v in full_info.items()}
#                     if "کد رهگیری" in cleaned_full_info and cleaned_full_info["کد رهگیری"] != "":
#                         cleaned_full_info["کد رهگیری"] = int(float(cleaned_full_info["کد رهگیری"]))

#                     # Enforce backend access control for unauthenticated users on theses
#                     if doc_type == "thesis" and not is_authenticated:
#                         chunk['full_content'] = {
#                             k: v for k, v in cleaned_full_info.items() if k in THESIS_PREVIEW_FIELDS
#                         }
#                         chunk['is_restricted'] = True
#                     else:
#                         chunk['full_content'] = cleaned_full_info
#                         chunk['is_restricted'] = False
#                 else:
#                     chunk['full_content'] = "اطلاعاتی در فایل CSV یافت نشد."
#                     chunk['is_restricted'] = (doc_type == "thesis" and not is_authenticated)

#             elif doc_type == "faq":
#                 semantic_field = chunk.get('semantic_field')
#                 chunk_text = chunk.get('semantic_text', '')

#                 if semantic_field == "پرسش":
#                     matched_row = faq_df[faq_df['پرسش'] == chunk_text]
#                     if not matched_row.empty:
#                         chunk['full_content'] = {
#                             "پرسش": chunk_text,
#                             "پاسخ": matched_row.iloc[0]['پاسخ']
#                         }
#                 elif semantic_field == "پاسخ":
#                     matched_row = faq_df[faq_df['پاسخ'] == chunk_text]
#                     if not matched_row.empty:
#                         chunk['full_content'] = {
#                             "پرسش": matched_row.iloc[0]['پرسش'],
#                             "پاسخ": chunk_text
#                         }
#                 chunk['is_restricted'] = False

#             yield chunk


import copy

THESIS_PREVIEW_FIELDS = {
    "عنوان",
    "عنوان انگلیسی",
    "نام دانشجو",
    "نام خانوادگی دانشجو",
    "دانشگاه/ موسسه",
    "مقطع پایان نامه",
    "کد رهگیری",
    "چکیده",
}


def enrich_retrieved_docs(retrieved_docs, is_authenticated: bool = False):
    for doc in retrieved_docs:
        doc_score = doc.get('score', 0)

        for chunk in doc.get('chunks', []):
            chunk['score'] = doc_score
            doc_type = chunk.get('type')

            if doc_type in ["thesis", "Research_Priority"]:
                if doc_type == "thesis":
                    tracking_code = str(chunk.get('tracking_code')).replace('.0', '')
                    matched_row = merged_df[
                        merged_df['کد رهگیری'].astype(str).str.replace('.0', '', regex=False) == str(tracking_code)
                    ]
                elif doc_type == "Research_Priority":
                    tracking_code = str(chunk.get('tracking_code'))
                    matched_row = priority_df[priority_df['کد رهگیری'].astype(str) == tracking_code]

                if not matched_row.empty:
                    full_info = matched_row.iloc[0].to_dict()
                    cleaned_full_info = {k: ("" if pd.isna(v) else v) for k, v in full_info.items()}
                    if "کد رهگیری" in cleaned_full_info and cleaned_full_info["کد رهگیری"] != "":
                        cleaned_full_info["کد رهگیری"] = int(float(cleaned_full_info["کد رهگیری"]))
                    chunk['full_content'] = cleaned_full_info
                else:
                    chunk['full_content'] = "اطلاعاتی در فایل CSV یافت نشد."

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

            # Prepare a safe copy to send to the frontend without mutating the original chunk
            client_chunk = copy.copy(chunk)
            if doc_type == "thesis" and not is_authenticated:
                client_chunk['is_restricted'] = True
                if isinstance(chunk.get('full_content'), dict):
                    client_chunk['full_content'] = {
                        k: v for k, v in chunk['full_content'].items() if k in THESIS_PREVIEW_FIELDS
                    }
            else:
                client_chunk['is_restricted'] = False

            yield client_chunk


# def home(request):
#     """Renders the main HTML page with user authentication state."""
#     return render(request, 'qa_app/index.html', {
#         'is_authenticated': request.user.is_authenticated
#     })

# def home(request):
#     """Renders the main HTML page with user authentication state."""
#     return render(request, 'qa_app/index.html', {
#         'is_authenticated': request.user.is_authenticated
#     })

from django.views.decorators.csrf import ensure_csrf_cookie

@ensure_csrf_cookie
def home(request):
    """Renders the main HTML page with user authentication state."""
    return render(request, 'qa_app/index.html', {
        'is_authenticated': request.user.is_authenticated
    })


# @csrf_exempt
# def ask_question(request):
#     if request.method == 'POST':
#         data = json.loads(request.body)
#         query = data.get('query', '').strip()
#         need_final_response = data.get('need_final_response', True)
#         is_authenticated = request.user.is_authenticated

#         if not query:
#             return JsonResponse({'error': 'Query cannot be empty.'}, status=400)

#         def event_stream():
#             extracted_data = extract_query_info(query)
#             if extracted_data["metadata"] is None and extracted_data["semantic"] is None:
#                 final_answer = generate_final_answer(query, [])
#                 for chunk in final_answer:
#                     yield json.dumps({"type": "answer", "data": chunk}, ensure_ascii=False) + "\n"
#             else:
#                 retrieved_docs = doc_retrieve(extracted_data)
#                 enriched_count = 0

#                 # Stream all retrieved documents (with thesis full_content restricted if logged out)
#                 for enriched_chunk in enrich_retrieved_docs(retrieved_docs, is_authenticated=is_authenticated):
#                     enriched_count += 1
#                     yield json.dumps({"type": "doc", "data": enriched_chunk}, ensure_ascii=False) + "\n"

#                 if enriched_count == 0:
#                     yield json.dumps({"type": "no_docs"}, ensure_ascii=False) + "\n"

#                 if need_final_response:
#                     try:
#                         retrieved_docs_with_full_content = get_full_content_docs(retrieved_docs)

#                         # Filter out 'thesis' documents before sending chunks to the LLM if user is not logged in
#                         if not is_authenticated:
#                             llm_allowed_docs = [
#                                 d for d in retrieved_docs_with_full_content
#                                 if d.get('type') != 'thesis'
#                             ]
#                         else:
#                             llm_allowed_docs = retrieved_docs_with_full_content

#                         if enriched_count == 0:
#                             final_answer = ["برای پرسش مطرح شده، اطلاعاتی در دسترس نیست."]
#                         elif not llm_allowed_docs:
#                             # Only theses were found, and the user is not logged in
#                             final_answer = [
#                                 "برای پرسش مطرح شده، تنها اسنادی در دسته‌بندی «پایان‌نامه» یافت شد. "
#                                 "به دلیل عدم ورود به حساب کاربری، امکان تولید پاسخ مبتنی بر محتوای پایان‌نامه‌ها وجود ندارد. "
#                                 "لطفاً برای دسترسی کامل وارد حساب کاربری خود شوید."
#                             ]
#                         else:
#                             retrieved_chunks = chunk_retrieve(llm_allowed_docs, extracted_data, query)
#                             final_answer = generate_final_answer(query, retrieved_chunks)

#                         for chunk in final_answer:
#                             yield json.dumps({"type": "answer", "data": chunk}, ensure_ascii=False) + "\n"

#                     except Exception as e:
#                         yield json.dumps({"type": "answer", "data": f"\nError: {str(e)}"}, ensure_ascii=False) + "\n"
#                 else:
#                     yield json.dumps({
#                         "type": "answer",
#                         "data": "شما تعیین کردید که به پاسخ نهایی نیاز ندارید.\nاسناد بازیابی شده برای شما ارسال شد."
#                     }, ensure_ascii=False) + "\n"

#         return StreamingHttpResponse(event_stream(), content_type="application/x-ndjson")

#     return JsonResponse({'error': 'Only POST method is allowed.'}, status=405)

@csrf_exempt
def ask_question(request):
    if request.method == 'POST':
        data = json.loads(request.body)
        query = data.get('query', '').strip()
        need_final_response = data.get('need_final_response', True)
        is_authenticated = request.user.is_authenticated

        if not query:
            return JsonResponse({'error': 'Query cannot be empty.'}, status=400)

        def event_stream():
            extracted_data = extract_query_info(query)
            if extracted_data["metadata"] is None and extracted_data["semantic"] is None:
                final_answer = generate_final_answer(query, [])
                for chunk in final_answer:
                    yield json.dumps({"type": "answer", "data": chunk}, ensure_ascii=False) + "\n"
            else:
                retrieved_docs = doc_retrieve(extracted_data)
                enriched_count = 0

                # Stream all retrieved documents (with thesis full_content restricted if logged out)
                for enriched_chunk in enrich_retrieved_docs(retrieved_docs, is_authenticated=is_authenticated):
                    enriched_count += 1
                    yield json.dumps({"type": "doc", "data": enriched_chunk}, ensure_ascii=False) + "\n"

                if enriched_count == 0:
                    yield json.dumps({"type": "no_docs"}, ensure_ascii=False) + "\n"

                if need_final_response:
                    try:
                        retrieved_docs_with_full_content = get_full_content_docs(retrieved_docs)

                        # Filter out 'thesis' documents before sending chunks to the LLM if user is not logged in
                        allowed_docs = [
                            d for d in retrieved_docs_with_full_content
                            if isinstance(d.get('full_content'), dict)
                            and (is_authenticated or d.get('type') != 'thesis')
                        ]

                        if enriched_count == 0:
                            final_answer = "برای پرسش مطرح شده، اطلاعاتی در دسترس نیست"
                        elif not allowed_docs:
                            final_answer = [
                                "برای پرسش مطرح شده، تنها اسنادی در دسته‌بندی «پایان‌نامه» یافت شد. "
                                "به دلیل عدم ورود به حساب کاربری، امکان تولید پاسخ مبتنی بر محتوای پایان‌نامه‌ها وجود ندارد. "
                                "لطفاً برای دسترسی کامل وارد حساب کاربری خود شوید."
                            ]
                        else:
                            chunks = chunk_retrieve(allowed_docs, extracted_data, query)
                            final_answer = generate_final_answer(query, chunks)

                        for chunk in final_answer:
                            yield json.dumps({"type": "answer", "data": chunk}, ensure_ascii=False) + "\n"

                    except Exception as e:
                        yield json.dumps({"type": "answer", "data": f"\nError: {str(e)}"}, ensure_ascii=False) + "\n"
                else:
                    yield json.dumps({
                        "type": "answer",
                        "data": "شما تعیین کردید که به پاسخ نهایی نیاز ندارید.\nاسناد بازیابی شده برای شما ارسال شد."
                    }, ensure_ascii=False) + "\n"

        return StreamingHttpResponse(event_stream(), content_type="application/x-ndjson")

    return JsonResponse({'error': 'Only POST method is allowed.'}, status=405)
            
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


# def home(request):
#     """Renders the main HTML page."""
#     return render(request, 'qa_app/index.html')


# @csrf_exempt 
# def ask_question(request):
#     if request.method == 'POST':
#         data = json.loads(request.body)
#         query = data.get('query', '')
#         need_final_response = data.get('need_final_response', True)
        
#         if not query:
#             return JsonResponse({'error': 'Query cannot be empty.'}, status=400)

#         def event_stream():
#             extracted_data = extract_query_info(query)
#             if extracted_data["metadata"] == None and extracted_data["semantic"] == None:
#                 final_answer = generate_final_answer(query, [])
#                 for chunk in final_answer:
#                         yield json.dumps({"type": "answer", "data": chunk}, ensure_ascii=False) + "\n"
                
#             else:
#                 retrieved_docs = doc_retrieve(extracted_data)                
#                 enriched_count = 0
#                 for enriched_chunk in enrich_retrieved_docs(retrieved_docs):
#                     enriched_count += 1
#                     yield json.dumps({"type": "doc", "data": enriched_chunk}, ensure_ascii=False) + "\n"
                
#                 if enriched_count == 0:
#                     yield json.dumps({"type": "no_docs"}, ensure_ascii=False) + "\n"

#                 if need_final_response:
#                     try:
#                         retrieved_docs_with_full_content = get_full_content_docs(retrieved_docs)
#                         retrieved_chunks = chunk_retrieve(retrieved_docs_with_full_content, extracted_data, query)
#                         if enriched_count != 0:
#                             final_answer = generate_final_answer(query, retrieved_chunks)
#                         else:
#                             final_answer = "برای پرسش مطرح شده، اطلاعاتی در دسترس نیست"
#                         for chunk in final_answer:
#                             yield json.dumps({"type": "answer", "data": chunk}, ensure_ascii=False) + "\n"
                            
#                     except Exception as e:
#                         yield json.dumps({"type": "answer", "data": f"\nError: {str(e)}"}, ensure_ascii=False) + "\n"
#                 else:
#                     yield json.dumps({"type": "answer", "data": "شما تعیین کردید که به پاسخ نهایی نیاز ندارید.\nاسناد بازیابی شده برای شما ارسال شد."}, ensure_ascii=False) + "\n"

#         return StreamingHttpResponse(event_stream(), content_type="application/x-ndjson")
        
#     return JsonResponse({'error': 'Only POST method is allowed.'}, status=405)

# def ask_question(request):
#     body = json.loads(request.body)
#     query = body.get("query", "")
#     need_final_response = body.get("need_final_response", True)

#     has_full_access = user_has_full_access(request.user)

#     def event_stream():
#         # 1. Extract query info & retrieve docs (your existing pipeline)
#         extracted_data = extract_query_info(query)  # Your query analyzer
#         retrieved_files = doc_retrieve(extracted_data)

#         if not retrieved_files:
#             yield json.dumps({"type": "no_docs"}) + "\n"
#             return

#         # 2. Stream access warning banner if user does not have full access
#         if not has_full_access:
#             yield json.dumps({
#                 "type": "access_warning",
#                 "message": "⚠️ شما به عنوان کاربر مهمان وارد شده‌اید. پاسخ نهایی تنها بر اساس «فراخوان اولویت‌های پژوهشی» و «سوالات متداول» تولید می‌شود. برای دسترسی به متن کامل پایان‌نامه‌ها و مشاهده جزئیات بیشتر، لطفاً وارد حساب کاربری خود شوید."
#             }) + "\n"

#         # 3. Stream documents to UI (sanitized if unauthenticated)
#         for doc in retrieved_files:
#             doc_to_send = doc if has_full_access else sanitize_doc_for_public_user(doc)
#             if has_full_access:
#                 doc_to_send["is_locked"] = False
#             yield json.dumps({"type": "doc", "data": doc_to_send}) + "\n"

#         # 4. Generate final LLM response using ONLY allowed chunks
#         if need_final_response:
#             chunks = chunk_retrieve(
#                 retrieved_files,
#                 extracted_data,
#                 query,
#                 has_full_access=has_full_access
#             )

#             if not chunks:
#                 yield json.dumps({
#                     "type": "answer",
#                     "data": "مدارک مرتبط با پرسش شما در بخش «پایان‌نامه‌ها» یافت شد، اما برای دریافت پاسخ تحلیلی از محتوای پایان‌نامه‌ها نیاز به **ورود به حساب کاربری** دارید."
#                 }) + "\n"
#                 return

#             # Stream your LLM response chunks as before
#             for token in generate_final_answer(query, chunks):
#                 yield json.dumps({"type": "answer", "data": token}) + "\n"

#     return StreamingHttpResponse(event_stream(), content_type="application/x-ndjson")

from django.http import JsonResponse
from django.contrib.auth import authenticate, login, logout
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import ensure_csrf_cookie


@ensure_csrf_cookie
def home(request):
    """Renders the main HTML page with user authentication state."""
    return render(request, 'qa_app/index.html', {
        'is_authenticated': request.user.is_authenticated
    })


@require_POST
def ajax_login_view(request):
    """Authenticates user via JSON fetch without leaving the Q&A page."""
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'فرمت درخواست نامعتبر است.'}, status=400)

    username = data.get('username', '').strip()
    password = data.get('password', '')

    user = authenticate(request, username=username, password=password)
    if user is not None:
        login(request, user)
        display_name = user.get_full_name().strip() or user.username
        return JsonResponse({
            'success': True,
            'display_name': display_name,
            'is_superuser': user.is_superuser,
        })

    return JsonResponse({
        'success': False,
        'error': 'نام کاربری یا رمز عبور اشتباه است.'
    }, status=401)
    
@csrf_exempt
def ask_question(request):
    if request.method == 'POST':
        data = json.loads(request.body)
        query = data.get('query', '').strip()
        need_final_response = data.get('need_final_response', True)
        is_authenticated = request.user.is_authenticated

        if not query:
            return JsonResponse({'error': 'Query cannot be empty.'}, status=400)

        def event_stream():
            extracted_data = extract_query_info(query)
            if extracted_data["metadata"] is None and extracted_data["semantic"] is None:
                final_answer = generate_final_answer(query, [])
                for chunk in final_answer:
                    yield json.dumps({"type": "answer", "data": chunk}, ensure_ascii=False) + "\n"
            else:
                retrieved_docs = doc_retrieve(extracted_data)
                enriched_count = 0

                # Stream all retrieved documents (with thesis full_content restricted if logged out)
                for enriched_chunk in enrich_retrieved_docs(retrieved_docs, is_authenticated=is_authenticated):
                    enriched_count += 1
                    yield json.dumps({"type": "doc", "data": enriched_chunk}, ensure_ascii=False) + "\n"

                if enriched_count == 0:
                    yield json.dumps({"type": "no_docs"}, ensure_ascii=False) + "\n"

                if need_final_response:
                    try:
                        retrieved_docs_with_full_content = get_full_content_docs(retrieved_docs)

                        # Filter out 'thesis' documents before sending chunks to the LLM if user is not logged in
                        # if not is_authenticated:
                        #     llm_allowed_docs = [
                        #         d for d in retrieved_docs_with_full_content
                        #         if d.get('type') != 'thesis'
                        #     ]
                        # else:
                        #     llm_allowed_docs = retrieved_docs_with_full_content

                        # if enriched_count == 0:
                        #     final_answer = ["برای پرسش مطرح شده، اطلاعاتی در دسترس نیست."]
                        # elif not llm_allowed_docs:
                        #     # Only theses were found, and the user is not logged in
                        #     final_answer = [
                        #         "برای پرسش مطرح شده، تنها اسنادی در دسته‌بندی «پایان‌نامه» یافت شد. "
                        #         "به دلیل عدم ورود به حساب کاربری، امکان تولید پاسخ مبتنی بر محتوای پایان‌نامه‌ها وجود ندارد. "
                        #         "لطفاً برای دسترسی کامل وارد حساب کاربری خود شوید."
                        #     ]
                        # else:
                        #     retrieved_chunks = chunk_retrieve(llm_allowed_docs, extracted_data, query)
                        #     final_answer = generate_final_answer(query, retrieved_chunks)

                        allowed_docs = [
                            d for d in retrieved_docs_with_full_content
                            if isinstance(d.get('full_content'), dict)
                            and (is_authenticated or d.get('type') != 'thesis')
                        ]

                        if enriched_count == 0:
                            final_answer = "برای پرسش مطرح شده، اطلاعاتی در دسترس نیست"
                        elif not allowed_docs:
                            final_answer = [
                                "برای پرسش مطرح شده، تنها اسنادی در دسته‌بندی «پایان‌نامه» یافت شد. "
                                "به دلیل عدم ورود به حساب کاربری، امکان تولید پاسخ مبتنی بر محتوای پایان‌نامه‌ها وجود ندارد. "
                                "لطفاً برای دسترسی کامل وارد حساب کاربری خود شوید."
                            ]
                        else:
                            chunks = chunk_retrieve(allowed_docs, extracted_data, query)
                            final_answer = generate_final_answer(query, chunks)
    
                        for chunk in final_answer:
                            yield json.dumps({"type": "answer", "data": chunk}, ensure_ascii=False) + "\n"

                    except Exception as e:
                        yield json.dumps({"type": "answer", "data": f"\nError: {str(e)}"}, ensure_ascii=False) + "\n"
                else:
                    yield json.dumps({
                        "type": "answer",
                        "data": "شما تعیین کردید که به پاسخ نهایی نیاز ندارید.\nاسناد بازیابی شده برای شما ارسال شد."
                    }, ensure_ascii=False) + "\n"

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
    if not user_has_full_access(request.user):
        return JsonResponse(
            {"error": "برای دانلود فایل‌های پیوست و مستندات، لطفاً ابتدا وارد حساب کاربری خود شوید."},
            status=403
        )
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


# from django.shortcuts import render, redirect
# from django.contrib.auth import authenticate, login
# from django.contrib.auth.decorators import login_required

# def custom_login_view(request):
#     error = None
#     if request.method == 'POST':
#         u = request.POST.get('username')
#         p = request.POST.get('password')
#         user = authenticate(request, username=u, password=p)
#         if user is not None and user.is_superuser:
#             login(request, user)
#             return redirect('panel_dashboard')
#         else:
#             error = "نام کاربری یا رمز عبور اشتباه است."
            
#     return render(request, 'qa_app/custom_login.html', {'error': error})

from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.utils.http import url_has_allowed_host_and_scheme


def custom_login_view(request):
    error = None
    next_url = request.GET.get('next') or request.POST.get('next') or ''

    if request.method == 'POST':
        u = request.POST.get('username')
        p = request.POST.get('password')
        user = authenticate(request, username=u, password=p)
        if user is not None:
            login(request, user)
            # Safely redirect back to the originating page (e.g., '/') if provided
            if next_url and url_has_allowed_host_and_scheme(
                url=next_url,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                return redirect(next_url)

            if user.is_superuser:
                return redirect('panel_dashboard')
            return redirect('home')
        else:
            error = "نام کاربری یا رمز عبور اشتباه است."

    return render(request, 'qa_app/custom_login.html', {
        'error': error,
        'next': next_url,
    })


def custom_logout_view(request):
    logout(request)
    return redirect('home')

@login_required(login_url='panel_login')
def custom_admin_view(request):
    # Ensure only admins can access this page
    if not request.user.is_superuser:
        return redirect('panel_login')
    return render(request, 'qa_app/custom_admin.html')


import copy
import json
from django.http import StreamingHttpResponse, JsonResponse
from django.contrib.auth import authenticate, login, logout
from .models import user_has_full_access

def sanitize_doc_for_public_user(doc):
    """
    Normalizes doc['type'] and doc['full_content'] from chunks if needed,
    then strips restricted modal details and download links for guest users.
    """
    safe_doc = copy.deepcopy(doc)

    # Pull payload from chunks[0] if top-level full_content is missing
    chunks = safe_doc.get("chunks") or []
    first_payload = chunks[0] if chunks and isinstance(chunks[0], dict) else {}

    if "full_content" not in safe_doc or not safe_doc["full_content"]:
        safe_doc["full_content"] = first_payload.get("full_content", first_payload)

    doc_type = (
        safe_doc.get("type")
        or safe_doc.get("doc_type")
        or first_payload.get("type")
        or first_payload.get("doc_type")
        # or _extract_doc_type(safe_doc["full_content"])
    )
    safe_doc["type"] = doc_type
    safe_doc["is_locked"] = True

    full_content = safe_doc.get("full_content", {})
    if not isinstance(full_content, dict):
        return safe_doc

    if doc_type == "thesis":
        abstract = full_content.get("چکیده", "")
        safe_doc["full_content"] = {
            "عنوان": full_content.get("عنوان", ""),
            "عنوان انگلیسی": full_content.get("عنوان انگلیسی", ""),
            "نام دانشجو": full_content.get("نام دانشجو", ""),
            "نام خانوادگی دانشجو": full_content.get("نام خانوادگی دانشجو", ""),
            "دانشگاه/ موسسه": full_content.get("دانشگاه/ موسسه", ""),
            "مقطع پایان نامه": full_content.get("مقطع پایان نامه", ""),
            "کد رهگیری": full_content.get("کد رهگیری", ""),
            "چکیده": abstract[:500] + "..." if len(abstract) > 500 else abstract,
        }
    elif doc_type == "Research_Priority":
        safe_doc["full_content"] = {
            "عنوان": full_content.get("عنوان", ""),
            "کد رهگیری": full_content.get("کد رهگیری", ""),
            "دپارتمان": full_content.get("دپارتمان", ""),
            "کارشناس": full_content.get("کارشناس", ""),
        }

    return safe_doc