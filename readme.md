# Take Home Assignment for HighLander

A document processing system that extracts metadata from multiple PDF files and determines which version is most recent.

# Overview

This application processes PDF documents to extract:
- Revision dates
- Revision numbers  
- Paragraph content
- Image counts

It then compares documents and identifies the most authoritative version using a two-tier approach: 
1) Metadata comparison for documents with different versions
2) Content-based scoring when metadata is identical.


## Installation

1) Create a virtual environment:

python -m venv venv

2) Activate the virtual environment:

source venv/bin/activate

3) Install dependencies:
pip install -r requirements.txt


## Usage

### Command Line Interface

Process PDFs from the pdfs folder:

# Command
python extract_pdfs.py

This will generate `output.json` with all extracted data and analysis.

## How It Works

### Extraction

The system extracts data from each PDF:
- Uses regex patterns to find revision dates and numbers
- Identifies paragraphs by their titles (e.g., "Paragraph 1")
- Counts images in each document
- Generates content hashes for comparison

### Comparison Algorithm

The system uses a two-tier approach:

**Tier 1 - Metadata Comparison:**
If documents have different revision dates or numbers, the system selects the document with the most recent date or highest version number.

**Tier 2 - Content-Based Scoring:**
When all documents share identical metadata, the system analyzes content using multiple methods:

1) Text Similarity - Direct character-by-character comparison
2) Normalized Text - Comparison ignoring whitespace differences
3) Paragraph Analysis - Individual paragraph comparison
4) Structural Match - Comparing paragraph and image counts
5) SimHash - Near-duplicate detection algorithm
6) Hash Fingerprints - Exact duplicate detection

The document that differs most from others is likely the newest (as it contains the latest changes).


## Technical Details


### Similarity Detection

The system uses several algorithms:

**SequenceMatcher:** Python's built-in text comparison algorithm based on finding the longest contiguous matching subsequence.

**SimHash:** A locality-sensitive hashing technique that produces similar hash values for similar documents. Documents with small Hamming distances in their SimHash values are considered similar.

**Content Hashing:** SHA-256 cryptographic hashing for exact duplicate detection.

### Scoring Logic

When metadata is identical, documents are scored based on:
- **Dissimilarity (70%):** How different the document is from others
- **Completeness (30%):** How much content the document contains

Higher scores indicate documents that are more likely to be the newest version.