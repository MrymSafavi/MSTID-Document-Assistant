from qdrant_client.models import Filter, FieldCondition
from collections import defaultdict
from qdrant_client.models import Filter, FieldCondition, MatchText
from langchain.embeddings.base import Embeddings
from qdrant_client.http.models import Prefetch
from qdrant_client.models import Filter, FieldCondition, MatchText, MatchTextAny
from qdrant_client.models import (
    Filter,
    FieldCondition,
    MatchText,
    MatchTextAny,
    MatchPhrase,
    Range,
)
from qdrant_client.models import models
from Advance_RAG.config import embeddings, sparse_embeddings, client, COLLECTION

def _build_field_condition(
    key: str,
    value,
):
    conditions: list[FieldCondition] = []

    if value is None:
        return conditions

    if (key == "year" or key == "duration") and isinstance(value, dict):
        conditions.append(
            FieldCondition(
                key=key,
                range=Range(
                    gte=value.get("gte"),
                    lte=value.get("lte"),
                ),
            )
        )
        return conditions
    
    if isinstance(value, list):
        for v in value:
            conditions.append(
                FieldCondition(
                    key=key,
                    match=MatchText(text=str(v)),
                )
            )
        return conditions

    conditions.append(
        FieldCondition(
            key=key,
            # match=MatchTextAny(text_any=str(value)),
            match=MatchText(text=str(value)),
            # match=MatchPhrase(phrase=str(value))
        )
    )

    return conditions

def build_metadata_filter(extra_data):
    
    must_conditions: list[FieldCondition] = []
    should_conditions: list[FieldCondition] = []
    must_not_conditions: list[FieldCondition] = []

    metadata = extra_data.get("metadata", {})
    must_not = extra_data.get("mustnot", {})
    
    if not metadata:
        metadata = {}

    for key, value in metadata.items():
        conditions = _build_field_condition(key, value)
        
        if not conditions:
            continue
        
        if isinstance(value, list):
            should_conditions.extend(conditions)
        else:
            must_conditions.extend(conditions)

    if must_not:
        for key, value in must_not.items():
            conditions = _build_field_condition(key, value)
            must_not_conditions.extend(conditions)
    
    if not must_conditions and not should_conditions and not must_not_conditions:
        return None

    return Filter(must=must_conditions or None, should=should_conditions or None, must_not=must_not_conditions or None)

def retriever_docs(query_extracted_info):
    metadata_filter = build_metadata_filter(query_extracted_info)
    print(metadata_filter)
    if query_extracted_info['semantic'] == None:
        all_results = []
        next_page = None
        while True:
            results, next_page = client.scroll(
            collection_name=COLLECTION,
            scroll_filter=metadata_filter,
            limit=1000, 
            offset=next_page
            )
            all_results.extend(results)
            if next_page is None:
                break
        final_results = []
        final_codes = []
        for doc in all_results:
            if doc.payload["filename"] not in final_codes:
                final_results.append({"chunks": [doc.payload]})
                final_codes.append(doc.payload["filename"])

        return final_results, final_codes
    
    dense_query=embeddings.embed_query(query_extracted_info['semantic'])
    sparse_query = next(sparse_embeddings.query_embed(query_extracted_info['semantic'])).as_object()

    prefetch = [
        Prefetch(
            query=dense_query,
            using="dense",
            limit=100,
            filter=metadata_filter
        ),
        Prefetch(
            query=sparse_query,
            using="sparse",
            limit=100,
            filter=metadata_filter

        ),

    ]
    
    results = client.query_points(
        COLLECTION,
        prefetch=prefetch,
        query=models.RrfQuery(rrf=models.Rrf(weights=[5.0, 0.5])),
        limit=20,
    )
    
    
    thesis_scores = defaultdict(float)
    thesis_chunks = defaultdict(list)

    for p in results.points:
        fname = p.payload["filename"]
        if p.payload["semantic_field"] in ["پرسش", "پاسخ"]:
            if p.payload["semantic_field"] == "پرسش":
                p.payload["پرسش"] = p.payload['semantic_text']
                p.payload["پاسخ"] = p.payload['semantic_text']
        if p.score >= thesis_scores[fname]:
          thesis_scores[fname] = p.score
          thesis_chunks[fname] = []
          thesis_chunks[fname].append(p.payload)

    ranked = sorted(
        thesis_scores.items(),
        key=lambda x: x[1],
        reverse=True
    )

    file_names = []
    final_results = []
    for fname, score in ranked:
      if fname not in file_names and score > 0.4:
        file_names.append(fname)
        final_results.append({
            "filename": fname,
            "score": score,
            "chunks": thesis_chunks[fname]
        })

    return final_results, file_names

def doc_retrieve(extracted_data):
    print("retrieving Related Docs...")
    results, file_names = retriever_docs(extracted_data)
    print(results)
    return results
