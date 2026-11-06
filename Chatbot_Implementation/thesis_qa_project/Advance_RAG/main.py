from extract_question_data_phase import extract_query_info
from retrieve_documents_phase import doc_retrieve
from retrieve_chunk_phase import chunk_retrieve
from generate_llm_answer_phase import generate_final_answer


questions = ["پایان نامه هایی که از شهر اصفهان در حوزه نورد گرم پژوهش انجام داده اند؟", "چرا پیامک برام ارسال نمیشه"]

for idx, question in enumerate(questions):
    print(f"-------- {idx} ---------")
    print("Sending to extract_query_info ....")
    extracted_data = extract_query_info(question)
    print(extracted_data)

    print("Sending to doc_retrieve ....")
    retrieved_docs = doc_retrieve(extracted_data)
    print(retrieved_docs)

    print("Sending to chunk_retrieve ....")
    retrieved_chunks = chunk_retrieve(retrieved_docs, extracted_data)
    print(retrieved_chunks)

    print("Sending to generate_final_answer ....")
    final_answer = generate_final_answer(question, retrieved_chunks)
    print(final_answer)
