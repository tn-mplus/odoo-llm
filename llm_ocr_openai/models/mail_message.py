import logging

from odoo import models, tools

_logger = logging.getLogger(__name__)


class MailMessage(models.Model):
    _inherit = "mail.message"

    def openai_format_message(self, is_multimodal=False, is_audio_model=False):
        self.ensure_one()

        if self.is_llm_user_message()[self] and is_multimodal:
            body = self.body
            if body:
                body = tools.html2plaintext(body)

            images = self._get_image_attachments()

            if images:
                content = [
                    {
                        "type": "text",
                        "text": body or "Extract all text from this image accurately.",
                    }
                ]
                for img in images:
                    content.append(
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:{img['mimetype']};base64,{img['data']}",
                            },
                        }
                    )
                return {"role": "user", "content": content}

        return super().openai_format_message(
            is_multimodal=is_multimodal, is_audio_model=is_audio_model
        )
