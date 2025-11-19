import streamlit as st

def remove_header():
    st.markdown("""    
    <style>
        header {visibility: hidden !important;}
        .stAppHeader {display: none !important;}
    </style>
    """, unsafe_allow_html=True)