import os
import uuid
from qdrant_client import QdrantClient
from qdrant_client.models import PointStruct, VectorParams, Distance
import unicodedata
import re
from qdrant_client.models import PointStruct
import uuid
import os
from qdrant_client.http.models import Distance, SparseVectorParams, VectorParams, Modifier
import csv
import sys
from config import VECTOR_SIZE, embeddings, sparse_embeddings
from utils import METADATA_FIELDS, SEMANTIC_FIELDS, preprocess_fa


def parse_thesis_row(row: dict, type):
    metadata = {}
    semantic_chunks = []

    for col_name, value in row.items():
        if value is None:
            continue
        value = str(value).strip()
        if not value:
            continue

        # METADATA
        metadata['type'] = type
        if col_name in METADATA_FIELDS:
            metadata_key = METADATA_FIELDS[col_name]
            if metadata_key == "status_change_date":
                metadata["year"] = int(value.split("/")[0])
                metadata[metadata_key] = preprocess_fa(value)
            if metadata_key == "duration":
                metadata["duration"] = int(value)
            else:
                metadata[metadata_key] = preprocess_fa(value)
            
        # SEMANTIC
        if col_name in SEMANTIC_FIELDS:
            semantic_chunks.append({
                "field": col_name,
                "text": preprocess_fa(value)
            })

    return metadata, semantic_chunks

client = QdrantClient(path="./hybrid_Thesis_new_total_data_V2")
COLLECTION = "hybrid_Thesis_new_total_data_V2"

client.create_collection(
    collection_name=COLLECTION,
    vectors_config={
        "dense": VectorParams(
            distance=Distance.COSINE,
            size=VECTOR_SIZE,
        ),
    },
    sparse_vectors_config={
        "sparse": SparseVectorParams(
            modifier=Modifier.IDF
        )
    }
)


csv.field_size_limit(sys.maxsize)
points = []
data_files = [{"name": "./Dataset/final_data_merged.csv", "type": "thesis"}, {"name": "./Dataset/2025-10-12_faq_data_cleaned.csv", "type": "faq"}, {"name": "./Dataset/2025-10-12_priority_data.csv", "type": "Research_Priority"}]

for data_file in data_files:
    with open(data_file["name"], "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        counter = 0
        for row in reader:
            counter += 1
            print(f"row {counter} ....")
            metadata, semantic_chunks = parse_thesis_row(row, data_file["type"])
        
            for chunk in semantic_chunks:
                semantic_text = chunk["text"]

                dense_vector = embeddings.embed_query(semantic_text)
                sparse_vector = next(sparse_embeddings.embed([semantic_text]))
                
                if data_file["type"] in ["thesis", "Research_Priority"]:
                    filename = row["کد رهگیری"]
                    
                    if filename == None or filename == "":
                        filename = 0
                    else:
                        filename = int(float(row["کد رهگیری"]))
                else:
                    filename = "FAQ"
                    
                payload = {
                    **metadata,
                    "semantic_text": semantic_text,
                    "semantic_field": chunk["field"], 
                    "filename": filename
                }

                points.append(
                    PointStruct(
                        id=str(uuid.uuid4()),
                        vector={
                            "dense": dense_vector,
                            "sparse": sparse_vector.as_object(),
                        },
                        payload=payload
                    )
                )

print(100*'-')
print("upsert started")
client.upsert(
    collection_name=COLLECTION,
    points=points
)
print("upsert finished")
print(f"✅ Indexed {len(points)} semantic chunks from theses")