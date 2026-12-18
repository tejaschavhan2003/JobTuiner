"""Skill / keyword lexicon used for keyword-coverage scoring and rewrite validation."""
from __future__ import annotations

import re
from functools import lru_cache

# canonical skill -> list of synonyms (literal terms; special regex only for "go")
SKILLS: dict[str, list[str]] = {
    # CI/CD & automation
    "ci/cd": ["ci/cd", "ci cd", "cicd", "continuous integration", "continuous delivery", "continuous deployment"],
    "jenkins": ["jenkins"],
    "github actions": ["github actions"],
    "gitlab ci": ["gitlab ci", "gitlab-ci"],
    "circleci": ["circleci", "circle ci"],
    "argocd": ["argocd", "argo cd"],
    "azure devops": ["azure devops", "azure pipelines"],
    "git": ["git", "github", "gitlab"],
    "ansible": ["ansible"],
    "terraform": ["terraform"],
    "pulumi": ["pulumi"],
    "cloudformation": ["cloudformation"],
    "packer": ["packer"],
    "automation": ["automation", "automate", "automated"],
    "scripting": ["scripting", "scripts"],
    "release engineering": ["release engineering", "release engineer", "build and release", "build-push-deploy"],
    # Containers / orchestration
    "docker": ["docker", "dockerfile"],
    "docker compose": ["docker compose", "docker-compose", "compose files", "compose file"],
    "docker swarm": ["docker swarm", "swarm mode", "swarm"],
    "kubernetes": ["kubernetes", "k8s", "eks", "aks", "gke"],
    "helm": ["helm"],
    "podman": ["podman"],
    "openshift": ["openshift"],
    "multi-stage builds": ["multi-stage build", "multi-stage builds", "multistage build"],
    "container registry": ["container registry", "private registry", "image registry", "docker registry"],
    # OS / infra
    "linux": ["linux", "ubuntu", "debian", "rhel", "red hat", "centos", "unix"],
    "linux administration": ["linux administration", "system administration", "sysadmin", "systems administrator", "system administrator", "server administration"],
    "systemd": ["systemd"],
    "bash": ["bash", "shell scripting", "shell script", "shell"],
    "nginx": ["nginx"],
    "caddy": ["caddy"],
    "haproxy": ["haproxy"],
    "traefik": ["traefik"],
    "wireguard": ["wireguard"],
    "vpn": ["vpn", "mesh vpn", "overlay network", "overlay networks"],
    "networking": ["networking", "tcp/ip", "dns", "load balancing", "reverse proxy", "proxy", "subnet", "firewall", "ufw", "iptables", "ssh"],
    "cloudflare": ["cloudflare"],
    "vps": ["vps", "vpses"],
    "gpu": ["gpu", "gpus", "cuda"],
    "virtualization": ["virtualization", "virtualisation", "vmware", "proxmox", "kvm", "qemu", "hyper-v"],
    # Cloud & storage
    "aws": ["aws", "amazon web services"],
    "ec2": ["ec2"],
    "s3": ["s3"],
    "rds": ["rds"],
    "gcp": ["gcp", "google cloud"],
    "azure": ["azure", "microsoft azure"],
    "minio": ["minio"],
    "cloud": ["cloud", "cloud infrastructure"],
    # Data
    "postgresql": ["postgresql", "postgres", "psql"],
    "mysql": ["mysql", "mariadb"],
    "mongodb": ["mongodb", "mongo"],
    "redis": ["redis"],
    "sqlite": ["sqlite"],
    "timescaledb": ["timescaledb", "timescale"],
    "prisma": ["prisma"],
    "sql": ["sql"],
    "nosql": ["nosql"],
    "kafka": ["kafka"],
    "rabbitmq": ["rabbitmq"],
    "elasticsearch": ["elasticsearch", "opensearch", "elk", "elk stack"],
    "oracle": ["oracle"],
    "sql server": ["sql server", "mssql"],
    "database": ["database", "databases", "database design"],
    "migration": ["migration", "migrations", "migrating"],
    # Observability
    "prometheus": ["prometheus"],
    "grafana": ["grafana"],
    "datadog": ["datadog"],
    "sentry": ["sentry"],
    "observability": ["observability", "monitoring", "alerting", "opentelemetry", "new relic", "loki"],
    "incident response": ["incident response", "on-call", "on call"],
    # Backup / resilience
    "backup": ["backup", "backups", "backup and recovery", "disaster recovery", "restore testing", "point-in-time recovery", "pitr", "wal", "replication", "high availability", "retention"],
    "zero downtime": ["zero downtime", "zero-downtime"],
    # Languages / frameworks
    "typescript": ["typescript"],
    "javascript": ["javascript"],
    "node.js": ["node.js", "nodejs", "node js", "node"],
    "python": ["python"],
    "go": ["go"],
    "java": ["java"],
    "c++": ["c++"],
    "c#": ["c#"],
    ".net": [".net", "dotnet", "asp.net"],
    "rust": ["rust"],
    "php": ["php"],
    "react": ["react", "react.js", "reactjs"],
    "next.js": ["next.js", "nextjs", "next js"],
    "express": ["express", "express.js", "expressjs"],
    "fastapi": ["fastapi"],
    "django": ["django"],
    "flask": ["flask"],
    "rest api": ["rest api", "rest apis", "restful"],
    "graphql": ["graphql"],
    "grpc": ["grpc"],
    "microservices": ["microservices", "microservice"],
    "api": ["api", "apis"],
    "wails": ["wails"],
    "tailwind": ["tailwind", "tailwind css", "tailwindcss"],
    "websocket": ["websocket", "websockets"],
    # Practices / roles
    "devops": ["devops", "dev ops"],
    "sre": ["sre", "site reliability"],
    "platform engineering": ["platform engineering", "platform engineer", "platform engineering team"],
    "infrastructure as code": ["infrastructure as code", "iac", "gitops"],
    "deployment": ["deployment", "deployments", "deploy"],
    "software engineer": ["software engineer", "software developer", "software engineering", "software development", "full stack", "fullstack", "full-stack", "backend", "back end", "back-end", "frontend", "front end", "front-end", "web developer", "sde", "swe"],
    "testing": ["testing", "unit testing", "integration testing", "test suite", "automated tests", "pytest"],
    "agile": ["agile", "scrum", "kanban"],
    "code review": ["code review", "code reviews"],
    "security": ["security", "hardening", "vulnerability", "penetration testing", "owasp", "iam", "rbac", "authentication", "authorization", "secrets"],
    "troubleshooting": ["troubleshooting", "debugging", "root cause"],
    "distributed systems": ["distributed systems", "distributed system"],
    "monorepo": ["monorepo", "turborepo"],
    "erp": ["erp"],
    "payments": ["payments", "payment gateway", "payment integration", "razorpay", "stripe"],
    "licensing": ["licensing", "license management"],
    "invoice": ["invoice", "invoicing"],
    # Domain
    "dicom": ["dicom"],
    "pacs": ["pacs"],
    "orthanc": ["orthanc"],
    "ohif": ["ohif"],
    "opc ua": ["opc ua", "opc-ua", "opcua"],
    "opc da": ["opc da", "opc-da", "opcda"],
    "healthcare": ["healthcare", "hospitals", "medical imaging", "clinical"],
    "manufacturing": ["manufacturing"],
    "maritime": ["maritime", "fleet management"],
    "blockchain": ["blockchain", "hyperledger", "ipfs"],
    "e-commerce": ["e-commerce", "ecommerce", "marketplace"],
}


def _term_pattern(term: str) -> str:
    term = term.lower().strip()
    if term == "go":
        return (
            r"(?<![a-z0-9])(?:golang(?![a-z0-9])|go(?=\s*(?:[,;/&|)]|\s+"
            r"(?:language|developer|engineer|backend|services?|programming))))"
        )
    body = r"\s+".join(re.escape(p) for p in term.split())
    return r"(?<![a-z0-9])" + body + r"(?![a-z0-9])"


_COMPILED: list[tuple[str, list[re.Pattern]]] = [
    (canon, [re.compile(_term_pattern(t), re.IGNORECASE) for t in terms])
    for canon, terms in SKILLS.items()
]


@lru_cache(maxsize=2048)
def _extract_cached(text: str) -> frozenset[str]:
    found: set[str] = set()
    lower = text.lower()
    for canon, patterns in _COMPILED:
        if canon in found:
            continue
        for pat in patterns:
            if pat.search(lower):
                found.add(canon)
                break
    return frozenset(found)


def extract_keywords(text: str | None) -> set[str]:
    if not text:
        return set()
    return set(_extract_cached(text[:60000]))


def all_canonical() -> list[str]:
    return list(SKILLS.keys())
