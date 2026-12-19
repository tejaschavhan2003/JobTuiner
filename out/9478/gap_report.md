# Gap report - Full-Stack Developer @ Fluence International, Inc.

- Job ID: 9478
- Source: remotive
- Location: Worldwide (remote=True)
- URL: https://remotive.com/remote-jobs/software-development/full-stack-developer-2091165
- Score: 87.9 / 100 (embed 1.0, keywords 0.842, title 0.5)
- Target family: swe
- Local LLM: not used; rewrites applied: 0, rejected: 0

## Keywords from the job description that ARE in your resume

api, automation, aws, cloud, docker, docker compose, git, healthcare, javascript, next.js, rds, react, s3, security, software engineer, typescript

## Keywords from the job description that are NOT in your resume (gaps)

datadog, observability, sentry

These gaps are reported only. They were NOT added to the resume. If you truly have one of
these skills, add a bullet for it to `resume/bullets.yaml` so future tailoring can use it.

## Provenance (every line on the resume traces to a bullet bank id)

- `miraki-opc-connectx` (Miraki Labs, verbatim): Contributed to OPC Connect X, a Windows desktop app built with Wails (Go backend, Next.js frontend, C# sidecar for OPC DA interop): license tiering, background polling service, structured logging, installer and auto-update, and the OPC UA/DA test suite.
- `miraki-cicd` (Miraki Labs, verbatim): Own CI/CD across 12+ product repositories: wrote and maintain the Jenkins pipelines that build and deploy Next.js, FastAPI, Express and Go services into Docker behind Nginx and Caddy on a shared internal network, with no host ports published. Added secret-file credential injection, Prisma migration stages, and granular post-deploy health checks (application, database reachability, proxy path) so a broken release fails the build instead of the site.
- `miraki-pacs-deploy` (Miraki Labs, verbatim): Deploy and maintain S-Health PACS, a medical imaging platform live at 10+ hospitals: Orthanc DICOM server and OHIF viewer behind Caddy, automated as a four-service Docker Swarm stack driven by Ansible roles from a Jenkins build-push-deploy pipeline, with the Caddy config validated in a throwaway container before it reaches a live host.
- `peakamp-aws` (Peakamp, verbatim): Deployed and configured the AWS VPS environment, wiring RDS for structured data and S3 for image hosting; built marketplace interfaces and APIs in Next.js and Node.js.
