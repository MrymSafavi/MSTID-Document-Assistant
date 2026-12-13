from qdrant_client import QdrantClient
from fastembed import SparseTextEmbedding
import torch
from transformers import AutoTokenizer, AutoModel
from langchain.embeddings.base import Embeddings
import requests
from typing import List, Dict, Tuple
import pandas as pd
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.output_parsers import PydanticOutputParser
import time 
import os
import json
from openai import OpenAI

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

VECTOR_SIZE = 1024
COLLECTION = "hybrid_Thesis_new_total_data"
LLM_NAME = "gemma4:latest"
# LLM_NAME = "gemma3:1b"
API_KEY = "sk-fnc4qsfU9ipah6IM1f9vZA"
BASE_URL = "http://5.198.179.62/v1"
# LLM_NAME = "local-coder"

class LLMClient:
    def __init__(self, api_key: str, base_url: str, model_name: str):
        self.model_name = model_name
        self.client = OpenAI(
            api_key=api_key,
            base_url=base_url,
        )

    def generate(self, prompt: str):
        stream = self.client.chat.completions.create(
            model=self.model_name,
            messages=[
                {
                    "role": "system",
                    "content": "You are a helpful AI assistant."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            temperature=0,
            stream=True,
        )

        for chunk in stream:
            delta = chunk.choices[0].delta.content
            if delta:
                yield delta
    

class OllamaClient:
    def __init__(self, model_name: str, base_url: str = "http://127.0.0.1:11434"):
        self.model_name = model_name
        self.generate_url = f"{base_url}/api/generate"

    def generate(self, prompt: str) -> Tuple[str, float]:
        payload = {
            "model": self.model_name,
            "prompt": prompt,
            "stream": False
        }
        
        response = requests.post(self.generate_url, json=payload)
        response.raise_for_status()
        
        return response.json().get("response", "")

    def generate_full(self, prompt: str) -> str:
        """Utility to consume the stream and return the full string."""
        return "".join(list(self.generate(prompt)))


class JinaEmbeddings(Embeddings):
    """
    Highly optimized GPU embedding class for Jina models.
    - Uses float16 for 2x speed + 2x less VRAM (safe on 3090)
    - Uses batching for speed
    - Keeps model & tokenizer on GPU
    - Reuses buffers to avoid allocations
    - Minimizes Python overhead
    """
    def __init__(self, model_path, batch_size=32):
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.batch_size = batch_size
        self.tokenizer = AutoTokenizer.from_pretrained(
            model_path,
            trust_remote_code=True,
            local_files_only=True,
            truncation_side="right"
        )
        self.model = AutoModel.from_pretrained(
            model_path,
            trust_remote_code=True,
            local_files_only=True
        ).to(self.device, dtype=torch.float16)

        self.model.eval()

        torch.backends.cuda.matmul.allow_tf32 = True
        torch.backends.cudnn.allow_tf32 = True

    def _embed_batch(self, texts):
        inputs = self.tokenizer(
            texts,
            padding=True,
            truncation=True,
            max_length=512,
            return_tensors="pt"
        ).to(self.device)

        with torch.no_grad():
            outputs = self.model(**inputs)

        embs = outputs.last_hidden_state[:, 0]

        return embs.float().cpu()


    def embed_documents(self, texts):
        """Batch-optimized document embedding."""
        all_embeddings = []
        for i in range(0, len(texts), self.batch_size):
            batch = texts[i : i + self.batch_size]
            batch_embs = self._embed_batch(batch)
            all_embeddings.append(batch_embs)

        embeddings = torch.cat(all_embeddings, dim=0)
        return embeddings.numpy().tolist()

    def embed_query(self, text):
        return self._embed_batch([text])[0].numpy().tolist()


from langchain_core.embeddings import Embeddings


# class JinaAPIEmbeddings(Embeddings):
#     def __init__(
#         self,
#         api_key: str,
#         base_url: str = "http://5.198.179.62/v1",
#         model: str = "jina-embeddings-v3-query",
#     ):
#         self.client = OpenAI(
#             api_key=api_key,
#             base_url=base_url,
#         )
#         self.model = model

#     def embed_query(self, text: str):
#         response = self.client.embeddings.create(
#             model=self.model,
#             input=text,
#             encoding_format="float",
#         )
#         return response.data[0].embedding

#     def embed_documents(self, texts):
#         response = self.client.embeddings.create(
#             model=self.model,
#             input=texts,
#             encoding_format="float",
#         )
#         return [item.embedding for item in response.data]
    
from transformers import AutoTokenizer, AutoModelForSequenceClassification
import torch

from transformers import AutoModelForSequenceClassification

# Load the model from your local path (trust_remote_code=True is required for Jina)
jina_model_path = "/public/huggingface/hub/jina-reranker-v3"

jina_tokenizer = AutoTokenizer.from_pretrained(
    jina_model_path, 
    trust_remote_code=True
)

# 1. Force the pad token to be the EOS token (or a specific Qwen token)
if jina_tokenizer.pad_token is None:
    if jina_tokenizer.eos_token is not None:
        jina_tokenizer.pad_token = jina_tokenizer.eos_token
    else:
        # Fallback for Qwen architectures if eos_token is missing
        jina_tokenizer.add_special_tokens({'pad_token': '<|endoftext|>'})

jina_reranker = AutoModelForSequenceClassification.from_pretrained(
    jina_model_path, 
    trust_remote_code=True
)

# 2. Crucially, tell the model config what the pad_token_id is
jina_reranker.config.pad_token_id = jina_tokenizer.pad_token_id
jina_reranker.eval()
    
text_splitter = RecursiveCharacterTextSplitter(
    chunk_size=500,
    chunk_overlap=100,
    separators=["\n\n", "\n", ".", " ", ""]
)

embeddings = JinaEmbeddings(
    "/public/huggingface/hub/models--jinaai--jina-embeddings-v3/snapshots/2893bc11f58237de971fa7734809a008d7abb1c6"
)

# embeddings = JinaAPIEmbeddings(
#     api_key="sk-fnc4qsfU9ipah6IM1f9vZA",
#     base_url="http://5.198.179.62/v1",
#     model="jina-embeddings-v3-query",
# )

# reranker = JinaReranker(
#     "/public/huggingface/hub/jina-reranker-v3"
# )

sparse_embeddings = SparseTextEmbedding("Qdrant/bm25")

# llm = LLMClient(API_KEY, BASE_URL, LLM_NAME)
llm = OllamaClient(model_name=LLM_NAME)

client = QdrantClient(path="/root/safavi/hybrid_Thesis_new_total_data")
print(client.get_collections())

csv_path = os.path.join(BASE_DIR, "2025-10-12_faq_data_cleaned.csv")
faq_df = pd.read_csv(csv_path)

COLLECTION = "hybrid_Thesis_new_total_data"
info = client.get_collection(COLLECTION)
print("Number of points:", info.points_count)
