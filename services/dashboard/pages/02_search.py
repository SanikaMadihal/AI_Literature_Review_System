from __future__ import annotations
import streamlit as st
import asyncio
from services.dashboard.api_client import check_health, search
from services.dashboard.style_utils import inject_premium_style, render_sidebar_header


def run_async(coro):
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(coro)


def render_page() -> None:
    # 1. Page Configuration
    st.set_page_config(
        page_title="Semantic Search",
        page_icon="🔍",
        layout="wide"
    )
    
    # 2. Premium Styling
    inject_premium_style()
    
    # 3. Sidebar
    api_online = check_health()
    render_sidebar_header(api_online)
    
    st.markdown('<h1 class="main-header">Semantic & Hybrid Search</h1>', unsafe_allow_html=True)
    st.markdown("Perform high-dimensional vector search, keyword search, or weighted hybrid queries across ingested papers.")
    
    if not api_online:
        st.error("Search is unavailable: The backend API is offline.")
        return

    # 4. Search Configuration Form
    with st.container():
        st.markdown('<div class="premium-card">', unsafe_allow_html=True)
        col1, col2, col3 = st.columns([2, 3, 2])
        
        with col1:
            search_type = st.selectbox(
                "Search Type",
                ["Semantic", "Keyword", "Hybrid"],
                index=0,
                key="sb_search_type"
            )
            
        with col2:
            query = st.text_input(
                "Enter Search Query",
                placeholder="e.g. self-attention models in machine translation",
                key="txt_search_query"
            )
            
        with col3:
            limit = st.slider(
                "Top-K Results",
                min_value=5,
                max_value=50,
                value=10,
                step=5,
                key="sld_top_k"
            )
            
        alpha = 0.5
        if search_type == "Hybrid":
            alpha = st.slider(
                "Hybrid Alpha (1.0 = Pure Semantic, 0.0 = Pure Keyword)",
                min_value=0.0,
                max_value=1.0,
                value=0.5,
                step=0.1,
                key="sld_alpha"
            )
            
        search_clicked = st.button("Search Database", type="primary", use_container_width=True)
        st.markdown('</div>', unsafe_allow_html=True)
        
    # 5. Execute and Render Results
    if search_clicked or (query and not search_clicked and st.session_state.get("last_query") != query):
        if not query:
            st.warning("Please enter a search query.")
            return
            
        st.session_state["last_query"] = query
        
        with st.spinner("Searching and ranking results..."):
            try:
                res = run_async(search(search_type, query, alpha, limit))
                results = res.get("data", [])
                
                if not results:
                    st.info("No matching results found in the database.")
                    return
                    
                st.markdown(f"### Found {len(results)} matching chunks:")
                
                for idx, result in enumerate(results):
                    # Extract fields from result
                    # result is dict of SearchResult: paper_id, chunk_index, text, score, metadata
                    paper_id = result.get("paper_id")
                    score = result.get("score", 0.0)
                    chunk_text = result.get("text", "")
                    
                    metadata = result.get("metadata") or {}
                    title = metadata.get("title") or f"Paper {paper_id}"
                    year = metadata.get("year") or "N/A"
                    venue = metadata.get("venue") or "N/A"
                    doi = metadata.get("doi") or ""
                    url = metadata.get("url") or ""
                    
                    # Truncate chunk text to 300 characters
                    truncated_text = chunk_text[:300] + "..." if len(chunk_text) > 300 else chunk_text
                    
                    # Clamp/normalize score for progress bar display (0.0 to 1.0)
                    norm_score = max(0.0, min(1.0, score))
                    
                    # Render Premium Result Card
                    with st.container():
                        st.markdown(
                            f"""
                            <div class="premium-card">
                                <div class="card-title">📄 {title}</div>
                                <div class="card-meta">Year: {year} | Venue: {venue} {f'| DOI: {doi}' if doi else ''}</div>
                                <div style="margin-bottom: 10px; font-style: italic; color: #334155; line-height: 1.5;">
                                    "{truncated_text}"
                                </div>
                            </div>
                            """,
                            unsafe_allow_html=True
                        )
                        
                        # Render relevance score and external URL buttons via Streamlit layout
                        col_score, col_link = st.columns([4, 1])
                        with col_score:
                            st.progress(norm_score, text=f"Relevance Score: {score:.4f}")
                        with col_link:
                            if url:
                                st.link_button("🔗 View Paper", url, use_container_width=True)
                            else:
                                st.button("No Link", disabled=True, use_container_width=True, key=f"btn_disabled_{idx}")
                        
                        st.markdown("<div style='height: 15px;'></div>", unsafe_allow_html=True)
                        
            except Exception as err:
                st.error(f"Search query execution failed: {err}")


if __name__ == "__main__":
    render_page()
