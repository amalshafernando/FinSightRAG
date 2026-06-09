import requests
from app.config import settings
from supabase import create_client

from langchain_text_splitters import RecursiveCharacterTextSplitter


# create a Supabase client defensively
supabase = None
supabase_key = settings.SUPABASE_KEY_RESOLVED
if settings.SUPABASE_URL and supabase_key:
    try:
        supabase = create_client(settings.SUPABASE_URL, supabase_key)
    except Exception as e:
        print(f"Error creating Supabase client: {e}")


def fetch_sec_filing(ticker: str):
    """
    This function attempts to fetch data from the SEC API.
    As a beginner, this is 'sugar-free' simple code.
    """
    # Required Headers for SEC EDGAR API (Important for system identification)
    headers = {
        "User-Agent": "MyFinSightProject/1.0 (contact@anne.com)"
    }
    
    url = f"https://efts.sec.gov/LATEST/search-index?q={ticker}"
    
    try:
        response = requests.get(url, headers=headers)
        response.raise_for_status() # Detects if there is an error
        return response.json()
    except Exception as e:
        print(f"Error fetching data: {e}")
        return None
    
    
def save_to_supabase(content: str, metadata: dict):
    """
    Inserts the received data into the raw_documents table.
    """
    if supabase is None:
        print("Supabase client is not initialized. Skipping DB insert.")
        return None

    data = {
        "content": content,
        "metadata": metadata
    }
    
    try:
        response = supabase.table("raw_documents").insert(data).execute()
        print("Data stored successfully!")
        return response
    except Exception as e:
        print(f"Supabase error: {e}")
        return None
    


def process_and_chunk_document(raw_text: str):
    """
    This function breaks down raw text into smaller chunks.
    """
    # Chunk size: Maximum number of characters in a single chunk
    # Chunk overlap: Overlap between chunks (important to prevent context from breaking)
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=100,
        length_function=len,
    )
    
    chunks = text_splitter.split_text(raw_text)
    return chunks

# Usage:
# chunks = process_and_chunk_document("Text of a long financial report...")
# print(f"Total number of chunks: {len(chunks)}")

# Testing
if __name__ == "__main__":
    print("Testing data ingestion pipeline...")
    print("This module provides:")
    print("  - fetch_sec_filing(ticker): Fetch data from SEC")
    print("  - save_to_supabase(content, metadata): Store raw documents")
    print("  - process_and_chunk_document(raw_text): Split into chunks")
    print("\nUse scripts/ingest.py for full pipeline execution.")