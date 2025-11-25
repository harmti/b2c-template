import base64
import logging

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from psycopg import AsyncConnection
from svix.webhooks import Webhook, WebhookVerificationError

from ..config import settings
from ..db.user_queries import get_or_create_user
from ..dependencies.db import get_db_connection

logger = logging.getLogger(__name__)

router = APIRouter()


async def process_user_created_event(payload: dict, conn: AsyncConnection):
    """Process Clerk user.created webhook event to sync user data to local database."""
    event_data = payload.get("data", {})
    clerk_user_id = event_data.get("id")
    email_addresses = event_data.get("email_addresses", [])
    primary_email_id = event_data.get("primary_email_address_id")
    first_name = event_data.get("first_name")
    last_name = event_data.get("last_name")

    email = None
    email_verified_status = False  # Default
    if primary_email_id and email_addresses:
        primary_email_obj = next((e for e in email_addresses if e.get("id") == primary_email_id), None)
        if primary_email_obj:
            email = primary_email_obj.get("email_address")
            verification_status = primary_email_obj.get("verification", {}).get("status")
            if verification_status == "verified":
                email_verified_status = True

    logger.info(f"Processing user.created event for Clerk User ID: {clerk_user_id}, Email: {email}")

    if not clerk_user_id:
        logger.error(f"user.created event missing critical data: clerk_id. Clerk ID: {clerk_user_id}")
        return

    try:
        user = await get_or_create_user(
            conn,
            clerk_id=clerk_user_id,
            email=email,
            first_name=first_name,
            last_name=last_name,
            email_verified=email_verified_status,
        )
        if user:
            logger.info(
                f"User processed (get_or_create) in DB for Clerk ID {clerk_user_id}. Internal User ID: {user.id}"
            )
        else:
            logger.error(
                f"Failed to get or create user for Clerk ID {clerk_user_id} "
                f"after calling user_queries.get_or_create_user."
            )

    except Exception as e:
        logger.error(f"Error processing user.created event for Clerk User ID {clerk_user_id}: {e}", exc_info=True)


@router.post("/clerk", include_in_schema=False)
async def clerk_webhook_endpoint(
    request: Request,
    svix_id: str = Header(None, alias="svix-id"),
    svix_timestamp: str = Header(None, alias="svix-timestamp"),
    svix_signature: str = Header(None, alias="svix-signature"),
    conn: AsyncConnection = Depends(get_db_connection),
):
    """
    Handle incoming Clerk webhooks for user synchronization.

    This endpoint processes webhook events from Clerk to keep local user data in sync.
    Currently supports:
    - user.created: Creates a new user record when a user signs up via Clerk
    """
    if not settings.CLERK_WEBHOOK_SIGNING_SECRET:
        logger.error("CLERK_WEBHOOK_SIGNING_SECRET is not set. Webhook verification is disabled.")
        raise HTTPException(status_code=500, detail="Webhook signing secret not configured.")

    if not svix_id or not svix_timestamp or not svix_signature:
        logger.error(f"Missing Svix headers. ID: {svix_id}, TS: {svix_timestamp}, Sig: {svix_signature}")
        raise HTTPException(status_code=400, detail="Missing Svix headers.")

    headers = {
        "svix-id": svix_id,
        "svix-timestamp": svix_timestamp,
        "svix-signature": svix_signature,
    }
    logger.info(f"Clerk webhook received. svix-id: {svix_id}, svix-timestamp: {svix_timestamp}")

    try:
        payload_bytes = await request.body()
        payload_str = payload_bytes.decode("utf-8")

        # Explicitly decode the secret if it starts with "whsec_"
        secret = settings.CLERK_WEBHOOK_SIGNING_SECRET
        if secret.startswith("whsec_"):
            secret_bytes = base64.b64decode(secret[6:])
        else:
            secret_bytes = secret.encode("utf-8")

        wh = Webhook(secret_bytes)
        event = wh.verify(payload_str, headers)
    except WebhookVerificationError as e:
        logger.error(f"Webhook verification failed: {e}")
        raise HTTPException(status_code=400, detail="Webhook verification failed")
    except Exception as e:
        logger.error(f"Error processing webhook payload: {e}")
        raise HTTPException(status_code=500, detail="Error processing webhook payload")

    event_type = event.get("type")
    logger.info(f"Received Clerk webhook event: {event_type}")

    if event_type == "user.created":
        await process_user_created_event(event, conn)
    else:
        logger.info(f"Received unhandled Clerk event type: {event_type}")

    return {"status": "success"}
