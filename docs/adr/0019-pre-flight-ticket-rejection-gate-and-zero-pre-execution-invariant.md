# ADR 0019: Pre-Flight Ticket Rejection Gate & Zero Pre-Execution Invariant

## Status
Accepted

## Context
In [ADR 0014](0014-single-ticket-micro-swarm-orchestration.md) and [ADR 0018](0018-hierarchical-subagent-orchestration-and-worker-context-hygiene.md), we established the Two-Stage Micro-Swarm and Hybrid Adaptive Pipeline patterns for single-ticket implementation (`/implement`). Under this architecture, the primary conversation session acts strictly as a **Pipeline Coordinator**, delegating all implementation, test execution, and code modifications to isolated worker subagents ([`agents/spec-implementer.md`](../../agents/spec-implementer.md)).

However, real-world sessions revealed an operational friction: **the primary orchestrator frequently engaged in extensive reasoning loops, executed broad test suites, and inspected dozens of codebase files prior to spawning the worker subagent**. This premature execution behavior consumed tens of thousands of tokens, repeatedly triggering Antigravity's rolling compaction (`/compact`) inside the primary session *before the subagent was even dispatched*.

Compaction in the primary orchestrator causes catastrophic loss of context:
1. Skenario penerimaan (*Given/When/Then*) diringkas secara lossy atau hilang.
2. Guardrails rekayasa (larangan `any`, ban mocking internal, boundary validation) terlupakan (*instruction drift*).
3. Structured Brief yang dikirimkan ke subagent menjadi kabur dan tidak berdasar.

### Root Cause Analysis (Hulu vs. Hilir)
Audit menyeluruh menunjukkan bahwa masalah ini bersumber dari dua kelemahan simultan:
1. **Hulu (Upstream Generator — `/to-tickets`)**:
   Tiket terkadang dihasilkan dengan metadata yang tidak cukup ketat:
   - `Seam:` hanya menunjuk direktori umum (misal `src/auth/`) bukan batas ekspor modul atau handler konkret.
   - `Verification:` menyertakan perintah pengujian yang terlalu luas (seperti `npm test` atau `./scripts/verify-build.sh`), bukan pengujian terarah (*targeted test*).
   - Tiket menampung terlalu banyak skenario penerimaan ($\ge 3$ skenario), membuat model merasa terbebani untuk langsung mendelegasikannya.
2. **Hilir (Downstream Executor — `/implement`)**:
   - `skills/implement/SKILL.md` mengandung klausul ambigu (*"Empirical Gate Pre-Flight: resolve empirical ambiguities autonomously through spike tests, /prototype, or direct code inspection"*), yang secara keliru ditafsirkan model sebagai izin untuk menjalankan test dan menganalisis kode di sesi utama.
   - Tidak adanya mekanisme validasi tiket otomatis (*Ticket Linter/Gate*). Saat menerima tiket yang kurang presisi, model mencoba "menambal" kekurangan tersebut dengan melakukan penelusuran kode dan pengujian coba-coba sendiri di sesi utama.

---

## Decision

Kami menetapkan arsitektur pertahanan ganda (**Dual-Gate Architecture: Hulu & Hilir**) untuk menjamin kebersihan konteks dan kecepatan dispatch pada `/implement`:

```mermaid
flowchart TD
    subgraph Hulu["1. Hulu: /to-tickets Quality Hardening"]
        T_GEN["Generate Tickets"] --> T_CHECK{"Targeted Seam, Targeted Test,<br/>& <=2 Scenarios per Ticket?"}
        T_CHECK -- No --> T_REF["Decompose into Tracer-Bullet Slices"]
        T_CHECK -- Yes --> T_EMIT["Emit Ticket with Concrete Metadata"]
    end

    subgraph Hilir["2. Hilir: /implement Pre-Flight Gate"]
        T_EMIT --> I_INGEST["/implement <NN> Ingestion"]
        I_INGEST --> REJ_GATE{"Pre-Flight Ticket Rejection Gate<br/>- Context line anchors present?<br/>- Concrete file/symbol Seam?<br/>- Targeted Verification command?<br/>- Given/When/Then scenarios present?"}
        REJ_GATE -- "Fail (Ambiguous/Incomplete)" --> HALT["🛑 HALT & REJECT<br/>Instruct user to run /to-tickets"]
        REJ_GATE -- "Pass (Concrete Contract)" --> ZERO_INV["Zero Primary Session Pre-Execution Invariant<br/>(Bans run_command & file reads >2)"]
        ZERO_INV --> DISPATCH["⚡ Turn 1/2: Silent Dispatch via invoke_subagent"]
        DISPATCH --> STANDBY["Standby (Context < 5k tokens)"]
    end
```

### 1. Hulu: Standarisasi Ketat Generator Tiket (`/to-tickets`)
Generator tiket pada [`skills/to-tickets/SKILL.md`](../../skills/to-tickets/SKILL.md) wajib menegakkan 3 invariant:
1. **Concrete Seam Anchor**: Nilai `Seam:` wajib mendefinisikan path file spesifik dan nama ekspor/fungsi (misal `src/auth/token-validator.ts#validateToken`), bukan direktori umum.
2. **Targeted Verification Command**: Nilai `Verification:` wajib menggunakan perintah pengujian terarah dengan selector skenario/file (misal `npm test -- tests/auth.test.ts -t "valid token" --bail 1`), bukan suite pengujian global.
3. **Tracer-Bullet Slicing Ceiling**: Setiap tiket dibatasi maksimal **1–2 skenario Given/When/Then**. Jika suatu fitur memiliki $\ge 3$ skenario, `to-tickets` wajib memecahnya menjadi tiket-tiket terpisah.

### 2. Hilir: Pre-Flight Ticket Rejection Gate pada `/implement`
Sebelum memulai eksekusi apa pun, `/implement` memvalidasi kelayakan tiket secara deterministik:
- Jika tiket tidak memiliki 4 metadata execution contracts (`Context` ber-anchor `#Lxx`, `Seam` konkret, `Verification` terarah, `Guardrails`), atau tidak memiliki skenario `Given/When/Then`:
  - **HALT & REJECT**: `/implement` dilarang keras mencoba menebak (*heuristic guessing*) atau melakukan inspeksi kode eksploratif.
  - Sesi utama langsung berhenti dengan pesan penolakan terstruktur, mengarahkan operator untuk meregenerasi tiket via `/to-tickets`.

### 3. Hilir: Zero Primary Session Pre-Execution Invariant
Diberlakukan secara mutlak pada sesi orchestrator `/implement`:
1. **Larangan Alat Uji Terminal**: Sesi utama dilarang memanggil `run_command` untuk menjalankan test runner, compiler, linter, atau skrip build sebelum subagent di-spawn.
2. **Batas Pembacaan File**: Sesi utama dibatasi membaca maksimal **2 file**: file tiket itu sendiri dan rentang baris spesifikasi (`read_file` dengan `StartLine`/`EndLine`). Dilarang membaca file implementasi codebase di sesi utama.
3. **Mandat Turn Dispatch**: Tool `invoke_subagent` WAJIB dipanggil pada Turn 1 atau Turn 2 setelah pembacaan tiket selesai, diikuti dengan silent standby.

---

## Consequences

### Positive
- **Eliminasi Total Auto-Compact pada Sesi Utama**: Sesi awal sebelum spawn subagent dijamin berukuran $<5.000$ token dengan waktu berpikir minimal.
- **Integritas Skenario Terjaga**: Skenario Given/When/Then dan guardrails diterima utuh oleh subagent tanpa degradasi kompresi.
- **Fail-Fast Ergonomics**: Tiket yang buruk tertahan di gerbang awal dalam 1 detik, mencegah pemborosan waktu dan token dalam eksplorasi buta.

### Negative
- **Toleransi Nol terhadap Tiket Ad-Hoc**: Tiket yang ditulis manual tanpa mematuhi format kontrak akan langsung ditolak oleh `/implement`, mengharuskan developer menjalankan alur formal `/to-tickets`.
