# Automated Operations Pattern

## Overview

In a B2C application, you'll need to handle automated processes that either:
1. Act on behalf of a specific user (user-scoped background jobs)
2. Operate at the system level without user context (global tasks)

This document outlines patterns for handling these scenarios.

---

## User-Scoped Background Jobs

Background jobs that process data for a specific user should use the user's ID as the acting user.

### Example: Processing User Uploads

```python
async def process_user_upload(user_id: UUID, file_path: str):
    """Background job that processes a user's uploaded file."""
    async with get_db_connection() as conn:
        # Process the file
        processed_data = await process_file(file_path)

        # Create records owned by the user
        await dbapi.create_user_document(
            conn,
            acting_user_id=user_id,  # User owns the result
            title=processed_data.title,
            content=processed_data.content
        )
```

### Example: Scheduled User Notifications

```python
async def send_daily_digest():
    """Send daily digest emails to all active users."""
    users = await get_active_users()

    for user in users:
        # Get user's data
        data = await dbapi.get_user_summary(
            conn,
            acting_user_id=user.id
        )

        # Send notification
        await send_email(user.email, data)
```

---

## System-Level Operations

Operations that aren't tied to any specific user should use functions marked with `RBAC: system_global`.

### Example: Database Cleanup

```sql
-- RBAC: system_global
CREATE OR REPLACE FUNCTION cleanup_expired_sessions()
RETURNS INTEGER
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
    deleted_count INTEGER;
BEGIN
    DELETE FROM sessions
    WHERE expires_at < NOW()
    RETURNING COUNT(*) INTO deleted_count;

    RETURN deleted_count;
END;
$$;
```

```python
# Background job
async def cleanup_task():
    """System-level cleanup task."""
    deleted = await dbapi.cleanup_expired_sessions(conn)
    logger.info(f"Cleaned up {deleted} expired sessions")
```

### Example: Analytics Aggregation

```sql
-- RBAC: system_global
CREATE OR REPLACE FUNCTION aggregate_daily_stats()
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
BEGIN
    INSERT INTO daily_stats (date, total_users, active_users)
    SELECT
        CURRENT_DATE,
        COUNT(*) as total_users,
        COUNT(*) FILTER (WHERE last_active_at > NOW() - INTERVAL '24 hours') as active_users
    FROM users;
END;
$$;
```

---

## Service Accounts (Optional)

For external integrations that need to act as a user, you can create dedicated service user accounts.

### Creating a Service Account

```python
from db_api import dbapi

# Create a service account for an integration
service_user = await dbapi.create_user(
    conn,
    clerk_id="service_stripe_webhook",  # Unique identifier
    email="service+stripe@yourdomain.com",
    name="Stripe Webhook Service"
)
```

### Using Service Accounts

```python
@router.post("/webhooks/stripe")
async def handle_stripe_webhook(
    payload: StripeWebhook,
    db: AsyncConnection = Depends(get_db_connection)
):
    """Process Stripe webhook."""

    # Find the user this payment belongs to
    user_id = payload.metadata.user_id

    # Record the payment using the user's ID
    await dbapi.create_payment_record(
        db,
        acting_user_id=user_id,  # Belongs to the user
        amount=payload.amount,
        status=payload.status
    )
```

---

## Testing Automated Operations

### Test User-Scoped Jobs

```python
async def test_background_job(user_factory, db_session_context):
    # Create a test user
    user = await user_factory.create()

    # Run background job
    await process_user_data(user_id=user.id)

    # Verify results
    results = await dbapi.list_user_documents(
        conn,
        acting_user_id=user.id
    )

    assert len(results) > 0
```

### Test System-Level Operations

```python
async def test_cleanup_task(db_session_context):
    # Create expired data
    await create_expired_sessions()

    # Run cleanup
    deleted = await dbapi.cleanup_expired_sessions(conn)

    assert deleted > 0
```

---

## Best Practices

### 1. **Use User Context When Possible**
Prefer user-scoped operations over system-level when the operation relates to a specific user.

```python
# ✅ Good - User-scoped
await process_user_subscription(user_id=user_id)

# ❌ Avoid - Loses user context
await process_subscription(subscription_id=sub_id)
```

### 2. **Audit System Operations**
Even system-level operations should be logged:

```sql
-- Add audit logging in system functions
INSERT INTO audit_log (action, details)
VALUES ('cleanup_expired_sessions', json_build_object('deleted', deleted_count));
```

### 3. **Use Descriptive Service Account Names**
If using service accounts, make them clearly identifiable:

```python
clerk_id="service_stripe_webhook"  # ✅ Clear purpose
clerk_id="service_bot_1"           # ❌ Unclear
```

### 4. **Handle Missing Users Gracefully**
Background jobs should handle cases where users no longer exist:

```python
try:
    await process_user_data(user_id=user_id)
except UserNotFound:
    logger.warning(f"User {user_id} no longer exists, skipping")
    return
```

---

## Alternative Approaches

### API Keys
For external integrations, API keys might be simpler:

```python
# User-specific API key
api_key = generate_api_key(user_id=user.id)
```

**Pros:** Standard approach, easy to rotate
**Cons:** Separate authentication mechanism

### OAuth Service Accounts
For machine-to-machine operations:

```python
# OAuth client credentials flow
service_token = get_m2m_token(scope="user:write")
```

**Pros:** Industry standard, better for external services
**Cons:** More complex infrastructure

---

## Summary

✅ **User-Scoped Operations:**
- Background jobs processing user data
- Use the user's ID as `acting_user_id`
- Maintains clear ownership and audit trail

✅ **System-Level Operations:**
- Global cleanup tasks
- Analytics aggregation
- Use `RBAC: system_global` marker
- No user context needed

✅ **Service Accounts (Optional):**
- External integrations
- Create dedicated user accounts with special IDs
- Use sparingly

---

## Related Documentation

- [Database README](../../db/README.md) - Authorization patterns
- [Audit Logging](../architecture.md#audit-logging)
- [Testing Guide](../testing.md)
