import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.pipeline.ingestion import process_and_chunk_document
from app.pipeline.embedder import generate_embeddings, insert_chunk_with_embedding, _get_supabase

def run_pipeline_test(ticker="AAPL"):
    print(f"\n🚀 Testing pipeline for {ticker}...\n")

    # Use realistic sample financial text
    sample_text = """
    APPLE INC. 10-K FILING 2024

    Business Overview:
    Apple Inc. designs, manufactures, and markets smartphones, tablets, and wearables.
    Our primary sources of revenue come from iPhone, Mac, iPad, and Services segments.

    Risk Factors:
    1. Supply Chain Risk: We depend on third-party suppliers for components and manufacturing.
    2. Geopolitical Risk: Production facilities in China face tariff and trade policy risks.
    3. Currency Risk: A significant portion of revenue is derived from international markets.

    Financial Performance:
    - Total Revenue: $394.3 billion (2024)
    - Gross Margin: 46.2%
    - Operating Income: $120.7 billion
    - Net Income: $93.8 billion
    - Earnings Per Share: $6.05

    Liquidity and Capital Resources:
    The company maintains strong liquidity with $29.9 billion in cash and equivalents.
    Operating cash flow remains robust at $110.5 billion annually.
    """

    try:
        # Step 1: Chunk the document
        print("✂️ Chunking document...")
        chunks = process_and_chunk_document(sample_text)
        print(f"✅ Created {len(chunks)} chunks\n")

        if not chunks:
            print("❌ No chunks generated!")
            return False

        # Step 2: Generate embeddings
        print("🧠 Generating embeddings...")
        embeddings = generate_embeddings(chunks)
        print(f"✅ Generated {len(embeddings)} embeddings\n")

        if not embeddings or len(embeddings) != len(chunks):
            print(f"❌ Embedding count mismatch! chunks={len(chunks)}, embeddings={len(embeddings)}")
            return False

        # Step 3: Check Supabase connection (don't insert if not available)
        print("🔍 Checking Supabase connection...")
        try:
            supabase = _get_supabase()
            print("✅ Supabase connected!\n")

            print("📌 Sample results (not inserted to avoid test data pollution):")
            print(f"   - First chunk (chars): {len(chunks[0])}")
            print(f"   - First embedding dim: {len(embeddings[0])}")
            print(f"   - Embedding sample: {embeddings[0][:3]}...")

            return True
        except RuntimeError as e:
            print(f"⚠️ Supabase not configured: {e}")
            print("   (This is OK for smoke tests - verify config.py and .env)\n")

            print("✅ Pipeline logic works! Results:")
            print(f"   - Chunks: {len(chunks)}")
            print(f"   - Embeddings: {len(embeddings)}")
            print(f"   - Embedding dimension: {len(embeddings[0])}")
            return True

    except Exception as e:
        print(f"❌ Pipeline test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = run_pipeline_test("AAPL")
    print("\n" + "="*50)
    if success:
        print("✅ SMOKE TEST PASSED!")
    else:
        print("❌ SMOKE TEST FAILED!")
    print("="*50 + "\n")
    sys.exit(0 if success else 1)