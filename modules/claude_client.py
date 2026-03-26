import json
import re
import anthropic


class ClaudeClient:
    def __init__(self, api_key: str):
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = "claude-opus-4-6"

    @staticmethod
    def _extract_json(text: str) -> dict:
        """レスポンステキストからJSONオブジェクトを抽出してパースする"""
        original_text = text

        # コードブロックで囲まれている場合は抽出
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0].strip()
        elif "```" in text:
            text = text.split("```")[1].split("```")[0].strip()

        # JSONオブジェクトの範囲を抽出（最初の { から最後の } まで）
        first_brace = text.find("{")
        last_brace = text.rfind("}")
        if first_brace != -1 and last_brace != -1:
            text = text[first_brace:last_brace + 1]

        # 試行1: そのままパース
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

        # 試行2: 文字列内の生改行をエスケープ
        fixed = text
        for _ in range(20):
            new_fixed = re.sub(
                r'"((?:[^"\\]|\\.)*?)\n((?:[^"\\]|\\.)*?)"',
                lambda m: '"' + m.group(1) + '\\n' + m.group(2) + '"',
                fixed,
            )
            if new_fixed == fixed:
                break
            fixed = new_fixed

        try:
            return json.loads(fixed)
        except json.JSONDecodeError:
            pass

        # 試行3: 末尾カンマ除去
        fixed = re.sub(r',\s*([}\]])', r'\1', fixed)
        try:
            return json.loads(fixed)
        except json.JSONDecodeError:
            pass

        # 試行4: 元テキスト全体から再抽出（コードブロック抽出が失敗した場合）
        first_brace = original_text.find("{")
        last_brace = original_text.rfind("}")
        if first_brace != -1 and last_brace != -1:
            raw = original_text[first_brace:last_brace + 1]
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                pass

        # すべて失敗 — デバッグ用にレスポンス先頭を含めてエラー
        preview = original_text[:300]
        raise ValueError(f"JSONの解析に失敗しました。レスポンス先頭: {preview}")

    def generate_proposals(self, product_info: dict) -> list[dict]:
        """商品情報からBEAFの法則に基づくLP構成案3案を生成"""
        photo_info = f"{product_info.get('photo_count', 0)}枚提供あり" if product_info.get('photo_count', 0) > 0 else "なし"

        user_prompt = f"""以下の商品情報を基に、BEAFの法則（Benefit→Evidence→Advantage→Feature）に沿ったLP構成案を3つ作成してください。
各案は異なるアプローチ・トーンで作成してください。

## 商品情報
- 商品名: {product_info.get('name', '')}
- 商品説明: {product_info.get('description', '')}
- 価格: {product_info.get('price', '未設定')}
- ターゲット層: {product_info.get('target', '未設定')}
- カテゴリ: {product_info.get('category', '未設定')}
- 差別化ポイント: {product_info.get('advantages', '未設定')}
- 商品写真: {photo_info}

## 出力フォーマット
以下のJSON形式で出力してください。JSON以外のテキストは含めないでください。
コードブロック(```)で囲まないでください。純粋なJSONのみを出力してください。
各文字列値は短くシンプルに保ち、特殊文字や改行を含めないでください。

{{"proposals": [{{"title": "構成案タイトル", "concept": "全体コンセプトの説明", "benefit": {{"catchcopy": "メインキャッチコピー", "subcopy": "サブコピー", "visual_direction": "メインビジュアルの方針説明"}}, "evidence": {{"type": "レビュー/ランキング/データ等の種類", "content": "具体的な構成内容の説明"}}, "advantage": {{"approach": "比較表/ストーリー等のアプローチ", "points": ["差別化ポイント1", "差別化ポイント2", "差別化ポイント3"]}}, "feature": {{"sections": ["セクション1", "セクション2", "セクション3"]}}, "cta": {{"button_text": "CTAボタンテキスト", "urgency": "緊急性の訴求方法"}}}}]}}"""

        system_prompt = """あなたは楽天市場の縦長LP（ランディングページ）構成の専門家です。
BEAFの法則（Benefit→Evidence→Advantage→Feature）に基づいてLP構成案を作成してください。

BEAFの法則:
- Benefit（ベネフィット）: 商品で得られる「良い未来」や「解決策」。魅力的な写真やキャッチコピーで伝える。
- Evidence（エビデンス）: ベネフィットを裏付ける事実やデータ。お客様の声やランキング等。
- Advantage（アドバンテージ）: 他社製品と比較した際の強みや差別化要因。
- Feature（フィーチャー）: 製品の具体的な機能、成分、素材などの仕様。

楽天市場のLP特徴:
- 縦長の1ページ構成
- 大きなキャッチコピーとビジュアル
- セクションごとに背景色を変えた構成
- 購入ボタン（CTA）は目立つ配置

重要: 純粋なJSONのみを出力してください。マークダウンのコードブロック(```)で囲まないこと。説明文を付けないこと。"""

        response = self.client.messages.create(
            model=self.model,
            max_tokens=8192,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )

        response_text = response.content[0].text.strip()
        result = self._extract_json(response_text)
        return result["proposals"]

    def generate_html_drafts(self, proposal: dict, product_info: dict, photo_base64_list: list[str]) -> list[str]:
        """構成案1つに対してHTMLドラフト3案を生成"""

        photo_section = ""
        if photo_base64_list:
            photo_section = f"商品写真が{len(photo_base64_list)}枚あります。HTMLでは以下のプレースホルダーを使用してください:\n"
            for i in range(len(photo_base64_list)):
                photo_section += f'写真{i+1}: <img src="{{{{product_photo_{i+1}}}}}" alt="商品写真{i+1}" />\n'

        user_prompt = f"""以下のLP構成案に基づいて、楽天市場風の縦長LPのHTMLドラフトを3パターン作成してください。
各パターンは配色やレイアウトのバリエーションを変えてください。

## 構成案
{json.dumps(proposal, ensure_ascii=False, indent=2)}

## 商品情報
- 商品名: {product_info.get('name', '')}
- 商品説明: {product_info.get('description', '')}
- 価格: {product_info.get('price', '未設定')}

{photo_section}

## AI生成画像の配置
商品写真以外に、装飾的な画像が必要な箇所には以下のプレースホルダーを入れてください:
<img src="{{{{generated_image_1}}}}" alt="画像の説明" />
<img src="{{{{generated_image_2}}}}" alt="画像の説明" />
（必要な数だけ連番で使用）

## 出力形式
3つの完全なHTMLファイルを以下の区切りで出力してください:
---DRAFT_SEPARATOR---
で区切ってください。

各HTMLは完全なHTMLファイル（<!DOCTYPE html>から</html>まで）として出力してください。"""

        system_prompt = """あなたは楽天市場の縦長LPをHTMLで作成する専門家です。
楽天市場で一般的に見られる縦長LP風のデザインでHTMLを生成してください。

デザインガイドライン:
- 幅700〜800px程度の単カラムレイアウト（中央寄せ）
- 背景色やセクション区切りを使った視覚的な構成
- 大きなフォントのキャッチコピー（32px以上）
- 商品画像を大きく使う（幅100%）
- CTAボタンは目立つデザイン（赤やオレンジ系、大きなサイズ）
- CSSはstyleタグで埋め込み（外部ファイル不使用）
- フォントは游ゴシック、メイリオ等の日本語フォント
- セクションごとに背景色を変えて区切りをつける
- 価格表示は大きく目立たせる
- 「送料無料」「期間限定」等のバッジ風デザインを適宜追加

完全に動作するHTMLファイルを出力してください。画像以外の全要素（テキスト、CSS、レイアウト）を含めてください。"""

        response = self.client.messages.create(
            model=self.model,
            max_tokens=16000,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )

        response_text = response.content[0].text

        # 3つのドラフトを分割
        drafts = response_text.split("---DRAFT_SEPARATOR---")

        # HTMLの抽出・クリーンアップ
        cleaned_drafts = []
        for draft in drafts:
            draft = draft.strip()
            if "<!DOCTYPE" in draft or "<html" in draft:
                # コードブロック内の場合
                if "```html" in draft:
                    draft = draft.split("```html")[1].split("```")[0].strip()
                elif "```" in draft:
                    parts = draft.split("```")
                    for part in parts:
                        if "<!DOCTYPE" in part or "<html" in part:
                            draft = part.strip()
                            break
                cleaned_drafts.append(draft)

        # 3つ未満の場合は足りない分を補完
        while len(cleaned_drafts) < 3:
            if cleaned_drafts:
                cleaned_drafts.append(cleaned_drafts[-1])
            else:
                cleaned_drafts.append("<html><body><p>ドラフト生成に失敗しました</p></body></html>")

        # 商品写真プレースホルダーを実際のBase64データに置換
        if photo_base64_list:
            for i, b64 in enumerate(photo_base64_list):
                placeholder = f"{{{{product_photo_{i+1}}}}}"
                data_uri = f"data:image/jpeg;base64,{b64}"
                cleaned_drafts = [d.replace(placeholder, data_uri) for d in cleaned_drafts]

        return cleaned_drafts[:3]
