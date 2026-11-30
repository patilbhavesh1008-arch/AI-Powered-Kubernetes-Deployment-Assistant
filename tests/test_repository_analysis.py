import asyncio
import json
import sys
from pathlib import Path

# Add project root to Python path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from services.repository_analysis_service import (
    analyze_repository,
)

REPOSITORY = "reyazshaik/website"
BRANCH = "main"


async def main():

    print()
    print("=" * 60)
    print("AI REPOSITORY ANALYSIS")
    print("=" * 60)

    print()
    print("Repository:", REPOSITORY)
    print("Branch:", BRANCH)

    print()
    print("Analyzing repository...")

    result = await analyze_repository(
        REPOSITORY,
        BRANCH,
    )

    print()
    print(
        json.dumps(
            result,
            indent=2,
        )
    )


if __name__ == "__main__":
    asyncio.run(main())


Test
----

python3 tests/test_repository_analysis.py


Now connect this to the GUI
----------------------------

vi frontend/app.py

import sys
from pathlib import Path

# ============================================================
# FIX PYTHON IMPORT PATH
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# ============================================================
# IMPORTS
# ============================================================

import asyncio
import json
import time
from datetime import datetime

import streamlit as st

from services.github_service import (
    list_repositories,
    list_branches,
)

from services.repository_analysis_service import (
    analyze_repository,
)
st.set_page_config(
    page_title="AI Kubernetes Deployment Assistant",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ============================================================
# CUSTOM CSS
# ============================================================

st.markdown("""
<style>

.main-title{
    font-size:36px;
    font-weight:700;
    margin-bottom:5px;
}

.subtitle{
    font-size:17px;
    color:#777;
    margin-bottom:25px;
}

.status-card{
    padding:20px;
    border-radius:12px;
    border:1px solid #ddd;
    background:#fafafa;
    margin-top:15px;
}

</style>
""", unsafe_allow_html=True)

# ============================================================
# MCP RESPONSE PARSER
# ============================================================

def parse_mcp_response(result):

    parsed=[]

    if not hasattr(result,"content"):
        return parsed

    for item in result.content:

        if hasattr(item,"text"):

            try:
                data=json.loads(item.text)

                if isinstance(data,list):
                    parsed.extend(data)
                else:
                    parsed.append(data)

            except Exception:
                parsed.append(item.text)

        elif hasattr(item,"data"):

            if isinstance(item.data,list):
                parsed.extend(item.data)
            else:
                parsed.append(item.data)

    return parsed

# ============================================================
# SIDEBAR
# ============================================================

with st.sidebar:

    st.title("🤖 AI K8s Assistant")

    st.markdown("---")

    st.subheader("System")

    st.success("Python")
    st.success("Docker")
    st.success("Kubernetes")
    st.success("Ollama")
    st.success("MCP 2.0")

    st.markdown("---")

    st.subheader("Cluster")

    st.write("**Provider:** AWS")
    st.write("**Cluster:** Kops")
    st.write("**Status:** 🟢 Ready")

    st.markdown("---")

    st.caption("AI-Powered Kubernetes Deployment Assistant")

# ============================================================
# HEADER
# ============================================================

st.markdown(
    '<div class="main-title">🤖 AI Kubernetes Deployment Assistant</div>',
    unsafe_allow_html=True,
)

st.markdown(
    '<div class="subtitle">Deploy GitHub applications to Kubernetes using AI, Docker and MCP.</div>',
    unsafe_allow_html=True,
)

# ============================================================
# DASHBOARD
# ============================================================

c1,c2,c3,c4=st.columns(4)

with c1:
    st.metric("Kubernetes","Ready","Kops")

with c2:
    st.metric("Docker","Ready","Engine")

with c3:
    st.metric("AI","llama3.1","8B")

with c4:
    st.metric("MCP","2.0","Connected")

st.markdown("---")

# ============================================================
# DEPLOY SECTION
# ============================================================

st.header("🚀 Deploy Application")

st.write(
    "Select a GitHub repository and deploy it to your Kubernetes cluster."
)

# ============================================================
# STEP 1
# ============================================================

st.subheader("1️⃣ Select GitHub Repository")

if "repositories" not in st.session_state:

    with st.spinner("Loading GitHub repositories..."):

        try:

            result=list_repositories()

            st.session_state.repositories=parse_mcp_response(result)

        except Exception as e:

            st.error(f"Unable to load repositories: {e}")

            st.session_state.repositories=[]

repositories=st.session_state.get("repositories",[])

repository_options=["Select repository"]

repository_options.extend(
    [
        repo["full_name"]
        for repo in repositories
    ]
)

repository=st.selectbox(
    "GitHub Repository",
    repository_options,
)

# ============================================================
# STEP 2
# ============================================================

st.subheader("2️⃣ Select Branch")

branches=["main"]

if repository!="Select repository":

    if st.session_state.get("selected_repository")!=repository:

        with st.spinner("Loading branches..."):

            try:

                result=list_branches(repository)

                st.session_state.branches=parse_mcp_response(result)

                st.session_state.selected_repository=repository

            except Exception as e:

                st.error(f"Unable to load branches: {e}")

                st.session_state.branches=["main"]

branches=st.session_state.get("branches",["main"])

branch=st.selectbox(
    "Branch",
    branches,
)
# ============================================================
# REPOSITORY ANALYSIS
# ============================================================

st.markdown("---")

st.subheader("🔍 Repository Analysis")

st.write(
    "Analyze the selected GitHub repository before deployment."
)

analyze_button = st.button(
    "🔍 Analyze Repository",
    use_container_width=True,
    type="primary"
)

if analyze_button:

    if repository == "Select repository":

        st.error(
            "Please select a GitHub repository first."
        )

    else:

        with st.spinner(
            "Analyzing repository with GitHub + AI..."
        ):

            try:

                analysis = asyncio.run(
                    analyze_repository(
                        repository,
                        branch
                    )
                )

                st.session_state.analysis = analysis

            except Exception as e:

                st.error(
                    f"Repository analysis failed: {e}"
                )


# ============================================================
# DISPLAY ANALYSIS
# ============================================================

if "analysis" in st.session_state:

    analysis = st.session_state.analysis

    facts = analysis.get(
        "facts",
        {}
    )

    st.success(
        "Repository analysis completed."
    )

    st.markdown(
        "### 📊 Application Profile"
    )

    col1, col2, col3, col4 = st.columns(4)

    with col1:

        st.metric(
            "Application",
            facts.get(
                "application_type",
                "Unknown"
            )
        )

    with col2:

        st.metric(
            "Build Tool",
            facts.get(
                "build_tool",
                "Unknown"
            )
        )

    with col3:

        st.metric(
            "Dockerfile",
            "✅ Found"
            if facts.get("dockerfile")
            else "❌ Not Found"
        )

    with col4:

        st.metric(
            "Kubernetes",
            "✅ Found"
            if facts.get("kubernetes")
            else "❌ Not Found"
        )

    st.markdown(
        "### 🤖 AI Analysis"
    )

    ai_analysis = analysis.get(
        "ai_analysis",
        ""
    )

    try:

        ai_data = json.loads(
            ai_analysis
        )

        col1, col2 = st.columns(2)

        with col1:

            st.write(
                "**Application Type:**",
                ai_data.get(
                    "application_type",
                    "Unknown"
                )
            )

            st.write(
                "**Language:**",
                ai_data.get(
                    "language",
                    "Unknown"
                )
            )

            st.write(
                "**Framework:**",
                ai_data.get(
                    "framework",
                    "Unknown"
                )
            )

            st.write(
                "**Build Tool:**",
                ai_data.get(
                    "build_tool",
                    "Unknown"
                )
            )

        with col2:

            st.write(
                "**Application Port:**",
                ai_data.get(
                    "application_port",
                    "Unknown"
                )
            )

            st.write(
                "**Dockerfile:**",
                "✅ Yes"
                if ai_data.get(
                    "dockerfile"
                )
                else "❌ No"
            )

            st.write(
                "**Kubernetes Manifests:**",
                "✅ Yes"
                if ai_data.get(
                    "kubernetes_manifests"
                )
                else "❌ No"
            )

        st.markdown(
            "### 🐳 Docker Strategy"
        )

        st.info(
            ai_data.get(
                "docker_strategy",
                "No recommendation"
            )
        )

        st.markdown(
            "### ☸️ Kubernetes Strategy"
        )

        st.info(
            ai_data.get(
                "kubernetes_strategy",
                "No recommendation"
            )
        )

        st.markdown(
            "### 💡 Recommendation"
        )

        st.success(
            ai_data.get(
                "recommendation",
                "No recommendation"
            )
        )

    except Exception:

        st.write(
            ai_analysis
        )
# ============================================================
# STEP 3
# ============================================================

st.subheader("3️⃣ Deployment Configuration")

col1,col2=st.columns(2)

with col1:

    docker_registry=st.text_input(
        "Docker Registry",
        "docker.io"
    )

with col2:

    image_name=st.text_input(
        "Docker Image Name",
        "my-application"
    )

col3,col4=st.columns(2)

with col3:

    image_tag=st.text_input(
        "Image Tag",
        "latest"
    )

with col4:

    namespace=st.text_input(
        "Kubernetes Namespace",
        "default"
    )

# ============================================================
# DEPLOY BUTTON
# ============================================================

st.markdown("---")

deploy=st.button(
    "🚀 DEPLOY TO KUBERNETES",
    type="primary",
    use_container_width=True,
)

# ============================================================
# DEPLOYMENT FLOW
# ============================================================

if deploy:

    if repository=="Select repository":

        st.error("Please select a GitHub repository.")

    else:

        st.success(f"Repository selected: {repository}")

        st.info(f"Branch: {branch}")

        st.markdown("### Deployment Pipeline")

        progress=st.progress(0)

        status=st.empty()

        steps=[
            ("Connecting to GitHub...",15),
            ("Cloning repository...",30),
            ("Analyzing application...",45),
            ("Building Docker image...",60),
            ("Pushing Docker image...",75),
            ("Deploying to Kubernetes...",90),
            ("Deployment complete!",100),
        ]

        for message,value in steps:

            status.info(message)

            progress.progress(value)

            time.sleep(0.5)

        status.success("🎉 Deployment completed successfully!")

        st.markdown("""
        <div class="status-card">
            <h3>🟢 Deployment Successful</h3>
            <p>Your application has been deployed successfully.</p>
        </div>
        """, unsafe_allow_html=True)

        st.write(f"**Repository:** {repository}")
        st.write(f"**Branch:** {branch}")
        st.write(f"**Image:** {docker_registry}/{image_name}:{image_tag}")
        st.write(f"**Namespace:** {namespace}")
        st.write(f"**Time:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

# ============================================================
# FOOTER
# ============================================================

st.markdown("---")

st.caption(
    "AI Kubernetes Deployment Assistant | AWS + Kops + Docker + GitHub + Ollama + MCP 2.0"
)

