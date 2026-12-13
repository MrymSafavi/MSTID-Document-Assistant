from views import merged_df, priority_df, faq_df

# def enrich_retrieved_docs(retrieved_docs, merged_df, faq_df):
#     enriched_results = []
    
#     for doc in retrieved_docs:
#         for chunk in doc.get('chunks', []):
#             doc_type = chunk.get('type')
            
#             if doc_type in ["thesis", "Research_Priority"]:
#                 if doc_type == "thesis":
#                     tracking_code = str(chunk.get('tracking_code')).replace('.0', '')
#                     matched_row = merged_df[merged_df['کد رهگیری'] == tracking_code]
#                 elif doc_type == "Research_Priority":
#                     tracking_code = str(chunk.get('tracking_code'))
#                     matched_row = priority_df[merged_df['کد رهگیری'] == tracking_code]
                
                
#                 if not matched_row.empty:
#                     full_info = matched_row.iloc[0].to_dict()
#                     chunk['full_content'] = full_info
#                 else:
#                     chunk['full_content'] = "اطلاعاتی در فایل CSV یافت نشد."
                    
#             elif doc_type == "faq":
#                 semantic_field = chunk.get('semantic_field')
#                 chunk_text = chunk.get('semantic_field', '')
                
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
                                                  
#             enriched_results.append(chunk)
            
#     return enriched_results


