import os

IMPORTANT_FILES = [
    "Dockerfile",
    "docker-compose.yml",
    "docker-compose.yaml",
    "package.json",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "requirements.txt",
    "pyproject.toml",
    "go.mod",
    "Cargo.toml",
    "manage.py",
    "index.html",
    "main.tf",
    "README.md",
]


def detect_application(files):
    paths = []
    for item in files:
        if isinstance(item, dict):
            p = (item.get("path") or item.get("name", "")).strip("/")
        elif isinstance(item, str):
            p = item.strip("/")
        else:
            p = ""
        if p:
            paths.append(p)

    basenames = {os.path.basename(p).lower() for p in paths}

    result = {
        "application_type": "Unknown",
        "build_tool": "Unknown",
        "dockerfile": False,
        "docker_compose": False,
        "kubernetes": False,
    }

    result["dockerfile"] = any(b == "dockerfile" or b.startswith("dockerfile.") for b in basenames)

    result["docker_compose"] = (
        "docker-compose.yml" in basenames
        or "docker-compose.yaml" in basenames
    )

    k8s_keywords = ("deployment", "service", "ingress", "statefulset", "daemonset", "pod", "configmap", "kustomization")
    k8s_dirs = ("k8s/", "manifests/", "deploy/", "kubernetes/", "helm/")
    result["kubernetes"] = any(
        any(k in os.path.basename(p).lower() for k in k8s_keywords)
        or any(p.lower().startswith(d) or f"/{d}" in p.lower() for d in k8s_dirs)
        for p in paths
    )

    if "package.json" in basenames:
        result["application_type"] = "Node.js"
        result["build_tool"] = "npm"
    elif "pom.xml" in basenames:
        result["application_type"] = "Java"
        result["build_tool"] = "Maven"
    elif "build.gradle" in basenames or "build.gradle.kts" in basenames:
        result["application_type"] = "Java"
        result["build_tool"] = "Gradle"
    elif (
        "requirements.txt" in basenames
        or "pyproject.toml" in basenames
        or "manage.py" in basenames
        or any(b.endswith(".py") for b in basenames)
    ):
        result["application_type"] = "Python"
        result["build_tool"] = "pip"
    elif "go.mod" in basenames or any(b.endswith(".go") for b in basenames):
        result["application_type"] = "Go"
        result["build_tool"] = "Go"
    elif "cargo.toml" in basenames:
        result["application_type"] = "Rust"
        result["build_tool"] = "Cargo"
    elif any(b.endswith(".html") for b in basenames):
        result["application_type"] = "Static Web"
        result["build_tool"] = "Nginx"
    elif any(b.endswith(".tf") for b in basenames):
        result["application_type"] = "Terraform Infra"
        result["build_tool"] = "Terraform"
    elif result["kubernetes"]:
        result["application_type"] = "Kubernetes Manifests"
        result["build_tool"] = "kubectl"

    return result
