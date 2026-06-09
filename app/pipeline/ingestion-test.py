import requests
from app.config import settings
from supabase import create_client
from langchain_text_splitters import RecursiveCharacterTextSplitter

# Create a Supabase client
supabase = create_client(settings.SUPABASE_URL, settings.SUPABASE_KEY)


def fetch_sec_filing(ticker: str):
    """
    Fetch data from the SEC API.
    """
    headers = {
        "User-Agent": "MyFinSightProject/1.0 (contact@anne.com)"
    }

    url = f"https://efts.sec.gov/LATEST/search-index?q={ticker}"

    try:
        response = requests.get(url, headers=headers, timeout=30)
        response.raise_for_status()
        return response.json()

    except Exception as e:
        print(f"Error fetching data: {e}")
        return None


def save_to_supabase(content: str, metadata: dict):
    """
    Inserts the received data into the raw_documents table.
    """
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
    Break raw text into smaller chunks.
    """
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=100,
        length_function=len,
    )

    chunks = text_splitter.split_text(raw_text)
    return chunks


def test_chunking():
    """
    Test the chunking function with sample text.
    """
    sample_text = " The fintech domain is revolutionizing financial services by fusing cutting-edge technology with traditional banking models. Driven by innovations like blockchain, AI, and mobile APIs, it democratizes access to capital, streamlines global payments, and automates wealth management. From mobile wallets and peer-to-peer lending to decentralized finance (DeFi), fintech eliminates legacy inefficiencies. By prioritizing user-centric digital experiences and real-time data analytics, it forces traditional institutions to adapt, ultimately shaping a more inclusive, secure, and frictionless global economy." * 50

    chunks = process_and_chunk_document(sample_text)

    print("\n--- Chunking Test Results ---")
    print(f"Total text length: {len(sample_text)}")
    print(f"Number of chunks produced: {len(chunks)}")

    if len(chunks) > 0:
        print("✅ Success: Text has been broken into chunks.")
        print(f"Length of the first chunk: {len(chunks[0])} characters")
    else:
        print("❌ Failed: No text chunks received.")


if __name__ == "__main__":
    # Test chunking
    test_chunking()

    # Test SEC API
    print("\n--- SEC API Test ---")
    data = fetch_sec_filing("AAPL")

    if data:
        print("✅ Data received successfully!")
    else:
        print("❌ Failed to fetch SEC data.")