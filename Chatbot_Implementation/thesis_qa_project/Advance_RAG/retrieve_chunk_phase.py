from langchain_core.documents import Document
from langchain_classic.retrievers import EnsembleRetriever
from langchain_chroma import Chroma
from langchain_community.retrievers import BM25Retriever
import torch
from Advance_RAG.utils import METADATA_FIELDS, SEMANTIC_FIELDS
from Advance_RAG.config import faq_df
from Advance_RAG.config import text_splitter
from Advance_RAG.config import embeddings, jina_reranker, jina_tokenizer
import ast
import gc
from transformers import AutoModelForSequenceClassification

def chunk_documents(doc):
    return text_splitter.split_text(doc)

def create_chunks(file_record):
    chunks = []
    
    base_metadata = {"file_name": file_record.get("tracking_code", "FAQ")}
    for persian_key, english_key in METADATA_FIELDS.items():
        if persian_key in file_record['full_content'] and file_record['full_content'][persian_key]:
            base_metadata[persian_key] = file_record['full_content'][persian_key]

    for field in SEMANTIC_FIELDS:
        if field in file_record['full_content']:
            if field in ["پرسش", "پاسخ"]:
                if field == "پرسش":
                    q = file_record['full_content']['پرسش']
                    answer = faq_df.loc[faq_df["پرسش"] == q, "پاسخ"].values
                    if len(answer) > 0:
                        a = answer[0]
                elif field == "پاسخ":
                    a = file_record['full_content']['پاسخ']
                    question = faq_df.loc[faq_df["پاسخ"] == a, "پرسش"].values
                    if len(question) > 0:
                        q = question[0]  
                if q or a:
                    qa_content = f"{q}\n{a}"
                    meta = base_metadata.copy()
                    meta["field"] = "پرسش و پاسخ"
                    chunks.append(Document(page_content=qa_content, metadata=meta))
                
            elif field in ['مستندات_ویرایش شده', 'پیوست‌ها_ویرایش شده', 'جزئیات پاپ‌آپ', "جزییات صورتجلسات_پردازش شده", "چکیده"]:
                for chunk_text in chunk_documents(file_record['full_content'][field]):
                    meta = base_metadata.copy()
                    meta["field"] = field
                    chunks.append(
                        Document(page_content=chunk_text, metadata=meta)
                    )
            else:
                meta = base_metadata.copy()
                meta["field"] = field
                chunks.append(
                    Document(page_content=file_record['full_content'][field], metadata=meta)
                )

    return chunks

# def chunk_retrieve(retrieved_files, extracted_data, q):
#     print("Retrieving Related Chunks...")
#     question = extracted_data["semantic"]
#     query_to_use = question if extracted_data["semantic"] else q
    
#     local_chunks = []
#     for file_record in (retrieved_files or [])[:5]:
#         local_chunks.extend(create_chunks(file_record))

    
#     with open("local_chunks_debug.txt", "w", encoding="utf-8") as f:
#         for i, chunk in enumerate(local_chunks):
#             f.write(f"--- Chunk {i+1} ---\n")
#             f.write(f"Metadata: {chunk.metadata}\n")
#             f.write(f"Content:\n{chunk.page_content}\n")
#             f.write("\n" + "="*50 + "\n\n")
    
#     bm25 = BM25Retriever.from_documents(local_chunks)
#     bm25.k = 10
    
#     vector_store = Chroma.from_documents(
#         documents=local_chunks,
#         embedding=embeddings,
#         collection_name="local_temp_store",
#         persist_directory=None 
#     )

#     retriever = vector_store.as_retriever(search_kwargs={"k": 10})
        
#     hybrid = EnsembleRetriever(
#         retrievers=[retriever, bm25],
#         weights=[0.8, 0.2]
#     )
    
#     retrieved_docs = hybrid.invoke(query_to_use)
    
#     # if retrieved_docs:
#     #     # Create pairs of [query, document_text]
#     #     sentence_pairs = [[query_to_use, d.page_content] for d in retrieved_docs]
        
#     #     # Tokenize the pairs
#     #     inputs = jina_tokenizer(
#     #         sentence_pairs,
#     #         padding=True,
#     #         truncation=True,
#     #         max_length=1024, # Adjust based on your memory and chunk sizes
#     #         return_tensors="pt"
#     #     ).to(jina_reranker.device)
        
#     #     # Compute scores using standard forward pass
#     #     with torch.no_grad():
#     #         outputs = jina_reranker(**inputs)
#     #         # The logits are the relevance scores
#     #         scores = outputs.logits.view(-1).float().cpu().tolist()
            
#     #     # Combine docs with their scores and sort descending
#     #     doc_score_pairs = list(zip(retrieved_docs, scores))
#     #     doc_score_pairs.sort(key=lambda x: x[1], reverse=True)
        
#     #     # Extract the sorted documents
#     #     retrieved_docs = [doc for doc, score in doc_score_pairs]

#     cleaned_chunks = [
#         {
#             "text": d.page_content,
#             "metadata": d.metadata
#         }
#         for d in retrieved_docs
#     ]
    
    
#     del vector_store
#     gc.collect()
    
#     return cleaned_chunks
    

def chunk_retrieve(retrieved_files, extracted_data, q, has_full_access=False):
    print("Retrieving Related Chunks...")
    question = extracted_data.get("semantic")
    query_to_use = question if question else q

    # Filter files based on user access level
    allowed_files = []
    for file_record in (retrieved_files or []):
        doc_type = file_record.get("type") or file_record.get("doc_type") or "thesis"
        if has_full_access or doc_type in ["Research_Priority", "faq"]:
            allowed_files.append(file_record)

    local_chunks = []
    for file_record in allowed_files[:5]:
        local_chunks.extend(create_chunks(file_record))

    # Guard clause: If all retrieved docs were theses and user is unauthenticated, local_chunks will be empty
    if not local_chunks:
        return []

    with open("local_chunks_debug.txt", "w", encoding="utf-8") as f:
        for i, chunk in enumerate(local_chunks):
            f.write(f"--- Chunk {i+1} ---\n")
            f.write(f"Metadata: {chunk.metadata}\n")
            f.write(f"Content:\n{chunk.page_content}\n")
            f.write("\n" + "=" * 50 + "\n\n")

    bm25 = BM25Retriever.from_documents(local_chunks)
    bm25.k = 10

    vector_store = Chroma.from_documents(
        documents=local_chunks,
        embedding=embeddings,
        collection_name="local_temp_store",
        persist_directory=None
    )

    retriever = vector_store.as_retriever(search_kwargs={"k": 10})

    hybrid = EnsembleRetriever(
        retrievers=[retriever, bm25],
        weights=[0.8, 0.2]
    )

    retrieved_docs = hybrid.invoke(query_to_use)

    cleaned_chunks = [
        {
            "text": d.page_content,
            "metadata": d.metadata
        }
        for d in retrieved_docs
    ]

    del vector_store
    gc.collect()

    return cleaned_chunks