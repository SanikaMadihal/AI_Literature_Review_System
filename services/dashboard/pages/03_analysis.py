from __future__ import annotations
import streamlit as st
import asyncio
import pandas as pd
import plotly.express as px
import streamlit.components.v1 as components
from services.dashboard.api_client import (
    check_health,
    get_citations,
    get_themes,
    get_trends,
    get_gaps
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
        page_title="Research Analysis",
        page_icon="📊",
        layout="wide"
    )
    
    # 2. Premium Styling
    inject_premium_style()
    
    # 3. Sidebar
    api_online = check_health()
    render_sidebar_header(api_online)
    
    st.markdown('<h1 class="main-header">Research Analysis & Graph Analytics</h1>', unsafe_allow_html=True)
    st.markdown("Visualize the database citation network, discover paper themes, analyze trends over time, and browse identified research gaps.")
    
    if not api_online:
        st.error("Analysis is unavailable: The backend API is offline.")
        return

    # 4. Tabs
    tab1, tab2, tab3, tab4 = st.tabs([
        "🕸 Citation Network", 
        "🏷 Topic Themes", 
        "📈 Trends Over Time", 
        "🔍 Research Gaps"
    ])
    
    # --- Tab 1: Citation Network ---
    with tab1:
        st.subheader("Citation Network Analysis")
        st.write("Constructs citation graphs from parsed bibliographies using NetworkX and PageRank.")
        
        run_cit = st.button("Run Citation Analysis", type="primary", key="btn_run_cit")
        
        if run_cit or st.session_state.get("citation_ran"):
            st.session_state["citation_ran"] = True
            with st.spinner("Extracting subgraphs and computing centrality..."):
                try:
                    res = run_async(get_citations())
                    # res contains top_papers, communities, betweenness_scores, graph_html
                    top_papers = res.get("top_papers", [])
                    graph_html = res.get("graph_html", "")
                    
                    col_graph, col_rank = st.columns([5, 3])
                    
                    with col_graph:
                        st.markdown("#### Interactive Network Graph")
                        if graph_html:
                            components.html(graph_html, height=550, scrolling=True)
                        else:
                            st.info("No citation edges or graph visualization available yet.")
                            
                    with col_rank:
                        st.markdown("#### PageRank Influence Leaderboard")
                        if top_papers:
                            df = pd.DataFrame(top_papers)
                            # Sort and plot
                            df_plot = df.head(10).sort_values("score", ascending=True)
                            fig = px.bar(
                                df_plot,
                                x="score",
                                y="title",
                                orientation="h",
                                labels={"score": "PageRank Influence Score", "title": "Paper Title"},
                                template="plotly_white"
                            )
                            fig.update_layout(
                                margin=dict(l=10, r=10, t=10, b=10),
                                height=450
                            )
                            st.plotly_chart(fig, use_container_width=True)
                        else:
                            st.info("No paper nodes found to calculate PageRank.")
                except Exception as err:
                    st.error(f"Citation analysis failed: {err}")
                    
    # --- Tab 2: Topic Themes ---
    with tab2:
        st.subheader("Thematic Mapping (BERTopic)")
        st.write("Identifies high-dimensional document clusters in the paper abstracts.")
        
        col_ctrl, _ = st.columns([2, 5])
        with col_ctrl:
            refit = st.checkbox("Refit/retrain topic model", value=False, key="chk_refit_themes")
            discover_themes = st.button("Discover Themes", type="primary", key="btn_run_themes")
            
        if discover_themes or st.session_state.get("themes_ran"):
            st.session_state["themes_ran"] = True
            with st.spinner("Embedding abstract texts and performing clustering..."):
                try:
                    themes = run_async(get_themes(refit=refit))
                    # list of Theme: id, label, keywords, description, paper_count
                    if not themes:
                        st.info("No themes discovered yet. Make sure abstracts exist in database.")
                    else:
                        themes_data = []
                        for idx, theme in enumerate(themes):
                            themes_data.append({
                                "theme_index": idx,
                                "label": theme.get("label", f"Theme {idx}"),
                                "paper_count": theme.get("paper_count", 0),
                                "keywords": ", ".join(theme.get("keywords", [])),
                                "description": theme.get("description", "")
                            })
                        
                        df_themes = pd.DataFrame(themes_data)
                        
                        # Show table / summary list
                        st.write("#### Discovered Cluster Themes:")
                        st.dataframe(
                            df_themes[["theme_index", "label", "paper_count", "keywords"]],
                            hide_index=True,
                            use_container_width=True
                        )
                        
                        # Bubble Chart
                        st.write("#### Thematic Bubble Chart")
                        fig_bubble = px.scatter(
                            df_themes,
                            x="theme_index",
                            y="paper_count",
                            size="paper_count",
                            color="theme_index",
                            text="label",
                            size_max=50,
                            labels={
                                "theme_index": "Theme Index ID",
                                "paper_count": "Paper Count (Cluster Size)"
                            },
                            title="Theme Cluster Frequency Graph"
                        )
                        fig_bubble.update_traces(textposition='top center')
                        fig_bubble.update_layout(height=450, template="plotly_white")
                        st.plotly_chart(fig_bubble, use_container_width=True)
                        
                except Exception as err:
                    st.error(f"Thematic discovery failed: {err}")
                    
    # --- Tab 3: Trends ---
    with tab3:
        st.subheader("Publication and Topic Evolution Trends")
        st.write("Dynamic charts showing publication counts and topic frequencies over time.")
        
        # Trends loaded automatically on page load
        with st.spinner("Loading database trend statistics..."):
            try:
                trends = run_async(get_trends())
                # trends contains papers_per_year, topics_over_time, top_venues_per_year
                ppy = trends.get("papers_per_year", {})
                tot = trends.get("topics_over_time", [])
                
                col_line, col_area = st.columns(2)
                
                with col_line:
                    st.markdown("#### Papers Published per Year")
                    if ppy:
                        df_ppy = pd.DataFrame(list(ppy.items()), columns=["Year", "Paper Count"])
                        df_ppy = df_ppy.sort_values("Year")
                        fig_line = px.line(
                            df_ppy,
                            x="Year",
                            y="Paper Count",
                            markers=True,
                            template="plotly_white"
                        )
                        fig_line.update_layout(height=400)
                        st.plotly_chart(fig_line, use_container_width=True)
                    else:
                        st.info("No year metadata available to draw publication trend line.")
                        
                with col_area:
                    st.markdown("#### Topics Distribution over Time")
                    if tot:
                        df_tot = pd.DataFrame(tot)
                        df_tot = df_tot.sort_values("year")
                        fig_area = px.area(
                            df_tot,
                            x="year",
                            y="frequency",
                            color="words",
                            labels={"year": "Year", "frequency": "Keyword Frequency", "words": "Topic Keywords"},
                            template="plotly_white"
                        )
                        fig_area.update_layout(height=400)
                        st.plotly_chart(fig_area, use_container_width=True)
                    else:
                        st.info("No dynamic topics over time discovered yet. Try fitting the topic model first.")
            except Exception as err:
                st.error(f"Failed to load trends: {err}")
                
    # --- Tab 4: Research Gaps ---
    with tab4:
        st.subheader("Identified Research Gaps")
        st.write("Browse syntheses gaps detected inside literature database.")
        
        with st.spinner("Fetching gaps data..."):
            try:
                gaps = run_async(get_gaps())
                if not gaps:
                    st.info("No research gaps identified yet.")
                else:
                    for gap in gaps:
                        # gap fields: id, description, severity, evidence
                        severity = gap.get("severity", "low").lower()
                        badge_class = "badge-danger" if severity == "high" else ("badge-warning" if severity == "medium" else "badge-success")
                        
                        evidence_str = ", ".join(gap.get("evidence", []))
                        
                        with st.expander(f"Gap: {gap.get('description')[:70]}..."):
                            st.markdown(
                                f"""
                                <div class="premium-card">
                                    <div style="margin-bottom: 8px;">
                                        <strong>Severity:</strong> <span class="badge {badge_class}">{severity}</span>
                                    </div>
                                    <div style="font-size: 1.05rem; line-height: 1.5; color: #1e293b; margin-bottom: 12px;">
                                        {gap.get('description')}
                                    </div>
                                    <div style="font-size: 0.85rem; color: #64748b;">
                                        <strong>Evidence/Papers:</strong> {evidence_str or 'None linked'}
                                    </div>
                                </div>
                                """,
                                unsafe_allow_html=True
                            )
            except Exception as err:
                st.error(f"Failed to load research gaps: {err}")


if __name__ == "__main__":
    render_page()
