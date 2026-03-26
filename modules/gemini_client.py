from google import genai
from google.genai import types


class GeminiClient:
    def __init__(self, api_key: str):
        self.client = genai.Client(api_key=api_key)
        self.model = "gemini-2.0-flash-exp"

    def generate_image(self, prompt: str, product_name: str = "") -> bytes | None:
        """プロンプトから画像を生成し、バイト列で返す"""
        full_prompt = f"""ECサイト（楽天市場）のランディングページ用の画像を生成してください。

商品: {product_name}
画像の用途: {prompt}
スタイル: 商品販売ページ向け、明るく清潔感があり、プロフェッショナルな仕上がり。日本のECサイト風。"""

        try:
            response = self.client.models.generate_content(
                model=self.model,
                contents=full_prompt,
                config=types.GenerateContentConfig(
                    response_modalities=["IMAGE", "TEXT"],
                ),
            )

            for part in response.candidates[0].content.parts:
                if part.inline_data is not None:
                    return part.inline_data.data

            return None
        except Exception as e:
            print(f"画像生成エラー: {e}")
            return None
