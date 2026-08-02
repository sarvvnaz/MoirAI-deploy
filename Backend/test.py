# مثال پایتون (Python)
import base64
import os
from openai import OpenAI
AVALAI_API_KEY = "aa-IvceLjdFdIwmHBFy3D9AppFMeWRZ19ooMDKY1Md5cUDnI2pB"
client = OpenAI(
    api_key=AVALAI_API_KEY,
    base_url="https://api.avalai.ir/v1",
)

response = client.images.generate(
    model="gpt-image-2",
    prompt="A cute baby sea otter floating on its back in the ocean",
    n=1,
    size="1024x1024",
    quality="medium",
)

image_base64 = response.data[0].b64_json
with open("sea-otter.png", "wb") as image_file:
    image_file.write(base64.b64decode(image_base64))
