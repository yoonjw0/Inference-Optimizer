"""Optional local interface for the same agent used by the benchmark CLI."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import streamlit as st
from optimizer.agent import ROOT, Index, run_agent
from optimizer.engine import AWQ

st.set_page_config(page_title="Inference-Optimizer · 문서 대화")
st.title("문서 대화")
with st.sidebar:
    mode=st.radio("실행 환경",["fixture","live"],format_func=lambda s:{"fixture":"CPU 예제","live":"모델 서버"}[s])
    model=st.text_input("서빙 모델",os.getenv("LAB_MODEL",AWQ))
    if st.button("새 대화"):
        st.session_state["turns"]=[]
st.session_state.setdefault("turns",[])
for turn in st.session_state.turns:
    with st.chat_message(turn["role"]):
        st.write(turn["content"])
        if turn.get("source"):
            st.caption(turn["source"])
item=st.chat_input("문서에 대해 질문하거나 이미지를 첨부하세요.",accept_file=True,file_type=["png","jpg","jpeg","webp"])
if item and item.text:
    history=[{"role":t["role"],"content":t["content"]} for t in st.session_state.turns[-8:]]
    idx=Index(Path(os.getenv("LAB_CORPUS",ROOT/"samples/benchmark/documents")))
    with TemporaryDirectory() as tmp:
        key=None
        if item.files:
            upload=item.files[0]
            file=Path(tmp)/Path(upload.name).name
            file.write_bytes(upload.getvalue())
            key="attachment/"+file.name
            idx.docs[key]=(file.stem,file)
        hints=[m["content"] for m in history[-4:] if m["role"]=="user"]
        row=run_agent(idx,item.text,query=" ".join([item.text,*reversed(hints)]),backend=mode,
                      base=os.getenv("LAB_BASE","http://127.0.0.1:8000/v1"),model=model,image=key,history=history)
    reply=row["answer"]
    st.session_state.turns.extend([{"role":"user","content":item.text},
        {"role":"assistant","content":row["error"] or reply.get("answer","UNKNOWN"),"source":reply.get("source","")}])
    st.rerun()
