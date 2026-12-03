"""
Design tampilan UI.
"""

from __future__ import annotations
import streamlit as st

DARK='#263C31'
MUTED='#60736A'
SAGE='#EAF3ED'
CLUSTER_COLORS=['#30463A', '#7E9F72', '#35825A', '#A9B889', '#566E3D', '#43846F', '#BDCCB1', '#476650', '#89964E']

def info_note(html, *, area=st):
    """Render trusted, static application copy with the Forest information style."""
    area.html(f'<div role="note" class="tp-feature-note">{html}</div>')


def install_css(is_login=False):
    heading = '#153D26' if is_login else DARK
    css=f'''
    <style>
    :root {{--tp-auth-background:radial-gradient(ellipse at 0% 12%,rgba(57,79,67,.46) 0%,transparent 48%),radial-gradient(ellipse at 100% 0%,rgba(85,107,95,.24) 0%,transparent 38%),radial-gradient(ellipse at 98% 100%,rgba(48,70,58,.36) 0%,transparent 47%),linear-gradient(128deg,#f7f9f7 0%,#ffffff 48%,#ffffff 64%,#f4f7f5 100%);--tp-font:Arial,sans-serif;--tp-icon:#28724d;
       --tp-title-size:1.86rem;--tp-body-size:1rem;--tp-eyebrow-size:.69rem;
       --tp-primary:#153D26;--tp-primary-dark:#0E2C1B;}}
    .stApp {{
        background:#fff!important;
    }}
    .stApp [data-testid="stAppViewContainer"], .stApp [data-testid="stMain"] {{
        background-color:#fff;
    }}
    .stApp header[data-testid="stHeader"] {{
        background:transparent;
    }}
    html,body,.stApp,[data-baseweb="popover"],[role="listbox"],
    .stApp [data-testid="stMarkdownContainer"],.stApp [data-testid="stMetricValue"],
    .stApp [data-baseweb],.stApp button,.stApp input,
    .stApp textarea,.stApp select,.stApp label,.stApp h1,.stApp h2,
    .stApp h3,.stApp h4 {{ font-family:var(--tp-font)!important;
      letter-spacing:.008em;word-spacing:normal; }}
    .stApp [data-testid="stMarkdownContainer"] p,
    .stApp [data-testid="stMarkdownContainer"] li {{line-height:1.56;word-spacing:normal;}}
    .stApp [data-testid="stWidgetLabel"] p {{font-size:.84rem;font-weight:400;line-height:1.35;}}
    .stApp [data-testid="stPlotlyChart"] svg text {{font-family:var(--tp-font)!important;}}
    .stApp h2 {{font-size:1.39rem!important;line-height:1.32!important;}}
    .stApp h3 {{font-size:1.2rem!important;line-height:1.34!important;}}
    #MainMenu,footer {{visibility:hidden;}}
    .block-container {{ max-width:1450px; padding-top:3.65rem;padding-bottom:2rem;}}
    h1,h2,h3,h4 {{color:{heading}!important;letter-spacing:-.018em;}}
    h1 {{font-weight:650!important;}}
    [data-testid="stSidebar"]{{border-right:0;}}
    /* BaseWeb places the visual circle immediately before its radio input. */
    [data-baseweb="radio"] > div:has(+ input[type="radio"]:checked) {{
        background-color:var(--tp-primary)!important;
        border-color:var(--tp-primary)!important;
    }}
    [data-baseweb="radio"] > div:has(+ input[type="radio"]:checked) > div {{
        background-color:white!important;
    }}
    [data-testid="stTabs"] [data-baseweb="tab-highlight"] {{
        background-color:var(--tp-primary)!important;
    }}
    [role="tab"]:is(:hover,[aria-selected="true"]) {{color:var(--tp-primary)!important;}}
    [data-testid="stTextInputRootElement"]:focus-within,
    [data-testid="stTextInput"] [data-baseweb="input"]:focus-within {{
        border-color:var(--tp-primary)!important;
        box-shadow:0 0 0 1px var(--tp-primary)!important;
    }}
    button[data-testid="stExpandSidebarButton"] {{
        visibility:visible; display:inline-flex; align-items:center; gap:.35rem;
        color:var(--tp-primary); background:white; border:1px solid #A6C3B1;
        border-radius:8px; padding:.4rem .7rem; min-height:36px;
    }}
    button[data-testid="stExpandSidebarButton"]::after {{
        content:"Navigasi"; font:600 .94rem var(--tp-font);
    }}
    button[data-testid="stExpandSidebarButton"] :is(span,svg),
    button[data-testid="stExpandSidebarButton"]::after {{
        color:var(--tp-primary)!important;background:#fff!important;
    }}
    button[data-testid="stExpandSidebarButton"]:focus-visible {{
        outline:2px solid var(--tp-primary); outline-offset:2px;
    }}
    [data-testid="stFormSubmitButton"] button[kind="primaryFormSubmit"],
    button[data-testid="stBaseButton-primaryFormSubmit"] {{
        background:var(--tp-primary)!important; border-color:var(--tp-primary)!important;
        color:white!important;
    }}
    button[data-testid="stBaseButton-primaryFormSubmit"]:hover {{
        background:var(--tp-primary-dark)!important;
    }}
    [data-testid="stSidebar"] button {{border-radius:12px;}}
    [data-testid="stSidebar"] .block-container {{padding-top:1.15rem!important;}}
    .tp-side-brand {{display:flex;align-items:center;gap:10px;
      font-size:1.18rem;font-weight:650;color:#fff;letter-spacing:.008em;margin:7px 0 2px;}}
    .tp-side-mark {{width:36px;height:36px;display:flex;align-items:center;
      justify-content:center;background:#D3E6DA;border-radius:10px;font-size:19px;}}
    .tp-side-caption {{font-size:.69rem;letter-spacing:.045em;font-weight:400;
      color:#fff;margin:5px 0 20px;}}
    .tp-side-label {{text-transform:uppercase;letter-spacing:.1em;
      font-size:.72rem;color:#fff;font-weight:400;margin-bottom:10px;}}
    .tp-side-account {{padding:8px 2px 4px;color:#fff;font-weight:400;font-size:.87rem;letter-spacing:.01em;}}
    .tp-page-kicker, .tp-dashboard-eyebrow, .tp-etl-kicker {{font-size:var(--tp-eyebrow-size);letter-spacing:.13em;
       text-transform:uppercase;color:#659071;font-weight:400;margin:0 0 .38rem;}}
    /* Sidebar menu: align spacing consistently on every page, even after reruns. */
    /* Hide native duplicate radio heading; use only our custom 'Navigasi'. */
    [data-testid="stSidebar"] [data-testid="stRadio"] [data-testid="stWidgetLabel"] {{display:none!important;}}
    [data-testid="stSidebar"] [data-testid="stRadio"] [role="radiogroup"] {{
       display:flex;flex-direction:column;gap:.30rem!important;width:100%;
    }}
    [data-testid="stSidebar"] [data-testid="stRadio"] label {{
       position:relative;box-sizing:border-box;width:100%;min-height:44px;
       border-radius:10px!important;color:white;
       padding:.55rem .65rem!important;margin:0!important;
       display:flex!important;align-items:center!important;
       transition:background-color .15s ease;
    }}
    [data-testid="stSidebar"] [data-testid="stRadio"] label p {{
       font-family:var(--tp-font)!important;font-size:var(--tp-body-size)!important;
       color:white;font-weight:400!important;letter-spacing:.012em!important;word-spacing:normal;
       line-height:1.42!important;margin:0!important;
    }}
    [data-testid="stSidebar"] hr {{border-color:#396249!important;
       margin:14px 0!important;}}
    @media(max-width:900px) {{
       :root {{--tp-title-size:1.62rem;}}
    }}
    [data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked) {{
      background:#285940!important;color:white;font-weight:600;box-shadow:inset 3px 0 #91c79e;}}
    [data-testid="stSidebarUserContent"] {{padding-right:0!important;}}
    [data-testid="stSidebar"] .stButton {{padding-right:1rem;}}
    [data-testid="stSidebarCollapseButton"] button span {{color:white!important;}}
    [data-testid="stSidebar"] [data-testid="stRadio"] label:hover:not(:has(input:checked)) {{
        background:rgba(0,0,0,.10);
    }}
    [data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:focus-visible) {{
        outline:2px solid #a6ddaf;outline-offset:-3px;
    }}
    [data-testid="stSidebar"] .stButton>button {{text-align:left;justify-content:flex-start;background:#254d36;color:white;border:1px solid #54735e;}}
    [data-testid="stMetric"] {{background:#fff;border:1px solid #D4E3D8;border-radius:13px;
      box-shadow:0 3px 10px rgba(20,60,38,.025);padding:17px 19px;min-height:117px;}}
    [data-testid="stMetricLabel"]{{color:#62796A;font-weight:400;}}
    [data-testid="stMetricValue"]{{color:{heading};font-weight:650;}}
    [data-testid="stForm"] {{border:1px solid #D4E3D8;border-radius:15px;padding:1.6rem;background:#fff;}}
    .stButton>button[kind="primary"],button[data-testid="stBaseButton-primary"]{{background:var(--tp-primary)!important;border:1px solid var(--tp-primary)!important;color:white!important;border-radius:12px;}}
    .stButton>button {{border-radius:12px;font-weight:400;}}
    .stTextInput>div>div>input, .stNumberInput input {{border-radius:9px;}}
    [data-testid="stFileUploader"]{{border:1px dashed #7D9C89;border-radius:16px;padding:14px;}}
    .page-heading, .tp-dashboard-heading, .tp-etl-title {{font-weight:800;color:{heading};font-size:var(--tp-title-size);
       line-height:1.12;letter-spacing:-.045em;margin:.08rem 0 .28rem;}}
    .page-subtitle, .tp-dashboard-sub {{color:#67786D;font-size:var(--tp-body-size);line-height:1.5;margin-bottom:1.22rem;}}
    .hero-banner {{width:100%;height:235px;object-fit:cover;border-radius:14px;display:block;}}
    .forest-panel {{background:#F3F8F4;border-radius:14px;padding:20px 24px;color:#153D26;}}
    .cluster-title {{font-size:1.15rem;font-weight:650;color:#173E2B;}}
    .stat-caption {{font-size:.8rem;color:#6C8173;}}
    .pill {{background:#E4F0E9;color:#174F34;border-radius:20px;padding:6px 12px;font-size:.8rem;font-weight:400;display:inline-block;}}
    div[data-testid="stDataFrame"]{{border:1px solid #DBE7DD;border-radius:12px;}}
    a {{color:#295F44;}}
    /* Streamlit draws the native radio, slider and tab indicators using primaryColor. */
    .stApp [data-testid="stMarkdownContainer"] p,
    .stApp [data-testid="stWidgetLabel"] p,
    .stApp [data-testid="stSidebar"] [data-testid="stRadio"] label p,
    .stApp button, .stApp input, .stApp textarea {{
        font-family:var(--tp-font);
        font-size:var(--tp-body-size)!important;
    }}
    [data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked) p {{
        color:white;
    }}

    .stApp [data-testid="stMain"] [data-testid="stMarkdownContainer"] strong,
    .stApp [data-testid="stMain"] a {{ color:#22623f; }}
    .stApp button [data-testid="stMarkdownContainer"] strong {{ color:inherit; }}
    .stApp :is(.tp-side-brand,.page-heading,.tp-dashboard-hero,.login-summary),
    .stApp [data-testid="stMarkdownContainer"] p {{ font-family:var(--tp-font)!important; }}
    /* Color the action glyph, keeping its original icon font and click target. */
    .stApp :is(button:not([data-testid="stExpandSidebarButton"]),summary) :is([data-testid="stIconMaterial"],[data-testid="stIconMaterialSmall"]),
    .stApp [data-testid="stTextInput"] button svg,
    .stApp [data-testid="stElementToolbar"] button svg {{
        background:var(--tp-icon);color:white!important;border-radius:50%;
        padding:3px;box-sizing:content-box;
    }}
    [data-testid="stSidebar"] [data-baseweb="radio"] > div:has(+ input[type="radio"]) {{
        display:grid;place-items:center;background:var(--tp-icon)!important;
        width:24px;height:24px;margin:0 .45rem 0 0;border-radius:50%;
        border:1px solid #76a88b;flex-shrink:0;
    }}
    [data-testid="stSidebar"] [data-baseweb="radio"] > div:has(+ input[type="radio"]) > div {{
        width:15px;height:15px;border:none;border-radius:0;background:white!important;
        -webkit-mask:var(--menu-glyph) center/contain no-repeat;
        mask:var(--menu-glyph) center/contain no-repeat;
    }}
    [data-testid="stSidebar"] [data-baseweb="radio"]:nth-of-type(1) {{ --menu-glyph:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%3E%3Cpath%20d%3D%22M3%203h7v8H3zM14%203h7v5h-7zM3%2015h7v6H3zM14%2012h7v9h-7z%22%2F%3E%3C%2Fsvg%3E"); }}
    [data-testid="stSidebar"] [data-baseweb="radio"]:nth-of-type(2) {{ --menu-glyph:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%3E%3Ccircle%20cx%3D%226%22%20cy%3D%2216%22%20r%3D%223%22%2F%3E%3Ccircle%20cx%3D%2212%22%20cy%3D%226%22%20r%3D%223%22%2F%3E%3Ccircle%20cx%3D%2219%22%20cy%3D%2215%22%20r%3D%223%22%2F%3E%3Cpath%20d%3D%22m7%2014%204-6m3%200%204%205M9%2016h7%22%20fill%3D%22none%22%20stroke%3D%22black%22%20stroke-width%3D%222%22%2F%3E%3C%2Fsvg%3E"); }}
    [data-testid="stSidebar"] [data-baseweb="radio"]:nth-of-type(3) {{ --menu-glyph:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%3E%3Cellipse%20cx%3D%2212%22%20cy%3D%225%22%20rx%3D%229%22%20ry%3D%223%22%2F%3E%3Cpath%20d%3D%22M3%208c4%203%2014%203%2018%200v4c-4%204-14%204-18%200zm0%207c4%203%2014%203%2018%200v4c-4%204-14%204-18%200z%22%2F%3E%3C%2Fsvg%3E"); }}
    </style>
    '''
    if is_login:
        css += """
<style>
.stApp {background:var(--tp-auth-background)!important;}
.stApp [data-testid="stMain"],.stApp [data-testid="stAppViewContainer"] {background:transparent;}
[data-testid="stSidebar"],button[data-testid="stExpandSidebarButton"] {display:none!important;}
 .stApp .block-container {width:100%;max-width:80rem;margin:0 auto;box-sizing:border-box;min-height:100dvh;padding:4rem clamp(1.2rem,5vw,5rem);}
@media(min-width:761px) {
    .stApp [data-testid="stHorizontalBlock"]:has(.auth-intro) {align-items:flex-start!important;}
    .stApp [data-testid="stHorizontalBlock"]:has(.auth-intro) > :has(.auth-intro) {
        align-self:flex-start!important;justify-content:flex-start!important;height:auto!important;
    }
    .stApp .auth-intro {padding-block-start:2.75rem;}
}
.st-key-auth_card [data-testid="stForm"] [data-testid="stHeadingWithActionElements"] {width:100%;justify-content:center;}
.st-key-auth_card [data-testid="stForm"] h2 {width:100%;text-align:center;}

.stApp .auth-intro :is(h1,h2) {font-family:Georgia,'Times New Roman',serif!important;font-weight:400!important;line-height:1.08!important;letter-spacing:-.05em;color:#112e21;padding:0;margin:0;}
.stApp .auth-intro h1 {font-size:clamp(2.75rem,5.2vw,5.4rem)!important;}
.stApp .auth-intro h2 {font-size:clamp(2rem,3.6vw,3.8rem)!important;}
.stApp .auth-intro p {color:#4d6157;max-width:32rem;font-size:1.08rem!important;line-height:1.55;margin:1.4rem 0 0;}
.st-key-auth_card {background:rgba(255,255,255,.72);border:1px solid rgba(255,255,255,.94);border-radius:1.85rem;padding:clamp(1.2rem,3vw,2.55rem);box-shadow:0 20px 65px rgba(40,75,43,.09);}
.st-key-auth_card :is([data-testid="stElementContainer"]:has([role="radiogroup"]),[data-testid="stRadio"]) {
    width:100%!important;max-width:100%;min-width:0;align-self:stretch;
}
.st-key-auth_card [role="radiogroup"] {
    display:grid;grid-template-columns:repeat(2,minmax(0,1fr));width:100%;
    box-sizing:border-box;gap:0;padding:.25rem;background:#e7efe7;border-radius:999px;
}
.st-key-auth_card label[data-baseweb="radio"] {
    box-sizing:border-box;width:100%;min-width:0;min-height:2.75rem;
    display:flex;align-items:center;justify-content:center;border-radius:999px;
    margin:0;padding:.4rem;cursor:pointer;white-space:nowrap;
}
.st-key-auth_card label[data-baseweb="radio"] p {white-space:nowrap;line-height:1.25;}
.st-key-auth_card label[data-baseweb="radio"] > div:has(+input) {display:none;}
.st-key-auth_card label[data-baseweb="radio"]:has(input:checked) {background:white;color:#153d26;box-shadow:0 2px 7px #153d2617;}
.st-key-auth_card label:has(input:focus-visible) {outline:2px solid #296b42;}
.st-key-auth_card [data-testid="stForm"] {background:transparent;border:0;padding:0;box-shadow:none;}
 .st-key-auth_card [data-testid="stTextInput"] :is([data-baseweb="input"],[data-testid="stTextInputRootElement"]) {
    background-color:#edf3ee!important;border-radius:.7rem;
}
.st-key-auth_card [data-testid="stTextInput"] :is([data-baseweb="base-input"],input,button) {
    background-color:transparent!important;
}
.st-key-auth_card [data-testid="stTextInput"] :is([data-testid="InputInstructions"],[data-testid="stWidgetInstructions"]) {
    display:none!important;
}
.st-key-auth_card [data-baseweb="base-input"] {flex:1 1 auto;min-width:0;}
.st-key-auth_card [data-testid="stTextInput"] button {width:auto;flex:none;margin-inline-start:auto;}
@media(max-width:760px){.stApp .block-container{padding:4.5rem 1rem 2rem;}.stApp .auth-intro h1{font-size:2.7rem!important;}.stApp .auth-intro p{margin:.75rem 0 1rem;}}
</style>
"""
    else:
        css += """
<style>
:root {--tp-primary:#30463a;--tp-primary-dark:#25392e;--tp-icon:#506e5d;}
.stApp,.stApp [data-testid="stAppViewContainer"],.stApp [data-testid="stMain"] {background:#efeeea!important;}
.stApp [data-testid="stSidebar"] {
    background:radial-gradient(ellipse at 105% 0%,#556b5f 0%,transparent 58%),
               linear-gradient(155deg,#394f43 0%,#30463a 58%,#283d32 100%)!important;
    color:#faf9f5;border-radius:15px;border:5px solid #efeeea;box-sizing:border-box;
}
.stApp [data-testid="stSidebar"] :is([data-testid="stSidebarContent"],[data-testid="stSidebarUserContent"],[data-testid="stSidebarHeader"]) {background:transparent!important;}
[data-testid="stSidebar"] :is(.tp-side-brand,.tp-side-caption,.tp-side-label,.tp-side-account),
[data-testid="stSidebar"] [data-testid="stRadio"] label p {color:#f4f3ed;}
[data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked) {
    background:rgba(248,247,240,.12)!important;box-shadow:none;
}
[data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked) p {color:white;font-weight:600!important;}
[data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:focus-visible) {outline-color:#f4f3ed;}
[data-testid="stSidebar"] [data-baseweb="radio"] > div:has(+ input[type="radio"]) {
    width:12px;height:12px;box-sizing:border-box;border:1px solid #bbc8bf;
    background:transparent!important;margin-inline:.35rem .8rem;
}
[data-testid="stSidebar"] [data-baseweb="radio"] > div:has(+ input[type="radio"]) > div {
    width:6px;height:6px;mask:none;-webkit-mask:none;border-radius:50%;background:transparent!important;
}
[data-testid="stSidebar"] [data-baseweb="radio"] > div:has(+ input[type="radio"]:checked) > div {background:#f4f3ed!important;}
[data-testid="stSidebar"] hr {border-color:rgba(249,248,244,.22)!important;}
[data-testid="stSidebar"] .stButton>button {background:transparent;color:#faf9f5;border-color:#8da094;}
[data-testid="stSidebar"] .stButton>button:hover {background:rgba(255,255,255,.1);}
.stApp [data-testid="stSidebarCollapseButton"] button :is(span,svg) {color:#faf9f5!important;background:transparent!important;}
.stApp :is(.tp-page-kicker,.tp-dashboard-eyebrow,.tp-etl-kicker,.stat-caption) {color:#4A6053;}
.stApp :is(.pill,.forest-panel) {background:#F9F8F4;color:#30463A;}
.stApp [data-testid="stMetric"] {background:#FAF9F5;border-color:#D9DBD3;}
.stApp [data-testid="stMetricLabel"] {color:#506953;}
.stApp [data-testid="stMain"] :is(a,[data-testid="stMarkdownContainer"] strong) {color:#394F43;}
.stApp [data-testid="stFileUploader"] {border-color:#87988B;}
.stApp [data-testid="stMain"] [data-testid="stCaptionContainer"] {color:#506358;}
.stApp [data-testid="stMain"] [data-testid="stCaptionContainer"] p {color:inherit;}
.stApp [data-testid="stFileUploaderDropzone"] {background:#e8ebe9;color:#30463a;}
.stApp [data-testid="stFileUploaderDropzone"] small {color:#506358;}
.stApp [data-testid="stFileUploaderDropzone"] button {background:#faf9f5;color:#30463a;border-color:#a5b2a9;}

</style>
"""
    css += """
<style>
.stApp .tp-feature-note {
    background:#e3ece5;color:#30463a;border:1px solid #c4d4c8;
    border-radius:.65rem;padding:.9rem 1rem;line-height:1.5;
}
.stApp [data-baseweb="select"] > div,
.stApp :is([data-testid="stTextInputRootElement"],[data-testid="stNumberInputContainer"],[data-baseweb="textarea"]),
.stApp :is([data-testid="stTextInput"],[data-testid="stNumberInput"]) :is([data-baseweb="input"],[data-baseweb="base-input"],input,button),
.stApp [data-testid="stTextArea"] textarea {
    background-color:#edf3ee!important;color:#30463a;
}
.stApp [data-testid="stNumberInput"] button:hover {background-color:#d8e5da!important;}
.stApp [data-testid="stMain"] [data-testid="stWidgetLabel"] p {color:#30463a;}
[data-baseweb="popover"] [role="option"]:is(:hover,[aria-selected="true"]) {
    background:#e3ece5;color:#30463a;
}
</style>
"""
    # Flatten whitespace before sending CSS through Streamlit Markdown.
    # An indented <style> can become a visible Markdown code block; st.html
    # may also behave differently from Streamlit's original Markdown renderer.
    # This keeps the login and dashboard styles but prevents literal CSS display.
    css_compact = ' '.join(line.strip() for line in css.splitlines()).strip()
    st.markdown(css_compact, unsafe_allow_html=True)



def install_dashboard_css():
    """Dashboard-only responsive skin. Other pages keep their original CSS.

    Important: the native Streamlit toolbar occupies the top of the viewport.
    Never put Dashboard content beneath it or force a fixed-height markdown block.
    """
    css = r"""
    <style>


    /*
       FIX 2026-11-20 (Mac / Streamlit >=1.50):
       Header Streamlit adalah layer fixed sekitar 3.75rem di atas halaman.
       Padding 2.05rem sebelumnya membuat teks eyebrow TERTUTUP header.
       Sisakan clearance yang cukup, sehingga keseluruhan hero tampil UTUH.
       Ini hanya halaman Dashboard; login/cluster/ETL tidak dipengaruhi.
    */
    .stApp:has(#tp-dashboard-anchor) [data-testid="stMain"] .block-container {
        max-width:1600px!important;
        padding-top:3.65rem!important;
        padding-bottom:.55rem!important;
        /* Align dashboard title and panels to Hasil Cluster (same ~80px gutter). */
        padding-left:5rem!important;
        padding-right:5rem!important;
    }
    .stApp:has(#tp-dashboard-anchor) [data-testid="stMain"] [data-testid="stVerticalBlock"] {
        gap:1rem!important;
    }
    .stApp:has(#tp-dashboard-anchor) [data-testid="stMain"] [data-testid="stHorizontalBlock"] {
        gap:.85rem!important;
        align-items:stretch;
    }
    .stApp:has(#tp-dashboard-anchor) .tp-dashboard-hero {
        position:relative;
        z-index:1;
    }

    .stApp:has(#tp-dashboard-anchor) .tp-dashboard-hero {
        min-height:49px;
        display:flex;align-items:center;justify-content:space-between;
        gap:16px;
        padding:0 1px 1px;
    }
    .stApp:has(#tp-dashboard-anchor) .tp-dash-pill {
        padding:7px 12px;border-radius:99px;white-space:nowrap;
        background:#B8C6BB;color:#30463A;font-size:.68rem;
        border:1px solid #D8DBD2;font-weight:400;
    }
    .stApp:has(#tp-dashboard-anchor) [data-testid="stWidgetLabel"] p {
        color:#405f48!important;font-size:var(--tp-body-size)!important;font-weight:400!important;
    }
    .stApp:has(#tp-dashboard-anchor) [data-testid="stSelectbox"] [data-baseweb="select"] > div {
        border-radius:10px!important;border-color:#D8E4DB!important;
        background:#FFFFFF!important;
    }
    .stApp:has(#tp-dashboard-anchor) [data-testid="stDownloadButton"] {
        margin-top:26px;
    }
    .stApp:has(#tp-dashboard-anchor) [data-testid="stDownloadButton"] button {
        border-radius:10px;min-height:40px;border:1px solid #D6E4DA;
        background:#FFFFFF;color:#394F43;font-weight:400;
    }
    /* KPI is content-sized: fixed 91px previously clipped descriptions under charts. */
    .stApp:has(#tp-dashboard-anchor) .tp-kpi-grid {
        display:grid;grid-template-columns:repeat(4,minmax(0,1fr));
        gap:12px;width:100%;margin:4px 0 9px;
    }
    .stApp:has(#tp-dashboard-anchor) .tp-kpi {
        box-sizing:border-box;
        background:#F9F8F4;border:1px solid #D9DBD3;border-radius:14px;
        padding:11px 15px 10px;min-height:94px;
        display:flex;flex-direction:column;justify-content:center;gap:3px;
        box-shadow:0 5px 14px rgba(17,62,38,.035);min-width:0;
    }
    .stApp:has(#tp-dashboard-anchor) .tp-kpi-top {
        color:#4A6053;font-size:.77rem;font-weight:400;
        display:flex;align-items:center;gap:7px;white-space:nowrap;
    }
    .stApp:has(#tp-dashboard-anchor) .tp-kpi-value {
        font-size:clamp(1.14rem,1.55vw,1.72rem);
        letter-spacing:-.035em;color:#263C31;font-weight:650;line-height:1.18;
        white-space:nowrap;overflow:hidden;text-overflow:ellipsis;
    }
    .stApp:has(#tp-dashboard-anchor) .tp-kpi-foot {
        font-size:.65rem;color:#4A6053;line-height:1.2;
        overflow:hidden;white-space:nowrap;text-overflow:ellipsis;
    }
    .stApp:has(#tp-dashboard-anchor) [data-testid="stPlotlyChart"] {
        border:1px solid #D8DBD2;background:#FFFFFF;border-radius:14px;
        box-shadow:0 5px 14px rgba(17,62,38,.025);overflow:hidden;
    }
    .stApp:has(#tp-dashboard-anchor) .tp-dash-footer {
        font-size:.68rem;color:#4A6053;line-height:1.4;padding:2px 1px;
    }

    /* Sidebar is styled once in install_css() so Dashboard matches the other pages. */

    /* Single screen is safe only when the browser actually has adequate space. */
    /* Avoid clipping the footer on shorter browser windows. */
    @media (min-width:1100px) and (min-height:900px) {
        .stApp:has(#tp-dashboard-anchor) [data-testid="stMain"] {
            overflow-y:auto!important;
        }
    }
    @media (max-height:980px) and (min-width:1100px) {
        .stApp:has(#tp-dashboard-anchor) .tp-kpi {min-height:83px;padding:8px 13px;}
                .stApp:has(#tp-dashboard-anchor) .tp-dash-footer {font-size:.62rem;}
    }
    @media (max-width:1099px), (max-height:899px) {
        .stApp:has(#tp-dashboard-anchor) [data-testid="stMain"] {overflow-y:auto!important;}
    }
    @media (max-width:1199px) {
        .stApp:has(#tp-dashboard-anchor) [data-testid="stMain"] .block-container {
            padding-left:clamp(1.1rem,3.6vw,3rem)!important;
            padding-right:clamp(1.1rem,3.6vw,3rem)!important;
        }
    }
    @media (max-width:900px) {
        .stApp:has(#tp-dashboard-anchor) .tp-kpi-grid {grid-template-columns:repeat(2,minmax(0,1fr));}
        .stApp:has(#tp-dashboard-anchor) .tp-dash-pill {display:none;}
        .stApp:has(#tp-dashboard-anchor) .tp-kpi-value {font-size:1.35rem;}
    }
    </style>
    """
    st.markdown(' '.join(line.strip() for line in css.splitlines()),
                unsafe_allow_html=True)
