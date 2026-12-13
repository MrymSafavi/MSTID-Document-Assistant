from pydantic import BaseModel, Field
from typing import Dict, Optional, List
import time 
from pydantic import BaseModel, Field
from typing import Dict, Optional
from langchain_core.output_parsers import PydanticOutputParser
from Advance_RAG.prompts import QUESTION_EXTRACT_DATA_PROMPT
from Advance_RAG.config import llm
import types

class QueryExtraction(BaseModel):
    metadata: Optional[Dict[str, str]] = Field(default=None, description="Extracted metadata fields or null")
    mustnot: Optional[Dict[str, str]] = Field(default=None, description="Extracted must not fields or null")
    semantic: Optional[str] = Field(default=None, description="The semantic search query or null")


class StructuredLLMWrap:
    def __init__(self, llm_client, output_model):
        self.llm_client = llm_client
        self.parser = PydanticOutputParser(pydantic_object=output_model)

    def invoke(self, messages):
        if isinstance(messages, list):
            prompt_string = "\n".join([m["content"] for m in messages])
        else:
            prompt_string = str(messages)
            
        raw_output = self.llm_client.generate(prompt_string)
        if isinstance(raw_output, types.GeneratorType):
            full_text = ""
            for chunk in raw_output:
                full_text += chunk
            raw_output = full_text
            
        elif isinstance(raw_output, tuple):
            raw_output = raw_output[0]
        return self.parser.parse(raw_output)


def extract_query_info(user_query: str):
    print("Extracting User Question Data...")
    final_content = f"{QUESTION_EXTRACT_DATA_PROMPT}\n\n<user_query>\n{user_query}\n</user_query>"
    response = structured_llm.invoke([
        {"role": "user", "content": final_content}
    ])
    
    extracted_data = {
        "metadata": response.metadata,
        "mustnot": response.mustnot,
        "semantic": response.semantic,
    }
    print("Extracted Data: ", extracted_data)
    
    return extracted_data
        
structured_llm = StructuredLLMWrap(llm, QueryExtraction)



