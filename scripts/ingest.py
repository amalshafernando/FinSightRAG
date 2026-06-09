# scripts/ingest.py
import argparse
import json
import logging
import os
import sys
import time
from typing import Iterable, List, Optional

from app.config import settings
from app.pipeline.ingestion import (
    fetch_sec_filing,
    process_and_chunk_document,
    save_to_supabase,
)
from app.pipeline.embedder import generate_embeddings, insert_chunk_with_embedding

# Configure logging
LOG_DIR = "logs"
os.makedirs(LOG_DIR, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(os.path.join(LOG_DIR, "ingest.log")),
    ],
)
logger = logging.getLogger("ingest")

# Helper to extract inserted id from Supabase response (defensive)
def extract_inserted_id(resp) -> Optional[int]:
    try:
        # supabase-py commonly returns a dict like {"data": [...], "status_code": ...}
        if resp is None:
            return None
        if isinstance(resp, dict) and "data" in resp and resp["data"]:
            first = resp["data"][0]
            return first.get("id") or first.get("raw_document_id") or None
        # some clients return an object with .data attribute
        data = getattr(resp, "data", None)
        if data and isinstance(data, list):
            return data[0].get("id")
        # fallback: try indexable
        if isinstance(resp, (list, tuple)) and resp:
            first = resp[0]
            if isinstance(first, dict):
                return first.get("id")
    except Exception:
        logger.exception("Failed to extract id from Supabase response")
    return None


def ingest_ticker(
    ticker: str,
    per_ticker_limit: int = 1,
    batch_size: int = 64,
    dry_run: bool = False,
):
    logger.info("Starting ingestion for ticker=%s", ticker)
    for attempt in range(per_ticker_limit):
        try:
            raw = fetch_sec_filing(ticker)
            if not raw:
                logger.warning("No data returned for %s (attempt %d)", ticker, attempt + 1)
                continue

            # Convert to stable string for storage/chunking
            try:
                raw_text = raw if isinstance(raw, str) else json.dumps(raw, ensure_ascii=False)
            except Exception:
                raw_text = str(raw)

            metadata = {"ticker": ticker, "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ")}

            if dry_run:
                logger.info("Dry-run: would save raw document (len=%d)", len(raw_text))
                raw_doc_id = None
            else:
                resp = save_to_supabase(raw_text, metadata)
                raw_doc_id = extract_inserted_id(resp)
                logger.info("Saved raw document for %s -> raw_doc_id=%s", ticker, raw_doc_id)

            # Chunking
            chunks = process_and_chunk_document(raw_text)
            logger.info("Chunked into %d chunks for %s", len(chunks), ticker)
            if not chunks:
                continue

            # Embeddings (batched)
            embeddings = generate_embeddings(chunks, batch_size=batch_size)
            if not embeddings or len(embeddings) != len(chunks):
                logger.error("Embeddings shape mismatch: chunks=%d embeddings=%d", len(chunks), len(embeddings) if embeddings else 0)
                continue

            # Insert chunks (per-chunk; could be changed to bulk)
            inserted = 0
            for chunk, emb in zip(chunks, embeddings):
                if dry_run:
                    inserted += 1
                    continue
                try:
                    insert_resp = insert_chunk_with_embedding(
                        raw_doc_id=raw_doc_id,
                        content=chunk,
                        embedding=emb,
                        metadata=metadata,
                    )
                    inserted += 1
                except Exception:
                    logger.exception("Failed to insert chunk for %s", ticker)
            logger.info("Inserted %d/%d chunks for %s", inserted, len(chunks), ticker)

            # Completed this ticker
            return True
        except Exception:
            logger.exception("Error ingesting ticker %s (attempt %d)", ticker, attempt + 1)
    logger.error("All attempts failed for %s", ticker)
    return False


def main(argv: Optional[Iterable[str]] = None):
    parser = argparse.ArgumentParser(description="End-to-end ingest from SEC -> Supabase")
    parser.add_argument("--tickers", nargs="+", required=True, help="Tickers to ingest, e.g. AAPL MSFT")
    parser.add_argument("--limit", type=int, default=1, help="Number of filings/attempts per ticker")
    parser.add_argument("--batch-size", type=int, default=64, help="Batch size for embedding generation")
    parser.add_argument("--dry-run", action="store_true", help="Do everything except write to Supabase")
    args = parser.parse_args(argv)

    logger.info("Using Supabase URL=%s", settings.SUPABASE_URL)
    results = {}
    for t in args.tickers:
        ok = ingest_ticker(t, per_ticker_limit=args.limit, batch_size=args.batch_size, dry_run=args.dry_run)
        results[t] = ok

    logger.info("Ingest results: %s", results)
    failed = [t for t, ok in results.items() if not ok]
    if failed:
        logger.error("Some tickers failed: %s", failed)
        sys.exit(2)
    logger.info("All tickers processed successfully")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())