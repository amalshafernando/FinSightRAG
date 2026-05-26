# FinSight RAG Project Structure

```
FinSightRAG/
├── app/
│   ├── __init__.py
│   ├── config.py
│   ├── main.py
│   ├── models/
│   │   ├── chunk.py
│   │   └── request.py
│   ├── pipeline/
│   │   ├── embedder.py
│   │   ├── generator.py
│   │   ├── ingestion.py
│   │   ├── reranker.py
│   │   └── retriever.py
│   └── ui/
│       └── app.py
├── chroma_db/
├── data/
│   ├── processed/
│   └── raw/
├── eval/
│   ├── ragas_results.csv
│   └── test_questions.json
├── notebooks/
│   ├── 01_data_exploration.ipynb
│   ├── 02_chunking_experiments.ipynb
│   └── 03_ragas_analysis.ipynb
├── scripts/
│   ├── evaluate.py
│   ├── guidebook_content.txt
│   └── ingest.py
├── tests/
│   ├── test_api.py
│   ├── test_ingestion.py
│   └── test_retrieval.py
├── .env
├── docker-compose.yml
├── Dockerfile
├── guide.md
├── LICENSE
├── README.md
└── requirements.txt
```