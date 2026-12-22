from __future__ import annotations
import streamlit as st


def inject_premium_style() -> None:
    st.markdown(
        """
        <style>
            @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;600;700&display=swap');
            
            /* Root Font override */
            html, body, [class*="css"], .stMarkdown, p, span, div, label {
                font-family: 'Outfit', sans-serif !important;
            }
            
            /* App header gradient styling */
            .main-header {
                font-size: 2.8rem;
                font-weight: 700;
                background: linear-gradient(135deg, #1e3c72 0%, #2a5298 100%);
                -webkit-background-clip: text;
                -webkit-text-fill-color: transparent;
                margin-bottom: 0.5rem;
            }
            
            /* Premium card block */
            .premium-card {
                background-color: #ffffff;
                padding: 1.5rem;
                border-radius: 12px;
                border: 1px solid #e2e8f0;
                box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05), 0 2px 4px -1px rgba(0, 0, 0, 0.03);
                margin-bottom: 1.25rem;
                transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
            }
            
            .premium-card:hover {
                transform: translateY(-2px);
                box-shadow: 0 10px 15px -3px rgba(0, 0, 0, 0.08), 0 4px 6px -2px rgba(0, 0, 0, 0.04);
                border-color: #cbd5e1;
            }
            
            /* Sidebar style enhancements */
            section[data-testid="stSidebar"] {
                background-color: #0f172a !important;
                color: #f8fafc !important;
            }
            section[data-testid="stSidebar"] [data-testid="stMarkdown"] p {
                color: #e2e8f0 !important;
            }
            
            /* Title styling */
            .card-title {
                font-size: 1.2rem;
                font-weight: 600;
                color: #0f172a;
                margin-bottom: 0.5rem;
            }
            
            .card-meta {
                font-size: 0.85rem;
                color: #64748b;
                margin-bottom: 0.75rem;
            }
            
            /* Custom badges */
            .badge {
                display: inline-block;
                padding: 0.25rem 0.6rem;
                font-size: 0.75rem;
                font-weight: 600;
                border-radius: 9999px;
                text-transform: uppercase;
                margin-right: 0.5rem;
            }
            .badge-primary { background-color: #e0f2fe; color: #0369a1; }
            .badge-success { background-color: #dcfce7; color: #15803d; }
            .badge-warning { background-color: #fef9c3; color: #a16207; }
            .badge-danger { background-color: #fee2e2; color: #b91c1c; }
            
            /* Health status */
            .health-badge {
                display: flex;
                align-items: center;
                gap: 6px;
                font-size: 0.9rem;
                font-weight: 500;
                padding: 0.4rem 0.8rem;
                border-radius: 8px;
                margin-top: 1rem;
            }
            .health-ok {
                background-color: rgba(21, 128, 61, 0.15);
                color: #4ade80;
                border: 1px solid rgba(74, 222, 128, 0.3);
            }
            .health-error {
                background-color: rgba(185, 28, 28, 0.15);
                color: #f87171;
                border: 1px solid rgba(248, 113, 113, 0.3);
            }
            
            .dot {
                height: 8px;
                width: 8px;
                border-radius: 50%;
                display: inline-block;
            }
            .dot-green { background-color: #4ade80; }
            .dot-red { background-color: #f87171; }
        </style>
        """,
        unsafe_allow_html=True
    )


def render_sidebar_header(health_ok: bool) -> None:
    st.sidebar.markdown(
        f"""
        <div style="text-align: center; margin-bottom: 1.5rem;">
            <h2 style="color: #ffffff; margin-bottom: 0.2rem;">L.I.S.</h2>
            <p style="color: #94a3b8; font-size: 0.85rem;">Literature Intelligence System</p>
        </div>
        <hr style="border-color: #334155; margin-bottom: 1rem;"/>
        """,
        unsafe_allow_html=True
    )
    
    # Health status indicator
    if health_ok:
        st.sidebar.markdown(
            """
            <div class="health-badge health-ok">
                <span class="dot dot-green"></span>
                API Status: ONLINE
            </div>
            """,
            unsafe_allow_html=True
        )
    else:
        st.sidebar.markdown(
            """
            <div class="health-badge health-error">
                <span class="dot dot-red"></span>
                API Status: OFFLINE
            </div>
            """,
            unsafe_allow_html=True
        )
    
    st.sidebar.markdown("<br/>", unsafe_allow_html=True)
