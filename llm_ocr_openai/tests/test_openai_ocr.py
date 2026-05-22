from unittest.mock import patch

from odoo.tests import tagged, TransactionCase


@tagged("post_install", "-at_install")
class TestOpenAIOcr(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.provider = cls.env["llm.provider"].create({
            "name": "Test OpenAI OCR",
            "service": "openai",
            "api_key": "test-key",
        })
        cls.model = cls.env["llm.model"].create({
            "name": "gpt-4o",
            "model_use": "multimodal",
            "provider_id": cls.provider.id,
        })

    def test_openai_ocr(self):
        """Test that openai_ocr creates temp records, calls chat, and unlinks them."""
        pages = [(b"fake_image_bytes_1", "image/png"), (b"fake_image_bytes_2", "image/png")]

        calls = []

        def mock_chat(messages, model, stream, **kwargs):
            self.assertTrue(messages.exists())
            self.assertEqual(len(messages.attachment_ids), 1)
            attachment = messages.attachment_ids[0]
            self.assertTrue(attachment.exists())
            self.assertEqual(attachment.res_model, "llm.provider")
            self.assertEqual(attachment.res_id, self.provider.id)

            calls.append((messages.id, attachment.id))
            return {"content": f"Text from page {len(calls)}"}

        with patch.object(type(self.provider), "chat", side_effect=mock_chat):
            result = self.provider.openai_ocr(pages, model=self.model)

        self.assertEqual(result.get("content"), "Text from page 1\n\nText from page 2")
        self.assertEqual(len(calls), 2)

        for msg_id, att_id in calls:
            self.assertFalse(self.env["mail.message"].browse(msg_id).exists())
            self.assertFalse(self.env["ir.attachment"].browse(att_id).exists())

    def test_openai_format_message(self):
        """Test custom openai_format_message with image attachments."""
        attachment = self.env["ir.attachment"].create({
            "name": "test_image.png",
            "datas": b"Y29udGVudA==",
            "mimetype": "image/png",
            "res_model": "llm.provider",
            "res_id": self.provider.id,
        })
        message = self.env["mail.message"].create({
            "body": "",
            "model": "llm.provider",
            "res_id": self.provider.id,
            "subtype_id": self.env.ref("llm.mt_user").id,
            "message_type": "comment",
            "attachment_ids": [(4, attachment.id)],
        })

        formatted = message.openai_format_message(is_multimodal=True)
        self.assertEqual(formatted["role"], "user")
        self.assertEqual(
            formatted["content"][0]["text"],
            "Extract all text from this image accurately.",
        )
        self.assertEqual(
            formatted["content"][1]["image_url"]["url"],
            "data:image/png;base64,Y29udGVudA==",
        )

