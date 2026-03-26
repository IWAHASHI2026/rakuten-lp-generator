import os
import json
from pathlib import Path
import streamlit as st
from dotenv import load_dotenv

from modules.claude_client import ClaudeClient
from modules.gemini_client import GeminiClient
from modules.image_handler import ImageHandler
from modules.lp_generator import LPGenerator

load_dotenv()

PRODUCT_INFO_PATH = Path(__file__).parent / "product_info.json"


def _load_saved_product_info() -> dict:
    if PRODUCT_INFO_PATH.exists():
        return json.loads(PRODUCT_INFO_PATH.read_text(encoding="utf-8"))
    return {}


def _save_product_info(info: dict):
    PRODUCT_INFO_PATH.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")

# ページ設定
st.set_page_config(
    page_title="楽天LP自動生成ツール",
    page_icon="🛒",
    layout="wide",
)

# --- セッション状態の初期化 ---
if "step" not in st.session_state:
    st.session_state.step = 1
if "product_info" not in st.session_state:
    st.session_state.product_info = {}
if "uploaded_photos" not in st.session_state:
    st.session_state.uploaded_photos = []
if "photo_base64_list" not in st.session_state:
    st.session_state.photo_base64_list = []
if "proposals" not in st.session_state:
    st.session_state.proposals = []
if "selected_proposals" not in st.session_state:
    st.session_state.selected_proposals = []
if "drafts" not in st.session_state:
    st.session_state.drafts = {}
if "generation_count" not in st.session_state:
    st.session_state.generation_count = 0


def init_clients():
    """APIクライアントの初期化"""
    anthropic_key = os.getenv("ANTHROPIC_API_KEY", "")
    google_key = os.getenv("GOOGLE_API_KEY", "")

    if not anthropic_key or not google_key:
        st.error("APIキーが設定されていません。`.env`ファイルに`ANTHROPIC_API_KEY`と`GOOGLE_API_KEY`を設定してください。")
        st.stop()

    claude = ClaudeClient(anthropic_key)
    gemini = GeminiClient(google_key)
    return LPGenerator(claude, gemini)


def render_sidebar():
    """サイドバー: 進捗表示"""
    with st.sidebar:
        st.title("楽天LP自動生成ツール")
        st.markdown("---")

        steps = [
            ("1. 商品情報入力", 1),
            ("2. LP構成案選択", 2),
            ("3. HTMLドラフト確認", 3),
        ]

        for label, step_num in steps:
            if st.session_state.step == step_num:
                st.markdown(f"**▶ {label}**")
            elif st.session_state.step > step_num:
                st.markdown(f"✅ {label}")
            else:
                st.markdown(f"⬜ {label}")

        st.markdown("---")
        if st.button("最初からやり直す"):
            for key in ["step", "product_info", "uploaded_photos", "photo_base64_list",
                        "proposals", "selected_proposals", "drafts", "generation_count"]:
                if key in st.session_state:
                    del st.session_state[key]
            st.rerun()


def step1_product_input():
    """Step 1: 商品情報入力"""
    st.header("Step 1: 商品情報を入力")
    st.markdown("販売する商品の情報を入力してください。LP構成案の生成に使用します。")

    saved = _load_saved_product_info()

    with st.form("product_form"):
        col1, col2 = st.columns(2)

        with col1:
            name = st.text_input("商品名 *", value=saved.get("name", ""), placeholder="例: 有機玄米プロテイン 500g")
            price = st.text_input("価格", value=saved.get("price", ""), placeholder="例: 3,980円（税込・送料無料）")
            target = st.text_input("ターゲット層", value=saved.get("target", ""), placeholder="例: 健康志向の30-50代女性")

        with col2:
            category = st.text_input("カテゴリ", value=saved.get("category", ""), placeholder="例: 健康食品・サプリメント")
            advantages = st.text_area(
                "競合との差別化ポイント",
                value=saved.get("advantages", ""),
                placeholder="例: 国産有機玄米100%使用、添加物不使用、管理栄養士監修",
                height=100,
            )

        description = st.text_area(
            "商品説明 *",
            value=saved.get("description", ""),
            placeholder="商品の特徴、セールスポイント、使用方法などを詳しく記載してください",
            height=200,
        )

        st.markdown("---")
        st.subheader("商品写真（任意）")
        photos = st.file_uploader(
            "商品写真をアップロード（複数可）",
            type=["jpg", "jpeg", "png", "webp"],
            accept_multiple_files=True,
        )

        submitted = st.form_submit_button("LP構成案を生成する", type="primary", use_container_width=True)

    if submitted:
        if not name or not description:
            st.error("商品名と商品説明は必須です。")
            return

        # 写真をBase64に変換
        photo_base64_list = []
        if photos:
            for photo in photos:
                b64 = ImageHandler.file_to_base64(photo)
                photo_base64_list.append(b64)

        st.session_state.product_info = {
            "name": name,
            "description": description,
            "price": price,
            "target": target,
            "category": category,
            "advantages": advantages,
            "photo_count": len(photos) if photos else 0,
        }
        _save_product_info(st.session_state.product_info)
        st.session_state.uploaded_photos = photos or []
        st.session_state.photo_base64_list = photo_base64_list
        st.session_state.step = 2
        st.session_state.generation_count = 0
        st.rerun()

    # 写真プレビュー
    if photos:
        st.subheader("アップロード写真プレビュー")
        cols = st.columns(min(len(photos), 4))
        for i, photo in enumerate(photos):
            with cols[i % 4]:
                st.image(photo, caption=f"写真{i+1}", use_container_width=True)


def step2_proposal_selection():
    """Step 2: LP構成案の選択"""
    st.header("Step 2: LP構成案を選択")

    product = st.session_state.product_info
    st.info(f"商品: **{product['name']}** の構成案を生成します")

    # 構成案がまだない、または再生成が必要な場合
    if not st.session_state.proposals:
        with st.spinner("BEAFの法則に基づいてLP構成案を生成中...（約15〜30秒）"):
            generator = init_clients()
            try:
                proposals = generator.create_proposals(product)
                st.session_state.proposals = proposals
                st.session_state.generation_count += 1
            except Exception as e:
                st.error(f"構成案の生成に失敗しました: {e}")
                if st.button("リトライ"):
                    st.rerun()
                return

    proposals = st.session_state.proposals

    # 構成案の表示
    tabs = st.tabs([f"案{i+1}: {p.get('title', f'構成案{i+1}')}" for i, p in enumerate(proposals)])

    selected = {}
    for i, (tab, proposal) in enumerate(zip(tabs, proposals)):
        with tab:
            selected[i] = st.checkbox(f"案{i+1}を採用する", key=f"select_{i}")

            st.markdown(f"### コンセプト")
            st.markdown(proposal.get("concept", ""))

            col1, col2 = st.columns(2)

            with col1:
                st.markdown("#### 🎯 Benefit（ベネフィット）")
                benefit = proposal.get("benefit", {})
                st.markdown(f"**キャッチコピー:** {benefit.get('catchcopy', '')}")
                st.markdown(f"**サブコピー:** {benefit.get('subcopy', '')}")
                st.markdown(f"**ビジュアル方針:** {benefit.get('visual_direction', '')}")

                st.markdown("#### 📊 Evidence（エビデンス）")
                evidence = proposal.get("evidence", {})
                st.markdown(f"**種類:** {evidence.get('type', '')}")
                st.markdown(f"**内容:** {evidence.get('content', '')}")

            with col2:
                st.markdown("#### 🏆 Advantage（アドバンテージ）")
                advantage = proposal.get("advantage", {})
                st.markdown(f"**アプローチ:** {advantage.get('approach', '')}")
                points = advantage.get("points", [])
                for point in points:
                    st.markdown(f"- {point}")

                st.markdown("#### 🔧 Feature（フィーチャー）")
                feature = proposal.get("feature", {})
                sections = feature.get("sections", [])
                for section in sections:
                    st.markdown(f"- {section}")

            st.markdown("#### 🛒 CTA（購入誘導）")
            cta = proposal.get("cta", {})
            st.markdown(f"**ボタン:** {cta.get('button_text', '')} | **訴求:** {cta.get('urgency', '')}")

    st.markdown("---")

    col1, col2, col3 = st.columns([1, 1, 1])

    with col1:
        if st.button("← 商品情報を修正", use_container_width=True):
            st.session_state.step = 1
            st.session_state.proposals = []
            st.rerun()

    with col2:
        if st.button("全て不採用・再生成", use_container_width=True):
            st.session_state.proposals = []
            st.rerun()

    with col3:
        selected_indices = [i for i, v in selected.items() if v]
        btn_label = f"選択した{len(selected_indices)}案のHTMLドラフトを生成"
        if st.button(btn_label, type="primary", disabled=len(selected_indices) == 0, use_container_width=True):
            st.session_state.selected_proposals = [proposals[i] for i in selected_indices]
            st.session_state.step = 3
            st.rerun()


def step3_draft_display():
    """Step 3: HTMLドラフト表示・ダウンロード"""
    st.header("Step 3: HTMLドラフトの確認・ダウンロード")

    selected_proposals = st.session_state.selected_proposals
    product = st.session_state.product_info
    photo_b64_list = st.session_state.photo_base64_list

    # ドラフトがまだない場合は生成
    if not st.session_state.drafts:
        generator = init_clients()
        all_drafts = {}

        for idx, proposal in enumerate(selected_proposals):
            st.subheader(f"構成案「{proposal.get('title', f'案{idx+1}')}」のドラフト生成中...")
            progress = st.progress(0)

            with st.spinner(f"HTMLドラフトを生成中...（約30〜60秒）"):
                try:
                    progress.progress(10)
                    drafts = generator.create_drafts(proposal, product, photo_b64_list)
                    progress.progress(100)
                    all_drafts[idx] = {
                        "title": proposal.get("title", f"案{idx+1}"),
                        "drafts": drafts,
                    }
                except Exception as e:
                    st.error(f"ドラフト生成に失敗しました: {e}")
                    progress.progress(100)

        st.session_state.drafts = all_drafts
        st.rerun()

    drafts_data = st.session_state.drafts

    if not drafts_data:
        st.warning("ドラフトが生成されていません。")
        if st.button("構成案選択に戻る"):
            st.session_state.step = 2
            st.rerun()
        return

    # 構成案ごとにドラフトを表示
    for proposal_idx, data in drafts_data.items():
        st.subheader(f"構成案: {data['title']}")

        draft_tabs = st.tabs([f"ドラフト {j+1}" for j in range(len(data['drafts']))])

        for j, (tab, draft_html) in enumerate(zip(draft_tabs, data['drafts'])):
            with tab:
                # プレビュー表示
                st.components.v1.html(draft_html, height=1500, scrolling=True)

                # ソースコード表示
                with st.expander("HTMLソースを表示"):
                    st.code(draft_html, language="html")

                # ダウンロードボタン
                file_name = f"lp_draft_{data['title']}_{j+1}.html"
                st.download_button(
                    label=f"📥 ドラフト{j+1}をダウンロード",
                    data=draft_html,
                    file_name=file_name,
                    mime="text/html",
                    key=f"dl_{proposal_idx}_{j}",
                    use_container_width=True,
                )

        st.markdown("---")

    # ナビゲーション
    col1, col2 = st.columns(2)
    with col1:
        if st.button("← 構成案選択に戻る", use_container_width=True):
            st.session_state.step = 2
            st.session_state.drafts = {}
            st.rerun()
    with col2:
        if st.button("🔄 最初からやり直す", use_container_width=True):
            for key in list(st.session_state.keys()):
                del st.session_state[key]
            st.rerun()


# --- メイン ---
def main():
    render_sidebar()

    if st.session_state.step == 1:
        step1_product_input()
    elif st.session_state.step == 2:
        step2_proposal_selection()
    elif st.session_state.step == 3:
        step3_draft_display()


if __name__ == "__main__":
    main()
