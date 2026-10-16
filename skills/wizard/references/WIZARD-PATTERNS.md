# Common Wizard Patterns & Recipes

This reference provides production-ready authoring patterns for `wizard` scripts across common real-world manual procedures.

All wizards build upon the standard library defined in [wizard-template.sh](../templates/wizard-template.sh). Author only the `run_wizard()` body beneath the `# STAGES` marker.

---

## Pattern 1: Third-Party SaaS & API Keys (e.g. Stripe)

### Scoping
- **Services**: Stripe Dashboard (Test Mode)
- **Local Persisted Values**: `STRIPE_PUBLISHABLE_KEY`, `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`
- **CI Secrets Needed**: `STRIPE_SECRET_KEY`

### Stage Implementation
```bash
run_wizard() {
TOTAL_STAGES=2
banner "Stripe Payment Setup"

# ── Stage 1: API Keys ─────────────────────────────────────────────────────
stage "Stripe: API Keys"
say "We will obtain your Stripe test keys for local development and CI testing."
open_url "https://dashboard.stripe.com/test/apikeys"
step "On the API keys dashboard, locate the 'Publishable key' (starts with pk_test_)."
ask STRIPE_PUBLISHABLE_KEY "Paste your Publishable Key:"

step "Click 'Reveal test key' on the Secret Key row, and copy it."
ask_secret STRIPE_SECRET_KEY "Paste your Secret Key:"

write_env STRIPE_PUBLISHABLE_KEY "$STRIPE_PUBLISHABLE_KEY"
write_env STRIPE_SECRET_KEY "$STRIPE_SECRET_KEY"
set_secret STRIPE_SECRET_KEY "$STRIPE_SECRET_KEY"

# ── Stage 2: Local Webhook Signing Secret ─────────────────────────────────
stage "Stripe: Webhook Secret"
say "Local webhook signature testing requires the Stripe CLI listening secret."
step "In a separate terminal, run: stripe listen --forward-to localhost:3000/api/webhooks/stripe"
step "Copy the webhook signing secret emitted by the CLI (starts with whsec_)."
ask_secret STRIPE_WEBHOOK_SECRET "Paste your Webhook Secret (or press Enter to skip):"

if [[ -n "$STRIPE_WEBHOOK_SECRET" ]]; then
  write_env STRIPE_WEBHOOK_SECRET "$STRIPE_WEBHOOK_SECRET"
fi

finish
}
```

---

## Pattern 2: Cloud Database Provisioning (e.g. Supabase / Neon)

### Scoping
- **Services**: Supabase Database Project
- **Local Persisted Values**: `DATABASE_URL`, `DIRECT_URL`, `SUPABASE_SERVICE_ROLE_KEY`
- **CI Secrets Needed**: `DATABASE_URL` (for running automated integration migrations)

### Stage Implementation
```bash
run_wizard() {
TOTAL_STAGES=2
banner "Supabase Database Provisioning"

# ── Stage 1: Project Connection Pooling ───────────────────────────────────
stage "Supabase: Connection Strings"
say "We'll configure the connection pooler string (Transaction mode) and direct connection string."
open_url "https://supabase.com/dashboard/project/_/settings/database"
step "Scroll to 'Connection Pooling' and ensure Mode is set to 'Transaction'."
step "Copy the pooled connection string (URI format)."
ask_secret DATABASE_URL "Paste the pooled DATABASE_URL:"

step "Copy the direct connection string (Port 5432) for schema migrations."
ask_secret DIRECT_URL "Paste the DIRECT_URL:"

write_env DATABASE_URL "$DATABASE_URL"
write_env DIRECT_URL "$DIRECT_URL"
set_secret DATABASE_URL "$DATABASE_URL"

# ── Stage 2: Service Role Admin Key ───────────────────────────────────────
stage "Supabase: Service Role Key"
say "Background workers and admin scripts require the privileged service role key."
open_url "https://supabase.com/dashboard/project/_/settings/api"
step "Under 'Project API keys', click 'Reveal' next to the 'service_role' key."
ask_secret SUPABASE_SERVICE_ROLE_KEY "Paste the service_role key:"

write_env SUPABASE_SERVICE_ROLE_KEY "$SUPABASE_SERVICE_ROLE_KEY"
set_secret SUPABASE_SERVICE_ROLE_KEY "$SUPABASE_SERVICE_ROLE_KEY"

finish
}
```

---

## Pattern 3: GitHub OAuth Application Setup

### Scoping
- **Services**: GitHub Developer Settings
- **Local Persisted Values**: `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, `NEXTAUTH_URL`
- **CI Secrets Needed**: None (typically mocked in CI, or shared via staging)

### Stage Implementation
```bash
run_wizard() {
TOTAL_STAGES=1
banner "GitHub OAuth App Registration"

stage "GitHub: Create OAuth App"
say "We will register a local development OAuth Application."
open_url "https://github.com/settings/applications/new"

step "Fill in the application details:"
note "  Application name: My App (Local Dev)"
note "  Homepage URL:     http://localhost:3000"
note "  Callback URL:     http://localhost:3000/api/auth/callback/github"
step "Click 'Register application'."

step "Copy the generated 'Client ID'."
ask GITHUB_CLIENT_ID "Paste the Client ID:"

step "Click 'Generate a new client secret' and copy the resulting string."
ask_secret GITHUB_CLIENT_SECRET "Paste the Client Secret:"

write_env GITHUB_CLIENT_ID "$GITHUB_CLIENT_ID"
write_env GITHUB_CLIENT_SECRET "$GITHUB_CLIENT_SECRET"
write_env NEXTAUTH_URL "http://localhost:3000"

finish
}
```

---

## Pattern 4: Irreversible Migration / Production Cutover

### Scoping
- **Objective**: One-off data schema backfill or cloud storage cutover.
- **Safety**: Uses `confirm` gates to halt execution before irreversible actions.

### Stage Implementation
```bash
run_wizard() {
TOTAL_STAGES=3
banner "Production Storage Bucket Cutover"

# ── Stage 1: Read-Only Verification ───────────────────────────────────────
stage "Cutover: Pre-flight Audit"
say "Verify that the legacy storage bucket has been switched to read-only."
open_url "https://console.cloud.google.com/storage/browser"
step "Confirm the legacy bucket ACL policy shows 'Public Read / No Write'."
if ! confirm "Is the legacy bucket verified as read-only?"; then
  warn "Halted by maintainer. Set bucket to read-only before continuing."
  exit 1
fi

# ── Stage 2: Capture Target Bucket Credentials ────────────────────────────
stage "Cutover: Target Bucket"
open_url "https://dash.cloudflare.com/?to=/:account/r2/overview"
step "Copy the new R2 Access Key ID and Secret Access Key."
ask R2_ACCESS_KEY_ID "Paste R2 Access Key ID:"
ask_secret R2_SECRET_ACCESS_KEY "Paste R2 Secret Access Key:"

write_env R2_ACCESS_KEY_ID "$R2_ACCESS_KEY_ID"
write_env R2_SECRET_ACCESS_KEY "$R2_SECRET_ACCESS_KEY"
set_secret R2_SECRET_ACCESS_KEY "$R2_SECRET_ACCESS_KEY"

# ── Stage 3: Irreversible Cutover Execution ───────────────────────────────
stage "Cutover: Trigger Synchronization"
warn "The following step initiates the irreversible background data sync."
if confirm "Do you want to launch the data backfill job now?"; then
  step "Triggering background data sync..."
  # Run non-interactive agent-safe sync script
  npm run backfill:storage
  say "Sync successfully started."
else
  note "Backfill skipped. You can trigger it manually later with: npm run backfill:storage"
fi

finish
}
```
