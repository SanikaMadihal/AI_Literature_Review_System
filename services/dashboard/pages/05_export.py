from __future__ import annotations
import streamlit as st
import asyncio
import httpx
from services.dashboard.api_client import check_health, list_reviews, list_papers, get_base_url
from services.dashboard.style_utils import inject_premium_style, render_sidebar_header


def run_async(coro):
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(coro)


def track_download():
    st.session_state["downloads"] = st.session_state.get("downloads", 0) + 1


def render_page() -> None:
    # 1. Page Configuration
    st.set_page_config(
        page_title="Export & Download",
        page_icon="💾",
        layout="wide"
    )
    
    # 2. Premium Styling
    inject_premium_style()
    
    # 3. Sidebar
    api_online = check_health()
    render_sidebar_header(api_online)
    
    st.markdown('<h1 class="main-header">Export & Download Center</h1>', unsafe_allow_html=True)
    st.markdown("Browse, preview, and download completed literature reviews in DOCX (Word) or PDF formats.")
    
    if not api_online:
        st.error("Exports are unavailable: The backend API is offline.")
        return

    # Initialize downloads session state
    if "downloads" not in st.session_state:
        st.session_state["downloads"] = 0
        
    # 4. Fetch stats and data
    total_papers = 0
    try:
        papers = run_async(list_papers())
        total_papers = len(papers) if papers else 0
    except Exception:
        pass

    try:
        reviews = run_async(list_reviews())
        completed_reviews = [r for r in reviews if r.get("status") in ("completed", "success")] if reviews else []
    except Exception as err:
        st.error(f"Failed to fetch reviews: {err}")
        return

    # --- Metrics Section ---
    st.subheader("Export Statistics")
    col_m1, col_m2, col_m3 = st.columns(3)
    
    with col_m1:
        st.markdown(
            f"""
            <div class="premium-card" style="text-align: center;">
                <div style="color: #64748b; font-size: 0.9rem; font-weight: 500;">COMPLETED REVIEWS</div>
                <div class="premium-metric-value">{len(completed_reviews)}</div>
            </div>
            """,
            unsafe_allow_html=True
        )
    with col_m2:
        st.markdown(
            f"""
            <div class="premium-card" style="text-align: center;">
                <div style="color: #64748b; font-size: 0.9rem; font-weight: 500;">TOTAL PAPERS ANALYZED</div>
                <div class="premium-metric-value">{total_papers}</div>
            </div>
            """,
            unsafe_allow_html=True
        )
    with col_m3:
        st.markdown(
            f"""
            <div class="premium-card" style="text-align: center;">
                <div style="color: #64748b; font-size: 0.9rem; font-weight: 500;">EXPORTS DOWNLOADED</div>
                <div class="premium-metric-value">{st.session_state["downloads"]}</div>
            </div>
            """,
            unsafe_allow_html=True
        )

    # --- Completed Reviews Section ---
    st.subheader("Generated Reviews")
    
    if not completed_reviews:
        st.info("No completed literature reviews found in the system.")
        return
        
    base_url = get_base_url()
    
    for idx, review in enumerate(completed_reviews):
        review_id = review.get("id")
        title = review.get("title", f"Literature Review: {review.get('query')}")
        created_at = review.get("created_at")[:10] if review.get("created_at") else "N/A"
        paper_count = review.get("paper_count") or len(review.get("paper_ids", []))
        
        # Draw Review Card
        st.markdown(
            f"""
            <div class="premium-card">
                <div class="card-title">📝 {title}</div>
                <div class="card-meta">Created: {created_at} | Papers Analyzed: {paper_count}</div>
            </div>
            """,
            unsafe_allow_html=True
        )
        
        # Action Buttons
        col_dl_docx, col_dl_pdf, col_prev, col_status = st.columns([2, 2, 2, 3])
        
        with col_dl_docx:
            if st.button("Word (.docx)", key=f"btn_docx_dl_{review_id}_{idx}", on_click=track_download, use_container_width=True):
                try:
                    with st.spinner("Preparing Word download..."):
                        res = httpx.get(f"{base_url}/exports/{review_id}/docx")
                        if res.status_code == 200:
                            st.download_button(
                                label="💾 Save DOCX",
                                data=res.content,
                                file_name=f"{title}.docx",
                                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                key=f"trigger_docx_{review_id}_{idx}",
                                use_container_width=True
                            )
                        else:
                            st.error("Failed to generate file from API.")
                except Exception as err:
                    st.error(f"Error fetching file: {err}")
                    
        with col_dl_pdf:
            if st.button("PDF Document", key=f"btn_pdf_dl_{review_id}_{idx}", on_click=track_download, use_container_width=True):
                try:
                    with st.spinner("Preparing PDF download..."):
                        res = httpx.get(f"{base_url}/exports/{review_id}/pdf")
                        if res.status_code == 200:
                            st.download_button(
                                label="💾 Save PDF",
                                data=res.content,
                                file_name=f"{title}.pdf",
                                mime="application/pdf",
                                key=f"trigger_pdf_{review_id}_{idx}",
                                use_container_width=True
                            )
                        else:
                            st.error("Failed to generate file from API.")
                except Exception as err:
                    st.error(f"Error fetching file: {err}")
                    
        with col_prev:
            if st.button("Toggle Preview", key=f"btn_prev_{review_id}_{idx}", use_container_width=True):
                if st.session_state.get("preview_id") == review_id:
                    st.session_state["preview_id"] = None
                else:
                    st.session_state["preview_id"] = review_id
                st.rerun()
                
        # Status / Message Area
        with col_status:
            if st.session_state.get("preview_id") == review_id:
                st.success("← Previewing content below...")
                
        # Inline Preview Display
        if st.session_state.get("preview_id") == review_id:
            st.markdown("#### Review Content Preview:")
            sections = review.get("sections") or {}
            
            ordered_sections = [
                "Introduction",
                "Methodology Comparison",
                "Key Findings",
                "Thematic Analysis",
                "Trend Analysis",
                "Research Gaps",
                "Conclusion"
            ]
            
            for sec in ordered_sections:
                if sec in sections:
                    with st.expander(sec, expanded=True):
                        for block in sections[sec].split("\n"):
                            block = block.strip()
                            if block:
                                st.write(block)
                                
            for sec, text in sections.items():
                if sec not in ordered_sections:
                    with st.expander(sec, expanded=True):
                        for block in text.split("\n"):
                            block = block.strip()
                            if block:
                                st.write(block)
                                
        st.markdown("<hr style='margin: 15px 0;'/>", unsafe_allow_html=True)


if __name__ == "__main__":
    render_page()
