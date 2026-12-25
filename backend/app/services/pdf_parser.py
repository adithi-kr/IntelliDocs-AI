from pypdf import PdfReader

# Marks where one page ends and the next begins in the stored text
PAGE_BREAK = "\f"


def extract_text_from_pdf(file_path):
    reader = PdfReader(file_path)

    # Pages without text stay as empty strings, so page numbers remain correct
    pages = [
        (page.extract_text() or "").replace(PAGE_BREAK, " ").strip()
        for page in reader.pages
    ]

    return {"pages": len(pages), "text": PAGE_BREAK.join(pages)}
