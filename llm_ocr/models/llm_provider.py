import base64
import logging
import requests

from odoo import models

from odoo.addons.llm.models.mail_message import _detect_image_mimetype

_logger = logging.getLogger(__name__)

try:
    import pymupdf
except ImportError:
    pymupdf = None


class LLMProvider(models.Model):
    _inherit = "llm.provider"

    def _pdf_to_images(self, pdf_bytes, dpi=200):
        """Convert PDF bytes to a list of PNG image bytes, one per page.

        Args:
            pdf_bytes: Raw PDF file content as bytes.
            dpi: Rendering resolution in DPI (default 200).

        Returns:
            list[bytes]: PNG-encoded image bytes for each page.

        Raises:
            ImportError: If PyMuPDF is not installed.
        """
        if pymupdf is None:
            raise ImportError(
                "PyMuPDF is required to convert PDFs to images. "
                "Install it: pip install PyMuPDF"
            )
        images = []
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
            for page_num in range(doc.page_count):
                page = doc[page_num]
                pixmap = page.get_pixmap(dpi=dpi)
                img_bytes = pixmap.tobytes("png")
                images.append(img_bytes)
        _logger.info(
            "Converted PDF (%d pages) to images at %d DPI",
            len(images),
            dpi,
        )
        return images

    def _detect_document_type(self, datas):
        """Detect whether base64-encoded data is a PDF or an image.

        Args:
            datas: base64-encoded string.

        Returns:
            str: 'pdf' if the data is a PDF, 'image' otherwise.

        Raises:
            ValueError: If the data cannot be decoded.
        """
        raw = base64.b64decode(datas)
        if raw.startswith(b"%PDF"):
            return "pdf"
        return "image"

    def _prepare_document_data(self, document_data):
        """Normalize document input to a list of (base64_datas, mimetype) tuples.

        Handles the following as input:
            - bytes: raw PDF or image bytes
            - str: already base64-encoded string (passed through as-is)
            - str: HTTP/HTTPS URL (fetched, then base64-encoded)

        A non-URL str is assumed to already be base64-encoded, not raw text.

        For images, returns a single-element list.
        For PDFs, converts each page to a PNG image and returns one entry per page.

        Args:
            document_data: bytes, base64 str, or URL str.

        Returns:
            list[tuple[str, str]]: List of (base64_datas, mimetype) tuples,
                one per page for PDFs, one total for images.
        """
        if isinstance(document_data, bytes):
            datas = base64.b64encode(document_data).decode("utf-8")
        elif isinstance(document_data, str):
            if document_data.startswith(("http://", "https://")):
                response = requests.get(document_data, timeout=30)
                response.raise_for_status()
                datas = base64.b64encode(response.content).decode("utf-8")
            else:
                datas = document_data
        else:
            raise TypeError(
                f"document_data must be bytes or str, got {type(document_data)}"
            )

        doc_type = self._detect_document_type(datas)

        if doc_type == "image":
            mimetype = _detect_image_mimetype(base64.b64decode(datas))
            if not mimetype:
                mimetype = "image/png"
            return [(datas, mimetype)]

        pdf_bytes = base64.b64decode(datas)
        page_images = self._pdf_to_images(pdf_bytes)
        return [
            (base64.b64encode(img).decode("utf-8"), "image/png")
            for img in page_images
        ]

    def ocr(self, image_data, prompt=None, model=None, **kwargs):
        """Extract text from images/PDFs using this provider.

        Dispatches to provider-specific ``{service}_ocr()`` via ``_dispatch``
        with a pre-normalized flat list of ``(base64_datas, mimetype)`` tuples.

        Args:
            image_data: list of bytes, base64 str, or URL — each item is one
                image or PDF document.
            prompt: Optional text instruction
                    (provider default: "Extract all text from this image accurately.").
            model: Optional specific ``llm.model`` record.
            **kwargs: Additional provider-specific parameters.

        Returns:
            dict: ``{'content': str}`` with extracted text, or ``{'error': str}``.
        """
        pages = []
        for item in image_data:
            pages.extend(self._prepare_document_data(item))
        return self._dispatch("ocr", pages, prompt=prompt, model=model, **kwargs)
