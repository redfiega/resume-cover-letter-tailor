import io
import pdfplumber
import os
from docx import Document


def extract_text_from_pdf(file_path) -> str:
    """Extract text from a PDF file."""
    text = ""
    with pdfplumber.open(file_path) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text += page_text + "\n"
    return text.strip()


def extract_text_from_docx(file_path) -> str:
    """Extract text from a Word document."""
    doc = Document(file_path)
    text = ""
    for paragraph in doc.paragraphs:
        if paragraph.text.strip():
            text += paragraph.text + "\n"
    return text.strip()


def extract_cv_text(uploaded_file) -> str:
    """Extract text from an uploaded CV file (PDF or Word).

    The file is read directly from memory and never saved to the server, so
    people using the app at the same time can't see each other's files.
    """
    file_extension = os.path.splitext(uploaded_file.name)[1].lower()
    file_data = io.BytesIO(uploaded_file.getvalue())

    if file_extension == ".pdf":
        return extract_text_from_pdf(file_data)
    if file_extension == ".docx":
        return extract_text_from_docx(file_data)
    return ""