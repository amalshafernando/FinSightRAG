I'm in **Plan mode**, so I'll help you design a comprehensive data ingestion pipeline architecture. Let me start with discovery and then seek clarification before drafting the full plan. 

Read memory

Created memory file [](file:///c%3A/Users/Amalsha/AppData/Roaming/Code/User/workspaceStorage/9362ebdeec96103357a2ebbe53719c3a/GitHub.copilot-chat/memory-tool/memories/MDY3ZWQxM2EtOGQ5MC00NGRjLWFiNjAtODZmZTZlMzY2MzYw/plan.md)

Now I'll ask clarifying questions to refine the architectural plan based on your specific requirements: 

Analyzing your answers...

Excellent! I have clarity on your setup. Let me update my session memory and design a comprehensive architectural plan. 

Updated memory file [](file:///c%3A/Users/Amalsha/AppData/Roaming/Code/User/workspaceStorage/9362ebdeec96103357a2ebbe53719c3a/GitHub.copilot-chat/memory-tool/memories/MDY3ZWQxM2EtOGQ5MC00NGRjLWFiNjAtODZmZTZlMzY2MzYw/plan.md)

Now I'll create the comprehensive architectural plan. This will be detailed enough for your development team to start building immediately.

---

## Plan: FinSight RAG Data Ingestion Pipeline Architecture

**TL;DR**: A serverless, multi-source data pipeline that fetches financial documents (SEC EDGAR, earnings calls, market data, regulatory feeds) via external APIs, stores raw data in Supabase, transforms (chunks, enriches, embeds) via Edge Functions + Python workers, and keeps ChromaDB/Pinecone synchronized. Weekly batch runs via pg_cron; errors trigger retry queues and Slack alerts. Designed for <100 docs/month, <30min latency, <0.1% errors.

---

## **Section 1: Data Sources & Update Frequencies**

| Source | API/Provider | Data Type | Frequency | Volume | Auth | Endpoint |
|--------|-------------|----------|-----------|--------|------|----------|
| **SEC EDGAR** | SEC Full-Text Search API | 10-K, 10-Q, 8-K filings | Weekly (Mon-Fri) | ~15-20 docs/wk | API key (free) | `efts.sec.gov/LATEST/search-index` |
| **Earnings Calls** | Seeking Alpha / SA Transcripts | Earnings call transcripts | Weekly (quarterly + ad-hoc) | ~10 docs/wk | API key (paid) | `seekingalpha.com/api/v3/...` |
| **Market Data** | IEX Cloud or Alpha Vantage | Stock prices, volume, ratios | Daily | ~50 records/day | API key | `cloud.iexapis.com/stable/...` |
| **Regulatory Feeds** | SEC FINRA Notices | FINRA/SEC announcements | Daily | ~5-10 docs/day | RSS feed (free) | SEC FINRA RSS feeds |
| **Company Reports** | Optional: investor.com APIs | MD&A, risk disclosures | Weekly | ~5 docs/wk | API key | Varies by provider |

**Update Strategy**:
- **Weekly batch**: SEC filings, earnings calls (Mondays 2 AM UTC)
- **Daily batch**: Market data, FINRA feeds (Daily 8 AM UTC)
- **Error recovery**: Missed runs retry within 6 hours (pg_cron retries)

---

## **Section 2: Extraction Logic**

### **2.1 SEC EDGAR Extraction**

```
Flow:
  1. Query SEC Full-Text API (Python boto3 wrapper)
  2. Filter by ticker + form_type + date range
  3. Paginate results (max 100/page)
  4. Download filing documents (PDF/HTML)
  5. Store raw bytes in Supabase (raw_documents table)
  6. Log metadata: CIK, ticker, form_type, filing_date, URL
  7. Mark extraction status: 'extracted', 'failed', 'retry'
```

**Code Structure** (Python module: `app/pipeline/extractors/sec_edgar.py`):
- `SECEdgarExtractor` class
- Methods: `query_filings()`, `download_document()`, `parse_metadata()`
- Error handling: Retry on 503, log 404s, rate-limit backoff
- Authentication: Use SEC headers (no API key needed, respectful user-agent)

### **2.2 Earnings Calls Extraction (Seeking Alpha)**

```
Flow:
  1. Authenticate with API key (OAuth2)
  2. Query latest earnings transcripts by company
  3. Paginate through transcript list
  4. Download full transcript (HTML/plain text)
  5. Extract speaker turns, timestamps
  6. Store in raw_documents table
```

**Error Handling**:
- 429 (rate limit): Exponential backoff (1s, 2s, 4s, 8s)
- 401 (auth): Re-authenticate, refresh token
- Timeout (>30s): Retry up to 3x, then mark 'failed'
- Malformed response: Log and skip, continue pipeline

### **2.3 Market Data Extraction (IEX Cloud)**

```
Flow:
  1. Authenticate with API key
  2. For each monitored ticker, fetch:
     - Daily price/volume data
     - Earnings dates
     - Company fundamentals
  3. Batch request (up to 100 tickers/call)
  4. Store time-series in market_data table
  5. Update last_sync timestamp
```

### **2.4 Regulatory Feeds (FINRA RSS)**

```
Flow:
  1. Fetch RSS feeds (FINRA Notices, SEC Announcements)
  2. Parse feed items (pubDate, title, link, description)
  3. Fetch full HTML from link
  4. Extract text, filter by fintech keywords
  5. Store in regulatory_notices table
  6. Deduplicate by URL hash (MD5 of link)
```

---

## **Section 3: Transformation Steps**

### **3.1 Data Cleaning & Preprocessing**

**Supabase Edge Function: `clean_and_normalize()`**
- Remove boilerplate (headers, footers, page numbers)
- Normalize encoding (UTF-8)
- Clean HTML/XML tags
- Remove excessive whitespace
- Detect language (skip non-English)
- Output: Plain text, metadata preserved

### **3.2 Text Chunking (LangChain)**

**Strategy**: Recursive Character Splitting (Phase 2 baseline from guidebook)
```
- Chunk size: 512 tokens (~2000 chars)
- Overlap: 50 tokens (~200 chars)
- Separators: ["\n\n", "\n", ". ", " ", ""]
- Preserve metadata per chunk: ticker, doc_type, section, source_url
```

**Rationale**: Balances granularity (prevent sparse context) with noise reduction.

### **3.3 Metadata Enrichment**

Each chunk enriched with:
```json
{
  "ticker": "AAPL",
  "doc_type": "10-K",
  "fiscal_year": 2024,
  "filing_date": "2024-01-31",
  "section": "Risk Factors",
  "source_url": "https://www.sec.gov/cgi-bin/...",
  "company_name": "Apple Inc.",
  "industry": "Technology",
  "chunk_index": 3,
  "char_count": 1850,
  "ingestion_timestamp": "2024-05-18T08:00:00Z"
}
```

### **3.4 Vectorization (OpenAI Embeddings)**

**Model**: `text-embedding-3-small` (recommended from guidebook)
```
- Embedding dimension: 1536
- Cost: $0.02 per 1M tokens (cheap)
- Latency: ~100ms per request
- Batch processing: 100 chunks per request
```

**Process**:
1. Batch chunks (100 per request)
2. Call OpenAI API
3. Store embeddings in Supabase `embeddings` table
4. Map embedding → chunk via foreign key
5. Handle partial failures: retry individual chunks

---

## **Section 4: Loading Strategy - Supabase Schema Design**

### **4.1 Table Structure**

```sql
-- 1. RAW DOCUMENTS (extracted from APIs, minimal processing)
CREATE TABLE raw_documents (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  source_type VARCHAR(50),  -- 'edgar', 'seeking_alpha', 'finra', 'market_data'
  ticker VARCHAR(10),
  doc_type VARCHAR(50),  -- '10-K', '10-Q', '8-K', 'transcript', 'notice'
  title TEXT,
  url TEXT UNIQUE NOT NULL,
  url_hash BYTEA NOT NULL,  -- MD5(url) for deduplication
  content_raw BYTEA,  -- Raw bytes (PDF, HTML)
  content_text TEXT,  -- Extracted plain text (filled after cleaning)
  metadata JSONB,  -- Flexible: filing_date, speaker_names, etc.
  extraction_status VARCHAR(50),  -- 'extracted', 'failed', 'retry'
  extracted_at TIMESTAMP,
  updated_at TIMESTAMP DEFAULT NOW(),
  created_at TIMESTAMP DEFAULT NOW(),
  
  CONSTRAINT unique_doc UNIQUE(source_type, ticker, doc_type, extracted_at)
);

-- 2. PROCESSED CHUNKS (after cleaning, chunking, enrichment)
CREATE TABLE processed_chunks (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  raw_document_id UUID NOT NULL REFERENCES raw_documents(id) ON DELETE CASCADE,
  chunk_index INT,
  chunk_text TEXT NOT NULL,
  chunk_tokens INT,  -- Approximate token count
  metadata JSONB,  -- Preserved from raw + enriched (ticker, section, etc.)
  processing_status VARCHAR(50),  -- 'processed', 'embedding_pending', 'embedded', 'failed'
  created_at TIMESTAMP DEFAULT NOW(),
  updated_at TIMESTAMP DEFAULT NOW(),
  
  INDEX idx_raw_document_id (raw_document_id),
  INDEX idx_ticker (metadata->>'ticker'),
  INDEX idx_doc_type (metadata->>'doc_type')
);

-- 3. EMBEDDINGS (vector representations)
CREATE TABLE embeddings (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  chunk_id UUID NOT NULL REFERENCES processed_chunks(id) ON DELETE CASCADE,
  embedding_model VARCHAR(50),  -- 'text-embedding-3-small'
  embedding_vector VECTOR(1536),  -- pgvector extension
  embedding_status VARCHAR(50),  -- 'embedded', 'failed', 'retry'
  embedded_at TIMESTAMP,
  tokens_used INT,  -- Track cost
  created_at TIMESTAMP DEFAULT NOW(),
  
  CONSTRAINT unique_chunk_embedding UNIQUE(chunk_id, embedding_model),
  INDEX idx_chunk_id (chunk_id),
  INDEX idx_embedding_vector ON embeddings USING ivfflat (embedding_vector vector_cosine_ops)
);

-- 4. INGESTION LOGS (audit trail, error recovery)
CREATE TABLE ingestion_logs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  run_id UUID,  -- Groups logs by pipeline run
  pipeline_stage VARCHAR(50),  -- 'extraction', 'cleaning', 'chunking', 'embedding', 'sync'
  source_type VARCHAR(50),
  status VARCHAR(50),  -- 'success', 'failed', 'retry', 'partial'
  record_count INT,
  error_message TEXT,
  error_details JSONB,
  started_at TIMESTAMP,
  completed_at TIMESTAMP,
  duration_seconds INT,
  created_at TIMESTAMP DEFAULT NOW(),
  
  INDEX idx_run_id (run_id),
  INDEX idx_status (status),
  INDEX idx_created_at (created_at DESC)
);

-- 5. API CREDENTIALS (encrypted, managed by Supabase Secrets)
CREATE TABLE api_credentials (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  provider VARCHAR(50),  -- 'sec_edgar', 'seeking_alpha', 'iex_cloud', 'finra'
  credential_name VARCHAR(100),
  encrypted_value TEXT,  -- Use Supabase vault for encryption
  is_active BOOLEAN DEFAULT TRUE,
  last_used_at TIMESTAMP,
  created_at TIMESTAMP DEFAULT NOW(),
  
  CONSTRAINT unique_credential UNIQUE(provider, credential_name)
);

-- 6. DATA SYNC STATUS (tracks what's already in ChromaDB/Pinecone)
CREATE TABLE sync_status (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  chunk_id UUID NOT NULL REFERENCES processed_chunks(id) ON DELETE CASCADE,
  vector_db VARCHAR(50),  -- 'chromadb', 'pinecone'
  synced BOOLEAN DEFAULT FALSE,
  synced_at TIMESTAMP,
  sync_status VARCHAR(50),  -- 'pending', 'synced', 'failed'
  
  INDEX idx_chunk_id (chunk_id),
  INDEX idx_vector_db_synced (vector_db, synced)
);
```

### **4.2 Indexing Strategy**

```sql
-- Composite indexes for common queries
CREATE INDEX idx_ticker_doctype_date 
  ON processed_chunks((metadata->>'ticker'), (metadata->>'doc_type'), created_at DESC);

CREATE INDEX idx_vector_search 
  ON embeddings USING ivfflat (embedding_vector vector_cosine_ops)
  WITH (lists = 100);  -- Tune based on volume

-- Deduplication index
CREATE UNIQUE INDEX idx_url_hash_unique 
  ON raw_documents(url_hash);
```

### **4.3 Row-Level Security (RLS)**

```sql
-- Allow only authenticated service roles to write
ALTER TABLE raw_documents ENABLE ROW LEVEL SECURITY;
CREATE POLICY raw_documents_insert_service 
  ON raw_documents 
  FOR INSERT 
  WITH CHECK (auth.role() = 'service_role');

-- Similar policies for other tables
```

---

## **Section 5: Scheduling & Monitoring**

### **5.1 Scheduling (pg_cron + Supabase Edge Functions)**

```sql
-- Weekly SEC EDGAR extraction (Mondays 2 AM UTC)
SELECT cron.schedule(
  'ingest-sec-edgar-weekly',
  '0 2 * * 1',  -- Cron: 2 AM Monday
  $$
    SELECT net.http_post(
      url:='https://<project-id>.supabase.co/functions/v1/ingest-sec-edgar',
      headers:=jsonb_build_object(
        'Content-Type', 'application/json',
        'Authorization', 'Bearer ' || current_setting('app.edge_function_key')
      ),
      body:=jsonb_build_object(
        'action', 'extract_filings',
        'tickers', ARRAY['AAPL', 'MSFT', 'JPM', 'GS', 'BAC'],
        'form_types', ARRAY['10-K', '10-Q']
      )
    );
  $$
);

-- Daily market data refresh (8 AM UTC)
SELECT cron.schedule(
  'ingest-market-data-daily',
  '0 8 * * *',
  $$SELECT net.http_post(...) $$
);

-- Daily FINRA regulatory feeds (9 AM UTC)
SELECT cron.schedule(
  'ingest-finra-feeds-daily',
  '0 9 * * *',
  $$SELECT net.http_post(...) $$
);
```

### **5.2 Supabase Edge Functions (TypeScript/Deno)**

**Function 1: `ingest-sec-edgar` (handler)**

```typescript
// supabase/functions/ingest-sec-edgar/index.ts
import { serve } from "https://deno.land/std@0.131.0/http/server.ts";

serve(async (req: Request) => {
  const { action, tickers, form_types } = await req.json();
  
  const runId = crypto.randomUUID();
  
  try {
    // Log start
    await logIngestion(runId, 'extraction', 'sec_edgar', 'started');
    
    // Call Python worker (asyncqueued task)
    const response = await fetch('http://python-worker:5000/extract-edgar', {
      method: 'POST',
      body: JSON.stringify({ runId, tickers, form_types }),
      timeout: 900000  // 15 min timeout
    });
    
    const result = await response.json();
    
    // Log completion
    await logIngestion(runId, 'extraction', 'sec_edgar', 'success', result.count);
    
    return new Response(JSON.stringify(result), { status: 200 });
  } catch (error) {
    await logIngestion(runId, 'extraction', 'sec_edgar', 'failed', 0, error.message);
    await notifySlack(`SEC EDGAR extraction failed: ${error.message}`);
    return new Response(JSON.stringify({ error: error.message }), { status: 500 });
  }
});
```

**Function 2: `process-chunks` (transformation orchestrator)**

```typescript
// supabase/functions/process-chunks/index.ts
serve(async (req: Request) => {
  const runId = crypto.randomUUID();
  
  // 1. Get unprocessed raw documents
  const unprocessed = await supabase
    .from('raw_documents')
    .select('id, content_text, metadata')
    .eq('extraction_status', 'extracted')
    .is_null('processed_at')
    .limit(10);
  
  for (const doc of unprocessed.data) {
    // 2. Clean text
    const cleaned = await cleanText(doc.content_text);
    
    // 3. Chunk via LangChain (Python worker)
    const chunks = await fetch('http://python-worker:5000/chunk-text', {
      method: 'POST',
      body: JSON.stringify({ 
        text: cleaned, 
        doc_id: doc.id, 
        metadata: doc.metadata 
      })
    }).then(r => r.json());
    
    // 4. Upsert chunks to processed_chunks table
    await supabase
      .from('processed_chunks')
      .insert(chunks.map(c => ({
        raw_document_id: doc.id,
        chunk_text: c.text,
        metadata: { ...doc.metadata, ...c.metadata },
        processing_status: 'embedding_pending'
      })));
  }
  
  return new Response(JSON.stringify({ processed: unprocessed.data.length }), { status: 200 });
});
```

### **5.3 Python Worker Service (Async Task Queue)**

**File: `app/pipeline/worker.py`** (FastAPI + Celery)

```python
from fastapi import FastAPI, BackgroundTasks
from celery import Celery
import os

app = FastAPI()
celery_app = Celery('rag_pipeline', broker=os.getenv('CELERY_BROKER_URL'))

@app.post('/extract-edgar')
async def extract_edgar(payload: dict, background_tasks: BackgroundTasks):
    """Handle SEC EDGAR extraction asynchronously."""
    background_tasks.add_task(celery_app.send_task, 'tasks.extract_sec_filings', 
                              args=(payload,))
    return {"run_id": payload['runId'], "status": "queued"}

@app.post('/chunk-text')
async def chunk_text(payload: dict):
    """Synchronous chunking using LangChain."""
    from langchain.text_splitter import RecursiveCharacterTextSplitter
    
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=512,
        chunk_overlap=50,
        separators=["\n\n", "\n", ". ", " ", ""]
    )
    
    chunks = splitter.split_text(payload['text'])
    
    return [
      {
        "text": chunk,
        "metadata": {
          "chunk_index": i,
          "source_url": payload['metadata'].get('source_url'),
          "ticker": payload['metadata'].get('ticker')
        }
      }
      for i, chunk in enumerate(chunks)
    ]

@app.post('/embed-chunks')
async def embed_chunks(payload: dict):
    """Call OpenAI embeddings API for chunks."""
    from openai import OpenAI
    import os
    
    client = OpenAI(api_key=os.getenv('OPENAI_API_KEY'))
    
    chunks = payload['chunks']
    embeddings = client.embeddings.create(
        model="text-embedding-3-small",
        input=[c['text'] for c in chunks]
    )
    
    return {
        "embeddings": [
            {
                "chunk_id": chunks[i]['id'],
                "embedding": emb.embedding,
                "tokens_used": emb.index
            }
            for i, emb in enumerate(embeddings.data)
        ]
    }
```

### **5.4 Error Handling & Retry Logic**

```python
# app/pipeline/error_handlers.py
from datetime import datetime, timedelta

async def retry_failed_extractions():
    """Retry extraction failures older than 1 hour."""
    failed_docs = supabase.table('raw_documents').select('*').eq(
        'extraction_status', 'failed'
    ).lt('updated_at', (datetime.utcnow() - timedelta(hours=1)).isoformat()).execute()
    
    for doc in failed_docs.data:
        if doc.get('retry_count', 0) < 3:
            # Re-queue extraction
            await queue_extraction(doc)
            # Increment retry counter
            supabase.table('raw_documents').update({
                'extraction_status': 'retry',
                'retry_count': doc.get('retry_count', 0) + 1
            }).eq('id', doc['id']).execute()
        else:
            # Mark as permanently failed
            await notify_slack(f"Document {doc['id']} failed after 3 retries")
            supabase.table('raw_documents').update({
                'extraction_status': 'failed_permanent'
            }).eq('id', doc['id']).execute()
```

### **5.5 Monitoring & Alerting**

**Slack Notifications (Python)**:
```python
import httpx

async def notify_slack(message: str, severity: str = 'info'):
    """Send alerts to Slack."""
    webhook_url = os.getenv('SLACK_WEBHOOK_URL')
    color = {'info': '#36a64f', 'warning': '#ff9900', 'error': '#ff0000'}[severity]
    
    payload = {
        "attachments": [{
            "color": color,
            "text": message,
            "ts": int(datetime.utcnow().timestamp())
        }]
    }
    
    await httpx.AsyncClient().post(webhook_url, json=payload)
```

**Monitoring Dashboard (Supabase Stats)**:
```sql
-- Query pipeline health
SELECT 
  source_type,
  status,
  COUNT(*) as record_count,
  AVG(duration_seconds) as avg_duration,
  MAX(created_at) as last_run
FROM ingestion_logs
WHERE created_at > NOW() - INTERVAL '7 days'
GROUP BY source_type, status;
```

---

## **Section 6: Pipeline Flow Diagram**

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         DATA INGESTION PIPELINE FLOW                         │
└─────────────────────────────────────────────────────────────────────────────┘

EXTERNAL SOURCES
      │
      ├─→ SEC EDGAR API ──→ ┐
      │                      │
      ├─→ Seeking Alpha ────→ │
      │                      │  
      ├─→ IEX Cloud ────────→ │
      │                      │
      └─→ FINRA RSS Feed ──→ │
                             ▼
                    ┌──────────────────┐
                    │   Supabase:      │
                    │  raw_documents   │
                    │  (extraction)    │
                    └──────────────────┘
                             │
                    pg_cron triggers (weekly/daily)
                    Edge Function: ingest-*
                             │
                             ▼
                    ┌──────────────────┐
         ┌─────────→│  Python Worker   │
         │          │  (FastAPI)       │
    [CLEANING]     └──────────────────┘
         ↑                   │
         │             [CHUNKING]
         │                   │
         └────────────────┬──┘
                          │
                          ▼
                    ┌──────────────────┐
                    │   Supabase:      │
                    │processed_chunks  │
                    │ (transformation)  │
                    └──────────────────┘
                             │
                    Edge Function: process-chunks
                    Background task queue (Celery)
                             │
                    [EMBEDDING via OpenAI]
                             │
                             ▼
                    ┌──────────────────┐
                    │   Supabase:      │
                    │  embeddings      │
                    │  (vectors)       │
                    └──────────────────┘
                             │
                             ▼
                    ┌──────────────────┐
         ┌─────────→│  Sync Worker     │──→ ChromaDB (local dev)
         │          │  (Python)        │──→ Pinecone (prod)
    [VECTORDB SYNC]└──────────────────┘
         │
         │          ┌──────────────────┐
         └─────────→│  sync_status     │
                    │  table (tracking)│
                    └──────────────────┘

Error Recovery Flow:
─────────────────
Failed Extraction ──→ Retry Queue ──(wait 1hr)──→ Celery Task ──→ Success/Failure
                                                       │
                                                       └──→ Slack Alert
                                                            (>3 retries)
                                                       
Monitoring:
──────────
ingestion_logs ──→ Dashboards (Metabase/Grafana)
                   ├─ Success rates
                   ├─ Processing latency
                   ├─ Error frequency
                   └─ Cost tracking (embeddings)
```

---

## **Section 7: Verification & Testing**

### **7.1 Unit Tests**

**File: `tests/test_ingestion_pipeline.py`**
```python
import pytest
from app.pipeline.extractors.sec_edgar import SECEdgarExtractor

def test_sec_edgar_extraction():
    """Verify SEC EDGAR extraction handles pagination & errors."""
    extractor = SECEdgarExtractor()
    result = extractor.query_filings(tickers=['AAPL'], form_types=['10-K'])
    
    assert len(result) > 0
    assert result[0]['ticker'] == 'AAPL'
    assert 'url' in result[0]

def test_chunk_text_preserves_metadata():
    """Verify chunking preserves and enriches metadata."""
    from app.pipeline.transformer import chunk_text
    
    chunks = chunk_text(
        text="Lorem ipsum dolor...",
        metadata={"ticker": "AAPL", "doc_type": "10-K"}
    )
    
    assert all(c.metadata['ticker'] == 'AAPL' for c in chunks)
    assert all(c.metadata['chunk_index'] >= 0 for c in chunks)

def test_retry_on_rate_limit():
    """Verify exponential backoff on 429."""
    extractor = SECEdgarExtractor()
    # Mock: simulate 429, expect retry
    result = extractor.fetch_with_retry(url="...", max_retries=3)
    assert result is not None
```

### **7.2 Integration Tests**

**End-to-end: API → Supabase → Vector DB**
```python
async def test_full_pipeline_integration():
    """Verify full extraction → transformation → sync."""
    run_id = "test-run-123"
    
    # 1. Extract sample document
    supabase.table('raw_documents').insert({
        'source_type': 'edgar',
        'ticker': 'TEST',
        'content_text': 'Sample financial text...',
        'extraction_status': 'extracted'
    })
    
    # 2. Run transformation
    await process_chunks(run_id)
    
    # 3. Verify chunks created
    chunks = supabase.table('processed_chunks').select('*').eq(
        'raw_document_id', raw_doc_id
    )
    assert len(chunks) > 0
    
    # 4. Verify embeddings created
    embeddings = supabase.table('embeddings').select('*').eq(
        'chunk_id', chunks[0]['id']
    )
    assert len(embeddings) > 0
    assert len(embeddings[0]['embedding_vector']) == 1536
```

### **7.3 Pipeline Verification Checklist**

- [ ] SEC EDGAR can extract filings for 5+ tickers without errors
- [ ] Seeking Alpha transcripts extracted with speaker metadata
- [ ] Market data syncs daily without duplicates
- [ ] FINRA feeds deduplicated by URL hash
- [ ] All chunks generated with proper metadata and indices
- [ ] Embeddings stored with correct dimensions (1536 for text-embedding-3-small)
- [ ] pg_cron jobs trigger on schedule (no missed runs)
- [ ] Failed jobs logged and retry after 1 hour
- [ ] Slack alerts fire for permanent failures (>3 retries)
- [ ] Sync to ChromaDB completes with all vectors
- [ ] <30min latency from extraction to vector DB (weekly batch)
- [ ] <0.1% error rate (max 1 failure per 1000 documents)

---

## **Section 8: Critical Decisions & Trade-offs**

| Decision | Choice | Rationale | Alternative |
|----------|--------|-----------|------------|
| **Deployment** | Supabase Edge Func + Python Worker | Serverless (low ops), cost-effective for small volume | Airflow (complex, overkill for <100 docs/month) |
| **Chunking** | Recursive Character (512 tokens) | Balances context size & token cost | Semantic chunking (slower, higher cost) |
| **Embeddings** | text-embedding-3-small | Cheap ($0.02/1M tokens), sufficient for fintech | text-embedding-3-large (3x cost, marginal improvement) |
| **Vector DB** | ChromaDB (dev) → Pinecone (prod) | Fast iteration + production scalability | Single Vector DB (less flexibility) |
| **Retry Strategy** | Exponential backoff + Celery queue | Handles rate limits & transient failures gracefully | Simple 3x retry (can hammer APIs) |
| **Monitoring** | ingestion_logs table + Slack alerts | Simple, queryable, real-time | External monitoring (added dependency) |

**Cost Estimate (monthly)**:
- SEC EDGAR: FREE (no API key needed)
- Seeking Alpha: ~$50-100/month (API tier)
- IEX Cloud: ~$50/month (starter plan)
- OpenAI Embeddings: ~$1-2 (<100 docs/month × 50 chunks avg × $0.02/1M tokens)
- Supabase (generous free tier): ~$0-25 (overage)
- **Total: ~$100-180/month**

---

## **Section 9: Technology Stack Summary**

| Layer | Technology | Rationale |
|-------|-----------|-----------|
| **Orchestration** | Supabase pg_cron + Edge Functions | Serverless, integrated, low cost |
| **Async Tasks** | Python FastAPI + Celery | Flexible, scalable task queue |
| **Extraction** | Python `requests` + `beautifulsoup4` | Lightweight, well-documented |
| **Chunking** | LangChain `RecursiveCharacterTextSplitter` | Production-proven, configurable |
| **Embeddings** | OpenAI `text-embedding-3-small` | Fast, cheap, high quality |
| **Database** | Supabase PostgreSQL + pgvector | Managed, vector-native, RLS support |
| **Vector DB** | ChromaDB (dev) / Pinecone (prod) | Easy local dev, serverless prod |
| **Monitoring** | Custom ingestion_logs + Slack | Simple, queryable, real-time |
| **Testing** | pytest + pytest-asyncio | Standard, async-compatible |

---

## **Section 10: Implementation Roadmap (Phases)**

| Phase | Timeline | Deliverables | Owner |
|-------|----------|--------------|-------|
| **Phase 1: Foundation** | Week 1 | Supabase schema, SEC EDGAR extractor, logging | Backend |
| **Phase 2: Multi-source** | Week 2 | Seeking Alpha, IEX Cloud, FINRA extractors | Backend |
| **Phase 3: Transformation** | Week 3 | Chunking, metadata enrichment, embedding pipeline | ML Eng |
| **Phase 4: Sync & Monitoring** | Week 4 | Vector DB sync, alerting, retry logic, tests | DevOps/Backend |
| **Phase 5: Scaling** | Week 5+ | Pinecone migration, load testing, cost optimization | DevOps |

---

## **Key Architectural Principles**

1. **Separation of Concerns**: Extraction, transformation, loading live in independent modules/functions
2. **Idempotence**: All operations can be safely retried without duplicates
3. **Observability**: Every step logged with run_id for tracing failures
4. **Cost Awareness**: Cheap embeddings model, batch processing, deduplication
5. **Error Recovery**: Retry queues, exponential backoff, Slack alerts for permanent failures
6. **Data Freshness**: Weekly extraction for documents, daily for market data

---

### **Next Steps for Development Team**

1. **Setup Supabase project** → Create schema from SQL above
2. **Implement SEC EDGAR extractor** → Test with 5 tickers
3. **Add pg_cron triggers** → Verify schedule execution
4. **Build Python worker** → FastAPI + Celery for async tasks
5. **Create Edge Functions** → Orchestrate extraction & transformation
6. **Implement embedding pipeline** → Call OpenAI API, store vectors
7. **Add sync to ChromaDB** → Verify vectors queryable
8. **Test error scenarios** → Rate limits, timeouts, malformed data
9. **Setup monitoring** → Slack alerts, dashboard
10. **Load test** → Verify <30min latency with full dataset

---

I've created a comprehensive architectural document tailored to your setup. Let me now present this as a clean, scannable plan for your review:

## **Plan: FinSight RAG Data Ingestion Pipeline**

**TL;DR**: Multi-source serverless pipeline (SEC EDGAR, earnings calls, market data, regulatory feeds) → Supabase (raw/processed/embeddings tables) → Transformation via Edge Functions + Python workers → ChromaDB/Pinecone sync. Scheduled weekly/daily via pg_cron; errors trigger retries + Slack alerts. Designed for <100 docs/month, <30min latency, <0.1% error rate.

**Steps**

1. **Data Source Extraction** (*depends on infrastructure setup*)
   - SEC EDGAR API: Weekly 10-K/10-Q fetches (free, no auth)
   - Seeking Alpha: Earnings transcripts via API key (weekly, paid)
   - IEX Cloud: Market data daily (price, volume, ratios)
   - FINRA RSS feeds: Regulatory notices daily (free)
   - All raw data → Supabase `raw_documents` table with URL deduplication

2. **Supabase Schema Design** (*foundation for all stages*)
   - `raw_documents`: Extracted bytes + metadata (ticker, doc_type, source_url)
   - `processed_chunks`: Cleaned, chunked text (512 tokens) with enriched metadata
   - `embeddings`: Vector representations (1536-dim from OpenAI text-embedding-3-small)
   - `ingestion_logs`: Audit trail for error recovery + monitoring
   - `sync_status`: Tracks what's synced to ChromaDB/Pinecone
   - All tables indexed on ticker, doc_type, timestamp for fast queries

3. **Extraction Pipeline** (*parallel with step 1*)
   - Python FastAPI worker: Handles SEC EDGAR, Seeking Alpha extraction with auth/pagination/error handling
   - Retry logic: Exponential backoff on 429 (rate limit), 3x max attempts
   - Error handling: Log failures to ingestion_logs, trigger Slack alerts for permanent failures
   - Deduplication: MD5 hash of URLs prevents duplicate ingestion

4. **Transformation Pipeline** (*depends on step 2 schema*)
   - **Cleaning**: Remove boilerplate, normalize encoding, validate text (via Supabase Edge Function)
   - **Chunking**: LangChain RecursiveCharacterTextSplitter (512 tokens, 50-token overlap) → preserves metadata
   - **Enrichment**: Add ticker, section, source_url, fiscal_year to each chunk
   - **Embedding**: Batch OpenAI calls (100 chunks/request) → store 1536-dim vectors in embeddings table
   - Processing status tracked: `embedding_pending` → `embedded` → `sync_pending`

5. **Loading & Indexing** (*depends on step 2*)
   - Upsert processed chunks with conflict handling (avoid duplicates)
   - Create pgvector ivfflat indexes on embedding_vector for similarity search
   - Composite indexes on (ticker, doc_type, created_at) for metadata filtering
   - Row-level security: Only service_role writes, public reads via API

6. **Scheduling & Orchestration** (*depends on steps 1-5*)
   - **pg_cron jobs** (no external orchestrator needed):
     - `0 2 * * 1`: Weekly SEC EDGAR extraction (Monday 2 AM UTC)
     - `0 8 * * *`: Daily market data refresh (daily 8 AM UTC)
     - `0 9 * * *`: Daily FINRA feeds (daily 9 AM UTC)
   - **Supabase Edge Functions**: Trigger extraction, transformation, sync workflows
   - **Python Celery**: Async task queue for long-running jobs (embedding, vector DB sync)
   - **Retry mechanism**: Failed jobs re-queued after 1 hour, max 3 attempts

7. **Error Recovery & Monitoring** (*depends on step 6*)
   - Ingestion logs with run_id linking: trace failures across stages
   - Slack notifications: Permanent failures (>3 retries), error rate >0.1%
   - Grafana dashboard (optional): Query ingestion_logs for latency, success rates
   - Cost tracking: Log tokens_used per embedding call

8. **Vector DB Sync** (*parallel with step 7*)
   - Sync worker polls sync_status table for `sync_pending` chunks
   - Batch insert to ChromaDB (dev) with metadata + embeddings
   - Later migrate to Pinecone serverless (prod) without schema changes
   - Idempotent: Re-syncing same chunks doesn't duplicate

**Relevant files**
- [app/pipeline/extractors/sec_edgar.py](app/pipeline/extractors/sec_edgar.py) — SEC EDGAR extraction logic (rate-limit handling, pagination)
- [app/pipeline/extractors/seeking_alpha.py](app/pipeline/extractors/seeking_alpha.py) — Earnings transcript extraction
- [app/pipeline/transformer.py](app/pipeline/transformer.py) — Text cleaning, LangChain chunking, metadata enrichment
- [app/pipeline/embedder.py](app/pipeline/embedder.py) — OpenAI embeddings API wrapper (batch calls, cost tracking)
- [app/pipeline/vector_sync.py](app/pipeline/vector_sync.py) — ChromaDB/Pinecone sync logic
- `supabase/functions/ingest-sec-edgar/index.ts` — Edge Function triggering extraction
- `supabase/functions/process-chunks/index.ts` — Edge Function orchestrating transformation
- `supabase/migrations/001_create_schema.sql` — Full Supabase schema (8 tables + indexes + RLS)

**Verification**
1. **Unit tests**: SEC EDGAR extraction, chunking metadata preservation, embedding vector dimensions
2. **Integration tests**: Raw document → chunks → embeddings → ChromaDB (end-to-end)
3. **Manual validation**:
   - SEC EDGAR extracts 5+ tickers without errors
   - Chunks generated with chunk_index and metadata intact
   - Embeddings stored with 1536 dimensions
   - pg_cron jobs execute on schedule (check Supabase logs)
   - Failed extractions retry after 1 hour
   - Slack alerts fire for permanent failures
4. **Performance**: <30min latency from extraction to vector DB, <0.1% error rate

**Decisions** (*from alignment phase*)
- **Deployment**: Supabase Edge Functions + pg_cron + Python workers → serverless, low ops, cost-effective for <100 docs/month
- **Chunking strategy**: Recursive Character (512 tokens) → balances context size & cost; semantic chunking too slow for weekly batch
- **Embeddings model**: text-embedding-3-small → $0.02/1M tokens (10x cheaper than large, sufficient for retrieval)
- **Retry strategy**: Exponential backoff + Celery queue → handles rate limits gracefully without hammering APIs
- **Schema design**: Separate raw/processed/embeddings tables → clean separation of concerns, easier to debug & trace
- **Vector DB**: ChromaDB (dev) → Pinecone (prod) → fast local iteration + production scalability without schema rework

**Further Considerations**

1. **Data Volume Scaling**: Plan supports <100 docs/month comfortably. For >1000 docs/month, recommend:
   - Switch to hourly batch ingestion (vs. weekly)
   - Implement streaming ingestion (Kafka) instead of batch
   - Use Pinecone serverless from day 1 (vs. ChromaDB → Pinecone migration)

2. **Cost Optimization**:
   - Use gpt-4o-mini for development ($0.00015/1K input tokens vs. $0.005 for gpt-4o)
   - Batch embeddings: 100 chunks per API call (vs. 1-by-1)
   - Estimated monthly cost: ~$100-180 (Seeking Alpha + IEX Cloud + OpenAI embeddings)

3. **Future Enhancements** (post-launch):
   - Multi-modal extraction: Parse charts/tables from PDFs using GPT-4o vision
   - Self-RAG: Add ISREL/ISSUP tokens to decide if retrieval is necessary
   - Real-time alerts: Webhook on new SEC filings or earnings announcements
   - LangGraph agents: Wrap RAG in agents that can call external tools (yfinance, news APIs)

---

**Would you like me to:**
- [ ] Refine any specific section (e.g., schema design, error handling)?
- [ ] Add implementation examples for SEC EDGAR or Seeking Alpha extractors?
- [ ] Expand the Supabase schema with additional tables (audit, versioning)?
- [ ] Create detailed SQL migrations file?
- [ ] Design monitoring dashboard queries?

Or are you ready for **handoff** to your development team?