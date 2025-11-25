-- RBAC: system_global
-- Function to create a new user or return existing if clerk_id matches
CREATE OR REPLACE FUNCTION create_user(
    p_clerk_id TEXT,
    p_email TEXT DEFAULT NULL,
    p_email_verified BOOLEAN DEFAULT FALSE,
    p_first_name TEXT DEFAULT NULL,
    p_last_name TEXT DEFAULT NULL
)
RETURNS users AS $$
DECLARE
    result_user users;
BEGIN
    -- Attempt to insert the new user
    INSERT INTO users (clerk_id, email, email_verified, first_name, last_name, updated_at)
    VALUES (p_clerk_id, p_email, p_email_verified, p_first_name, p_last_name, now())
    ON CONFLICT ON CONSTRAINT users_clerk_id_key DO NOTHING; -- If clerk_id exists, do nothing here

    -- Whether inserted or conflict, select the user by clerk_id
    -- This ensures we get the full user row, including all details.
    SELECT * INTO result_user
    FROM users u
    WHERE u.clerk_id = p_clerk_id;

    RETURN result_user; -- This will be NULL if no user is found by p_clerk_id
END;
$$ LANGUAGE plpgsql;

-- RBAC: exempt_read
-- Function to get a user by their clerk_id
CREATE OR REPLACE FUNCTION get_user_by_clerk_id(p_clerk_id TEXT)
RETURNS users AS $$
DECLARE
    result users;
BEGIN
    SELECT * INTO result FROM users WHERE clerk_id = p_clerk_id AND is_deleted = FALSE LIMIT 1;
    RETURN result;
END;
$$ LANGUAGE plpgsql;

-- RBAC: exempt_read
-- Function to get a user by their internal id
CREATE OR REPLACE FUNCTION get_user_by_id(p_id UUID)
RETURNS users AS $$
DECLARE
    result users;
BEGIN
    SELECT * INTO result FROM users WHERE id = p_id AND is_deleted = FALSE LIMIT 1;
    RETURN result;
END;
$$ LANGUAGE plpgsql;

-- RBAC: system_global
-- Function to get all non-deleted users
-- WARNING: This function returns ALL users in the system without any permission checks.
-- It should only be called by trusted system processes, never by user-facing code.
-- Consider removing this function if not needed for system operations.
CREATE OR REPLACE FUNCTION get_users()
RETURNS SETOF users AS $$
BEGIN
    RETURN QUERY
    SELECT * FROM users WHERE is_deleted = FALSE ORDER BY created_at DESC;
END;
$$ LANGUAGE plpgsql;

-- RBAC: self_scope
-- Function to update user details
CREATE OR REPLACE FUNCTION update_user(
    p_acting_user_id UUID,
    p_id UUID,
    p_email TEXT DEFAULT NULL,
    p_email_verified BOOLEAN DEFAULT NULL,
    p_first_name TEXT DEFAULT NULL,
    p_last_name TEXT DEFAULT NULL,
    p_last_sign_in_at TIMESTAMPTZ DEFAULT NULL
)
RETURNS users AS $$
DECLARE
    updated_user users;
BEGIN
    -- Verify the acting user is updating themselves
    IF p_acting_user_id != p_id THEN
        RAISE EXCEPTION 'User % cannot update user %. Users can only update themselves.', p_acting_user_id, p_id USING ERRCODE = 'XE403';
    END IF;

    -- First update and store the result
    UPDATE users
    SET
        email = COALESCE(p_email, email),
        email_verified = COALESCE(p_email_verified, email_verified),
        first_name = COALESCE(p_first_name, first_name),
        last_name = COALESCE(p_last_name, last_name),
        last_sign_in_at = COALESCE(p_last_sign_in_at, last_sign_in_at),
        updated_at = now()
    WHERE id = p_id AND is_deleted = FALSE
    RETURNING * INTO updated_user;

    -- Check if a row was updated
    IF updated_user.id IS NULL THEN
        RAISE EXCEPTION 'User with ID % not found or already deleted.', p_id USING ERRCODE = 'XE404';
    END IF;

    -- Return the updated user
    RETURN updated_user;
END;
$$ LANGUAGE plpgsql;

-- RBAC: self_scope
-- Function to mark a user as deleted
CREATE OR REPLACE FUNCTION delete_user(
    p_acting_user_id UUID,
    p_id UUID
)
RETURNS UUID AS $$
DECLARE
    deleted_id UUID;
BEGIN
    -- Verify the acting user is deleting themselves
    IF p_acting_user_id != p_id THEN
        RAISE EXCEPTION 'User % cannot delete user %. Users can only delete themselves.', p_acting_user_id, p_id USING ERRCODE = 'XE403';
    END IF;

    UPDATE users
    SET is_deleted = TRUE, updated_at = now()
    WHERE id = p_id AND is_deleted = FALSE
    RETURNING users.id INTO deleted_id;

    -- Raise an exception if no user was deleted
    IF deleted_id IS NULL THEN
        RAISE EXCEPTION 'User with ID % not found or already deleted.', p_id USING ERRCODE = 'XE404';
    END IF;

    RETURN deleted_id;
END;
$$ LANGUAGE plpgsql;
