import streamlit as st
from modules.claude_client import ClaudeClient
from modules.gemini_client import GeminiClient
from modules.image_handler import ImageHandler


class LPGenerator:
    def __init__(self, claude_client: ClaudeClient, gemini_client: GeminiClient):
        self.claude = claude_client
        self.gemini = gemini_client
        self.image_handler = ImageHandler()

    def create_proposals(self, product_info: dict) -> list[dict]:
        """LP構成案3案を作成"""
        return self.claude.generate_proposals(product_info)

    def create_drafts(self, proposal: dict, product_info: dict, photo_base64_list: list[str]) -> list[str]:
        """選択した構成案からHTMLドラフト3案（画像埋め込み済み）を作成"""

        # Step 1: Claude APIでHTMLドラフト生成（プレースホルダー付き）
        raw_drafts = self.claude.generate_html_drafts(proposal, product_info, photo_base64_list)

        # Step 2: 各ドラフトのプレースホルダーをAI生成画像で置換
        final_drafts = []
        for i, draft in enumerate(raw_drafts):
            st.text(f"ドラフト{i+1}の画像を生成中...")
            final_draft = self._fill_images(draft, product_info.get("name", ""))
            final_drafts.append(final_draft)

        return final_drafts

    def _fill_images(self, html: str, product_name: str) -> str:
        """HTMLのプレースホルダーをGemini生成画像で埋める"""
        placeholders = self.image_handler.extract_placeholders(html)

        if not placeholders:
            return html

        images = {}
        for ph in placeholders:
            image_bytes = self.gemini.generate_image(
                prompt=ph["alt_text"],
                product_name=product_name,
            )

            if image_bytes:
                data_uri = self.image_handler.to_base64(image_bytes)
            else:
                data_uri = self.image_handler.create_placeholder_image(
                    text=ph["alt_text"]
                )

            images[ph["placeholder"]] = data_uri

        return self.image_handler.replace_placeholders(html, images)
