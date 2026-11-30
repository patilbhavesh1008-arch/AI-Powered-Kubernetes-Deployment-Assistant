import os
import re
import glob
import json
import requests
from dotenv import load_dotenv

load_dotenv()

OLLAMA_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1:8b")

VALID_INSTRUCTIONS = (
    "FROM", "RUN", "CMD", "LABEL", "MAINTAINER", "EXPOSE", "ENV",
    "ADD", "COPY", "ENTRYPOINT", "VOLUME", "USER", "WORKDIR", "ARG",
    "ONBUILD", "STOPSIGNAL", "HEALTHCHECK", "SHELL",
)


def clean_response(text: str) -> str:
    text = re.sub(r"```[a-zA-Z]*", "", text)
    text = text.replace("```", "")
    lines = text.splitlines()
    docker_lines = []
    started = False
    in_continuation = False

    for line in lines:
        stripped = line.strip()
        if not stripped:
            if started and not in_continuation:
                docker_lines.append("")
            continue
        if stripped == "..." or stripped.startswith("..."):
            continue

        upper_first = stripped.split()[0].upper()
        if not started:
            if upper_first == "FROM":
                started = True
                docker_lines.append(line)
                in_continuation = stripped.endswith("\\")
            continue

        if in_continuation or stripped.startswith("#") or upper_first in VALID_INSTRUCTIONS:
            docker_lines.append(line)
            in_continuation = stripped.endswith("\\")

    return "\n".join(docker_lines).strip()


def _normalize_files(files):
    normalized = []
    for f in files:
        if isinstance(f, dict):
            p = (f.get("path") or f.get("name", "")).strip("/").replace("\\", "/")
        elif isinstance(f, str):
            p = f.strip("/").replace("\\", "/")
        else:
            p = ""
        if p:
            normalized.append(p)
    return normalized


def _scan_disk_files(project_path):
    disk_files = []
    if not os.path.isdir(project_path):
        return disk_files
    for root, dirs, filenames in os.walk(project_path):
        dirs[:] = [d for d in dirs if d not in (".git", "node_modules", ".venv", "__pycache__")]
        for fn in filenames:
            rel = os.path.relpath(os.path.join(root, fn), project_path).replace("\\", "/")
            disk_files.append(rel)
    return disk_files


def _find_file(paths, target_names):
    """Find target file at root first, then shallowest subfolder. Returns (subdir, full_rel_path)."""
    targets = {t.lower() for t in target_names}
    matches = [p for p in paths if os.path.basename(p).lower() in targets]
    if not matches:
        return None, None
    matches.sort(key=lambda p: (p.count("/"), len(p)))
    best = matches[0]
    subdir = os.path.dirname(best)
    return subdir, best


def detect_project(files):
    normalized = _normalize_files(files)
    basenames = {os.path.basename(f).lower() for f in normalized}

    if "package.json" in basenames:
        subdir, _ = _find_file(normalized, ["package.json"])
        if subdir and subdir.lower() in ("frontend", "client", "web", "ui"):
            return "node-frontend"
        return "node"

    if (
        "requirements.txt" in basenames
        or "pyproject.toml" in basenames
        or "manage.py" in basenames
        or any(b.endswith(".py") for b in basenames)
    ):
        return "python"

    if "pom.xml" in basenames:
        return "java-maven"

    if "build.gradle" in basenames or "build.gradle.kts" in basenames:
        return "java-gradle"

    if "go.mod" in basenames or any(b.endswith(".go") for b in basenames):
        return "go"

    if "index.html" in basenames or any(b.endswith(".html") for b in basenames):
        return "static"

    code_exts = (".js", ".ts", ".jsx", ".tsx", ".py", ".java", ".go", ".rs", ".php", ".rb", ".html")
    if not any(b.endswith(code_exts) for b in basenames):
        return "infra-only"

    return "unknown"


def _sanitize_dockerfile(dockerfile: str, project_path: str) -> str:
    """Remove any COPY/ADD instruction referencing files or folders that do not exist on disk."""
    if not os.path.isdir(project_path):
        return dockerfile

    cleaned = []
    copy_kept = 0
    for line in dockerfile.splitlines():
        stripped = line.strip()
        upper = stripped.upper()
        if (upper.startswith("COPY ") or upper.startswith("ADD ")) and "--FROM=" not in upper:
            parts = stripped.split()
            srcs = [p for p in parts[1:-1] if not p.startswith("--")]
            if srcs:
                valid = True
                for s in srcs:
                    s_clean = s.rstrip("/")
                    if s_clean in (".", "./"):
                        continue
                    full_pattern = os.path.join(project_path, s_clean)
                    if not os.path.exists(full_pattern) and not glob.glob(full_pattern):
                        valid = False
                        break
                if not valid:
                    continue
                copy_kept += 1
        cleaned.append(line)

    result = "\n".join(cleaned)
    if copy_kept == 0 and "WORKDIR " in result:
        result = result.replace("WORKDIR /app", "WORKDIR /app\nCOPY . .", 1)
    return result


def _build_node_dockerfile(project_path, normalized):
    subdir, pkg_path = _find_file(normalized, ["package.json"])
    src_prefix = f"{subdir}/" if subdir else ""
    is_spa = False
    start_cmd = '["npm", "start"]'

    full_pkg = os.path.join(project_path, pkg_path) if pkg_path else ""
    if full_pkg and os.path.isfile(full_pkg):
        try:
            with open(full_pkg, "r", encoding="utf-8") as f:
                pkg = json.load(f)
            scripts = pkg.get("scripts", {})
            deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
            if ("vite" in deps or "react-scripts" in deps) and "build" in scripts:
                is_spa = True
            elif "start" not in scripts:
                for candidate in ("server.js", "app.js", "index.js", "main.js"):
                    check_p = os.path.join(project_path, subdir, candidate) if subdir else os.path.join(project_path, candidate)
                    if os.path.isfile(check_p):
                        start_cmd = f'["node", "{candidate}"]'
                        break
        except Exception:
            pass

    if is_spa:
        return f"""FROM node:20-alpine AS builder
WORKDIR /app
COPY {src_prefix}package*.json ./
RUN npm install
COPY {src_prefix if src_prefix else '.'} .
RUN npm run build && (cp -r dist /out 2>/dev/null || cp -r build /out)

FROM nginx:alpine
COPY --from=builder /out /usr/share/nginx/html
RUN printf 'server {{ listen 80; location / {{ root /usr/share/nginx/html; index index.html; try_files $uri $uri/ /index.html; }} }}\\n' > /etc/nginx/conf.d/default.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
"""

    return f"""FROM node:20-alpine
WORKDIR /app
COPY {src_prefix}package*.json ./
RUN npm install --omit=dev || npm install
COPY {src_prefix if src_prefix else '.'} .
EXPOSE 3000
CMD {start_cmd}
"""


def _build_python_dockerfile(project_path, normalized):
    req_dir, req_path = _find_file(normalized, ["requirements.txt"])
    entry_dir, entry_path = _find_file(normalized, ["manage.py", "app.py", "main.py", "server.py", "run.py"])
    if not entry_path:
        py_files = sorted([p for p in normalized if p.endswith(".py")], key=lambda p: p.count("/"))
        entry_path = py_files[0] if py_files else "app.py"
        entry_dir = os.path.dirname(entry_path)

    work_sub = entry_dir or req_dir or ""
    copy_src = f"{work_sub}/" if work_sub else "."
    entry_file = os.path.basename(entry_path)

    install_step = ""
    if req_path:
        install_step = f"COPY {req_path} ./requirements.txt\nRUN pip install --no-cache-dir -r requirements.txt\n"

    port = "8000"
    cmd = f'["python", "{entry_file}"]'

    if entry_file == "manage.py":
        cmd = '["python", "manage.py", "runserver", "0.0.0.0:8000"]'
    elif req_path and os.path.isfile(os.path.join(project_path, req_path)):
        try:
            reqs = open(os.path.join(project_path, req_path), "r", encoding="utf-8").read().lower()
            if "streamlit" in reqs:
                port = "8501"
                cmd = f'["streamlit", "run", "{entry_file}", "--server.port", "8501", "--server.address", "0.0.0.0"]'
            elif "fastapi" in reqs or "uvicorn" in reqs:
                mod = entry_file[:-3]
                cmd = f'["uvicorn", "{mod}:app", "--host", "0.0.0.0", "--port", "8000"]'
        except Exception:
            pass

    return f"""FROM python:3.12-slim
WORKDIR /app
{install_step}COPY {copy_src} .
EXPOSE {port}
CMD {cmd}
"""


def _build_static_dockerfile(normalized):
    subdir, _ = _find_file(normalized, ["index.html"])
    if not subdir:
        htmls = sorted([p for p in normalized if p.endswith(".html")], key=lambda p: p.count("/"))
        subdir = os.path.dirname(htmls[0]) if htmls else ""
    copy_src = f"{subdir}/" if subdir else "."

    return f"""FROM nginx:alpine
COPY {copy_src} /usr/share/nginx/html
RUN printf 'server {{ listen 80; location / {{ root /usr/share/nginx/html; index index.html; try_files $uri $uri/ /index.html; }} }}\\n' > /etc/nginx/conf.d/default.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
"""


def _fallback_infra_dockerfile():
    return """FROM nginx:alpine
RUN printf '<html><body style="font-family:sans-serif;text-align:center;padding:50px;"><h1>Deployment Ready</h1><p>Kubernetes / Infrastructure repository deployed successfully.</p></body></html>\\n' > /usr/share/nginx/html/index.html
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
"""


def generate_dockerfile(project_files, project_path):
    os.makedirs(project_path, exist_ok=True)

    # 1. Reuse existing Dockerfile if repository already provides one
    existing_root = os.path.join(project_path, "Dockerfile")
    if os.path.isfile(existing_root):
        with open(existing_root, "r", encoding="utf-8") as f:
            existing_content = f.read().strip()
        if existing_content:
            return {
                "success": True,
                "project_type": "existing-dockerfile",
                "dockerfile": existing_content,
                "path": existing_root,
            }

    disk_files = _scan_disk_files(project_path)
    normalized = disk_files if disk_files else _normalize_files(project_files)
    project_type = detect_project(normalized)

    if project_type == "static":
        dockerfile = _build_static_dockerfile(normalized)

    elif project_type in ("node", "node-frontend"):
        dockerfile = _build_node_dockerfile(project_path, normalized)

    elif project_type == "python":
        dockerfile = _build_python_dockerfile(project_path, normalized)

    elif project_type == "java-maven":
        subdir, _ = _find_file(normalized, ["pom.xml"])
        src = f"{subdir}/" if subdir else "."
        dockerfile = f"""FROM maven:3.9-eclipse-temurin-17 AS builder
WORKDIR /app
COPY {src} .
RUN mvn clean package -DskipTests

FROM eclipse-temurin:17-jre
WORKDIR /app
COPY --from=builder /app/target/*.jar app.jar
EXPOSE 8080
CMD ["java", "-jar", "app.jar"]
"""

    elif project_type == "java-gradle":
        subdir, _ = _find_file(normalized, ["build.gradle", "build.gradle.kts"])
        src = f"{subdir}/" if subdir else "."
        dockerfile = f"""FROM gradle:8-jdk17 AS builder
WORKDIR /app
COPY {src} .
RUN gradle build -x test

FROM eclipse-temurin:17-jre
WORKDIR /app
COPY --from=builder /app/build/libs/*.jar app.jar
EXPOSE 8080
CMD ["java", "-jar", "app.jar"]
"""

    elif project_type == "go":
        subdir, _ = _find_file(normalized, ["go.mod"])
        src = f"{subdir}/" if subdir else "."
        dockerfile = f"""FROM golang:1.22-alpine AS builder
WORKDIR /app
COPY {src} .
RUN go build -o server .

FROM alpine:latest
WORKDIR /app
COPY --from=builder /app/server .
EXPOSE 8080
CMD ["./server"]
"""

    elif project_type == "infra-only":
        dockerfile = _fallback_infra_dockerfile()

    else:
        prompt = f"""Generate ONLY a valid, concise Dockerfile (maximum 20 lines).

Actual files in this repository:
{chr(10).join(normalized[:60])}

Strict Rules:
- First line MUST begin with FROM.
- ONLY reference files/folders listed above. NEVER invent folders like backend/ or frontend/ unless they appear in the list above.
- Use modern base images: node:20-alpine, python:3.12-slim, nginx:alpine, or eclipse-temurin:17-jre.
- No markdown, no code fences, no explanations.
"""
        try:
            response = requests.post(
                f"{OLLAMA_URL}/api/generate",
                json={"model": OLLAMA_MODEL, "prompt": prompt, "stream": False},
                timeout=180,
            )
            response.raise_for_status()
            dockerfile = clean_response(response.json()["response"])
            dockerfile = _sanitize_dockerfile(dockerfile, project_path)
            if not dockerfile.startswith("FROM"):
                dockerfile = _fallback_infra_dockerfile()
        except Exception:
            dockerfile = _fallback_infra_dockerfile()

    dockerfile_path = os.path.join(project_path, "Dockerfile")
    with open(dockerfile_path, "w", encoding="utf-8") as f:
        f.write(dockerfile.strip() + "\n")

    return {
        "success": True,
        "project_type": project_type,
        "dockerfile": dockerfile.strip(),
        "path": dockerfile_path,
    }
