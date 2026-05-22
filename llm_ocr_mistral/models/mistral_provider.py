import json
import logging

from odoo import models

_logger = logging.getLogger(__name__)


class LLMProvider(models.Model):
    _inherit = "llm.provider"

    def _dispatch(self, method, *args, record=None, **kwargs):
        if method == "ocr" and self.service == "mistral":
            return self.mistral_ocr(*args, **kwargs)
        return super()._dispatch(method, *args, record=record, **kwargs)

    def mistral_ocr(self, pages, prompt=None, model=None, **kwargs):
        model = self.get_model(model, "ocr")
        contents = []
        raw_responses = []

        for raw_bytes, mimetype in pages:
            ocr_response = self.process_ocr(
                model_name=model.name,
                data=raw_bytes,
                mimetype=mimetype,
                **kwargs,
            )
            page_text = "\n\n".join(
                page.markdown for page in ocr_response.pages if page.markdown
            )
            contents.append(page_text)
            raw_responses.append(json.loads(ocr_response.model_dump_json()))

        return {
            "content": "\n\n".join(c for c in contents if c),
            "raw_responses": raw_responses,
        }
