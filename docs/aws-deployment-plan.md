# AWS deployment plan and operating cost

Status: plan only. Nothing here has been created in AWS. Prices are on-demand list prices for **eu-central-1 (Frankfurt)** as known in 2026, not queried live; confirm them in the [AWS Pricing Calculator](https://calculator.aws/) before committing. Months are 730 hours.

## 1. What has to run

Taken from `docker-compose.production.yml`, `Makefile`, `etc/nginx/`, and `etc/crontab`:

| Process | Today | Notes for AWS |
| --- | --- | --- |
| Web (`club_app`) | Gunicorn, 2 workers x 2 threads, `:8814` | Runs migrations on start, copies `frontend/static` to the host for Nginx |
| Queue (`queue`) | `qcluster`, 2 workers | Needs Redis; must share `gdpr/downloads` with Nginx |
| Club bot, helpdeskbot | Webhooks on `:8816`, `:8817` | Exactly one instance each |
| Cron | Supercronic running `etc/crontab` | Exactly one instance; binary is amd64-only |
| Redis | Compose container | Cache and queue broker; losing it only drops queued jobs |
| PostgreSQL 16 | On the host, behind pgbouncer `:6432` | Only extension used is `uuid-ossp` (RDS supports it) |
| Nginx | On the host | TLS, `/static/`, `/downloads/`, bot webhook proxying, rate limit |
| Image service (pepic) | Separate service at `i.vas3k.club` | Not in this repo; stores uploads; needs its own container and disk |
| OG image generator | `scr.reliableengineer.club` | Not in this repo; optional for a fork |

Estimated memory for the app containers is about 3 GB (Gunicorn about 500 MB, qcluster about 750 MB, two bots about 450 MB, cron jobs up to 300 MB, Redis, Nginx, pepic, OS). That rules out 4 GB instances once Postgres or pepic share the box.

## 2. Recommended architecture

Keep the current model, because AGENTS.md requires the existing GitHub Actions → Docker image → Docker Compose over SSH deployment: **one EC2 host running `docker-compose.production.yml` plus Nginx, with PostgreSQL moved to RDS.**

```text
Route 53 ─► Elastic IP ─► EC2 t3.large (public subnet, AZ a)
                           ├ Nginx + Let's Encrypt (static, downloads, webhooks, proxy)
                           ├ Compose: web, queue, bot, helpdeskbot, cron, redis, pepic
                           └ EBS gp3 (Docker, images, gdpr/downloads), daily DLM snapshots
                                │ 5432, security group to security group
                           RDS PostgreSQL 16 db.t4g.small (private subnets, same AZ)
Optional: CloudFront in front of the image domain only
SES (eu-central-1, already the default EMAIL_HOST) · S3 bucket for weekly pg_dump copies
```

Choices and why:

- **Region eu-central-1.** `EMAIL_HOST` already defaults to SES in Frankfurt and the audience is in Europe. eu-north-1 (Stockholm) is roughly 10% cheaper if latency allows.
- **x86 instances (t3), not Graviton.** The Dockerfile downloads an amd64 Supercronic binary and `deploy.yml` builds a single-arch image. Graviton (t4g) saves about 20% on EC2 but needs a multi-arch build first.
- **RDS instead of Postgres on the host** gives automated backups, point-in-time recovery, and patching for about $30/month. Put RDS in the same AZ as EC2 to avoid cross-AZ transfer charges.
- **No NAT Gateway** (would add about $38/month plus $0.052/GB). EC2 sits in a public subnet; RDS needs no internet access.
- **No ALB, ECS, or ElastiCache yet.** The bots, cron, and queue must be single instances, Nginx serves files from local disk, and the deploy is Compose over SSH. Load balancing would require code and deployment changes the project rules rule out.
- **Secrets stay in GitHub Actions secrets** and are written to `.env` on the host by `deploy.yml`, so Secrets Manager is not needed.

## 3. Repository changes needed before any AWS work

These block a fork deployment regardless of provider:

1. `docker-compose.production.yml` pins `image: ghcr.io/vas3k/club:${GITHUB_SHA}` while `deploy.yml` builds `ghcr.io/<owner>/club`. As is, the fork's server would pull upstream's image.
2. `deploy.yml` copies files to `/home/vas3k/reliableengineer.club`; the host layout must match or the path must change.
3. `club/settings.py` hardcodes `MEDIA_UPLOAD_URL` to `i.vas3k.club` and ignores the `MEDIA_UPLOAD_URL` variable that Compose and `deploy.yml` already pass. It also hardcodes `DEFAULT_AVATAR`, `OG_IMAGE_*`, the guide URLs, and the crew Telegram chat IDs.
4. `JWT_PUBLIC_KEY` is hardcoded in `club/settings.py`; it must match the fork's `JWT_PRIVATE_KEY` secret or OpenID tokens will not verify.
5. Compose sets `POSTGRES_HOST=host.docker.internal` and `POSTGRES_PORT=6432` (host pgbouncer). For RDS, either point them at the RDS endpoint on 5432 (recommended; about 15 connections, well under the limit) or run pgbouncer on the host in front of RDS.
6. `etc/nginx/*.conf` use vas3k domains and certificate paths.

Per AGENTS.md, any new environment variable must be wired through `club/.env.example`, the Compose environments (including the queue's), and `deploy.yml` secrets in the same change.

## 4. Rollout steps

1. **Account guardrails:** MFA on root, an IAM Identity Center admin user, AWS Budgets alerts at 80% and 100% of the expected monthly cost (the first two budgets are free), Cost Explorer on.
2. **Network:** a VPC with two public and two private subnets across two AZs (RDS subnet groups need two). Security groups: web allows 80/443 from anywhere and 22 for the GitHub Actions deploy (key-only SSH as in `deploy.yml`; GitHub runner IPs are too broad to pin); database allows 5432 only from the web security group.
3. **RDS:** PostgreSQL 16, gp3 storage with autoscaling cap, encryption, 7-day automated backups, deletion protection, Single-AZ in the EC2 AZ.
4. **EC2:** Ubuntu 24.04 or Amazon Linux 2023, encrypted gp3 root volume, Docker with the Compose plugin, Nginx, certbot, an Elastic IP, and an instance profile that can write the backup bucket and use SSM Session Manager for break-glass access. Set CPU credits to `standard` or alarm on surplus credits (see section 6). Add a Data Lifecycle Manager policy for daily snapshots kept 7 days.
5. **Supporting services:** Route 53 hosted zone; SES domain identity with DKIM, a production-access request (new accounts start in the sandbox), and SMTP credentials for `EMAIL_HOST_USER`/`EMAIL_HOST_PASSWORD`; an S3 bucket with a lifecycle rule for weekly `pg_dump` copies; optionally CloudFront for the image domain.
6. **GitHub:** set `PRODUCTION_SSH_HOST`, `PRODUCTION_SSH_USERNAME`, `PRODUCTION_SSH_KEY`, `PRODUCTION_SSH_KNOWN_HOSTS`, `POSTGRES_PASSWORD`, `EMAIL_HOST_*`, and the rest of the secrets `deploy.yml` maps.
7. **Cutover:** lower DNS TTLs a day ahead; put the old site in maintenance; `pg_dump -Fc` and `pg_restore` into RDS; rsync uploaded images and `gdpr/downloads`; deploy; switch DNS; let the bots re-register their webhooks on start; verify login, posting, payments webhooks, email, and cron logs; keep the old host read-only for a week.

## 5. Monthly cost

Workload assumptions are mine, since traffic data is not in the repo. Email volume comes from the daily and weekly digests in `etc/crontab`.

### Tier A: small club, cheapest (up to about 2,000 members, Postgres on the EC2 host)

| Item | Assumption | USD/month |
| --- | --- | ---: |
| EC2 t3.large | $0.096/h | 70.08 |
| EBS gp3 | 120 GB x $0.0952 | 11.42 |
| EBS snapshots | about 80 GB stored x $0.054 | 4.32 |
| Public IPv4 (Elastic IP) | $0.005/h | 3.65 |
| Data transfer out | 250 GB, first 100 GB free, $0.09/GB | 13.50 |
| S3 backup copies | 30 GB x $0.0245 | 0.74 |
| Route 53 | 1 zone + 1M queries | 0.90 |
| SES | 20,000 emails x $0.10/1,000 | 2.00 |
| **Total on-demand** | | **106.61** |
| With a 1-year no-upfront Savings Plan on EC2 (about 30% off) | | about 85.60 |

### Tier B: recommended (same traffic, Postgres on RDS)

| Item | Assumption | USD/month |
| --- | --- | ---: |
| EC2 t3.large | $0.096/h | 70.08 |
| EBS gp3 | 80 GB x $0.0952 | 7.62 |
| EBS snapshots | about 50 GB stored | 2.70 |
| RDS PostgreSQL db.t4g.small, Single-AZ | $0.037/h | 27.01 |
| RDS gp3 storage | 40 GB x $0.137 | 5.48 |
| RDS backups | 7 days, within the free allowance equal to storage size | 0.00 |
| Public IPv4 | $0.005/h | 3.65 |
| Data transfer out | 250 GB, first 100 GB free | 13.50 |
| S3, Route 53, SES | as tier A | 3.64 |
| **Total on-demand** | | **133.68** |
| With 1-year no-upfront Savings Plan (EC2) and reserved instance (RDS), about 30% off both | | about 104.60 |

### Tier C: reliableengineer.club scale (about 15,000 members, about 2 TB egress)

| Item | Assumption | USD/month |
| --- | --- | ---: |
| EC2 t3.xlarge (more Gunicorn workers) | $0.192/h | 140.16 |
| EBS gp3 | 400 GB (image uploads) | 38.08 |
| EBS snapshots | about 300 GB stored | 16.20 |
| RDS PostgreSQL db.t4g.large, Single-AZ | $0.148/h | 108.04 |
| RDS gp3 storage | 100 GB | 13.70 |
| Public IPv4 | | 3.65 |
| Data transfer out, site | 600 GB, 500 GB billable | 45.00 |
| CloudFront for images | 1.4 TB, first 1 TB free, $0.085/GB | 34.00 |
| CloudFront requests | 40M HTTPS, first 10M free, $0.012/10,000 | 36.00 |
| S3 backup copies | 100 GB | 2.45 |
| Route 53 | 1 zone + 2M queries | 1.30 |
| SES | 120,000 emails | 12.00 |
| CloudWatch Logs | 10 GB ingested x $0.63 | 6.30 |
| **Total on-demand** | | **456.88** |
| With 1-year commitments on EC2 and RDS (about 30% off) | | about 382.40 |

### Sensitivities

- Each extra 100 GB of egress from EC2: +$9. Each extra 100 GB of image storage: about +$9.50 for EBS and +$5.40 for snapshots.
- RDS Multi-AZ doubles the RDS instance and storage lines (+$32.50 in tier B, +$121.70 in tier C).
- A future HA setup (ALB about $26, a second EC2, ElastiCache, S3 or EFS for shared files) adds roughly $120 to $250 per month on top of tier B and needs application changes first.
- New AWS accounts may receive Free Tier credits that cover the first months; they are not included above.

Not included: OpenAI, Sentry, Stripe and YooKassa fees, domains, and GitHub (Actions and GHCR are free for public repositories).

## 6. Cost traps to watch

- **t3 unlimited mode** bills surplus CPU at $0.05 per vCPU-hour when average use exceeds the baseline (30% per vCPU on t3.large). Weekly `rebuild_search_index` and digest jobs are short spikes, but sustained load would show up here; RDS t4g instances behave the same way.
- **Public IPv4 addresses** are billed even when attached; avoid extra ones.
- **NAT Gateways, cross-AZ traffic, and CloudWatch detailed monitoring** are easy to add by accident; this plan uses none of them.
- **EBS snapshots and S3 backups** grow quietly; keep the DLM retention and S3 lifecycle rules.
