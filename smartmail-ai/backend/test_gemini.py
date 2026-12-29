from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI

load_dotenv()

model = ChatGoogleGenerativeAI(
    model = "gemma-4-31b-it",
    temperature = 0.8
)

response = model.invoke("Hello My name is Aman Sharma.")

print(response)