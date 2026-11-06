import time
import pandas as pd
import json
from utils import parse_extra_data
from retrieve_documents_phase import retrieve
from extract_question_data_phase import extract_query_info
from utils import extract_no_metadata_field
from retrieve_chunk_phase import chunk_retrieve
import ast
from generate_llm_answer_phase import generate_final_answer

def start_doc_retrieval_evaluate(path="./dataset.csv"):
    df = pd.read_csv(path)
    df["Extracted Data"] = df["Extracted Data"].apply(parse_extra_data)
    results = []
    filenames = []
    
    processing_times = []

    for idx, row in df.iterrows():
        print(f"Processing row {idx} ...")
        start = time.time()
        retrieved, file_names = retrieve(row)
        end = time.time()

        elapsed_time = end - start
        print(f"Time taken: {elapsed_time:.4f} seconds")

        results.append(json.dumps(retrieved, ensure_ascii=False))
        filenames.append(file_names)
        processing_times.append(elapsed_time)   

    df["Retrieved Files"] = results
    df["Retrieved Files Name"] = filenames
    df["Processing Time (seconds)"] = processing_times

    df.to_csv("doc_retrieval_evaluaet.csv", index=False)
    

def start_extract_question_data_evaluate(path="small_dataset.csv"):
    df = pd.read_csv(path)
    results = []
    times = []
    for question in df["Question"]:
        start = time.time()
        try:
            extracted = extract_query_info(question)
            print(extracted)
        except Exception as e:
            extracted = {"error": str(e)}
        end = time.time()
        results.append(json.dumps(extracted, ensure_ascii=False))
        times.append(end - start)

    df["LLM_Extracted"] = results
    df["LLM_Time_sec"] = times

    df.to_csv("extarct_question_data_evaluaet.csv", index=False)
    
    
def start_chunk_retrieval_evaluation(path="small_dataset.csv"):
    df = pd.read_csv(path)
    df["Retrieved Files"] = df["Retrieved Files"].apply(ast.literal_eval)

    top_chunks_list = []
    for idx, row in df.iterrows():

        question = extract_no_metadata_field(row["Extracted Data"])

        if question is None:
            print("Warning: no field in no_metadata for row", idx)
            continue

        retrieved_files = row["Retrieved Files"]

        print(100 * "-")
        print(question)
        
        cleaned = chunk_retrieve(retrieved_files)
        top_chunks_list.append(cleaned)
        print("finish\n")

    df["10 top chunks"] = top_chunks_list
    df.to_csv("chunk_retrieval_evaluaet.csv", index=False, encoding="utf-8-sig")

    print("Saved data_with_top_chunks.csv")
    
    
def start_generating_final_RAG_answer(path="top_chunks_chroma_chunk10.csv"):
    
    df = pd.read_csv(path)
    df["10 top chunks"] = df["10 top chunks"].apply(ast.literal_eval)

    llm_answers = []
    llm_times = []
    for idx, row in df.iterrows():
        question = row["Question"]
        chunks = row["10 top chunks"]
        answer, elapsed = generate_final_answer(question, chunks)
        llm_answers.append(answer)
        llm_times.append(elapsed)

    df["LLM Answer"] = llm_answers
    df["LLM Answer Time (seconds)"] = llm_times
    df.to_csv("generate_final_answer_evaluate.csv", index=False, encoding="utf-8-sig")
    print("Saved: data_with_llm_answers.csv")