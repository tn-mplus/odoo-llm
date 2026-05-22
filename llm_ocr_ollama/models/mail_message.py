import logging

from odoo import models, tools

_logger = logging.getLogger(__name__)


class MailMessage(models.Model):
    _inherit = "mail.message"

    def ollama_format_message(self):
        self.ensure_one()

        if self.is_llm_user_message()[self]:
            body = self.body
            if body:
                body = tools.html2plaintext(body)

            images = self._get_image_attachments()

            formatted = {"role": "user"}

            if images:
                formatted["content"] = body or "Extract all text from this image accurately."
                formatted["images"] = [img["data"] for img in images]
            elif body:
                formatted["content"] = body

            return formatted

        return super().ollama_format_message()
