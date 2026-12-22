from __future__ import annotations
import streamlit as st
import asyncio
from services.dashboard.api_client import (
    check_health,
    generate_review,
    get_job_status,
    list_reviews,
    get_base_url
)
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
        page_title="Generate Literature Review",
        page_icon="📝",
        layout="wide"
    )
    
    # 2. Premium Styling
    inject_premium_style()
    
    # 3. Sidebar
    api_online = check_health()
    render_sidebar_header(api_online)
    
    st.markdown('<h1 class="main-header">Generate Literature Review</h1>', unsafe_allow_html=True)
    st.markdown("Configure LLM synthesis and review generated literature reviews.")
    
    if not api_online:
        st.error("Review generator is unavailable: The backend API is offline.")
        return

    # 5. Columns Layout (1/3 left for form, 2/3 right for display)
    left_col, right_col = st.columns([1, 2])
    
    # --- Left Column: Configuration Form ---
    with left_col:
        st.subheader("Synthesis Settings")
        st.markdown('<div class="premium-card">', unsafe_allow_html=True)
        
        query = st.text_area(
            "Research Query / Seed Topic",
            placeholder="e.g., Deep learning applications in automated medical diagnostics",
            key="txt_review_query"
        )
        
        all_sections = [
            "Introduction",
            "Methodology Comparison",
            "Key Findings",
            "Thematic Analysis",
            "Trend Analysis",
            "Research Gaps",
            "Conclusion"
        ]
        
        sections = st.multiselect(
            "Sections to Include",
            all_sections,
            default=all_sections,
            key="ms_review_sections"
        )
        
        limit = st.number_input(
            "Max papers to analyze",
            min_value=5,
            max_value=100,
            value=50,
            step=5,
            key="num_review_limit"
        )
        
        title = st.text_input(
            "Review Custom Title",
            placeholder="Optional custom title",
            key="txt_review_title"
        )
        
        generate_clicked = st.button("Generate Review", type="primary", use_container_width=True, key="btn_generate_review")
        st.markdown('</div>', unsafe_allow_html=True)
        
        if generate_clicked:
            if not query:
                st.warning("Please enter a research query.")
            elif not sections:
                st.warning("Please select at least one section.")
            else:
                st.info("Dispatched generation request. Polling task...")
                try:
                    res = run_async(generate_review(query, sections, limit, title))
                    # Response format: {"job_id": "...", "review_id": "..."}
                    job_id = res.get("job_id")
                    review_id = res.get("review_id")
                    
                    st.write(f"Job ID: `{job_id}`")
                    
                    # Polling
                    progress_bar = st.progress(10, text="Enqueuing job...")
                    
                    while True:
                        job_res = run_async(get_job_status(job_id))
                        status = job_res["data"]["status"].lower()
                        
                        if status in ("success", "completed"):
                            progress_bar.progress(100, text="Literature review completed!")
                            st.success("✓ Generation succeeded!")
                            st.session_state["review_generated"] = True
                            st.rerun()
                            break
                        elif status in ("failure", "failed"):
                            progress_bar.progress(100, text="Generation failed.")
                            error_msg = job_res["data"].get("error") or "Unknown generation error"
                            st.error(f"✗ Failed: {error_msg}")
                            break
                        elif status == "started" or status == "processing":
                            progress_bar.progress(60, text="Synthesizing literature sections (running LLM)...")
                        else:
                            progress_bar.progress(30, text=f"Job status: {status}")
                            
                        # wait 3 seconds
                        asyncio.run(asyncio.sleep(3.0))
                except Exception as err:
                    st.error(f"Failed to dispatch review generation: {err}")
                    
    # --- Right Column: Review Display ---
    with right_col:
        st.subheader("Review Viewer")
        
        try:
            reviews = run_async(list_reviews())
            if not reviews:
                st.info("No literature reviews found in system. Generate one using the left form panel.")
            else:
                # Build list of options for selectbox
                # Each review is a dict: id, title, query, status, paper_count, created_at, docx_path, pdf_path
                review_options = {
                    f"{rev.get('title')} ({rev.get('created_at')[:10] if rev.get('created_at') else 'N/A'})": rev
                    for rev in reviews
                }
                
                selected_label = st.selectbox(
                    "Select Literature Review to View",
                    options=list(review_options.keys()),
                    key="sb_select_review"
                )
                
                if selected_label:
                    selected_review = review_options[selected_label]
                    
                    # Metadata
                    st.markdown(
                        f"""
                        <div class="premium-card" style="padding: 12px 18px;">
                            <strong>Query:</strong> "{selected_review.get('query')}"<br/>
                            <strong>Status:</strong> <span class="badge {'badge-success' if selected_review.get('status') == 'completed' else 'badge-warning'}">{selected_review.get('status')}</span> | 
                            <strong>Papers Analyzed:</strong> {selected_review.get('paper_count') or len(selected_review.get('paper_ids', []))}
                        </div>
                        """,
                        unsafe_allow_html=True
                    )
                    
                    # Sections Display
                    st.markdown("#### Review Content:")
                    review_sections = selected_review.get("sections") or {}
                    
                    ordered_sections = [
                        "Introduction",
                        "Methodology Comparison",
                        "Key Findings",
                        "Thematic Analysis",
                        "Trend Analysis",
                        "Research Gaps",
                        "Conclusion"
                    ]
                    
                    # Display existing sections in logical order
                    found_any = False
                    for sec in ordered_sections:
                        if sec in review_sections:
                            found_any = True
                            with st.expander(sec, expanded=True):
                                # Display paragraphs
                                for p_block in review_sections[sec].split("\n"):
                                    p_block = p_block.strip()
                                    if p_block:
                                        st.write(p_block)
                                        
                    # Any other sections not in logical list
                    for sec, text in review_sections.items():
                        if sec not in ordered_sections:
                            found_any = True
                            with st.expander(sec, expanded=True):
                                for p_block in text.split("\n"):
                                    p_block = p_block.strip()
                                    if p_block:
                                        st.write(p_block)
                                        
                    if not found_any:
                        st.warning("No sections found in this review (status may be pending/failed).")
                        
                    # Download Links
                    if selected_review.get("status") == "completed" or selected_review.get("status") == "success":
                        st.markdown("<hr/>", unsafe_allow_html=True)
                        st.markdown("#### Export and Download Report:")
                        
                        col_d1, col_d2 = st.columns(2)
                        base_url = get_base_url()
                        review_id = selected_review.get("id")
                        
                        with col_d1:
                            st.link_button(
                                "📥 Download Word Document (.docx)",
                                f"{base_url}/exports/{review_id}/docx",
                                use_container_width=True
                            )
                        with col_d2:
                            st.link_button(
                                "📥 Download PDF Document (.pdf)",
                                f"{base_url}/exports/{review_id}/pdf",
                                use_container_width=True
                            )
        except Exception as err:
            st.error(f"Failed to load literature reviews: {err}")


if __name__ == "__main__":
    render_page()
