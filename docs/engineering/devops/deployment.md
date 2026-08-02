# Deployment Notes

## Environments

- local
- development
- staging
- production

## Deployment model

Start with Dockerized services:

- web
- api
- postgres
- redis/queue
- worker
- object storage adapter

## Secrets

Use environment variables or managed secret storage. Never commit secrets.

## Backups

- Daily database backup
- Document storage backup
- Restore test monthly
- Audit log retention defined by policy

## Monitoring

- API uptime
- Job queue depth
- AI failures
- OCR failures
- Deadline reminder delivery
- Authentication failures
