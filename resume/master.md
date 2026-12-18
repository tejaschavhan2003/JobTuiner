# Tejas Chavhan

**DevOps Engineer · Full-Stack Developer**

+91 70586 00105 · ctejas44@gmail.com · github.com/tejaschavhan2003 · Navi Mumbai, India

---

Software engineer working mainly on infrastructure. I own the Jenkins CI/CD pipelines behind 12+ production applications at Miraki Labs and help run the self-hosted Docker Swarm estate they deploy onto, including the backup and recovery layer under a medical imaging platform used by 10+ hospitals. Roughly 70% infrastructure, 30% application code.

## Technical Skills

- **CI/CD** — Jenkins declarative pipelines, secret-file credentials, database migration stages, post-deploy health gates, image promotion (build / latest / stable), Ansible, Git
- **Containers** — Docker, Compose (dev / prod / CI / GPU profiles), multi-stage builds, Docker Swarm, overlay and external bridge networks, named volumes, private registry
- **Infrastructure** — Linux server administration (Ubuntu, bare-metal and VM), WireGuard mesh VPN, Nginx, Caddy, Cloudflare, UFW, systemd, PM2
- **Backup & DR** — rustic, PostgreSQL WAL archiving and point-in-time recovery, retention policy, restore testing
- **Cloud & Storage** — AWS (EC2, S3, RDS), self-hosted VPS estate, MinIO
- **Databases** — PostgreSQL, TimescaleDB, Prisma, MongoDB, Redis, SQLite
- **Languages** — TypeScript, JavaScript, Python, Go, SQL, Bash
- **Frameworks** — Next.js (App Router), React, Node.js / Express, FastAPI, Wails, Tailwind CSS
- **Domain** — DICOM / PACS (Orthanc, OHIF), OPC UA and OPC DA industrial protocols

## Experience

### Software Engineer — DevOps · Miraki Labs
*Apr 2026 – Present*

- **Own CI/CD across 12+ product repositories.** Wrote and maintain the Jenkins pipelines that build and deploy Next.js, FastAPI, Express and Go services into Docker behind Nginx and Caddy on a shared internal network, with no host ports published. Added secret-file credential injection, Prisma migration stages, and granular post-deploy health checks (application, database reachability, proxy path) so a broken release fails the build instead of the site.
- **Deploy and maintain S-Health PACS, a medical imaging platform live at 10+ hospitals** — Orthanc DICOM server and OHIF viewer behind Caddy. Migrated the Orthanc index from SQLite to PostgreSQL against a 216 GB image store, keeping the old service intact as a rollback path. Built the Ansible-driven Jenkins deployment for the test estate, with the Caddy config validated in a throwaway container before it can reach a live host.
- **Built the backup and recovery layer for the estate:** rustic repositories on a dedicated 16 TB vault node covering container volumes, database dumps and compose files — restore-tested before use — plus PostgreSQL WAL streaming and point-in-time recovery. Separate repo passwords per source host so one compromised server cannot read another's backups.
- **Help operate a 7-node self-hosted estate** (bare metal, VMs and two GPU nodes) joined by a WireGuard mesh that carries peer Docker subnets, so containers reach each other directly across hosts, and a Docker Swarm overlay where moving a workload is a DNS alias swap rather than an IP change. Wrote the estate handover documentation — per-host inventory, network map and runbooks — and ran a read-only security and infrastructure audit covering external port exposure, SSH posture and firewall rules.
- **Hardened CI for mixed hosts:** pipelines fail fast when a GPU build targets a machine without a GPU, Nginx upstreams resolve by container name so a redeploy cannot leave the proxy pointing at a dead IP, and workspace cleaning no longer wipes stateful ledger data.
- **Application work (the other 30%):** live Razorpay checkout with server-verified pricing, an email-OTP licensing and invoice flow, signed installer distribution, self-hosted Umami funnel analytics, and biometric fingerprint attendance in an internal ERP. Contributed to **OPC Connect X**, a Wails desktop app (Go backend, Next.js frontend, C# sidecar for OPC DA interop) — license tiering, background polling service, structured logging, installer and auto-update, and the OPC UA/DA test suite.

### Full Stack Developer · Peakamp
*Oct 2025 – Dec 2025 · Remote*

- Managed the `marketplace.peakamp.in` ecosystem as a Turborepo monorepo, handling shared code and unified package management across applications.
- Deployed and configured the AWS VPS environment, wiring RDS for structured data and S3 for image hosting; built marketplace interfaces and APIs in Next.js and Node.js.

## Selected Project Work

- **LegacyChain** — deployed a Hyperledger Fabric and IPFS backed record archive to its own VPS: edge network, Nginx upstream resolution, and CI that survives redeploys without destroying the Fabric ledger crypto material.
- **Catalyst · HELIX** — containerised and shipped a manufacturing-intelligence platform (3D digital twin, predictive-maintenance ML, local Ollama assistant), with the pipeline gated on simulator and service health checks.
- **ESS** — moved an HR platform's CI from host scripts to a fully dockerised Jenkins pipeline, recovered six tables of Prisma schema drift with catch-up migrations, and added the database health probe the pipeline verifies before calling a deploy successful.

## Education & Certifications

- **B.E. Information Technology** — MGM College of Engineering, Navi Mumbai · CGPA 7.77 · 2020 – 2024
- **Higher Secondary (12th)** — Vidya Bharati Mahavidyalaya, Amravati · 82% · 2019 – 2021
- **Certifications** — XPMC Malware Analysis · Optimization of Coding, Campus Credentials (2025)
