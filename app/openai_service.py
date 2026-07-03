from openai import OpenAI

from app.config import settings


class OpenAIService:
    def __init__(self) -> None:
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is required")
        self.client = OpenAI(api_key=settings.openai_api_key)

    def answer_question(self, question: str, context: str) -> str:
        response = self.client.responses.create(
            model=settings.openai_chat_model,
            input=[
                {
                    "role": "system",
                    "content": (
                        "You are a legal QA assistant. Answer only from the provided legal sources. "
                        "If the sources do not contain enough information, say that the provided corpus "
                        "does not contain enough information. Include concise legal reasoning and do not "
                        "invent citations."
                    ),
                },
                {
                    "role": "user",
                    "content": f"Question:\n{question}\n\nLegal source excerpts:\n{context}",
                },
            ],
        )
        return response.output_text.strip()

    def ocr_page_image(self, image_data_url: str, page_number: int) -> str:
        response = self.client.responses.create(
            model=settings.openai_ocr_model,
            input=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_text",
                            "text": (
                                "Transcribe this scanned Vietnamese legal document page exactly into plain text. "
                                "Preserve article headings such as 'Điều 1', section/chapter headings, numbering, "
                                "and Vietnamese diacritics. Do not summarize. If a word is unclear, keep the best "
                                f"readable transcription. Page number: {page_number}."
                            ),
                        },
                        {"type": "input_image", "image_url": image_data_url},
                    ],
                }
            ],
        )
        return response.output_text.strip()


def get_openai_service() -> OpenAIService:
    return OpenAIService()
