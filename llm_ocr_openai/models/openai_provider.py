import base64
import logging

from odoo import Command, models

_logger = logging.getLogger(__name__)


class LLMProvider(models.Model):
    _inherit = "llm.provider"

    def openai_ocr(self, pages, prompt=None, model=None, **kwargs):
        """Extract text from image pages using OpenAI multimodal chat."""
        model = self.get_model(model, "multimodal")
        prompt = prompt or "Extract all text from this image accurately."
        mt_user_id = self.env.ref("llm.mt_user").id
        page_texts = []

        # Default max_tokens to 4000 for compatibility with free tier and OpenRouter limits
        if "max_tokens" not in kwargs and "max_completion_tokens" not in kwargs:
            kwargs["max_tokens"] = 4000

        for raw_bytes, mimetype in pages:
            datas = base64.b64encode(raw_bytes).decode("utf-8")
            attachment = self.env["ir.attachment"].create({
                "name": "ocr_temp_image",
                "datas": datas,
                "mimetype": mimetype,
                "res_model": "llm.provider",
                "res_id": self.id,
            })
            message = self.env["mail.message"].create({
                "body": prompt,
                "model": "llm.provider",
                "res_id": self.id,
                "subtype_id": mt_user_id,
                "message_type": "comment",
                "author_id": self.env.user.partner_id.id,
                "attachment_ids": [Command.link(attachment.id)],
            })
            response = self.chat(
                messages=message,
                model=model,
                stream=False,
                **kwargs,
            )
            page_texts.append(response.get("content", ""))

        return {"content": "\n\n".join(r for r in page_texts if r)}

    def openai_chat(
        self,
        messages,
        model=None,
        stream=False,
        tools=None,
        prepend_messages=None,
        **kwargs,
    ):
        """Override to support completions parameters like max_tokens."""
        model = self.get_model(model, "chat")
        formatted_messages = self.format_messages(messages, model=model)
        if prepend_messages:
            formatted_messages = prepend_messages + formatted_messages

        params = {
            "model": model.name,
            "stream": stream,
            "messages": formatted_messages,
        }

        # Forward standard API arguments from kwargs
        for param in (
            "max_tokens",
            "max_completion_tokens",
            "temperature",
            "top_p",
            "response_format",
        ):
            if param in kwargs:
                params[param] = kwargs[param]

        if tools:
            formatted_tools = self.format_tools(tools)
            if formatted_tools:
                params["tools"] = formatted_tools
                params["tool_choice"] = kwargs.get("tool_choice", "auto")

        response = self.client.chat.completions.create(**params)

        if not stream:
            return self._openai_process_non_streaming_response(response)
        return self._openai_process_streaming_response(response)

