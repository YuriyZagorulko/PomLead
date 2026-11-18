import json
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import EmailStatus, INTEGRATION_LABELS, IntegrationKind
from app.core.secrets import decrypt_secrets, encrypt_secrets, mask_secret
from app.models import Company, Contact, DiscoveryJob, IntegrationSetting
from app.schemas.crm import DashboardStats
from app.schemas.settings import IntegrationConfigUpdate, IntegrationPublic, IntegrationTestResult

INTEGRATION_SECRET_FIELDS: dict[IntegrationKind, list[str]] = {
    IntegrationKind.OPENAI: ["api_key"],
    IntegrationKind.SEARCH_API: ["api_key"],
    IntegrationKind.HUNTER: ["api_key"],
    IntegrationKind.APOLLO: ["api_key"],
    IntegrationKind.SNOV: ["client_id", "client_secret"],
    IntegrationKind.PROSPEO: ["api_key"],
    IntegrationKind.EMAIL_VERIFICATION: ["api_key"],
    IntegrationKind.EMAIL_SENDING: ["password", "smtp_password"],
}


async def ensure_integration_rows(session: AsyncSession) -> None:
    for kind in IntegrationKind:
        result = await session.execute(select(IntegrationSetting).where(IntegrationSetting.kind == kind.value))
        if not result.scalar_one_or_none():
            session.add(IntegrationSetting(kind=kind.value, enabled=False))


async def get_dashboard_stats(session: AsyncSession) -> DashboardStats:
    total_companies = (await session.execute(select(func.count(Company.id)))).scalar_one()
    total_contacts = (await session.execute(select(func.count(Contact.id)))).scalar_one()
    total_emails = (
        await session.execute(select(func.count(Contact.id)).where(Contact.email.isnot(None), Contact.email != ""))
    ).scalar_one()
    verified_emails = (
        await session.execute(
            select(func.count(Contact.id)).where(Contact.email_status == EmailStatus.VERIFIED.value)
        )
    ).scalar_one()

    by_country = (
        await session.execute(
            select(Company.country, func.count(Company.id))
            .where(Company.country.isnot(None), Company.country != "")
            .group_by(Company.country)
            .order_by(func.count(Company.id).desc())
            .limit(10)
        )
    ).all()
    by_industry = (
        await session.execute(
            select(Company.industry, func.count(Company.id))
            .where(Company.industry.isnot(None), Company.industry != "")
            .group_by(Company.industry)
            .order_by(func.count(Company.id).desc())
            .limit(10)
        )
    ).all()
    by_status = (await session.execute(select(Company.lead_status, func.count(Company.id)).group_by(Company.lead_status))).all()

    jobs = (
        await session.execute(select(DiscoveryJob).order_by(DiscoveryJob.created_at.desc()).limit(5))
    ).scalars().all()

    return DashboardStats(
        total_companies=total_companies,
        total_contacts=total_contacts,
        total_emails=total_emails,
        verified_emails=verified_emails,
        leads_by_country=[{"country": c or "Unknown", "count": n} for c, n in by_country],
        leads_by_industry=[{"industry": i or "Unknown", "count": n} for i, n in by_industry],
        leads_by_status=[{"status": s, "count": n} for s, n in by_status],
        recent_discovery_jobs=[
            {
                "id": j.id,
                "name": j.name,
                "status": j.status,
                "companies_found": j.customers_found,
                "customers_found": j.customers_found,
                "progress_percent": j.progress_percent,
                "error_message": j.error_message,
            }
            for j in jobs
        ],
        campaign_stats={"status": "not_implemented", "total_campaigns": 0, "emails_sent": 0},
    )


def _integration_to_public(row: IntegrationSetting) -> IntegrationPublic:
    kind = IntegrationKind(row.kind)
    config = json.loads(row.config_json) if row.config_json else {}
    secrets = decrypt_secrets(row.encrypted_secrets)
    secret_fields = INTEGRATION_SECRET_FIELDS.get(kind, ["api_key"])
    masked = {f: mask_secret(secrets.get(f)) for f in secret_fields}
    capabilities = config.get("last_capabilities") if isinstance(config.get("last_capabilities"), dict) else None
    return IntegrationPublic(
        kind=kind,
        label=INTEGRATION_LABELS[kind],
        enabled=row.enabled,
        config=config,
        secret_fields=secret_fields,
        masked_secrets=masked,
        has_secrets=any(secrets.get(f) for f in secret_fields),
        last_test_status=row.last_test_status,
        last_test_message=row.last_test_message,
        last_tested_at=row.last_tested_at,
        provider_capabilities=capabilities,
        usage_hint=config.get("last_usage") if kind in (IntegrationKind.APOLLO, IntegrationKind.PROSPEO, IntegrationKind.HUNTER, IntegrationKind.SNOV) else None,
    )


async def list_integrations(session: AsyncSession) -> list[IntegrationPublic]:
    await ensure_integration_rows(session)
    result = await session.execute(select(IntegrationSetting).order_by(IntegrationSetting.kind))
    return [_integration_to_public(r) for r in result.scalars().all()]


async def update_integration(
    session: AsyncSession, kind: IntegrationKind, data: IntegrationConfigUpdate
) -> IntegrationPublic:
    await ensure_integration_rows(session)
    result = await session.execute(select(IntegrationSetting).where(IntegrationSetting.kind == kind.value))
    row = result.scalar_one()
    if data.enabled is not None:
        row.enabled = data.enabled
    if data.config:
        existing = json.loads(row.config_json) if row.config_json else {}
        existing.update(data.config)
        row.config_json = json.dumps(existing)
    if data.secrets:
        current = decrypt_secrets(row.encrypted_secrets)
        for k, v in data.secrets.items():
            if v:
                current[k] = v
        row.encrypted_secrets = encrypt_secrets(current)
        if kind == IntegrationKind.SEARCH_API and any(current.get(f) for f in INTEGRATION_SECRET_FIELDS[kind]):
            row.enabled = True
    await session.flush()
    return _integration_to_public(row)


async def test_integration(session: AsyncSession, kind: IntegrationKind) -> IntegrationTestResult:
    await ensure_integration_rows(session)
    result = await session.execute(select(IntegrationSetting).where(IntegrationSetting.kind == kind.value))
    row = result.scalar_one()
    secrets = decrypt_secrets(row.encrypted_secrets)
    secret_fields = INTEGRATION_SECRET_FIELDS.get(kind, ["api_key"])

    if not row.enabled:
        msg = "Integration is disabled. Enable it after configuring credentials."
        row.last_test_status = "skipped"
        row.last_test_message = msg
        row.last_tested_at = datetime.now(timezone.utc)
        return IntegrationTestResult(ok=False, message=msg)

    if not any(secrets.get(f) for f in secret_fields):
        msg = "No credentials configured. Add API keys in Settings (stored encrypted on the server)."
        row.last_test_status = "not_configured"
        row.last_test_message = msg
        row.last_tested_at = datetime.now(timezone.utc)
        return IntegrationTestResult(ok=False, message=msg)

    if kind == IntegrationKind.HUNTER:
        from app.database_sync import SessionLocal
        from app.email_enrichment.factory import get_hunter_provider

        sync = SessionLocal()
        try:
            provider = get_hunter_provider(sync)
            ok, msg = provider.test_connection()
            if ok:
                from app.people_search.providers.hunter import HunterEmailProvider

                hp = HunterEmailProvider.from_backend(provider)
                health = hp.health_check()
                cfg = json.loads(row.config_json) if row.config_json else {}
                cfg["last_capabilities"] = health.data.get("capabilities") if health.ok and health.data else {}
                row.config_json = json.dumps(cfg)
        except Exception as exc:
            ok, msg = False, str(exc)
        finally:
            sync.close()
        row.last_test_status = "ok" if ok else "error"
        row.last_test_message = msg
        row.last_tested_at = datetime.now(timezone.utc)
        return IntegrationTestResult(ok=ok, message=msg)

    if kind in (IntegrationKind.APOLLO, IntegrationKind.PROSPEO, IntegrationKind.SNOV):
        from app.database_sync import SessionLocal
        from app.people_search.factory import get_people_provider

        pid = kind.value
        sync = SessionLocal()
        try:
            provider = get_people_provider(sync, pid)
            if not provider:
                ok, msg = False, f"{INTEGRATION_LABELS[kind]} is disabled or missing credentials."
            else:
                health = provider.health_check()
                ok, msg = health.ok, health.message or ("OK" if health.ok else "Health check failed")
                if health.ok and health.data:
                    cfg = json.loads(row.config_json) if row.config_json else {}
                    cfg["last_capabilities"] = health.data.get("capabilities") or provider.capability_map()
                    if health.data.get("account"):
                        cfg["last_usage"] = health.data.get("account")
                    row.config_json = json.dumps(cfg)
                    msg = msg or f"{INTEGRATION_LABELS[kind]} connection verified."
        except Exception as exc:
            ok, msg = False, str(exc)
        finally:
            sync.close()
        row.last_test_status = "ok" if ok else "error"
        row.last_test_message = msg
        row.last_tested_at = datetime.now(timezone.utc)
        return IntegrationTestResult(ok=ok, message=msg)

    if kind == IntegrationKind.SEARCH_API:
        from app.database_sync import SessionLocal
        from app.discovery.search.factory import get_web_search_provider

        sync = SessionLocal()
        try:
            provider = get_web_search_provider(sync)
            ok, msg = provider.test_connection()
        except Exception as exc:
            ok, msg = False, str(exc)
        finally:
            sync.close()
        row.last_test_status = "ok" if ok else "error"
        row.last_test_message = msg
        row.last_tested_at = datetime.now(timezone.utc)
        return IntegrationTestResult(ok=ok, message=msg)

    msg = f"{INTEGRATION_LABELS[kind]} credentials are stored. Live connection test will run when the integration module is implemented."
    row.last_test_status = "mock_ok"
    row.last_test_message = msg
    row.last_tested_at = datetime.now(timezone.utc)
    return IntegrationTestResult(ok=True, message=msg)
