from dotenv import load_dotenv
from docling.document_converter import DocumentConverter
from pathlib import Path
import os

# Load environment variables
load_dotenv()

PDF_PATH = os.getenv("PDF_PATH")
OUTPUT_DIR = os.getenv("OUTPUT_DIR")

if not PDF_PATH:
    raise ValueError("PDF_PATH not found in .env file")

if not OUTPUT_DIR:
    raise ValueError("OUTPUT_DIR not found in .env file")

# Convert OUTPUT_DIR string to Path object
OUTPUT_DIR = Path(OUTPUT_DIR)

# Create output directory if it doesn't exist
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

print("Initializing Docling DocumentConverter...")

# Initialize converter
converter = DocumentConverter()

print(f"Starting conversion for: {PDF_PATH}")
print("⚡ Note: For 1500-2000 pages, this will take some time and heavy RAM usage.")

try:
    # Convert PDF
    result = converter.convert(PDF_PATH)
    document = result.document

    # 1. Export to Markdown
    print("Exporting content to Markdown...")
    markdown_content = document.export_to_markdown()

    with open(OUTPUT_DIR / "output.md", "w", encoding="utf-8") as f:
        f.write(markdown_content)

    # 2. Export to Lossless JSON
    print("Exporting structure to JSON...")
    document.save_as_json(OUTPUT_DIR / "output.json")

    print(f"🎉 PDF parsed and exported successfully to: {OUTPUT_DIR}")

except Exception as e:
    print(f"❌ An error occurred during parsing: {e}")