from __future__ import annotations
import streamlit as st
import asyncio
import pandas as pd
from services.dashboard.api_client import (
    check_health,
    upload_paper,
    get_job_status,
    fetch_openalex,
    fetch_arxiv,
    list_papers,
    delete_paper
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
        page_title="Paper Ingestion",
        page_icon="📥",
        layout="wide"
    )
    
    # 2. Premium Styling
    inject_premium_style()
    
    # 3. Sidebar
    api_online = check_health()
    render_sidebar_header(api_online)
    
    st.markdown('<h1 class="main-header">Paper Ingestion</h1>', unsafe_allow_html=True)
    st.markdown("Add research publications to the system database via local upload or external API search.")
    
    if not api_online:
        st.error("Cannot ingest papers: The backend API is offline.")
        return
        
    # 4. Tabs Setup
    tab1, tab2, tab3 = st.tabs(["📤 Upload PDFs", "🔍 Fetch from OpenAlex", "🌐 Fetch from arXiv"])
    
    # --- Tab 1: Upload PDFs ---
    with tab1:
        st.subheader("Upload local research papers (PDFs)")
        uploaded_files = st.file_uploader(
            "Select one or more PDF files",
            type="pdf",
            accept_multiple_files=True
        )
        
        if uploaded_files:
            if st.button("Upload and Process Files", key="btn_upload_pdf"):
                for uploaded_file in uploaded_files:
                    st.write(f"Uploading **{uploaded_file.name}**...")
                    try:
                        # Upload file contents
                        file_bytes = uploaded_file.read()
                        res = run_async(upload_paper(uploaded_file.name, file_bytes))
                        task_id = res["data"]["task_id"]
                        
                        st.info(f"File uploaded successfully. Job ID: `{task_id}`. Polling status...")
                        
                        # Poll job status
                        status_box = st.empty()
                        while True:
                            job_res = run_async(get_job_status(task_id))
                            status = job_res["data"]["status"]
                            if status == "success":
                                status_box.success(f"✓ Ingested **{uploaded_file.name}** successfully!")
                                break
                            elif status in ("failure", "failed"):
                                error_msg = job_res["data"].get("error") or "Unknown ingestion error"
                                status_box.error(f"✗ Failed to ingest **{uploaded_file.name}**: {error_msg}")
                                break
                            else:
                                status_box.info(f"⏳ Processing **{uploaded_file.name}**... (Status: {status})")
                                asyncio.run(asyncio.sleep(2.0))
                    except Exception as err:
                        st.error(f"Error processing {uploaded_file.name}: {err}")
                st.success("All file upload tasks complete!")
                
    # --- Tab 2: Fetch from OpenAlex ---
    with tab2:
        st.subheader("Search and Fetch from OpenAlex API")
        oa_query = st.text_input("Enter search topic / query", key="txt_oa_query")
        oa_max = st.number_input("Max results", min_value=1, max_value=50, value=10, key="num_oa_max")
        
        if st.button("Fetch from OpenAlex", key="btn_fetch_oa"):
            if not oa_query:
                st.warning("Please enter a query.")
            else:
                with st.spinner(f"Requesting OpenAlex search for '{oa_query}'..."):
                    try:
                        res = run_async(fetch_openalex(oa_query, oa_max))
                        task_id = res["data"]["task_id"]
                        st.info(f"OpenAlex fetch job dispatched (Job ID: `{task_id}`). Polling task status...")
                        
                        status_box = st.empty()
                        while True:
                            job_res = run_async(get_job_status(task_id))
                            status = job_res["data"]["status"]
                            if status == "success":
                                status_box.success("✓ OpenAlex fetch task completed successfully!")
                                break
                            elif status in ("failure", "failed"):
                                error_msg = job_res["data"].get("error") or "Fetch failed"
                                status_box.error(f"✗ OpenAlex fetch failed: {error_msg}")
                                break
                            else:
                                status_box.info(f"⏳ Ingesting papers from OpenAlex... (Status: {status})")
                                asyncio.run(asyncio.sleep(2.0))
                    except Exception as err:
                        st.error(f"Failed to fetch from OpenAlex: {err}")
                        
    # --- Tab 3: Fetch from arXiv ---
    with tab3:
        st.subheader("Search and Fetch from arXiv API")
        arxiv_query = st.text_input("Enter search topic / query", key="txt_arxiv_query")
        arxiv_max = st.number_input("Max results", min_value=1, max_value=50, value=10, key="num_arxiv_max")
        
        if st.button("Fetch from arXiv", key="btn_fetch_arxiv"):
            if not arxiv_query:
                st.warning("Please enter a query.")
            else:
                with st.spinner(f"Requesting arXiv search for '{arxiv_query}'..."):
                    try:
                        res = run_async(fetch_arxiv(query=arxiv_query, max_results=arxiv_max))
                        task_id = res["data"]["task_id"]
                        st.info(f"arXiv fetch job dispatched (Job ID: `{task_id}`). Polling task status...")
                        
                        status_box = st.empty()
                        while True:
                            job_res = run_async(get_job_status(task_id))
                            status = job_res["data"]["status"]
                            if status == "success":
                                status_box.success("✓ arXiv fetch task completed successfully!")
                                break
                            elif status in ("failure", "failed"):
                                error_msg = job_res["data"].get("error") or "Fetch failed"
                                status_box.error(f"✗ arXiv fetch failed: {error_msg}")
                                break
                            else:
                                status_box.info(f"⏳ Ingesting papers from arXiv... (Status: {status})")
                                asyncio.run(asyncio.sleep(2.0))
                    except Exception as err:
                        st.error(f"Failed to fetch from arXiv: {err}")

    # --- Bottom section: papers already in system ---
    st.markdown("<hr/>", unsafe_allow_html=True)
    st.subheader("Papers currently in Literature Intelligence System")
    
    try:
        papers = run_async(list_papers())
        if not papers:
            st.info("No papers currently in the system. Use the tabs above to add papers.")
        else:
            # We will show papers in a custom clean list with delete button per row
            df_data = []
            for paper in papers:
                df_data.append({
                    "id": paper.get("id"),
                    "Title": paper.get("title"),
                    "Year": paper.get("year"),
                    "Source": paper.get("source"),
                    "Created At": paper.get("created_at")[:19] if paper.get("created_at") else ""
                })
            
            # Show a summary count
            st.write(f"Showing **{len(papers)}** parsed papers:")
            
            # Render a grid of papers with a delete button for each paper
            for idx, row in enumerate(df_data):
                col1, col2 = st.columns([6, 1])
                with col1:
                    st.markdown(
                        f"""
                        <div class="premium-card" style="padding: 10px 15px; margin-bottom: 8px;">
                            <strong>{row['Title']}</strong> ({row['Year']})<br/>
                            <span style="font-size: 0.85rem; color: #64748b;">Source: {row['Source']} | Ingested: {row['Created At']}</span>
                        </div>
                        """,
                        unsafe_allow_html=True
                    )
                with col2:
                    st.markdown("<div style='height: 10px;'></div>", unsafe_allow_html=True)
                    if st.button("Delete", key=f"btn_del_paper_{row['id']}_{idx}"):
                        with st.spinner("Deleting paper..."):
                            success = run_async(delete_paper(row["id"]))
                            if success:
                                st.success("Paper deleted successfully!")
                                st.rerun()
                            else:
                                st.error("Failed to delete paper.")
    except Exception as err:
        st.error(f"Failed to retrieve paper list: {err}")


if __name__ == "__main__":
    render_page()
