from google import genai

if __name__ == '__main__':
   client = genai.Client(
       vertexai=True,
       project='gd-gcp-internship-ds',
       location='us-central1'
   )


   response = client.models.generate_content(
       model='gemini-2.0-flash-001', contents='Why is sky blue?'
   )
   
print(response.text)

