from retrieve_documents_phase import retrieve
from extract_question_data_phase import extract_query_info
import time
from retrieve_chunk_phase import chunk_retrieve
from generate_llm_answer_phase import generate_final_answer

start = time.time()
retrieved, file_names = retrieve({'Extracted Data':{'metadata': {}, 'semantic': "چرا اطلاعیه ها ارسال نمیشود؟"}})
end = time.time()
print(retrieved)
print("names:")
print(file_names)
print("time: ", end-start)

start = time.time()
extracted_query_info = extract_query_info("پایان نامه های ارشد که از شهر تهران درمورد آلودگی هوا پژوهش انجام دادند.")
end = time.time()
print(extracted_query_info)
print("time: ", end-start)


start = time.time()
retrieved_chunks = chunk_retrieve("", "")
end = time.time()
print(retrieved_chunks)
print("time: ", end-start)

start = time.time()
final_answer = generate_final_answer(question="سلام", chunks=retrieved_chunks)
end = time.time()
print(final_answer)
print("time: ", end-start)



