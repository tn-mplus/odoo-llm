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

    def _detect_document_type(self, raw_data):
        """Detect whether raw binary data is a PDF or an image.

        Args:
            raw_data: raw bytes.

        Returns:
            str: 'pdf' if the data is a PDF, 'image' otherwise.
        """
        if raw_data.startswith(b"%PDF"):
            return "pdf"
        return "image"

    def _prepare_document_data(self, document_data):
        """Normalize document input to a list of (raw_bytes, mimetype) tuples.

        Handles the following as input:
            - bytes: raw PDF or image bytes (passed through as-is)
            - str: already base64-encoded string (decoded to raw bytes)
            - str: HTTP/HTTPS URL (fetched, returned as raw bytes)

        A non-URL str is assumed to already be base64-encoded, not raw text.

        For images, returns a single-element list.
        For PDFs, converts each page to a PNG image and returns one entry per page.

        Args:
            document_data: bytes, base64 str, or URL str.

        Returns:
            list[tuple[bytes, str]]: List of (raw_bytes, mimetype) tuples,
                one per page for PDFs, one total for images.
        """
        if isinstance(document_data, bytes):
            raw = document_data
        elif isinstance(document_data, str):
            if document_data.startswith(("http://", "https://")):
                response = requests.get(document_data, timeout=30)
                response.raise_for_status()
                raw = response.content
            else:
                raw = base64.b64decode(document_data)
        else:
            raise TypeError(
                f"document_data must be bytes or str, got {type(document_data)}"
            )

        doc_type = self._detect_document_type(raw)

        if doc_type == "image":
            mimetype = _detect_image_mimetype(raw) or "image/png"
            return [(raw, mimetype)]

        page_images = self._pdf_to_images(raw)
        return [(img, "image/png") for img in page_images]

    def ocr(self, image_data, prompt=None, model=None, **kwargs):
        """Extract text from images/PDFs using this provider.

        Dispatches to provider-specific ``{service}_ocr()`` via ``_dispatch``
        with a pre-normalized flat list of ``(raw_bytes, mimetype)`` tuples.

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
