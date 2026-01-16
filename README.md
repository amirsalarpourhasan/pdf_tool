# PDF Toolset (Python + Flask)

A web-based tool for manipulating PDF files.

## Features

*   **PDF Separator**: Upload a PDF, view pages in a grid, select specific pages (click or drag), and extract them into a new file.
*   **OCR (Image to Text)**: Convert scanned Persian/English PDFs to text with progress tracking.
*   **File Management**: Download or delete generated files directly from the UI.

## Requirements

*   Python 3.x
*   `tesseract-ocr` and `poppler-utils` installed on your system.

## Installation

1.  **Install System Dependencies**:
    ```bash
    sudo apt-get update
    sudo apt-get install -y python3-pip poppler-utils tesseract-ocr tesseract-ocr-fas
    ```

2.  **Install Python Packages**:
    ```bash
    pip3 install flask PyPDF2 pdf2image pytesseract
    ```

## Usage

1.  Run the application:
    ```bash
    python3 app.py
    ```
2.  Open your browser and go to `http://localhost:5000`.

## How it works

*   **Upload**: Files are temporarily saved in `uploads/`.
*   **Processing**:
    *   **Separator**: Uses `PyPDF2` to extract selected pages.
    *   **OCR**: Uses `pdf2image` to convert pages to images, then `pytesseract` to read text.
*   **Output**: All generated files are saved in `output/` and can be managed from the dashboard.
