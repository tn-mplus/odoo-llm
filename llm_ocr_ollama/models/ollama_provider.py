import base64
import logging

from odoo import Command, models

_logger = logging.getLogger(__name__)


class LLMProvider(models.Model):
    _inherit = "llm.provider"

    def ollama_ocr(self, pages, prompt=None, model=None, **kwargs):
        """Extract text from images using Ollama multimodal models.

        Args:
            pages: list of (raw_bytes, mimetype) tuples, one per page.
            prompt: Optional text instruction.
            model: Optional specific ``llm.model`` record.
            **kwargs: Additional parameters passed to ``chat()``.

        Returns:
            dict: ``{'content': str}`` with extracted text, or ``{'error': str}``.
        """
        model = self.get_model(model, "multimodal")
        prompt = prompt or "Extract all text from this image accurately."
        results = []

        for raw_bytes, mimetype in pages:
            datas = base64.b64encode(raw_bytes).decode("utf-8")

            attachment = self.env["ir.attachment"].create({
                "name": "ocr_image",
                "datas": datas,
                "mimetype": mimetype,
                "res_model": "llm.provider",
                "res_id": self.id,
            })

            message = self.env["mail.message"].create({
                "body": prompt,
                "model": "llm.provider",
                "res_id": self.id,
                "subtype_id": self.env.ref("llm.mt_user").id,
                "message_type": "comment",
                "author_id": self.env.user.partner_id.id,
                "attachment_ids": [Command("link", attachment.id)],
            })

            response = self.chat(
                messages=message,
                model=model,
                stream=False,
                **kwargs,
            )
            results.append(response.get("content", ""))

        return {"content": "\n\n".join(r for r in results if r)}
