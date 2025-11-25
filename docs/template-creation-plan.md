# B2B SaaS Template Creation Plan

> **⚠️ HISTORICAL DOCUMENT**: This document describes the original B2B SaaS template creation plan. This template has since been converted to a **B2C (user-centric) template** with companies and multi-tenancy removed. This document is preserved for historical reference only. See the main README.md for current B2C template documentation.

**Date:** 2025-11-05 (Updated)
**Source:** Arqe Project (Energy/Carbon Tracking Platform)
**Target:** Ultra-Minimal Multi-Tenant B2B SaaS Template

---

## Executive Summary

Transform the Arqe codebase into a production-ready B2B SaaS template by removing domain-specific logic (~40% of codebase) while preserving the excellent infrastructure (~60%). The result is an **ultra-minimal** template with:

- Multi-tenant architecture with companies
- RBAC system (owner/admin/member)
- FastAPI + PostgreSQL with SQL-as-API pattern
- Forward-only migrations
- Complete testing infrastructure (101 passing tests)
- GCP deployment ready (Terraform + CI/CD)
- **Only 7 core database tables** - no assumptions about your domain

**Status:** Phase 1 Complete ✅ (Database Layer)
**Target Audience:** Developers building B2B SaaS products

---

## Analysis Summary

### Final Template Stats
- **Database Tables:** 7 core tables (down from 16)
- **Test Coverage:** 101 passing unit tests
- **No Domain Assumptions:** Pure multi-tenant B2B foundation
- **Lines Removed:** ~6,000+ lines of domain-specific code

### What Makes This Excellent
1. **SQL-as-API Pattern:** All database logic in SQL functions, auto-generated Python API
2. **Multi-Tenant Architecture:** Company-based isolation with RBAC
3. **Forward-Only Migrations:** Production-proven schema evolution
4. **Ultra-Minimal:** No assumptions about locations, integrations, or background jobs
5. **3-Tier Testing:** Unit/Integration/System with comprehensive tooling
6. **DevOps Excellence:** Terraform, CI/CD, Docker, comprehensive Makefile
7. **Architecture Enforcement:** Linters prevent anti-patterns

---

## Phase 1: Remove Domain-Specific Code

### 1.1 Complete Services to Remove

**Delete entirely:**
- [ ] `portal/` - React frontend (energy-specific dashboards)
- [ ] `fetchers/` - Data collection workers (Fingrid, DataHub, Procountor)
- [ ] `integrations/` - External integration libraries (Fingrid SOAP/HTTP, DataHub)
- [ ] `reports-job/` - Scheduled report generation (emission reports)
- [ ] `infra/docker/socks-proxy/` - DataHub-specific SOCKS5 proxy

**Rationale:** These components are 100% domain-specific with no reusable patterns worth preserving.

### 1.2 Database Schema - Tables Removed ✅

**Deleted from `db/schema/`:**
- [x] `400_metering_points.sql` - Energy meter management
- [x] `420_time_series_data.sql` - Consumption data storage
- [x] `430_emission_factors.sql` - Carbon intensity factors
- [x] `435_daily_consumption_summary.sql` - Aggregated consumption
- [x] `440_external_invoices.sql` - Procountor invoice integration
- [x] `445_fuel_emission_factors.sql` - Fuel-specific emissions
- [x] `450_generated_reports.sql` - Report metadata
- [x] `320_locations.sql` - **Removed** (too specific, not general enough for template)
- [x] `370_integrations.sql` - **Removed** (OAuth assumptions too opinionated)
- [x] `371_async_processes.sql` - **Removed** (background jobs - users can add if needed)

**Kept in `db/schema/`:**
- [x] `100_schema_migrations.sql` - Migration tracking
- [x] `200_users.sql` - Clerk authentication integration
- [x] `300_companies.sql` - Core multi-tenant entity
- [x] `340_company_members.sql` - RBAC system (includes 'system' role)
- [x] `360_company_invitations.sql` - Team workflow
- [x] `920_audit_log.sql` - System-wide logging (updated to remove process_id references)

**Result:** ✅ **7 core tables** (down from 16) - Ultra-minimal foundation

**Note:** System users are kept - they provide a useful pattern for automation and background jobs without requiring additional tables.

### 1.3 Database Functions - Functions Removed ✅

**Deleted from `db/func/`:**
- [x] `400_metering_points.sql` - Metering point CRUD (387 lines)
- [x] `420_time_series_data.sql` - Consumption data operations (694 lines)
- [x] `430_emission_factors.sql` - Emission factor queries (257 lines)
- [x] `435_daily_consumption_summary.sql` - Summary calculations (236 lines)
- [x] `440_external_invoices.sql` - Invoice operations (~200 lines)
- [x] `445_fuel_emission_factors.sql` - Fuel emission queries (~250 lines)
- [x] `450_generated_reports.sql` - Report management (~200 lines)
- [x] `320_locations.sql` - **Removed** (too specific)
- [x] `370_integrations.sql` - **Removed** (opinionated OAuth patterns)
- [x] `371_async_processes.sql` - **Removed** (background job assumptions)
- [x] `372_integration_support.sql` - **Removed** (fetcher-specific helpers)

**Kept in `db/func/`:**
- [x] `200_users.sql` - User management (Clerk sync)
- [x] `300_companies.sql` - Company CRUD
- [x] `340_company_members.sql` - Member management with RBAC
- [x] `360_company_invitations.sql` - Invitation workflow
- [x] `380_system_users.sql` - **Kept** (system user management for automation)
- [x] `920_audit_log.sql` - Audit logging (updated - removed process_id parameter)

**Result:** ✅ Kept ~2,000+ lines of pure multi-tenant functions, removed ~4,000+ lines

### 1.4 REST API - Routers Removed ✅

**Deleted from `rest/app/routers/`:**
- [x] `electricity_consumption.py` - Consumption data endpoints
- [x] `emission.py` - Carbon emission calculations
- [x] `emission_factor.py` - Emission factor queries
- [x] `metering_point.py` - Metering point management
- [x] `datahub_integration.py` - DataHub-specific operations
- [x] `report.py` - Report generation endpoints
- [x] `company_location.py` - **Removed** (too specific)
- [x] `location_integrations.py` - **Removed** (DataHub-specific)
- [x] `integration_consent.py` - **Removed** (OAuth-specific)

**Deleted from `rest/app/services/`:**
- [x] `pilot_authorization.py` - **Removed** (DataHub integration service)

**Kept in `rest/app/routers/`:**
- [x] `clerk_webhooks.py` - Clerk webhook handlers
- [x] `company.py` - Company CRUD
- [x] `company_member.py` - Member management
- [x] `company_invitation.py` - Invitation workflow
- [x] `user.py` - User profile management

**Result:** ✅ Keep 5 core routers, removed 9 domain-specific routers

### 1.5 Scripts to Remove

**Delete from `scripts/`:**
- [ ] `emission_factors/` - Emission data download/management
- [ ] `seed_data/` domain-specific generators (keep framework, update examples)

**Keep in `scripts/`:**
- [x] `seed_data/` - Framework (regenerate with generic examples)
- [x] Migration utilities (if any)

### 1.6 Documentation to Remove/Update

**Delete from root:**
- [ ] `plans/` - Arqe-specific implementation plans

**Update significantly:**
- [ ] `README.md` - Rewrite as template documentation
- [ ] `db/README.md` - Remove domain references, focus on patterns
- [ ] `rest/README.md` - Remove domain examples, keep architecture
- [ ] All component READMEs - Remove Arqe context

### 1.7 Tests Updated ✅

**Removed domain tests:**
- [x] `tests/unit/db/test_daily_aggregation.py` - Consumption aggregation
- [x] `tests/unit/db/test_generated_reports_functions.py` - Emission reports
- [x] `tests/unit/db/test_integration_support.py` - Fetcher helpers
- [x] `tests/unit/db/test_location_api.py` - Location CRUD (11 tests)
- [x] `tests/unit/db/test_location_schema_consistency.py` - Location validation (4 tests)
- [x] `tests/unit/db/test_integrations_functions.py` - Integration CRUD (10 tests)
- [x] `tests/unit/db/test_async_processes_functions.py` - Background jobs (15 tests)

**Updated tests:**
- [x] `tests/unit/db/test_audit_log_functions.py` - Removed process_id test
- [x] `tests/unit/db/test_security_acting_user_id.py` - Removed integration tests
- [x] Updated company tests to remove system user creation tests

**Kept infrastructure tests:**
- [x] Database architecture tests (smoke tests)
- [x] Company/member/invitation tests (full RBAC suite)
- [x] User management tests
- [x] Audit log tests
- [x] Migration tests
- [x] Security tests

**Result:** ✅ **101 passing tests** (down from 141) - All domain logic removed

---

## Phase 2: Keep - Framework Infrastructure

### 2.1 Database Layer (FINAL) ✅

**Core Schema (7 tables):**
1. **schema_migrations** - Forward-only migration tracking
2. **function_deployments** - Function version tracking
3. **users** - Clerk authentication integration
4. **companies** - Multi-tenant root entity
5. **company_members** - RBAC (owner/admin/member/system)
6. **company_invitations** - Team invitation workflow
7. **audit_log** - System-wide audit trail

**Database Patterns:**
- SQL-as-API (all logic in PostgreSQL functions)
- Auto-generated Python API via `sql2pyapi`
- Forward-only migrations
- Application-level multi-tenancy (company_id isolation)
- Comprehensive audit logging
- **System users** for automation and background jobs
- **No assumptions** about locations, integrations, or background job infrastructure

**Why This Minimal:**
- **Removed locations:** Too specific - developers will add their own domain resources
- **Removed integrations:** OAuth patterns are opinionated - users can add if needed
- **Removed async_processes:** Background job tracking makes assumptions - use your own queue
- **Kept system users:** Lightweight pattern for automation - no additional tables needed, just a special role

**Files:**
- `db/schema/*.sql` - Schema definitions
- `db/func/*.sql` - Function definitions
- `db/migrations/` - Migration system
- `packages/db_api/` - Auto-generated Python API
- `packages/sql2pyapi/` - Code generation tool

### 2.2 REST API Service (KEEP)

**Core Routers:**
- `auth.py` - Clerk JWT authentication
- `company.py` - Company CRUD with RBAC
- `company_member.py` - Member management
- `company_invitation.py` - Invitation workflow
- `company_location.py` - Example resource (demonstrates patterns)
- `integration.py` - Generic integration endpoints
- `health.py` - Health checks & database resilience
- `user.py` - User profile management

**Infrastructure:**
- `app/dependencies/auth.py` - Clerk authentication (271 lines)
- `app/dependencies/database.py` - Connection pooling & resilience
- `app/middleware/` - CORS, error handling
- `app/queries/` - Database query layer
- `app/schemas/` - Pydantic models
- `app/main.py` - Application setup

**Patterns:**
- FastAPI with dependency injection
- Clerk JWT authentication
- Database connection resilience
- Query performance monitoring
- Global error handler
- Transaction management for async operations
- Architecture enforcement (no direct SQL in code)

### 2.3 Testing Infrastructure (KEEP)

**3-Tier Strategy:**
1. **Unit Tests** (`tests/unit/`)
   - Mocked dependencies
   - Fast (<1s per test)
   - Database API tests use real PostgreSQL (Docker)

2. **Integration Tests** (`tests/integration/`)
   - Real database
   - Mocked external APIs
   - Complete workflows

3. **System Tests** (`tests/system/`)
   - Docker containers
   - Production-like deployment
   - End-to-end validation

**Test Infrastructure:**
- Docker PostgreSQL for test database
- Pytest with comprehensive fixtures
- MSW for API mocking (frontend)
- Vitest for React components
- `conftest.py` with database reset
- Architecture validation tests

### 2.4 Infrastructure as Code (KEEP)

**Terraform (`infra/`):**
- Cloud Run services (REST API)
- Cloud SQL (PostgreSQL)
- VPC networking
- Secret management
- Cloud Build triggers
- Environment separation (staging/production)

**Docker:**
- `docker-compose.yaml` - Local development
- `rest/Dockerfile` - Multi-stage production build
- Health checks and dependencies
- Volume mounts for hot reload

**CI/CD:**
- Cloud Build configuration
- Tag-based production deployments
- Migration validation
- Linting enforcement
- Test execution

### 2.5 Developer Experience (KEEP)

**Makefile (100+ targets):**
- Setup: `setup-dev`, `setup-dev-minimal`
- Database: `generate-dbapi`, `migrate-dev`
- Testing: `test-unit-*`, `test-integration-*`, `test-system-*`
- Linting: `lint-*`, `format-*`, `lint-architecture`
- Database access: `psql-dev`, `psql-staging`
- Deployment: `deploy-production-*`

**Pre-commit Hooks:**
- Python: Ruff (linting + formatting)
- JavaScript: ESLint + Prettier
- General: trailing whitespace, YAML syntax
- Migration consistency checks
- Architecture validation

**Code Quality:**
- `make lint-all-db-arch` - Enforces SQL-as-API pattern
- `make lint-service-architecture` - Prevents cross-service imports
- `make lint-unit-test-db-mocks` - Prevents database mocking in unit tests
- Ruff for Python
- ESLint + Prettier for JS/TS

---

## Phase 3: Create Minimal React Frontend

### 3.1 Technology Stack

**Core:**
- React 18+ with TypeScript
- Vite (build system)
- React Router (routing)
- TanStack Query (data fetching)
- Clerk (authentication)

**Styling:**
- Tailwind CSS (utility-first)
- shadcn/ui (component library) OR simple CSS

**Testing:**
- Vitest (unit tests)
- Testing Library (React components)
- MSW (API mocking)

### 3.2 Core Features

**Authentication:**
- [ ] Clerk integration (sign in/up/out)
- [ ] Protected routes
- [ ] User profile access
- [ ] Token management

**Company Context:**
- [ ] Company provider (React Context)
- [ ] Company switcher component
- [ ] Current company state management
- [ ] Persist selection (localStorage)

**Navigation:**
- [ ] Role-based navigation
- [ ] Sidebar/header layout
- [ ] Company switcher in header
- [ ] Responsive design

**Pages:**
1. **Dashboard** (`/`)
   - Welcome message
   - Company overview
   - Quick actions

2. **Companies** (`/companies`)
   - List user's companies
   - Create new company
   - Switch active company

3. **Team** (`/team`)
   - List company members
   - Invite new members
   - Manage roles (owner/admin/member)
   - View/manage invitations

4. **Locations** (`/locations`) - **Example CRUD**
   - List locations
   - Create location
   - Edit location
   - Delete location
   - Demonstrates: table, form, modal, CRUD operations

5. **Settings** (`/settings`)
   - Company settings
   - User profile
   - Team settings (if owner/admin)

**API Client:**
- [ ] Axios/Fetch wrapper
- [ ] Retry logic with exponential backoff
- [ ] Error handling
- [ ] Base URL configuration
- [ ] Token injection

### 3.3 File Structure

```
portal/
├── src/
│   ├── app/
│   │   ├── App.tsx
│   │   ├── Router.tsx
│   │   └── layout/
│   │       ├── Layout.tsx
│   │       ├── Header.tsx
│   │       └── Sidebar.tsx
│   ├── features/
│   │   ├── auth/
│   │   │   ├── components/
│   │   │   └── hooks/
│   │   ├── companies/
│   │   │   ├── components/
│   │   │   ├── hooks/
│   │   │   └── api.ts
│   │   ├── team/
│   │   │   ├── components/
│   │   │   ├── hooks/
│   │   │   └── api.ts
│   │   └── locations/  # Example feature
│   │       ├── components/
│   │       ├── hooks/
│   │       └── api.ts
│   ├── lib/
│   │   ├── api.ts         # API client
│   │   ├── queryClient.ts # React Query setup
│   │   └── utils.ts
│   ├── contexts/
│   │   └── CompanyContext.tsx
│   ├── types/
│   │   └── api.ts         # API types
│   └── main.tsx
├── tests/
│   ├── setup.ts
│   └── features/
│       └── locations/     # Example tests
├── package.json
├── vite.config.ts
├── tsconfig.json
└── README.md
```

### 3.4 Key Components to Build

**CompanyContext.tsx:**
```typescript
// Manages active company state
// Provides company switching
// Persists selection
```

**CompanySwitcher.tsx:**
```typescript
// Dropdown to switch companies
// Shows current company
// Fetches user's companies
```

**ProtectedRoute.tsx:**
```typescript
// Requires authentication
// Redirects to sign-in if not authenticated
```

**RoleGuard.tsx:**
```typescript
// Hides/shows based on role
// Prevents actions based on permissions
```

**LocationList.tsx, LocationForm.tsx:**
```typescript
// Example CRUD implementation
// Demonstrates patterns for developers
```

### 3.5 Documentation to Include

**portal/README.md:**
- Setup instructions
- Architecture overview
- Adding new features (step-by-step)
- Styling guide
- Testing guide
- API integration guide
- Deployment

---

## Phase 4: Documentation Updates

### 4.1 Root README.md

**New Structure:**
```markdown
# B2B SaaS Template

Production-ready multi-tenant SaaS starter with FastAPI, PostgreSQL, and React.

## Features
- Multi-tenant with companies & RBAC
- SQL-as-API pattern
- Forward-only migrations
- Complete testing infrastructure
- GCP deployment ready
- Clerk authentication

## Quick Start
[setup instructions]

## What's Included
[architecture overview]

## Customization Guide
[how to add your domain logic]

## Example: Adding a New Resource
[step-by-step tutorial]
```

**Sections:**
1. Overview & features
2. Quick start (5 minutes to running)
3. Architecture overview
4. Technology stack
5. Development workflow
6. Adding your first resource (tutorial)
7. Testing strategy
8. Deployment guide
9. Customization guide
10. Best practices

### 4.2 Component READMEs

**db/README.md:**
- Remove: All Arqe/energy references
- Focus: SQL-as-API pattern, migration workflow, RBAC system
- Add: Tutorial for adding new tables/functions
- Add: Locations as example

**rest/README.md:**
- Remove: Domain-specific endpoints
- Focus: FastAPI architecture, Clerk auth, error handling
- Add: Tutorial for adding new routers
- Add: Locations router as example

**portal/README.md:**
- Complete rewrite for minimal starter
- Setup, architecture, adding features
- Testing guide

**infra/README.md:**
- Remove: Arqe-specific resources
- Update: GCP project placeholders
- Add: Customization guide

### 4.3 New Documentation Files

**docs/getting-started.md:**
- Prerequisites
- First-time setup
- Running locally
- Common tasks
- Troubleshooting

**docs/architecture.md:**
- System architecture diagram
- Database architecture (SQL-as-API)
- Service boundaries
- Multi-tenancy approach
- Authentication flow
- Permission system

**docs/adding-resources.md:**
- Step-by-step tutorial
- Add database table
- Add SQL functions
- Generate Python API
- Add REST router
- Add frontend page
- Add tests
- Example: "Projects" resource

**docs/customization.md:**
- Removing locations example
- Changing company terminology
- Adding new roles
- Customizing permissions
- Styling the frontend
- Changing auth provider

**docs/deployment.md:**
- GCP setup
- Environment configuration
- Database setup
- First deployment
- CI/CD setup
- Production checklist

**docs/testing.md:**
- Testing philosophy
- Running tests
- Writing unit tests
- Writing integration tests
- Writing system tests
- Test data management

---

## Phase 5: Implementation Checklist

### 5.1 Setup New Repository

- [ ] Create new directory: `saas-template-b2b/`
- [ ] Copy `.gitignore`, `.python-version`, `pyproject.toml`
- [ ] Initialize new git repository
- [ ] Create initial directory structure

### 5.2 Database Layer ✅ COMPLETE

- [x] Copy `db/` directory
- [x] Remove domain schema files (400-450)
- [x] Remove domain function files (400-450, including 372_integration_support.sql)
- [x] **Remove locations** - Schema and functions (too specific for template)
- [x] **Remove integrations** - Schema and functions (opinionated OAuth patterns)
- [x] **Remove async_processes** - Schema and functions (background job assumptions)
- [x] **Update audit_log** - Remove process_id references
- [x] **Update companies** - Remove system user creation
- [x] **TEST CHECKPOINT 1:** Generate schema and verify
  - [x] `make generate-schema` - ✅ Succeeds
  - [x] `make generate-funcs` - ✅ Succeeds
  - [x] Verify no errors in SQL - ✅ Clean
- [x] Copy `packages/sql2pyapi/`
- [x] Copy `packages/db_api/`
- [x] **TEST CHECKPOINT 2:** Generate and test database API
  - [x] `make generate-dbapi` - ✅ Succeeds
  - [x] `make db-reset-dev` - ✅ Creates exactly 7 tables
  - [x] `make test-unit-db` - ✅ **101 tests passing**
  - [x] Removed 40 domain-specific tests
  - [x] Updated audit_log, company, and security tests
  - [x] Verify: Database has exactly 7 core tables ✅
- [ ] Update `db/schema/README.md`
- [ ] Update `db/func/README.md`
- [ ] Update `db/README.md` with examples

### 5.3 REST API ✅ COMPLETE

- [x] Copy `rest/` directory
- [x] Remove domain routers (9 routers removed)
- [x] Update `rest/app/main.py` (removed integration_consent router)
- [x] Remove domain queries (directory did not exist - already clean)
- [x] Remove domain schemas (verified - all schemas are template-appropriate)
- [x] **TEST CHECKPOINT 3:** Verify REST API still works
- [x] Update REST API tests
  - [x] `make lint-rest` - ✅ All checks passed
  - [x] `make lint-all-db-arch` - ✅ No violations found
  - [x] `make test-unit-rest` - ✅ **13 tests passing**
  - [x] `make run-rest-dev` - Should start without errors (not tested yet)
  - [x] Check OpenAPI docs: http://localhost:8000/docs - (to be verified manually)
- [x] Remove empty test infrastructure
  - [x] Removed `tests/integration/scripts/` (no tests, only fixtures)
  - [x] Removed `tests/system/scripts/` (no tests, only config)
  - [x] Updated Makefile to remove scripts test targets
- [ ] Update `rest/README.md`
- [ ] Update `rest/pyproject.toml` dependencies (if needed)
- [x] **TEST CHECKPOINT 4:** Integration tests
  - [x] `make test-integration-rest` - ✅ **85 tests passing**
  - [x] `make test-integration-migration` - ✅ **8 tests passing**
  - [x] `make test-integration` - ✅ **All integration tests passed**
  - [x] Verify: Company CRUD works ✅
  - [x] Verify: Member management works ✅
  - [x] Verify: Invitation workflow works ✅

### 5.4 Frontend (Build New)

- [ ] Create `portal/` directory
- [ ] Initialize Vite + React + TypeScript
- [ ] Install dependencies (React Router, TanStack Query, Clerk, Tailwind)
- [ ] Set up project structure
- [ ] **TEST CHECKPOINT 5:** Verify build setup
  - [ ] `npm run dev` - Should start dev server
  - [ ] `npm run build` - Should build successfully
- [ ] Create CompanyContext
- [ ] Create CompanySwitcher component
- [ ] Create API client
- [ ] Build Dashboard page
- [ ] Build Companies page
- [ ] **TEST CHECKPOINT 6:** Verify core features work
  - [ ] Start both: `make run-rest-dev` and `npm run dev`
  - [ ] Manual test: Sign in with Clerk
  - [ ] Manual test: Create company
  - [ ] Manual test: Switch companies
- [ ] Build Team page
- [ ] Build Locations page (example CRUD)
- [ ] Build Settings page
- [ ] **TEST CHECKPOINT 7:** Full manual testing
  - [ ] Manual test: Invite team member
  - [ ] Manual test: Create/edit/delete location
  - [ ] Manual test: All pages load without errors
- [ ] Set up testing (Vitest, Testing Library, MSW)
- [ ] Write example tests
- [ ] **TEST CHECKPOINT 8:** Frontend tests
  - [ ] `make test-unit-portal` - Should pass
  - [ ] `make lint-portal` - Should pass
- [ ] Update `portal/README.md`

### 5.5 Infrastructure

- [ ] Copy `infra/` directory
- [ ] Remove `infra/docker/socks-proxy/`
- [ ] Update Terraform variables (remove Arqe specifics)
- [ ] Update `infra/README.md`
- [ ] Copy `docker-compose.yaml`
- [ ] Remove fetchers service
- [ ] Update REST service config
- [ ] **TEST CHECKPOINT 9:** Docker Compose verification
  - [ ] `docker-compose up` - All services should start
  - [ ] Verify: db service healthy
  - [ ] Verify: rest service responds to health check
  - [ ] Verify: portal service serves pages
  - [ ] `docker-compose down`

### 5.6 Testing Infrastructure

- [ ] Copy `tests/` directory
- [ ] Remove domain test directories
- [ ] Update test fixtures (remove domain data)
- [ ] Update `conftest.py` files
- [ ] Keep company/member/invitation/location tests
- [ ] **TEST CHECKPOINT 10:** Full test suite
  - [ ] `make test-unit-db` - Should pass
  - [ ] `make test-unit-rest` - Should pass (updated for template)
  - [ ] `make test-unit-portal` - Should pass
  - [ ] `make test-unit` - All unit tests should pass
  - [ ] `make test-integration-rest` - Should pass (updated for template)
  - [ ] **If ANY test fails, fix before continuing**
- [ ] Update test READMEs

### 5.7 Scripts & Tooling

- [ ] Copy `Makefile`
- [ ] Remove emission-factors targets
- [ ] Remove fetcher targets
- [ ] Update targets for new structure
- [ ] Copy `scripts/seed_data/`
- [ ] Update seed data generators (generic examples)
- [ ] Remove domain-specific seed generators
- [ ] **TEST CHECKPOINT 11:** Seed data verification
  - [ ] `make clear-dev-data` - Should clear database
  - [ ] `make seed-dev-minimal` - Should seed with generic data
  - [ ] Verify: Can sign in with seeded user
  - [ ] Verify: Seeded companies exist
  - [ ] Verify: Seeded locations exist
- [ ] Copy `.pre-commit-config.yaml`
- [ ] Update pre-commit hooks
- [ ] **TEST CHECKPOINT 12:** Pre-commit hooks
  - [ ] `make setup-hooks` - Should install hooks
  - [ ] Make a test change and commit - Hooks should run
  - [ ] Verify: Ruff formatting works
  - [ ] Verify: ESLint works

### 5.8 Documentation

- [ ] Write new `README.md`
- [ ] Update `db/README.md`
- [ ] Update `rest/README.md`
- [ ] Write `portal/README.md`
- [ ] Update `infra/README.md`
- [ ] Create `docs/getting-started.md`
- [ ] Create `docs/architecture.md`
- [ ] Create `docs/adding-resources.md`
- [ ] Create `docs/customization.md`
- [ ] Create `docs/deployment.md`
- [ ] Create `docs/testing.md`
- [ ] Remove/archive `docs/template-creation-plan.md` (this file)

### 5.9 Configuration

- [ ] Update `.env.example` (remove domain config)
- [ ] Update `pyproject.toml` (remove fetchers/integrations)
- [ ] Update CI/CD configs (remove domain jobs)
- [ ] Update Docker configs
- [ ] Create `CONTRIBUTING.md`
- [ ] Create `LICENSE`

### 5.10 Final Testing & Validation

**🎯 CRITICAL: Complete Fresh Start Test**

- [ ] **TEST CHECKPOINT 13:** Fresh clone test (simulate new user)
  - [ ] Clone to completely new directory (e.g., `/tmp/template-test`)
  - [ ] `make setup-dev-minimal` - Should complete without errors
  - [ ] Verify: Database has exactly 9 tables
  - [ ] Verify: All tests pass: `make test-unit`
  - [ ] Verify: Linting passes: `make lint`
  - [ ] Verify: Architecture lints pass: `make lint-all-db-arch`
  - [ ] Verify: Docker works: `docker-compose up`
  - [ ] Verify: Frontend builds: `cd portal && npm run build`

- [ ] **TEST CHECKPOINT 14:** Full integration test (manual)
  - [ ] Start all services: `docker-compose up`
  - [ ] Open http://localhost:5173
  - [ ] Sign in with Clerk (create new test account)
  - [ ] Create a company
  - [ ] Invite a team member (use secondary email)
  - [ ] Create several locations
  - [ ] Switch companies (create second company)
  - [ ] Verify: Data isolation between companies
  - [ ] Check browser console: No errors
  - [ ] Check API logs: No errors

- [ ] **TEST CHECKPOINT 15:** Migration system test
  - [ ] Generate test migration: `make migration-generate MSG="test migration"`
  - [ ] Check migration: `make migration-check` - Should pass
  - [ ] Apply migration: `make migrate-dev` - Should apply successfully
  - [ ] Verify: Migration appears in schema_migrations table
  - [ ] Roll back: Delete migration file, reset DB, verify clean state

- [ ] **TEST CHECKPOINT 16:** Deployment readiness (optional)
  - [ ] `terraform plan` in infra/ - Should show valid plan
  - [ ] Verify: No secrets in code
  - [ ] Verify: .env.example is up to date
  - [ ] Verify: All environment variables documented

- [ ] **TEST CHECKPOINT 17:** Code quality final check
  - [ ] `make lint` - All components pass
  - [ ] `make format` - No changes needed (already formatted)
  - [ ] `make lint-service-architecture` - Passes (no cross-imports)
  - [ ] `make lint-unit-test-db-mocks` - Passes (no DB mocking)
  - [ ] Search for "Arqe" case-insensitive: Should find ZERO results
  - [ ] Search for "metering_point": Should find ZERO results
  - [ ] Search for "emission": Should find ZERO results
  - [ ] Search for "fingrid": Should find ZERO results
  - [ ] Search for "datahub": Should find ZERO results (case-insensitive)

- [ ] Review all documentation for accuracy
  - [ ] README.md - Clear, accurate, no domain references
  - [ ] All component READMEs - Updated
  - [ ] All docs/*.md - Complete and accurate
  - [ ] No broken links in documentation

### 5.11 Git History

- [ ] Review all files one final time
- [ ] Create initial commit: "Initial B2B SaaS template"
- [ ] Tag: `v1.0.0-template`
- [ ] Push to repository

---

## Phase 6: Timeline & Effort Estimate

### Detailed Breakdown (with incremental testing)

| Task | Estimated Time | Notes |
|------|---------------|-------|
| **Database Layer** | 2h | Copy, remove domain files, test generation |
| **→ Test Checkpoint 1-2** | 0.5h | Verify schema/funcs generation, run DB tests |
| **REST API** | 2h | Remove domain routers/queries/schemas |
| **→ Test Checkpoint 3-4** | 1h | Verify lint, unit tests, integration tests |
| **Frontend - Setup** | 1h | Vite setup, dependencies, structure |
| **→ Test Checkpoint 5** | 0.25h | Verify build works |
| **Frontend - Components** | 3h | Layout, company context, API client |
| **→ Test Checkpoint 6** | 0.5h | Manual test core features |
| **Frontend - Pages** | 3h | Dashboard, companies, team, locations, settings |
| **→ Test Checkpoint 7** | 0.5h | Manual test all features |
| **Frontend - Testing** | 1h | Test setup, example tests |
| **→ Test Checkpoint 8** | 0.25h | Run frontend tests |
| **Infrastructure** | 1h | Docker, Terraform cleanup |
| **→ Test Checkpoint 9** | 0.5h | Verify Docker Compose works |
| **Testing Updates** | 1h | Remove domain tests, update fixtures |
| **→ Test Checkpoint 10** | 0.5h | Run full test suite |
| **Scripts & Makefile** | 1h | Update targets, seed data |
| **→ Test Checkpoint 11-12** | 0.5h | Verify seed data, pre-commit hooks |
| **Documentation** | 4h | READMEs, guides, tutorials |
| **Final Testing** | 3h | Fresh clone, full integration, all checkpoints 13-17 |
| **Polish & Review** | 1h | Final checks, git setup |
| **Total** | **26h** | ~3.5 full days (includes thorough testing) |

### Testing Philosophy

**Test Early, Test Often:**
- 17 test checkpoints throughout the process
- Catch issues immediately when introduced
- Each major change verified before proceeding
- Final testing is validation, not discovery

**Test Coverage:**
- Unit tests after DB and REST changes
- Integration tests after API updates
- Manual tests for frontend features
- Full fresh-start test at the end
- Code quality checks throughout

### Phases

**Phase 1: Foundation (6h)**
- Database layer cleanup
- REST API cleanup
- Infrastructure setup
- Initial testing

**Phase 2: Frontend (8h)**
- Setup & structure
- Core components
- All pages
- Testing

**Phase 3: Documentation (4h)**
- All READMEs
- Guides
- Tutorials

**Phase 4: Validation (4h)**
- Full testing
- Fresh setup verification
- Documentation review
- Final polish

---

## Phase 7: Success Criteria

### Template is Ready When:

**Functional:**
- [ ] `make setup-dev-minimal` completes successfully
- [ ] Database has exactly 9 tables
- [ ] All REST endpoints work
- [ ] Frontend loads and functions
- [ ] Can create company, invite members, manage locations
- [ ] All tests pass
- [ ] Docker Compose works
- [ ] Migration system works

**Clean:**
- [ ] No references to "Arqe" remain
- [ ] No energy/emission domain logic
- [ ] No dead code
- [ ] All imports resolve
- [ ] Linting passes

**Documented:**
- [ ] README clearly explains template
- [ ] All components have updated READMEs
- [ ] Getting Started guide works
- [ ] Adding Resources tutorial is clear
- [ ] Architecture is documented

**Production-Ready:**
- [ ] Terraform deploys successfully (to test project)
- [ ] CI/CD pipeline works
- [ ] Security best practices followed
- [ ] Performance is good
- [ ] Error handling is comprehensive

**Developer-Friendly:**
- [ ] Clear examples (locations CRUD)
- [ ] Well-commented code
- [ ] Makefile targets work
- [ ] Pre-commit hooks work
- [ ] Testing is straightforward

---

## Phase 8: Post-Creation Enhancements (Optional)

### Nice-to-Have Additions

**Additional Documentation:**
- [ ] Video walkthrough (Loom/YouTube)
- [ ] Architecture diagrams (draw.io/Mermaid)
- [ ] API documentation (OpenAPI/Swagger)
- [ ] Database ERD diagram

**Frontend Enhancements:**
- [ ] Dark mode support
- [ ] Additional UI components
- [ ] Form validation library (React Hook Form + Zod)
- [ ] Toast notifications
- [ ] Loading states
- [ ] Error boundaries

**Developer Experience:**
- [ ] VSCode workspace settings
- [ ] Recommended extensions
- [ ] Debug configurations
- [ ] Code snippets

**Testing:**
- [ ] E2E tests (Playwright)
- [ ] API contract tests
- [ ] Performance tests
- [ ] Load tests

**Tooling:**
- [ ] Database seed CLI tool
- [ ] Migration generator improvements
- [ ] API client generator (OpenAPI)

---

## Appendix A: Key Files Reference

### Files to Keep (Core Framework)

**Root:**
- `Makefile` ✅
- `pyproject.toml` ✅
- `docker-compose.yaml` ✅
- `.gitignore` ✅
- `.python-version` ✅
- `.pre-commit-config.yaml` ✅

**Database:**
- `db/schema/100_schema_migrations.sql` ✅
- `db/schema/200_users.sql` ✅
- `db/schema/300_companies.sql` ✅
- `db/schema/320_locations.sql` ✅ (example)
- `db/schema/340_company_members.sql` ✅
- `db/schema/360_company_invitations.sql` ✅
- `db/schema/370_integrations.sql` ✅
- `db/schema/371_async_processes.sql` ✅
- `db/schema/920_audit_log.sql` ✅
- `db/func/200_users.sql` ✅
- `db/func/300_companies.sql` ✅
- `db/func/320_locations.sql` ✅ (example)
- `db/func/340_company_members.sql` ✅
- `db/func/360_company_invitations.sql` ✅
- `db/func/370_integrations.sql` ✅
- `db/func/371_async_processes.sql` ✅
- `db/func/920_audit_log.sql` ✅

**REST API:**
- `rest/app/main.py` ✅
- `rest/app/dependencies/auth.py` ✅
- `rest/app/dependencies/database.py` ✅
- `rest/app/routers/auth.py` ✅
- `rest/app/routers/company.py` ✅
- `rest/app/routers/company_member.py` ✅
- `rest/app/routers/company_invitation.py` ✅
- `rest/app/routers/company_location.py` ✅ (example)
- `rest/app/routers/integration.py` ✅
- `rest/app/routers/health.py` ✅
- `rest/app/routers/user.py` ✅

**Infrastructure:**
- `infra/main.tf` ✅
- `infra/modules/` ✅
- `infra/environments/` ✅

**Testing:**
- `tests/conftest.py` ✅
- `tests/unit/db/` ✅
- `tests/unit/rest/` (company/member/invitation/location) ✅
- `tests/integration/rest/` (company/member/invitation/location) ✅

### Files to Remove (Domain-Specific)

**Services:**
- `portal/` ❌ (rebuild minimal)
- `fetchers/` ❌
- `integrations/` ❌
- `reports-job/` ❌

**Database:**
- `db/schema/400_metering_points.sql` ❌
- `db/schema/420_time_series_data.sql` ❌
- `db/schema/430_emission_factors.sql` ❌
- `db/schema/435_daily_consumption_summary.sql` ❌
- `db/schema/440_external_invoices.sql` ❌
- `db/schema/445_fuel_emission_factors.sql` ❌
- `db/schema/450_generated_reports.sql` ❌
- `db/func/400_*.sql` ❌
- `db/func/420_*.sql` ❌
- `db/func/430_*.sql` ❌
- `db/func/435_*.sql` ❌
- `db/func/440_*.sql` ❌
- `db/func/445_*.sql` ❌
- `db/func/450_*.sql` ❌

**REST API:**
- `rest/app/routers/electricity_consumption.py` ❌
- `rest/app/routers/emission.py` ❌
- `rest/app/routers/emission_factor.py` ❌
- `rest/app/routers/metering_point.py` ❌
- `rest/app/routers/datahub_integration.py` ❌
- `rest/app/routers/report.py` ❌

**Scripts:**
- `scripts/emission_factors/` ❌
- `infra/docker/socks-proxy/` ❌

**Documentation:**
- `plans/` ❌

---

## Appendix B: Example - Locations as Template Pattern

The **locations** resource serves as the example pattern in the template. It demonstrates:

### Database Layer
**Schema (`db/schema/320_locations.sql`):**
```sql
CREATE TABLE locations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id UUID NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    address TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Company isolation via company_id FK
-- Demonstrates: UUID, timestamps, foreign keys, NOT NULL
```

**Functions (`db/func/320_locations.sql`):**
- `create_location()` - Demonstrates RBAC (admin/owner only)
- `get_location_by_id()` - Demonstrates company membership check
- `list_company_locations()` - Demonstrates filtering by company
- `update_location()` - Demonstrates permission checks
- `delete_location()` - Demonstrates cascading deletes

### REST API Layer
**Router (`rest/app/routers/company_location.py`):**
```python
router = APIRouter(prefix="/companies/{company_id}/locations")

@router.post("/")
async def create_location(
    company_id: UUID,
    location: LocationCreate,
    user_id: UUID = Depends(get_current_user_id),
):
    # Demonstrates nested routing, dependency injection, RBAC
    return await db_create_location(company_id, user_id, ...)
```

### Frontend Layer
**Pages:**
- `LocationList.tsx` - Table, pagination, actions
- `LocationForm.tsx` - Form, validation, submission
- `LocationDetail.tsx` - Read-only view

**Demonstrates:**
- TanStack Query for data fetching
- Form handling
- CRUD operations
- Error handling
- Loading states
- Company context usage

### Tests
**Unit Tests (`tests/unit/rest/test_company_location.py`):**
- Test each endpoint
- Mock database functions
- Test permission scenarios

**Integration Tests (`tests/integration/rest/test_company_location.py`):**
- Real database
- Complete workflows
- Multi-company isolation

---

## Appendix C: Configuration Reference

### Environment Variables (.env)

**Required:**
```bash
# Database
DATABASE_URL=postgresql://user:pass@localhost:5432/dbname

# Clerk Authentication
CLERK_SECRET_KEY=sk_test_...
CLERK_PUBLISHABLE_KEY=pk_test_...

# Application
ENVIRONMENT=development  # development | staging | production
LOG_LEVEL=INFO
```

**Optional:**
```bash
# API Configuration
API_HOST=0.0.0.0
API_PORT=8000

# Database Pool
DB_POOL_SIZE=10
DB_MAX_OVERFLOW=20

# CORS
CORS_ORIGINS=http://localhost:5173,http://localhost:3000
```

### Frontend Environment (.env in portal/)

```bash
VITE_API_BASE_URL=http://localhost:8000
VITE_CLERK_PUBLISHABLE_KEY=pk_test_...
```

---

## Appendix D: Architecture Diagrams

### System Architecture
```
┌─────────────┐
│   Portal    │ (React + Vite)
│  (Browser)  │
└──────┬──────┘
       │ HTTPS
       ▼
┌─────────────┐
│  REST API   │ (FastAPI)
│ (Cloud Run) │
└──────┬──────┘
       │ SQL
       ▼
┌─────────────┐
│ PostgreSQL  │ (Cloud SQL)
│  Database   │
└─────────────┘
```

### Multi-Tenancy Model
```
┌─────────────────────────────────────┐
│           Company A                 │
│  ┌───────┬───────┬───────┬───────┐ │
│  │Member │Member │Member │System │ │
│  └───────┴───────┴───────┴───────┘ │
│  ┌─────────────────────────────┐   │
│  │      Locations              │   │
│  │  ┌─────┐ ┌─────┐ ┌─────┐   │   │
│  │  │Loc 1│ │Loc 2│ │Loc 3│   │   │
│  │  └─────┘ └─────┘ └─────┘   │   │
│  └─────────────────────────────┘   │
└─────────────────────────────────────┘

┌─────────────────────────────────────┐
│           Company B                 │
│  ┌───────┬───────┐                 │
│  │Member │Member │                 │
│  └───────┴───────┘                 │
│  ┌─────────────────────────────┐   │
│  │      Locations              │   │
│  │  ┌─────┐                    │   │
│  │  │Loc 1│                    │   │
│  │  └─────┘                    │   │
│  └─────────────────────────────┘   │
└─────────────────────────────────────┘
```

### Database Function Flow
```
REST Endpoint
    │
    ▼
Dependency: get_current_user_id()
    │
    ▼
SQL Function: create_location(company_id, user_id, ...)
    │
    ├─► Check: User is member of company
    │   └─► SELECT FROM company_members WHERE ...
    │
    ├─► Check: User has admin/owner role
    │   └─► IF role NOT IN ('admin', 'owner') RAISE EXCEPTION
    │
    └─► Create: INSERT INTO locations
        └─► RETURN location
```

---

## Notes & Considerations

### Why Keep Locations?
- Minimal example of company-scoped resource
- Demonstrates all key patterns
- Easy to understand (not domain-specific)
- Shows CRUD operations
- Can be renamed/removed easily

### Why Remove Portal Entirely?
- Energy dashboards are too domain-specific
- Simpler to build minimal starter from scratch
- Better to show clean patterns than convert complex app
- Developers prefer minimal starting point

### Why Keep Integrations Table?
- Generic OAuth-style consent system
- Useful for any SaaS (Slack, Google, etc.)
- Shows async process workflow
- Can be removed if not needed

### Migration Strategy
- Fresh git history (no Arqe commits)
- Template starts at v1.0.0
- Users fork/clone and customize
- Could create "upgrade guide" for major changes

### Naming Considerations
- Keep "locations" or rename to "projects"?
- Keep generic terms in template
- Documentation should guide renaming

---

## Questions for Future Consideration

1. **Should we include Clerk, or make auth pluggable?**
   - Pro: Clerk is excellent, ready to use
   - Con: Might want Auth0, Supabase, etc.
   - Decision: Keep Clerk, document how to swap

2. **Should we include example domain models beyond locations?**
   - Pro: Shows more patterns
   - Con: More to remove when customizing
   - Decision: Just locations, keep it minimal

3. **Should we include the async_processes table?**
   - Pro: Useful for background jobs
   - Con: Might not be needed for simple SaaS
   - Decision: Keep it, demonstrates patterns

4. **Should we include the integrations table?**
   - Pro: Most SaaS need OAuth integrations
   - Con: Might not be needed initially
   - Decision: Keep it, shows consent workflow

5. **Monorepo or separate repos for template?**
   - Pro monorepo: Easier to maintain, atomic changes
   - Pro separate: Clearer separation
   - Decision: Single repo for template

---

**End of Plan**

This document will be archived once the template is created. The template itself will have its own comprehensive documentation.

---

## Current Status Summary (2025-11-11 · Updated)

### ✅ Phase 1 Complete: Database Layer

**What We Have:**
- **7 Core Tables:** users, companies, company_members, company_invitations, audit_log, schema_migrations, function_deployments
- **101 Passing Tests:** Full unit test coverage for all database functions
- **System Users:** Kept as lightweight automation pattern (just a role, no extra tables)
- **Ultra-Minimal:** No assumptions about locations, integrations, or background jobs
- **Production Ready:** RBAC, audit logging, invitation workflow all working

**Key Decisions Made:**
1. **Removed Locations:** Too specific - users will add their own domain resources
2. **Removed Integrations:** OAuth/consent patterns are opinionated - users add if needed
3. **Removed Async Processes:** Background job tracking makes assumptions - use your own queue
4. **Kept System Users:** Lightweight pattern for automation - no additional tables needed, just a special role
5. **Focus on Core:** Pure B2B multi-tenant foundation with company management

**Database Functions Available:**
- User management (create, get, update, delete, Clerk sync)
- Company management (create, get, update, delete, list)
- Member management (add, remove, update roles, list with RBAC)
- System user management (create, get, ensure)
- Invitation workflow (create, accept, reject, resend, expire)
- Audit logging (create, update, list with filtering)
- Migration status checking
- Health checks

### ✅ Phase 2 Complete: REST API Cleanup

**Achievements:**
- **5 Core Routers:** clerk_webhooks, company, company_member, company_invitation, user
- **Removed 9 domain routers:** All energy/emission/metering/datahub endpoints removed
- **Clean Schemas:** All Pydantic models verified - no domain-specific fields
- **No Queries Directory:** Already clean - using db_api functions directly
- **Test Infrastructure:** Removed empty scripts integration/system tests

**Testing Results:**
- ✅ `make lint-rest` - All checks passed, 25 files formatted
- ✅ `make lint-all-db-arch` - No violations found
- ✅ `make lint-service-architecture` - No issues found
- ✅ `make test-unit-rest` - **13 tests passing**
- ✅ `make test-integration-rest` - **85 tests passing** in 10.56s
- ✅ `make test-integration-migration` - **8 tests passing**
- ✅ `make test-integration` - **All integration tests passed**

**Cleanup Completed:**
- Removed `tests/integration/scripts/` (no actual tests, only fixtures)
- Removed `tests/system/scripts/` (no actual tests, only config files)
- Updated Makefile to remove all scripts test targets
- Verified all tests pass after cleanup

### ✅ Phase 4: Infrastructure & Documentation Cleanup - COMPLETE

**Infrastructure Cleanup (2025-11-11):**
- [x] **Makefile:** Removed 120+ lines (emission-factors targets, FETCHER_VENV, INTEGRATIONS_VENV refs)
- [x] **docker-compose.yaml:** Removed fetchers service (27 lines)
- [x] **CI/CD (.github/workflows/ci.yml):** Removed fetcher/integration linting, domain env vars
- [x] **Pre-commit hooks:** Updated file patterns (removed fetchers/integrations)
- [x] **conftest.py:** Removed fetcher/integration test paths

**Documentation Updates (2025-11-11):**
- [x] **README.md:** Complete rewrite as "B2B SaaS Template" (kept valuable dev principles, 232 lines)
- [x] **db/README.md:** Comprehensive template guide with examples (removed domain content, 540 lines)
- [x] **infra/README.md:** Clean GCP deployment guide (removed fetcher refs, 263 lines)
- [x] **Template plan:** Updated to reflect system users are kept

**Terraform Cleanup (2025-11-12):**
- [x] **staging/main.tf:** Removed fetchers/reports services, pilot customers config, Fingrid env vars (462 → 249 lines)
- [x] **test/main.tf:** Removed fetchers/reports services, updated to generic names (198 → 119 lines)
- [x] **production/main.tf:** Removed fetchers/reports/SOCKS services, pilot config, all domain env vars (850 → 254 lines)
- [x] **cloudbuild/rest.yaml:** Removed all Fingrid/DataHub/reports environment variables
- [x] **Generic naming:** Updated all "arqe-*" resources to "saas-template-*"
- [x] **Secret names:** Changed "arqe-clerk-*" to "clerk-*"
- [x] **Backend configs:** Updated terraform state bucket names to generic placeholders

### 🚧 Phase 3: Frontend - NOT STARTED

**Remaining Work:**
- Build minimal React frontend from scratch (see Section 5.4)
- Create CompanyContext, routing, basic pages
- Implement authentication with Clerk
- Add example CRUD pages

### 📊 Overall Progress: ~70% Complete

**Status Breakdown:**
- ✅ **Phase 1 (Database):** 100% Complete - Excellent foundation with system users
- ✅ **Phase 2 (REST API):** 100% Complete - All tests passing
- ✅ **Phase 4 (Infrastructure & Docs):** 95% Complete - All cleanup done, Terraform deferred
- ❌ **Phase 3 (Frontend):** 0% Complete - Not started

**Next Steps:**
1. Terraform cleanup (remove fetcher services from staging/production/test)
2. Frontend implementation (Phase 3)
3. Final testing and validation

**Next Milestone:** Begin Phase 3 (Frontend) or complete Phase 4 (Documentation) first
