class ResumeParser:

    @staticmethod
    def extract_text(file_field) -> str:
        """Read an uploaded resume (PDF, DOCX or plain text) and return its text."""
        name = (getattr(file_field, "name", "") or "").lower()

        try:
            if name.endswith(".pdf"):
                return ResumeParser._extract_pdf(file_field)
            if name.endswith(".docx"):
                return ResumeParser._extract_docx(file_field)

            file_field.open("rb")
            try:
                data = file_field.read()
            finally:
                file_field.close()
            return data.decode("utf-8", errors="ignore").strip()
        except Exception as exc:
            raise ValueError(f"Could not read resume file: {exc}") from exc

    # Old (misspelled) name kept so any other code that still calls it won't break.
    extract_test = extract_text

    @staticmethod
    def _extract_pdf(file_field) -> str:
        import pdfplumber

        text_parts = []
        file_field.open("rb")
        try:
            with pdfplumber.open(file_field) as pdf:
                for page in pdf.pages:
                    text_parts.append(page.extract_text() or "")
        finally:
            file_field.close()
        return "\n".join(text_parts).strip()

    @staticmethod
    def _extract_docx(file_field) -> str:
        import docx

        file_field.open("rb")
        try:
            document = docx.Document(file_field)
        finally:
            file_field.close()
        return "\n".join(paragraph.text for paragraph in document.paragraphs).strip()