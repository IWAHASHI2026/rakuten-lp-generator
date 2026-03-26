import base64
import re
from io import BytesIO
from PIL import Image


class ImageHandler:
    @staticmethod
    def to_base64(image_bytes: bytes, mime_type: str = "image/png") -> str:
        """画像バイト列をBase64データURIに変換"""
        b64 = base64.b64encode(image_bytes).decode("utf-8")
        return f"data:{mime_type};base64,{b64}"

    @staticmethod
    def file_to_base64(uploaded_file) -> str:
        """Streamlitのアップロードファイルをbase64文字列に変換"""
        file_bytes = uploaded_file.read()
        uploaded_file.seek(0)
        b64 = base64.b64encode(file_bytes).decode("utf-8")
        return b64

    @staticmethod
    def file_to_base64_data_uri(uploaded_file) -> str:
        """Streamlitのアップロードファイルをbase64データURIに変換"""
        file_bytes = uploaded_file.read()
        uploaded_file.seek(0)
        mime = uploaded_file.type or "image/jpeg"
        b64 = base64.b64encode(file_bytes).decode("utf-8")
        return f"data:{mime};base64,{b64}"

    @staticmethod
    def extract_placeholders(html: str) -> list[dict]:
        """HTMLからプレースホルダー({{generated_image_N}})とalt属性を抽出"""
        pattern = r'<img[^>]*src=["\']?\{\{generated_image_(\d+)\}\}["\']?[^>]*>'
        matches = re.finditer(pattern, html)

        placeholders = []
        for match in matches:
            full_tag = match.group(0)
            image_num = match.group(1)

            alt_match = re.search(r'alt=["\']([^"\']*)["\']', full_tag)
            alt_text = alt_match.group(1) if alt_match else f"生成画像{image_num}"

            placeholders.append({
                "placeholder": f"{{{{generated_image_{image_num}}}}}",
                "number": int(image_num),
                "alt_text": alt_text,
                "full_tag": full_tag,
            })

        return placeholders

    @staticmethod
    def replace_placeholders(html: str, images: dict[str, str]) -> str:
        """プレースホルダーをBase64画像データURIに置換
        images: {"{{generated_image_1}}": "data:image/png;base64,...", ...}
        """
        for placeholder, data_uri in images.items():
            html = html.replace(placeholder, data_uri)
        return html

    @staticmethod
    def create_placeholder_image(width: int = 600, height: int = 400, text: str = "画像生成中...") -> str:
        """プレースホルダー用のダミー画像をBase64で生成"""
        img = Image.new("RGB", (width, height), color=(230, 230, 230))
        buffer = BytesIO()
        img.save(buffer, format="PNG")
        b64 = base64.b64encode(buffer.getvalue()).decode("utf-8")
        return f"data:image/png;base64,{b64}"
