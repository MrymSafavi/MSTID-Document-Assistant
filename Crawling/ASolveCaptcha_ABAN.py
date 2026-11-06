from PIL import Image
from transformers import AutoProcessor
from transformers import SmolVLMForConditionalGeneration
from transformers.image_utils import load_image
import torch
import re
import asyncio

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
# DEVICE = "cpu"

# Load model that saved on my system 
processor = AutoProcessor.from_pretrained("/root/safavi/Crawling/SmolVLM")
model = SmolVLMForConditionalGeneration.from_pretrained("/root/safavi/Crawling/SmolVLM").to(DEVICE)

# Define synchronous function to extract handwritten text from an image
def extract_math_expression_sync(image_path) -> str:
    # Load image
    image = load_image(image_path)

    # Build chat messages
    messages = [
        {
            "role": "user",
            "content": [
                {"type": "image", "image": image},
                {"type": "text", "text": "Extract the handwritten text from this image, recognizing it as a mathematical expression such as '4+5' or '5-4' or '4*5'"}
            ]
        },
    ]

    # Prepare input
    prompt = processor.apply_chat_template(messages, add_generation_prompt=True)
    inputs = processor(text=prompt, images=[image], return_tensors="pt").to(DEVICE)

    # Generate
    outputs = model.generate(**inputs, max_new_tokens=32)
    response = processor.decode(outputs[0], skip_special_tokens=True)
    print("Raw Model output is ", response)
    print("1. -----------------------------------------------------")

    # Try to capture mathematical expression
    match = re.search(r'Assistant:\s*(\d+\s*[+\-*/x×]\s*\d+)', response, re.IGNORECASE)
    if match:
        math_expression = match.group(1).strip()
        print("Extracted mathematical expression:", math_expression)
        print("2.------------------------------------------")
    else:
        print("No mathematical expression found.")
        print("3. -----------------------------------------------")
        return None
    
    # Clean the expression
    math_expression = math_expression.replace('\u200b', '').strip()
    print(math_expression)
    print("4. -----------------------------------------------")

    match = re.match(r'(\d+)\s*([+\-*/x×])\s*(\d+)', math_expression)
    print(match)
    print("5.----------------------------------------------")

    if not match:
        print("Could not parse expression structure. ")
        return None

    n1, op, n2 = match.groups()
    n1, n2 = int(n1), int(n2)
    if op in ['x', 'X', '×']:
        op = '*'

    # Perform the calculation based on operator
    result = None
    if op == '+':
        result = n1 + n2
    elif op == '-':
        result = n1 - n2
    elif op == '*':
        result = n1 * n2
        
    print(f"The expression is {n1} {op} {n2}")
    if result is not None:
        print(f'The result is: {result}')
    else:
        print("Could not parse and extract text of image.....")
    
    return result

# Async wrapper for the synchronous function
async def extract_math_expression(image_path) -> str:
    return await asyncio.to_thread(extract_math_expression_sync, image_path)

# Example async main function to test the async wrapper
async def main():
    result = await extract_math_expression(
        "/root/safavi/Crawling/captcha.png"
        )
    
    print(result)

if __name__ == "__main__":
    asyncio.run(main())