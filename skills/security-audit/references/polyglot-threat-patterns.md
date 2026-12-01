# Polyglot Threat Vectors & Code Patterns Reference

[← Back to security-audit SKILL.md](../SKILL.md) | [← Security Auditor Agent](../../../agents/security-auditor.md)

Canonical vulnerable (`❌`) and remediated (`✅`) code patterns across **TypeScript, Python, Go, and Rust** (Domain A) and **CLI / Tooling / Platform Infrastructure** (Domain B).

---

## Domain A: Full-Stack Application Threat Vectors (`[SEC-POLY-01..05]`)

### 1. Tenancy & BOLA/IDOR (`[SEC-POLY-01]`)
Every ORM mutation (`update`, `delete`, `upsert`, `deleteMany`, `updateMany`) or sensitive query must filter by verified `tenantId` / `tenant_id` / `userId` from the authenticated session, never solely by unverified caller-supplied `id`/`slug`.

- **TypeScript (Prisma/Drizzle)**:
  ```typescript
  // ❌ IDOR: Updates resource by ID alone without verifying tenant
  export async function updateDocument(docId: string, content: string) {
    return await db.document.update({ where: { id: docId }, data: { content } });
  }
  // ✅ Secure: Strictly filters by verified session tenantId
  export async function updateDocumentSecure(docId: string, content: string) {
    const session = await getSession();
    return await db.document.update({
      where: { id: docId, tenantId: session.tenantId },
      data: { content },
    });
  }
  ```
- **Python (SQLAlchemy/Django)**:
  ```python
  # ❌ IDOR: Mutates resource by caller doc_id without tenant filter
  def update_document(doc_id: str, content: str, db: Session):
      doc = db.query(Document).filter(Document.id == doc_id).first()
      doc.content = content; db.commit()
  # ✅ Secure: Filters by doc_id and verified session.tenant_id
  def update_document_secure(doc_id: str, content: str, session: SessionData, db: Session):
      doc = db.query(Document).filter(Document.id == doc_id, Document.tenant_id == session.tenant_id).first()
      if not doc: raise NotFoundOrUnauthorized()
      doc.content = content; db.commit()
  ```
- **Go (GORM/sqlc)**:
  ```go
  // ❌ IDOR
  db.Where("id = ?", docID).Delete(&Document{})
  // ✅ Secure
  tenantID := auth.GetTenantID(ctx)
  db.Where("id = ? AND tenant_id = ?", docID, tenantID).Delete(&Document{})
  ```
- **Rust (SQLx/Diesel)**:
  ```rust
  // ❌ IDOR
  sqlx::query!("UPDATE documents SET content = $1 WHERE id = $2", content, doc_id).execute(pool).await?;
  // ✅ Secure
  sqlx::query!("UPDATE documents SET content = $1 WHERE id = $2 AND tenant_id = $3", content, doc_id, tenant_id).execute(pool).await?;
  ```

### 2. Unauthenticated Boundary Endpoints & Server Actions (`[SEC-POLY-02]`)
Every exported route, handler, or `'use server'` action must enforce explicit authentication before business logic or state mutations.

- **TypeScript (`'use server'`)**:
  ```typescript
  'use server';
  // ❌ Unauthenticated
  export async function deleteProjectAction(projectId: string) {
    return await db.project.delete({ where: { id: projectId } });
  }
  // ✅ Secure
  export async function deleteProjectActionSecure(projectId: string) {
    const session = await auth();
    if (!session?.userId) throw new Error("Unauthorized");
    return await db.project.delete({ where: { id: projectId, tenantId: session.tenantId } });
  }
  ```
- **Python (FastAPI/Flask)**:
  ```python
  # ❌ Unauthenticated
  @app.post("/projects/{project_id}/delete")
  def delete_project(project_id: str, db: Session = Depends(get_db)):
      db.query(Project).filter(Project.id == project_id).delete()
  # ✅ Secure: Injects verified auth dependency
  @app.post("/projects/{project_id}/delete")
  def delete_project_secure(project_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
      db.query(Project).filter(Project.id == project_id, Project.tenant_id == current_user.tenant_id).delete()
  ```
- **Go (Gin/Echo)**:
  ```go
  // ❌ Unauthenticated
  router.POST("/projects/:id/delete", deleteHandler)
  // ✅ Secure: Guarded by auth middleware
  authGroup := router.Group("/api", authMiddleware.RequireAuth())
  authGroup.POST("/projects/:id/delete", deleteHandler)
  ```
- **Rust (Axum/Actix)**:
  ```rust
  // ❌ Unauthenticated: Missing Claims / AuthenticatedUser extractor
  pub async fn delete_project(Path(id): Path<Uuid>, State(pool): State<PgPool>) -> StatusCode { ... }
  // ✅ Secure: Enforces AuthenticatedUser extractor
  pub async fn delete_project_secure(auth: AuthenticatedUser, Path(id): Path<Uuid>, State(pool): State<PgPool>) -> Result<StatusCode, StatusCode> { ... }
  ```

### 3. Boundary Schema Validation (`[SEC-POLY-03]`)
Parse untrusted edge inputs through runtime schemas (Zod/Valibot, Pydantic v2, `go-playground/validator`, Serde + validation) rather than blind casts or untyped dictionaries.

- **TypeScript (Zod)**:
  ```typescript
  // ❌ Blind cast
  const input = rawInput as { email: string; role: string };
  // ✅ Zod schema parse
  const CreateUserSchema = z.object({ email: z.string().email(), role: z.enum(["member", "admin"]) });
  const input = CreateUserSchema.parse(rawInput);
  ```
- **Python (Pydantic v2)**:
  ```python
  # ❌ Untyped dict
  def create_user(raw_input: dict): ...
  # ✅ Pydantic v2 BaseModel
  class CreateUserSchema(BaseModel):
      email: EmailStr
      role: Literal["member", "admin"]
  ```
- **Go (`go-playground/validator`)**:
  ```go
  // ❌ Raw map
  var input map[string]interface{}; c.BindJSON(&input)
  // ✅ Validated struct
  type CreateUserInput struct {
      Email string `json:"email" validate:"required,email"`
      Role  string `json:"role" validate:"required,oneof=member admin"`
  }
  ```
- **Rust (Serde + Validate)**:
  ```rust
  // ❌ Unvalidated Value
  let payload: serde_json::Value = serde_json::from_slice(&body)?;
  // ✅ Bounded Serde DTO
  #[derive(Deserialize, Validate)]
  pub struct CreateUserPayload { #[validate(email)] pub email: String, pub role: UserRole }
  ```

### 4. Mass Assignment Prevention (`[SEC-POLY-04]`)
Never spread, unpack (`**kwargs`, `**payload.model_dump()`), or directly bind raw inputs into persistence models; project explicit allowlisted fields.

- **TypeScript**: Use explicit destructuring `{ displayName, avatarUrl }` from schema parse instead of `data: { ...payload }`.
- **Python**: Validate with `UpdateProfileSchema.model_validate(raw_payload).model_dump(exclude_unset=True)` rather than `Model(**request.json)`.
- **Go**: Map explicit validated DTO fields instead of `c.ShouldBindJSON(&user); db.Model(&user).Updates(user)`.
- **Rust**: Use dedicated input DTOs (`UpdateProfileDTO`) with explicit column projection instead of `Json<UserEntity>`.

### 5. Client Secret & Credential Exposure (`[SEC-POLY-05]`)
Never import or serialize server secrets (`STRIPE_SECRET_KEY`, `DATABASE_URL`, `AWS_SECRET_ACCESS_KEY`, `os.environ`, Docker build `ARG` secrets) into `'use client'` modules, frontend templates, public HTTP responses, or Wasm bundles. Only expose explicit `NEXT_PUBLIC_*` / `VITE_*` publishable keys.

---

## Domain B: CLI, Tooling & Platform Infrastructure

### 6. Subprocess Injection & Unsafe Command Execution
- Avoid `shell=True` with string interpolation (`subprocess.run(f"git checkout {branch}", shell=True)`), unquoted shell variables (`$1`), or `os.system(...)`.
- Use explicit argument vectors (`subprocess.run(["git", "checkout", branch_name], check=True)`) and `"$var"` quoting in bash.

### 7. SQLite Parameter Binding & Query Injection
- Avoid f-string / `%` SQL formatting (`cursor.execute(f"SELECT * FROM tickets WHERE id = '{ticket_id}'")`).
- Always use parameterized bindings (`cursor.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,))`).

### 8. Insecure Temporary File Operations & Path Traversal
- Avoid `tempfile.mktemp()` or predictable `/tmp/<name>` paths; use `tempfile.NamedTemporaryFile` / `tempfile.TemporaryDirectory`.
- Reject path traversal (`..` resolution escaping workspace/bundle root).
