"""CSS ธีมของแอพ"""
import streamlit as st

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Exo+2:wght@400;600;700;800&family=Rajdhani:wght@400;500;600;700&family=Share+Tech+Mono&display=swap');

.stApp { background: #060c10; }
* { font-family: 'Rajdhani', sans-serif; }

.gem-panel {
    background: #0d1e2e;
    border: 1px solid rgba(0,255,136,0.15);
    border-radius: 8px;
    padding: 14px 16px;
    margin-bottom: 10px;
}
.gem-label {
    font-family: 'Share Tech Mono', monospace;
    font-size: 0.72rem;
    color: #00ff88;
    letter-spacing: 0.1em;
    border-left: 3px solid #00ff88;
    padding-left: 8px;
    margin-bottom: 10px;
}
.gem-divider {
    border-top: 1px solid rgba(0,255,136,0.1);
    margin: 14px 0;
}
.gate-pass {
    background: rgba(0,255,136,0.08);
    border-left: 3px solid #00ff88;
    border-radius: 0 4px 4px 0;
    padding: 10px 14px;
    margin-bottom: 6px;
}
.gate-fail {
    background: rgba(255,59,92,0.08);
    border-left: 3px solid #ff3b5c;
    border-radius: 0 4px 4px 0;
    padding: 10px 14px;
    margin-bottom: 6px;
}
.signal-card {
    border-radius: 0 4px 4px 0;
    padding: 10px 14px;
    margin-bottom: 6px;
}
.signal-valid {
    background: rgba(0,255,136,0.10);
    border: 2px solid #00ff88;
    border-radius: 8px;
    padding: 16px 20px;
    margin: 12px 0;
}
.signal-invalid {
    background: rgba(255,59,92,0.08);
    border: 2px solid #ff3b5c;
    border-radius: 8px;
    padding: 16px 20px;
    margin: 12px 0;
}
h1, h2, h3 { font-family: 'Exo 2', sans-serif !important; color: #e8f5ee !important; }
[data-testid="stSidebar"] { background: #050a0d; border-right: 1px solid rgba(0,255,136,0.1); }
</style>
"""


def apply():
    st.markdown(CSS, unsafe_allow_html=True)
