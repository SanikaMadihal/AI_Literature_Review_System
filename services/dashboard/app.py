from __future__ import annotations
import streamlit as st
import asyncio
from services.dashboard.api_client import check_health, list_papers, list_reviews
from services.dashboard.style_utils import inject_premium_style, render_sidebar_header

def main() -> None:
    # 1. Page Configuration
    st.set_page_config(
        page_title="Literature Intelligence System",
        page_icon="🤖",
        layout="wide",
        initial_sidebar_state="expanded"
    )
    
    # 2. Premium Styling
    inject_premium_style()
    
    # 3. Check Health for Sidebar
    api_online = check_health()
    render_sidebar_header(api_online)
    
    # 4. Homepage Content
    st.markdown('<h1 class="main-header">Literature Intelligence Platform</h1>', unsafe_allow_html=True)
    st.markdown(
        """
        Welcome to the **Literature Intelligence System** — a state-of-the-art platform for automated research ingestion, 
        semantic search, theme discovery, trend analysis, and LLM-powered literature review generation.
        """
    )
    
    # Grid of platform features
    col1, col2 = st.columns(2)
    
    with col1:
        st.markdown(
            """
            <div class="premium-card">
                <div class="card-title">📥 Paper Ingestion & Parsing</div>
                <div class="card-meta">Upload PDF publications or sync from OpenAlex and arXiv.</div>
                <p>Features: Automatic metadata extraction, abstract parsing, and background ingestion pipeline scheduling.</p>
            </div>
            <div class="premium-card">
                <div class="card-title">🔍 Advanced Semantic Search</div>
                <div class="card-meta">Query papers using vector representations and hybrid scoring.</div>
                <p>Features: Support for Semantic, Keyword, and Hybrid search algorithms with customizable weights (alpha) and score visualizations.</p>
            </div>
            <div class="premium-card">
                <div class="card-title">📊 Graph & Theme Analysis</div>
                <div class="card-meta">Discover citation networks and thematic topics.</div>
                <p>Features: PyVis citation graphs, BERTopic theme mapping, research gap severity analysis, and trend tracking.</p>
            </div>
            """,
            unsafe_allow_html=True
        )
        
    with col2:
        # Fetch some stats asynchronously (or run in sync block)
        papers_count = 0
        reviews_count = 0
        if api_online:
            try:
                # Async calls resolved synchronously using loop or run
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                papers = loop.run_until_complete(list_papers())
                papers_count = len(papers) if papers else 0
                
                reviews = loop.run_until_complete(list_reviews())
                reviews_count = len(reviews) if reviews else 0
                loop.close()
            except Exception:
                pass
                
        st.markdown('<div class="card-title">📈 System Statistics</div>', unsafe_allow_html=True)
        metric_col1, metric_col2 = st.columns(2)
        with metric_col1:
            st.markdown(
                f"""
                <div class="premium-card" style="text-align: center;">
                    <div style="color: #64748b; font-size: 0.9rem; font-weight: 500;">TOTAL PAPERS</div>
                    <div class="premium-metric-value">{papers_count}</div>
                </div>
                """,
                unsafe_allow_html=True
            )
        with metric_col2:
            st.markdown(
                f"""
                <div class="premium-card" style="text-align: center;">
                    <div style="color: #64748b; font-size: 0.9rem; font-weight: 500;">GENERATED REVIEWS</div>
                    <div class="premium-metric-value">{reviews_count}</div>
                </div>
                """,
                unsafe_allow_html=True
            )
            
        st.markdown(
            """
            <div class="premium-card">
                <div class="card-title">📝 Literature Review Generator</div>
                <div class="card-meta">Generate comprehensive literature syntheses.</div>
                <p>Features: Define custom research queries, configure requested sections, analyze citations, and export generated papers to PDF and Word format.</p>
            </div>
            """,
            unsafe_allow_html=True
        )
        
    # Quick Navigation Alert
    st.info("👈 Use the sidebar navigation menu to get started and upload papers, run queries, or compile reviews.")


if __name__ == "__main__":
    main()
