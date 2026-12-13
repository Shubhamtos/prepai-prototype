"""Server-side configuration: environment first, then st.secrets. Nothing here is shown in the UI."""
import os


def secret(name: str, default: str = "") -> str:
    if name in os.environ:
        return os.environ[name]
    try:
        import streamlit as st
        return str(st.secrets.get(name, default))
    except Exception:  # no secrets file
        return default
