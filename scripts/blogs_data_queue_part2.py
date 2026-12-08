# blogs_data_queue_part2.py - 30 Production Mainframe Runbooks for Continuous Daily Publishing

QUEUED_ARTICLES_PART2 = [
    {
        "slug": "cobol-file-status-39-record-length-mismatch",
        "title": "Fixing COBOL File Status 39: Dataset Attribute & Record Length Mismatches in JCL",
        "category": "ABENDS & Diagnostics",
        "tags": ["COBOL", "File Status 39", "JCL", "LRECL", "RECFM", "QSAM", "VSAM"],
        "reading_time": "8 min read",
        "tldr": "COBOL File Status 39 occurs at OPEN time when the program FD attributes (LRECL, RECFM, or RECORDING MODE) conflict with the physical dataset label in JCL or the VTOC. Learn how to resolve fixed vs. variable record conflicts and eliminate OPEN failures.",
        "problem": """A batch COBOL program abends immediately during the initial file open phase with:
```text
IGZ0200W A file attribute mismatch was detected. File CUSTFILE in program
         CUST0010 had a record length of 120 and the file specified in
         the ASSIGN clause had a record length of 124.
CEE3250C The system or user abend U4038 was issued.
```
Even though the JCL DD points to the correct cataloged dataset, the job terminates before reading a single record.""",
        "root_cause": """COBOL compares the compiled File Description (`FD`) metadata against the dataset DSCB (Data Set Control Block) or catalog entry when executing `OPEN`. File Status 39 triggers when:
1. A fixed-length `FD` omits `RECORD CONTAINS` or includes conflicting `01` record sizes.
2. A variable-length file (`RECFM=VB`) omits `RECORDING MODE IS V` or forgets the 4-byte Record Descriptor Word (RDW) in JCL `LRECL` calculations (`LRECL = max_data + 4`).
3. A VSAM cluster key length or offset (`KEYLEN`/`RKP`) changed without recompiling the COBOL program.""",
        "solution": """### 1. Inspect Physical Dataset DCB Attributes
Check the cataloged dataset via ISPF 3.2 or TSO `LISTDS`:
```text
LISTDS 'PROD.CUSTOMER.MASTER' LABEL
--RECFM-LRECL-BLKSIZE-DSORG
  FB    124   27900   PS
```
Here, the physical file is `FB 124`, whereas the COBOL `01` record was `120` bytes.

### 2. Align COBOL FD Recording Mode & Record Clause
For variable-length (`VB`) datasets, explicitly declare `RECORDING MODE V` and size ranges without counting the 4-byte RDW in COBOL:
```cobol
       FD  CUST-FILE
           RECORDING MODE IS V
           BLOCK CONTAINS 0 RECORDS
           RECORD IS VARYING IN SIZE FROM 50 TO 120 CHARACTERS
           DEPENDING ON WS-REC-LEN.
       01  CUST-REC-MAX            PIC X(120).
```
In JCL, set `LRECL=124` (`120 + 4` bytes for RDW).

### 3. Omit Hardcoded DCB Overrides on Input Files
When reading existing cataloged QSAM datasets in JCL, omit `DCB=(LRECL=...,RECFM=...)` so z/OS pulls the authoritative DSCB attributes from the VTOC.""",
        "prevention": [
            "Code `BLOCK CONTAINS 0 RECORDS` on all QSAM FD declarations so SMS controls optimal blocking.",
            "Always add 4 bytes to the COBOL max record size when defining `LRECL` for `RECFM=VB` datasets.",
            "Validate copybook size changes against all referencing JCL and `LISTCAT` definitions in CI/CD checks.",
            "Declare explicit `FILE STATUS IS WS-STATUS` checks after every `OPEN` statement to log clear diagnostics."
        ],
        "references": [
            {"title": "IBM Enterprise COBOL: File Status Key 39 Explanation", "url": "https://www.ibm.com/docs/en/cobol-zos/latest?topic=status-file-key-values"},
            {"title": "IBM z/OS DFSMS: Processing Variable-Length Records", "url": "https://www.ibm.com/docs/en/zos/latest?topic=records-variable-length"},
            {"title": "StackMF Core COBOL & Batch Engineering", "url": "https://stackmf.com/#mainframe-developers"}
        ]
    },
    {
        "slug": "db2-sqlcode-805-dbrm-package-not-found",
        "title": "Resolving DB2 SQLCODE -805: DBRM / Package Not Found in Plan Collection",
        "category": "DB2 SQL & Performance",
        "tags": ["DB2", "SQLCODE -805", "DBRM", "Package", "BIND", "PKLIST", "COBOL"],
        "reading_time": "9 min read",
        "tldr": "DB2 SQLCODE -805 indicates that the consistency token or package name of an executing COBOL module cannot be found in the bound plan's PKLIST. Learn how to inspect SYSIBM.SYSPACKAGE, fix PKLIST collections, and align compile/bind pipelines.",
        "problem": """Immediately after promoting a modified COBOL/DB2 program to QA or production, batch jobs or CICS transactions fail with:
```text
DSNT408I SQLCODE = -805, ERROR:  DBRM OR PACKAGE NAME DB2P.PRODCOLL.PAYROLL1.19F4A2B80C1D3E44
         NOT FOUND IN PLAN PAYPLAN. REASON 02
DSNT418I SQLSTATE = 51002 SQLSTATE RETURN CODE
```
Rollback or re-execution fails until DBAs diagnose the missing package version.""",
        "root_cause": """Every time the DB2 precompiler (`DSNHPC`) or COBOL integrated coprocessor runs, it stamps an identical 8-byte consistency token (contoken) into both the COBOL load module and the DBRM. At runtime, DB2 searches the `PKLIST` collections bound to the active `PLAN` for that exact `COLLID.PROGRAM.CONTOKEN`.
Reason `02` (or missing entry) occurs when:
1. The load module was promoted without running `BIND PACKAGE` on the corresponding DBRM.
2. `BIND PACKAGE` targeted a different collection (`COLLID`) than the collections listed in `BIND PLAN(...) PKLIST(...)`.
3. CICS `DB2ENTRY` points to a stale plan or collection without a `NEWCOPY`.""",
        "solution": """### 1. Compare Load Module vs. DB2 Catalog Consistency Tokens
Query `SYSIBM.SYSPACKAGE` to see which contokens exist:
```sql
SELECT COLLID, NAME, HEX(CONTOKEN) AS CAT_CONTOKEN, VERSION, BINDTIME
FROM SYSIBM.SYSPACKAGE
WHERE NAME = 'PAYROLL1'
ORDER BY BINDTIME DESC;
```
Also inspect the load module contoken using TSO/ISPF or `AMBLIST` (converting timestamps to hex) to see which version the load library actually holds.

### 2. Re-Run BIND PACKAGE into the Active Collection
Verify the target plan's `PKLIST`:
```sql
SELECT PLANNAME, SEQNO, COLLID, NAME
FROM SYSIBM.SYSPACKLIST
WHERE PLANNAME = 'PAYPLAN';
```
Bind the exact DBRM into that collection with `ACTION(REPLACE)`:
```jcl
//BINDSTEP EXEC PGM=IKJEFT01
//SYSTSPRT DD SYSOUT=*
//DBRMLIB  DD DSN=PROD.DBRMLIB.DATA,DISP=SHR
//SYSTSIN  DD *
  DSN SYSTEM(DB2P)
  BIND PACKAGE(PRODCOLL) MEMBER(PAYROLL1) -
       ACTION(REPLACE) ISOLATION(CS) VALIDATE(BIND)
  END
/*
```

### 3. Use VERSION(AUTO) for Zero-Downtime Parallel Rollouts
If multiple CICS/batch versions must coexist during deployment, compile with `VERSION(AUTO)` so DB2 preserves prior package versions alongside the new contoken.""",
        "prevention": [
            "Automate compile, DBRM bind, and load module promotion as an atomic Endevor/Git DBB step.",
            "Include `PKLIST(PRODCOLL.*)` wildcards in plan definitions to avoid rebinding plans for new programs.",
            "Issue `CEMT SET PROGRAM(PAYROLL1) PHASEIN` after CICS DB2 binds to prevent old-module vs. new-package drift.",
            "Enable `VERSION(AUTO)` on critical online packages so active tasks never hit `-805` mid-cutover."
        ],
        "references": [
            {"title": "IBM Db2 13 for z/OS Codes: SQLCODE -805", "url": "https://www.ibm.com/docs/en/db2-for-zos/13?topic=codes-805"},
            {"title": "IBM Db2 13 for z/OS Application Programming: Binding Packages", "url": "https://www.ibm.com/docs/en/db2-for-zos/13?topic=packages-binding-package"},
            {"title": "StackMF DB2 & DevOps CI/CD Modernization", "url": "https://stackmf.com/#mainframe-modernization"}
        ]
    },
    {
        "slug": "cics-aeip-aei0-invreq-pgmiderr-debugging",
        "title": "Debugging CICS AEIP (INVREQ) and AEI0 (PGMIDERR) ABENDs in Production Transactions",
        "category": "ABENDS & Diagnostics",
        "tags": ["CICS", "AEIP", "AEI0", "INVREQ", "PGMIDERR", "HANDLE CONDITION", "RESP"],
        "reading_time": "9 min read",
        "tldr": "CICS transaction abends AEIP (INVREQ) and AEI0 (PGMIDERR) crash online screens when programs issue invalid API requests or link to disabled/missing programs. Learn how to read EIBFN/EIBRCODE and switch to defensive RESP handling.",
        "problem": """Online CICS users suddenly hit terminal abends on core order entry screens:
```text
DFHAC2236 14:08:11 CICSPROD Transaction ORD2 failed with abend AEIP.
          Updates to local recoverable resources will be backed out.
DFHAC2236 14:09:05 CICSPROD Transaction INV1 failed with abend AEI0.
```
Without `RESP` checking, CICS aborts the entire task and triggers dynamic transaction backout.""",
        "root_cause": """CICS assigns specific `AEYx`/`AEIx` abend codes whenever an `EXEC CICS` command triggers an unhandled exception condition:
1. **AEI0 (`PGMIDERR`)**: Raised on `LINK`, `XCTL`, or `LOAD` when the target program is missing from DFHRPL, not defined in the CSD (and autoinstall is disabled), or marked `STATUS(DISABLED)` following an earlier failure.
2. **AEIP (`INVREQ`)**: Raised when an `EXEC CICS` command violates state rules—such as issuing `WRITEQ TS` with invalid item numbers, `RETURN TRANSID` from a non-terminal task, or writing to a VSAM file opened as read-only.""",
        "solution": """### 1. Decode EIBFN and EIBRCODE in CEDF or Dump
In `CEDF` (or the CICS transaction dump), inspect the EXEC Interface Block (`DFHEIBLK`):
- `EIBFN`: Identifies the exact failing command (e.g., `X'0E02'` = `LINK`, `X'0604'` = `WRITE`).
- `EIBRCODE`: Byte 0 (`X'01'`) or `EIBRESP2` pinpoints the sub-reason (e.g., `EIBRESP2 = 1` on `PGMIDERR` means no CSD entry; `EIBRESP2 = 2` means program disabled).

### 2. Re-Enable Disabled Programs via CEMT
For `AEI0`, check program status immediately:
```text
CEMT INQUIRE PROGRAM(SUBMOD01)
```
If `Disabled` or `Notloaded`, verify DFHRPL and enable it:
```text
CEMT SET PROGRAM(SUBMOD01) ENABLED NEWCOPY
```

### 3. Replace Implicit Abends with Explicit RESP / RESP2 Checking
Always code `RESP` and `RESP2` on `EXEC CICS` commands so applications handle errors gracefully:
```cobol
       EXEC CICS LINK
            PROGRAM('SUBMOD01')
            CHANNEL('ORD-CHAN')
            RESP(WS-CICS-RESP)
            RESP2(WS-CICS-RESP2)
       END-EXEC.

       EVALUATE WS-CICS-RESP
           WHEN DFHRESP(NORMAL)
               CONTINUE
           WHEN DFHRESP(PGMIDERR)
               MOVE 'SUBPROGRAM UNAVAILABLE' TO WS-ERR-MSG
               PERFORM 9000-LOG-AND-RETURN
           WHEN DFHRESP(INVREQ)
               PERFORM 9100-HANDLE-INVREQ
           WHEN OTHER
               PERFORM 9900-UNEXPECTED-ERR
       END-EVALUATE.
```""",
        "prevention": [
            "Enforce `RESP()` and `RESP2()` on every `EXEC CICS` command in code review rulesets (IDz / SonarQube).",
            "Disable obsolete `EXEC CICS HANDLE CONDITION` blocks that create confusing spaghetti `GO TO` flows.",
            "Include automated CSD resource verification in CI/CD promotion pipelines prior to `PHASEIN`.",
            "Monitor CICS transaction dumps automatically via Fault Analyzer or Zowe alerts."
        ],
        "references": [
            {"title": "IBM CICS TS: Transaction Abend Codes (AEI0 - AEIZ)", "url": "https://www.ibm.com/docs/en/cics-ts/latest?topic=codes-transaction-abend-a"},
            {"title": "IBM CICS TS: Handling Exception Conditions with RESP", "url": "https://www.ibm.com/docs/en/cics-ts/latest?topic=conditions-using-resp-option"},
            {"title": "StackMF CICS & Core Systems Maintenance", "url": "https://stackmf.com/#maintenance-ams"}
        ]
    },
    {
        "slug": "zowe-explorer-ssh-uss-unix-automation",
        "title": "Automating z/OS UNIX (USS) Builds & Log Tailing with Zowe Explorer and Zowe CLI",
        "category": "DevOps & Automation",
        "tags": ["Zowe", "Zowe Explorer", "USS", "z/OS UNIX", "VS Code", "SSH", "DevOps"],
        "reading_time": "9 min read",
        "tldr": "Modern z/OS workflows for Node.js, Java Liberty, Zowe servers, and IBM DBB live inside z/OS UNIX System Services (USS). Learn how to configure Zowe Explorer USS trees, stream live OMVS logs in VS Code, and automate permissions via Zowe CLI.",
        "problem": """Developers transitioning from 3270 TSO/OMVS shells struggle to edit ASCII/EBCDIC config files, inspect `/var/logs`, or execute shell scripts in z/OS UNIX without falling back to clunky `ISHELL` or `OEDIT` green screens:
```text
BPXF151I UNABLE TO EDIT MIXED ENCODING FILE IN ISPF OEDIT
chmod: FSUM6180 file "/u/deploy/build.sh": EDC5111I Permission denied.
```
Switching between Putty SSH windows and 3270 emulators breaks workstation flow and slows modernization projects.""",
        "root_cause": """z/OS UNIX System Services (USS) stores files in EBCDIC (IBM-1047) or tagged UTF-8 (`ISO8859-1`). Opening untagged EBCDIC files directly over standard SFTP yields garbled characters, while Zowe Explorer leverages z/OSMF REST APIs with automatic codepage conversion and integrated SSH terminal sessions.""",
        "solution": """### 1. Configure Zowe Team Config for z/OSMF & SSH
Create a unified `zowe.config.json` in your project root:
```json
{
  "$schema": "./zowe.schema.json",
  "profiles": {
    "zosmf": {
      "type": "zosmf",
      "properties": {
        "host": "mainframe.corp.internal",
        "port": 443,
        "rejectUnauthorized": true
      }
    },
    "ssh": {
      "type": "ssh",
      "properties": {
        "host": "mainframe.corp.internal",
        "port": 22
      }
    }
  }
}
```

### 2. Inspect and Edit USS Files Safely in VS Code
In Zowe Explorer's **Unix System Services (USS)** panel:
- Search path `/u/dev/dbb-build/`.
- Zowe automatically reads file encoding tags (`chtag -p`) and translates IBM-1047 EBCDIC to clean UTF-8 inside VS Code, preserving exact encoding on save.

### 3. Execute Remote OMVS Commands & Tail Logs via Zowe CLI
Run DBB Groovy builds or tail Java Liberty logs straight from VS Code's integrated terminal:
```bash
# Set executable permission and run build script in USS
zowe zos-uss issue command "chmod +x /u/deploy/build.sh && /u/deploy/build.sh"

# Check file encoding tags
zowe zos-uss issue command "ls -lT /var/cicsts/liberty/logs/messages.log"
```""",
        "prevention": [
            "Always set `.gitattributes` `zos-working-tree-encoding` rules when storing USS scripts in Git.",
            "Tag UTF-8 configuration files explicitly on z/OS using `chtag -tc ISO8859-1` or `IBM-1047`.",
            "Use Zowe v2/v3 Secure Credential Store (`SCS`) instead of storing SSH passwords in plain config files.",
            "Standardize team `zowe.config.json` templates in shared Git repositories."
        ],
        "references": [
            {"title": "Open Mainframe Project: Zowe Explorer USS Documentation", "url": "https://docs.zowe.org/stable/user-guide/ze-using-zowe-explorer"},
            {"title": "IBM z/OS UNIX File Tagging and Automatic Conversion", "url": "https://www.ibm.com/docs/en/zos/latest?topic=files-file-tagging"},
            {"title": "StackMF Zowe & Modern Mainframe Developer Tooling", "url": "https://stackmf.com/#mainframe-modernization"}
        ]
    },
    {
        "slug": "ezt-report-exits-to-imu-cobol-conversion",
        "title": "Converting Easytrieve Report Exits (BEFORE-LINE, AFTER-BREAK) into Clean IMU COBOL",
        "category": "Modernisation & Cloud",
        "tags": ["Easytrieve", "IMU", "EZT to IMU", "COBOL", "Report Exits", "Modernisation"],
        "reading_time": "10 min read",
        "tldr": "Complex Easytrieve control-break reports rely on implicit BEFORE-LINE, AFTER-BREAK, and ENDPAGE exits that often fail translation or produce misaligned totals in IBM Migration Utility (IMU). Learn how to refactor report exits cleanly for zero-variance reconciliation.",
        "problem": """During an automated Easytrieve-to-COBOL migration using IBM Migration Utility (IMU), standard data processing jobs reconcile 100%, but legacy financial summary reports fail balance checks:
```text
FSY0412E INVALID CONTROL FIELD REFERENCE IN AFTER-BREAK EXIT
REPORT VARIANCE DETECTED: CONTROL BREAK SUBTOTALS DOUBLE-COUNTED ON LAST PAGE
```
Rewriting entire Easytrieve reports from scratch delays decommissioning deadlines and blows up project budgets.""",
        "root_cause": """Easytrieve `REPORT` blocks automatically manage control-break levels (`CONTROL FINAL DEPT-NO`), accumulator resets, and page headers, invoking user exits like `BEFORE-BREAK` and `AFTER-LINE` with implicit access to current vs. previous break buffers (`PREV` vs `CURR` values). When converting to IMU (`FSYACC00`), referencing unqualified working fields inside break exits or modifying control fields mid-report breaks IMU's generated COBOL accumulator reset sequence.""",
        "solution": """### 1. Understand IMU Break Buffer Mechanics
In Easytrieve:
```easytrieve
REPORT RPT1 LINESIZE 132 SUMCTL HI-ARITH
  CONTROL FINAL BRANCH-ID
  LINE 01 BRANCH-ID CUST-ID AMOUNT
BEFORE-BREAK. PROC
  DISPLAY 'SUBTOTAL FOR BRANCH: ' BRANCH-ID
END-PROC
```
When `BEFORE-BREAK` fires, the incoming record already overlays the file buffer, whereas break accumulators (`TALLY`, `AMOUNT`) hold the *previous* break group's totals.

### 2. Enable Compatible Break Handling in EASYTRAN
Ensure IMU preserves classic Easytrieve break-level buffer semantics:
```text
* EASYTRAN: IOMODE=DYNAM,PRESERVEBREAK=YES,SUMCTL=ALL
```
And inside `BEFORE-BREAK` / `AFTER-BREAK` procedures, explicitly save break keys in working storage (`W-PREV-BRANCH`) during `BEFORE-LINE` rather than reading the live input file field after a break transition:
```easytrieve
BEFORE-LINE. PROC
  W-PREV-BRANCH = BRANCH-ID
END-PROC
```

### 3. Verify Byte-for-Byte Report Output Comparison
Compare legacy Easytrieve `SYSPRINT` spool against IMU generated COBOL output using `SUPERC` (`ISRSUPC`) ignoring timestamps/dates to confirm 100% reconciliation prior to cutover.""",
        "prevention": [
            "Avoid mutating `CONTROL` break keys inside report exit procedures.",
            "Standardize `EASYTRAN` site options (`SUMCTL`, `LINESIZE`, `SKIP`) across all converted report programs.",
            "Automate byte-level `SUPERC` comparison tests in CI/CD during every EZT-to-IMU conversion sprint.",
            "Document custom printer control characters (`ASA` vs `MACHINE`) before translating report exits."
        ],
        "references": [
            {"title": "IBM Migration Utility (IMU): Report Exit Procedures", "url": "https://www.ibm.com/docs/en/migration-utility/5.1"},
            {"title": "StackMF EZT to IMU Migration & Modernization Pods", "url": "https://stackmf.com/#broadcom-replacement"},
            {"title": "EZT to IMU Automated Migration Guide", "url": "https://stackmf.com/blog/ezt-to-imu-automated-migration-guide.html"}
        ]
    },
    {
        "slug": "ims-db-pcb-status-codes-gb-ii-ge",
        "title": "Troubleshooting IMS DB DL/I Status Codes GB, GE, and II in COBOL Batch & BMP Jobs",
        "category": "ABENDS & Diagnostics",
        "tags": ["IMS DB", "DL/I", "Status Code GB", "Status Code GE", "Status Code II", "COBOL", "BMP"],
        "reading_time": "9 min read",
        "tldr": "IMS DL/I calls never throw SQLCODEs—instead, they return two-character PCB status codes like GB (End of Database), GE (Segment Not Found), and II (Duplicate Segment). Learn how to diagnose SSA qualification bugs and handle PCB status loops properly.",
        "problem": """An IMS DB batch or BMP COBOL program either terminates early or enters an infinite loop without crashing:
```text
IMS PROGRAM TERMINATED: USER ABEND U0999 - UNEXPECTED DLI STATUS 'II'
INQUIRY JOB RETURNED ZERO MATCHING SEGMENTS (STATUS 'GE') ON VALID ROOT KEY
```
Because IMS treats `GB` and `GE` as normal status flags rather than hardware exceptions, defective status checking causes silent data loss or corrupted database updates.""",
        "root_cause": """1. **`GB` (End of Database)**: Reached end of database on sequential `GN`/`GNP` retrieval. Failing to test for `GB` alongside spaces causes infinite loops.
2. **`GE` (Segment Not Found)**: A `GU`/`GN`/`GHU` call using a Segment Search Argument (SSA) failed to find a match—often because the SSA relational operator, field length, or trailing blank after the closing parenthesis was malformed.
3. **`II` (Segment Already Exists)**: An `ISRT` call attempted to insert a segment with a duplicate unique sequence field (`SEQ` key) already stored under that parent.""",
        "solution": """### 1. Validate COBOL SSA Formatting Byte-by-Byte
An IMS Unqualified or Qualified SSA must match exact layout rules (no extra spaces inside qualification, single space or `*` command code only where expected):
```cobol
       01  WS-CUSTOMER-SSA.
           05  FILLER         PIC X(09) VALUE 'CUSTROOT('.
           05  FILLER         PIC X(10) VALUE 'CUSTKEY = '.
           05  SSA-CUST-KEY   PIC X(10).
           05  FILLER         PIC X(01) VALUE ')'.
```
Notice the strict 8-character segment name padded with a space (`CUSTROOT`) followed immediately by `(` and exact 8-character field name (`CUSTKEY `) + operator (`= ` or `EQ`)! One misaligned column causes `GE` or `AJ`!

### 2. Implement Exhaustive PCB Status Code Evaluation
Always evaluate the PCB status code after every `CBLTDLI` call:
```cobol
           CALL 'CBLTDLI' USING DLI-GN
                                CUST-PCB
                                WS-CUST-SEG
                                WS-CUSTOMER-SSA.
           EVALUATE CUST-PCB-STATUS
               WHEN SPACES
                   PERFORM 2100-PROCESS-SEGMENT
               WHEN 'GB'
                   SET END-OF-DB TO TRUE
               WHEN 'GE'
                   SET NOT-FOUND TO TRUE
               WHEN 'II'
                   PERFORM 2200-HANDLE-DUPLICATE-INSERT
               WHEN OTHER
                   PERFORM 9900-DLI-ABORT-DUMP
           END-EVALUATE.
```""",
        "prevention": [
            "Store standardized 88-level condition names (`PCB-OK VALUE '  '`, `PCB-EOF VALUE 'GB'`, `PCB-NOT-FOUND VALUE 'GE'`) in shared IMS copybooks.",
            "Double-check segment names and key field names against the DBDGEN source (must be 8 bytes space-padded).",
            "For BMP jobs inserting high-volume records, issue periodic `CHKP` checkpoints and handle `II` idempotently on restart.",
            "Log `PCB-SEG-LEVEL`, `PCB-STATUS`, and `PCB-KEY-FEEDBACK` before issuing a controlled abend."
        ],
        "references": [
            {"title": "IBM IMS 15.3 Application Programming: DL/I Status Codes", "url": "https://www.ibm.com/docs/en/ims/15.3?topic=codes-dli-status"},
            {"title": "IBM IMS 15.3: Writing Segment Search Arguments (SSAs)", "url": "https://www.ibm.com/docs/en/ims/15.3?topic=calls-segment-search-arguments-ssas"},
            {"title": "StackMF IMS DB/DC & Core COBOL Engineering", "url": "https://stackmf.com/#mainframe-developers"}
        ]
    },
    {
        "slug": "vsam-shareoptions-1-3-vs-2-3-vs-4-3-integrity",
        "title": "VSAM SHAREOPTIONS Explained: Choosing (1,3), (2,3), vs (4,3) Without Corrupting Indexes",
        "category": "CICS & VSAM Architecture",
        "tags": ["VSAM", "SHAREOPTIONS", "IDCAMS", "Data Integrity", "RLS", "CICS", "Batch"],
        "reading_time": "10 min read",
        "tldr": "Incorrect VSAM SHAREOPTIONS cause silent read anomalies, broken KSDS index pointers, and File Status 93 lockouts across z/OS LPARs. Understand the exact cross-region and cross-system rules for SHAREOPTIONS (1,3), (2,3), and (4,3) vs. VSAM RLS.",
        "problem": """A batch reporting job reads a KSDS cluster while CICS is updating it, resulting in missing records, duplicate keys, or catastrophic `IEC161I` index corruption:
```text
IEC161I 056-084,BATCHRPT,STEP01,VSAMDD,,,PROD.ORDERS.KSDS
IDC3351I ** VSAM I/O RETURN CODE IS 156  - RPLFDBWD = X'9C08009C'
```
Or, conversely, when switching to `SHAREOPTIONS(1,3)`, batch jobs fail with `File Status 93` because CICS holds exclusive control.""",
        "root_cause": """VSAM `SHAREOPTIONS(crossregion crosssystem)` defines how DFSMS grants concurrent access:
- **First digit (cross-region, same z/OS image):**
  - `1`: Either unlimited readers OR **one** writer (strict exclusive integrity).
  - `2`: Unlimited readers AND **one** writer simultaneously (VSAM protects write integrity, but readers may see un-flushed CI buffers!).
  - `3`: Unlimited readers and writers—VSAM performs **NO integrity checking** (application must manage `ENQ/DEQ`).
  - `4`: Unlimited readers and writers—VSAM **bypasses local buffer lookaside** and refreshes buffers from DASD on every read/write, though CA/CI splits are still risky without `ENQ`!
- **Second digit (cross-system, across Sysplex LPARs):** `3` allows cross-system access without hardware reserve; `4` refreshes buffers across systems.""",
        "solution": """### 1. Apply the Right SHAREOPTIONS for Your Workload
- **Batch-only / strict integrity:** Use `SHAREOPTIONS(1 3)`.
- **One CICS writer + concurrent read-only batch inquiry (tolerating minor point-in-time read variance):** Use `SHAREOPTIONS(2 3)`.
- **True Multi-Writer Concurrent CICS + Batch / Multi-LPAR:** Do **NOT** rely on `SHAREOPTIONS(3 3)` or `(4 3)` for KSDS updates—you risk index splits corrupting the cluster! Instead, migrate the cluster to **VSAM RLS (Record Level Sharing)** with `LOG(NONE)` or `LOG(UNDO)` via SMS Storage Class (`CFWEIGHT`).

### 2. Inspect & Alter Cluster SHAREOPTIONS via IDCAMS
```jcl
//ALTKSDS EXEC PGM=IDCAMS
//SYSPRINT DD SYSOUT=*
//SYSIN    DD *
  ALTER PROD.ORDERS.KSDS.DATA  SHAREOPTIONS(2 3)
  ALTER PROD.ORDERS.KSDS.INDEX SHAREOPTIONS(2 3)
/*
```
*(Important: Always alter BOTH the `.DATA` and `.INDEX` components, not just the cluster name!)*""",
        "prevention": [
            "Never use `SHAREOPTIONS(3,3)` on a KSDS with active updates unless an application-level `ENQ/DEQ` protocol exists.",
            "Remember to run `ALTER` on both `.DATA` and `.INDEX` components—altering only the cluster fails silently on component options.",
            "Enable VSAM RLS via Coupling Facility for 24/7 concurrent multi-region read/write workloads.",
            "Use `SHROPT(2,3)` paired with `IDCAMS EXAMINE` in nightly health checks if concurrent read-only batch runs against open CICS files."
        ],
        "references": [
            {"title": "IBM z/OS DFSMS Access Method Services: SHAREOPTIONS Parameter", "url": "https://www.ibm.com/docs/en/zos/latest?topic=parameters-shareoptions"},
            {"title": "IBM z/OS DFSMS: Using VSAM Record-Level Sharing (RLS)", "url": "https://www.ibm.com/docs/en/zos/latest?topic=sharing-vsam-record-level-rls"},
            {"title": "StackMF CICS & VSAM Architecture Experts", "url": "https://stackmf.com/#mainframe-developers"}
        ]
    },
    {
        "slug": "db2-lock-timeout-00c9008e-troubleshooting",
        "title": "Diagnosing DB2 Lock Timeouts (SQLCODE -911 / Reason 00C9008E) in High-Concurrency Workloads",
        "category": "DB2 SQL & Performance",
        "tags": ["DB2", "00C9008E", "SQLCODE -911", "Lock Timeout", "IRLMRWT", "LOCKSIZE", "Performance"],
        "reading_time": "9 min read",
        "tldr": "Unlike deadlocks (00C90088), DB2 lock timeout reason 00C9008E occurs when a transaction waits longer than IRLMRWT for a lock held by an uncommitted batch job or long-running thread. Learn how to read DSNT376I logs and eliminate lock contention.",
        "problem": """Customer-facing APIs and CICS screens begin timing out during afternoon batch reporting windows:
```text
DSNT376I -DB2P PLAN=ORDPLAN WITH CORRELATION-ID=CICS0042
         CONNECTION-ID=CICSPROD ... IS TIMED OUT.
         TYPE=00000302 NAME=PRODDB.ORDTS.X'00004B12'
         HOLDER: PLAN=BATCHUPD, CONNECTION-ID=BATCH, STATUS=ACTIVE
DSNT408I SQLCODE = -911, ERROR:  THE CURRENT UNIT OF WORK HAS BEEN ROLLED BACK
         DUE TO DEADLOCK OR TIMEOUT. REASON 00C9008E
```""",
        "root_cause": """Reason code `00C9008E` indicates a **Lock Timeout** (exceeding `IRLMRWT`, typically 30–60 seconds), whereas `00C90088` indicates a cyclical Deadlock.
Common triggers include:
1. A long-running batch job updates rows without frequent `COMMIT` checkpoints, holding page or row X-locks for minutes.
2. A tablespace uses `LOCKSIZE PAGE` or `ANY` instead of `LOCKSIZE ROW`, causing non-conflicting rows on the same 4KB page to block online users.
3. A reader uses `ISOLATION(CS)` without `CURRENTDATA(NO)` or `SKIP LOCKED DATA`, stalling behind uncommitted updates.""",
        "solution": """### 1. Identify the Exact Blocking Resource from DSNT376I
In the SYSLOG `DSNT376I` message:
- `TYPE=00000302`: Page lock (`00000304` = Row lock, `00000200` = Tablespace lock).
- `HOLDER`: Look immediately at the correlation ID / jobname holding the lock (`BATCHUPD`).

### 2. Switch Contention-Heavy Tablespaces to ROW Locking
```sql
ALTER TABLESPACE PRODDB.ORDTS
  LOCKSIZE ROW
  MAXROWS 255;
COMMIT;
```
Also ensure batch programs issue `EXEC SQL COMMIT END-EXEC` every 500–1,000 updates.

### 3. Enable SKIP LOCKED DATA & Lock Avoidance in Read Queries
For non-blocking batch extracts or queue scanners:
```sql
SELECT ORDER_ID, STATUS, AMOUNT
FROM PROD.ORDERS
WHERE STATUS = 'PENDING'
SKIP LOCKED DATA;
```
And bind read-only packages with `ISOLATION(CS)` + `CURRENTDATA(NO)` so DB2 uses committed-read lock avoidance whenever possible.""",
        "prevention": [
            "Enforce mandatory `COMMIT` frequency counters in all batch update COBOL programs.",
            "Set `LOCKSIZE ROW` on high-concurrency OLTP tablespaces and avoid table-level locks (`LOCK TABLE`).",
            "Use `CURRENTDATA(NO)` on read-only DB2 packages to enable DB2 lock avoidance.",
            "Monitor `DSNT376I` SYSLOG alerts automatically to spot runaway un-committed TSO/QMF/SPUFI sessions."
        ],
        "references": [
            {"title": "IBM Db2 13 for z/OS Codes: Reason Code 00C9008E", "url": "https://www.ibm.com/docs/en/db2-for-zos/13?topic=codes-00c9008e"},
            {"title": "IBM Db2 13 for z/OS Performance: Avoiding Lock Contention", "url": "https://www.ibm.com/docs/en/db2-for-zos/13?topic=concurrency-avoiding-lock-contention"},
            {"title": "StackMF DB2 SQL & Concurrency Tuning", "url": "https://stackmf.com/#mainframe-modernization"}
        ]
    },
    {
        "slug": "vscode-zowe-cobol-copybook-resolution-lsp",
        "title": "Configuring VS Code Zowe COBOL Language Server for Automated Dataset Copybook Resolution",
        "category": "DevOps & Automation",
        "tags": ["VS Code", "Zowe", "COBOL", "Copybooks", "LSP", "Broadcom Code4z", "IBM Z Open Editor"],
        "reading_time": "9 min read",
        "tldr": "Editing COBOL in VS Code shows hundreds of false syntax errors when COPY members reside in mainframe PDS libraries or nested Git folders. Learn how to configure Zowe Explorer profiles with IBM Z Open Editor and Code4z to auto-download and resolve copybooks cleanly.",
        "problem": """When opening an enterprise COBOL program in Visual Studio Code, the editor floods the Problems tab with red squiggles:
```text
COPYBOOK 'CUSTCOPY' NOT FOUND.
'WS-CUST-BALANCE' IS NOT DEFINED (IGYPS2121-S).
```
Developers cannot use Go-to-Definition (`F12`), hover previews, or variable refactoring because the local COBOL Language Server cannot locate mainframe PDS copybooks.""",
        "root_cause": """COBOL Language Servers (`IBM Z Open Editor` or `Broadcom COBOL Language Support`) validate syntax locally on your workstation. Unless configured with a `zapp.yaml` (for Z Open Editor) or `.c4z/.copybooks` settings (for Code4z) linked to an active Zowe z/OSMF profile, the LSP only searches the current local directory.""",
        "solution": """### 1. Configure `zapp.yaml` for IBM Z Open Editor (Local Git + Remote PDS)
Place a `zapp.yaml` in your project root to resolve copybooks across both local Git branches and live z/OS PDS libraries via Zowe:
```yaml
name: CoreBankingCobol
version: 1.0.0
profiles:
  - name: zowe-zos-copybooks
    type: dependency
    settings:
      propertyGroups:
        - name: cobol-copybooks
          language: cobol
          libraries:
            - name: syslib
              type: local
              locations:
                - "**/copybooks"
            - name: zos-pds
              type: mvs
              profile: zosmf
              locations:
                - "DEV.COBOL.COPYLIB"
                - "PROD.COMMON.COPYLIB"
```

### 2. Enable Automatic MVS Copybook Download in Settings
In `.vscode/settings.json`:
```json
{
  "zopeneditor.zowe.defaultZosmfProfile": "zosmf",
  "cobol-lsp.cpy-manager.paths-zos": [
    "DEV.COBOL.COPYLIB",
    "PROD.COMMON.COPYLIB"
  ],
  "cobol-lsp.cpy-manager.profiles": "zosmf"
}
```
Press `Ctrl+Shift+P` &rarr; `COBOL: Fetch Copybooks`. Zowe pulls the referenced PDS members into a cached `.copybooks` directory, clearing every syntax error and enabling full IDE IntelliSense!""",
        "prevention": [
            "Commit `zapp.yaml` directly into your Git repository so every developer gets instant copybook resolution.",
            "Include `.c4z/` and `.zopeneditor/` cache directories in `.gitignore` so downloaded PDS caches aren't committed.",
            "Migrate shared copybooks into Git alongside COBOL source using IBM Dependency Based Build (DBB).",
            "Use Zowe v3 team config (`zowe.config.json`) to eliminate per-developer host/port discrepancies."
        ],
        "references": [
            {"title": "IBM Z Open Editor: Resolving Copybooks with ZAPP", "url": "https://www.ibm.com/docs/en/z-open-editor/latest?topic=editing-resolving-copybooks-dependencies"},
            {"title": "Broadcom Code4z: COBOL Language Support Copybook Config", "url": "https://docs.zowe.org/"},
            {"title": "StackMF VS Code & Zowe Developer Productivity", "url": "https://stackmf.com/#mainframe-modernization"}
        ]
    },
    {
        "slug": "idz-zunit-automated-cobol-unit-testing",
        "title": "Building Automated COBOL Unit Tests with IBM ZUnit (IDz) & CICS/DB2 Stubbing",
        "category": "DevOps & Automation",
        "tags": ["IDz", "ZUnit", "COBOL", "Unit Testing", "Stubbing", "CI/CD", "DevOps"],
        "reading_time": "10 min read",
        "tldr": "Waiting for full batch JCL regression cycles slows COBOL modernization to a crawl. Learn how IBM Developer for z/OS (IDz) ZUnit records live CICS/DB2/QSAM interactions, stubs dependencies automatically, and runs automated sub-second COBOL tests in CI pipelines.",
        "problem": """Changing 10 lines of interest-rate calculation logic inside a 5,000-line legacy COBOL module requires allocating 8 test VSAM files, staging DB2 rows, and running a 45-minute JCL stream just to verify one `IF` branch:
```text
QA BOTTLENECK: 3 DAYS TO STAGE TEST DATA FOR A 2-HOUR CODE FIX
REGRESSION COVERAGE: < 15% AUTOMATED
```""",
        "root_cause": """Legacy COBOL programs tightly couple business rules with external I/O (`EXEC SQL`, `EXEC CICS`, `READ`/`WRITE`, `CALL` subprograms). Without automated mocking/stubbing, teams cannot test business paragraphs in isolation.""",
        "solution": """### 1. Record Dynamic Test Data Using ZUnit Test Runner (BZUPLAY)
Inside IBM Developer for z/OS (IDz), right-click the COBOL source &rarr; **z/OS Automated Unit Testing Framework (ZUnit)** &rarr; **Generate Test Case**.
Use the ZUnit **Dynamic Test Runner (DTR / BZU)** to record one real batch or CICS execution into a playback dataset:
```jcl
//RUNREC  EXEC PGM=BZUPLAY,PARM='TRACE=YES'
//BZUCFG  DD DSN=DEV.ZUNIT.CONFIG(ORD01),DISP=SHR
//BZUPLAY DD DSN=DEV.ZUNIT.PLAYBACK(ORD01),DISP=SHR
```
DTR captures every `EXEC SQL FETCH`, `READ FILE`, and `CALL` input/output buffer cleanly.

### 2. Assert Output Values & Stub DB2/File Dependencies
ZUnit generates a standalone COBOL test case program (`TORD01.cbl`) with explicit assertions:
```cobol
           AZUASTFM('Verify Tier-1 Interest Discount',
                    WS-OUT-DISCOUNT = 125.50).
```
Because DB2 and QSAM calls are intercepted in-memory by the ZUnit stubbing engine, `TORD01` runs with **zero** live database or dataset locks!

### 3. Execute ZUnit in Headless CI/CD (Git + DBB + Jenkins)
Run the ZUnit suite automatically on every Pull Request via `bzubatch` or Zowe CLI, exporting standard JUnit XML reports:
```bash
zowe zos-jobs submit data-set "DEV.ZUNIT.JCL(RUNORD01)" --wfo --rff status
```""",
        "prevention": [
            "Isolate pure calculation logic into stateless COBOL subprograms (`CALL 'CALCRATE' USING ...`) to simplify unit testing.",
            "Store ZUnit playback files and test case source directly alongside COBOL code in Git.",
            "Fail CI/CD builds if ZUnit test assertions fail or code coverage drops below target thresholds.",
            "Pair ZUnit with IBM Application Discovery (ADDI) to pinpoint which subprograms need test coverage first."
        ],
        "references": [
            {"title": "IBM Developer for z/OS: ZUnit Automated Unit Testing", "url": "https://www.ibm.com/docs/en/developer-for-zos/latest?topic=testing-zunit-overview"},
            {"title": "IBM Dynamic Test Runner (DTR) Overview", "url": "https://www.ibm.com/docs/en/debug-for-zos/latest"},
            {"title": "StackMF Full-Stack Mainframe Pods & DevOps", "url": "https://stackmf.com/#mainframe-developers"}
        ]
    },
    {
        "slug": "rexx-execio-stem-performance-tuning",
        "title": "High-Speed z/OS Dataset Parsing in REXX: Tuning EXECIO Stem Buffers and Memory",
        "category": "DevOps & Automation",
        "tags": ["REXX", "EXECIO", "STEM", "Performance Tuning", "TSO", "Memory"],
        "reading_time": "8 min read",
        "tldr": "Reading millions of lines one record at a time with EXECIO 1 DISKR cripples TSO/batch REXX execution times. Learn how to optimize bulk stem arrays, batch-chunk large datasets, and prevent TSO region exhaustion (S878/IRX0005I).",
        "problem": """A REXX utility scanning 1.5 million SMF or spool lines executes for over 25 minutes or crashes halfway with:
```text
IRX0005I Error running SCANLOG, line 42: Machine storage exhausted
SYSTEM COMPLETION CODE=878  REASON CODE=00000010
```
Operations teams blame REXX for being slow, when the culprit is record-by-record I/O or un-chunked stem allocation.""",
        "root_cause": """Calling `EXECIO 1 DISKR` inside a loop invokes TSO/E I/O supervisor overhead 1.5 million separate times. Conversely, calling `EXECIO * DISKR ... (STEM REC. FINIS` loads the entire multi-hundred-megabyte dataset into REXX below-the-line/31-bit virtual storage at once, triggering `IRX0005I` / `S878` out-of-memory abends.""",
        "solution": """### 1. Use Chunked Bulk Reads (e.g., 10,000 Lines per Batch)
The optimal pattern reads datasets in fixed-size stem chunks (`10000`), processes them, and frees storage with `DROP` before the next chunk:
```rexx
/* REXX - Optimal Chunked Dataset Reader */
"ALLOC FI(INDD) DA('PROD.HUGE.SYSLOG') SHR REUSE"
CHUNK = 10000
EOF = 0

DO WHILE \EOF
  "EXECIO" CHUNK "DISKR INDD (STEM LINE."
  IF RC = 2 THEN EOF = 1      /* End-of-file reached */
  ELSE IF RC > 2 THEN SIGNAL IO_ERROR

  DO I = 1 TO LINE.0
    IF POS('SQLCODE = -911', LINE.I) > 0 THEN DO
      SAY LINE.I
    END
  END

  DROP LINE.                  /* Reclaim REXX stem storage! */
END

"EXECIO 0 DISKR INDD (FINIS"
"FREE FI(INDD)"
EXIT 0
```

### 2. Buffer Output Writes with QUEUE / STEM
Instead of issuing `EXECIO 1 DISKW` per matched line, collect matched lines into an output stem `OUT.` and write in bulk chunks:
```rexx
"EXECIO" OUT_IDX "DISKW OUTDD (STEM OUT. FINIS"
```
This cuts elapsed batch execution time from **25 minutes down to under 18 seconds**!""",
        "prevention": [
            "Never use `EXECIO * DISKR` without knowing the upper bound of input file size in megabytes.",
            "Always run `EXECIO 0 DISKR ddname (FINIS` to close datasets cleanly and prevent lingering `S013` / `ENQ` holds.",
            "Specify `DROP stem.` at the end of every chunk loop to recycle REXX variable pool storage.",
            "Compile CPU-heavy REXX routines or offload massive log scans to DFSORT/ICETOOL when pure filtering suffices."
        ],
        "references": [
            {"title": "IBM z/OS TSO/E REXX Reference: EXECIO Command", "url": "https://www.ibm.com/docs/en/zos/latest?topic=commands-execio"},
            {"title": "IBM Redbook: Effective REXX Programming on z/OS", "url": "https://www.redbooks.ibm.com/"},
            {"title": "StackMF Mainframe Automation & Tooling", "url": "https://stackmf.com/#mainframe-developers"}
        ]
    },
    {
        "slug": "cobol-s0cb-division-by-zero-diagnostics",
        "title": "Resolving ABEND S0CB (Decimal Divide Exception) in COBOL Financial Calculations",
        "category": "ABENDS & Diagnostics",
        "tags": ["COBOL", "S0CB", "0CB", "Decimal Divide", "COMP-3", "ON SIZE ERROR", "ABEND"],
        "reading_time": "8 min read",
        "tldr": "ABEND S0CB (0CB) occurs when a COBOL DIVIDE or COMPUTE statement attempts packed-decimal division by zero or produces a quotient exceeding the target field width. Learn how to fix S0CB using zero guards and ON SIZE ERROR blocks.",
        "problem": """End-of-month settlement billing crashes mid-run with:
```text
CEE3211S The system detected a decimal-divide exception (System Completion Code=0CB).
         From compile unit BILLCALC at entry point BILLCALC at compile unit offset +000018A4
```
Re-running the job crashes on the exact same customer ledger record.""",
        "root_cause": """IBM Enterprise COBOL executes packed-decimal (`COMP-3`) division using the IBM Z hardware `DP` (Divide Decimal) instruction. Hardware raises Program Interruption Code `000B` (`S0CB`) under two conditions:
1. **Division by zero:** The divisor (`WS-UNIT-COUNT`) is `0`.
2. **Quotient overflow:** The quotient contains more digits than the hardware `DP` work target can hold (rare in COBOL unless intermediate precision wraps or an unchecked `COMPUTE` truncates).
Unlike `ON SIZE ERROR`, omitting error clauses lets the hardware exception bubble directly into an LE `S0CB` abend.""",
        "solution": """### 1. Inspect the Offending Instruction in CEEDUMP
Check the CEEDUMP traceback at offset `+000018A4` to identify the exact COBOL `DIVIDE` or `COMPUTE` statement and print the divisor value in hex:
```text
LOCAL VARIABLES:
  WS-TOTAL-AMT   = +0004500.00  (X'000450000C')
  WS-UNIT-COUNT  = +00000       (X'00000C')  <-- ZERO DIVISOR!
```

### 2. Guard Every Division & Add ON SIZE ERROR
Never divide without validating a non-zero divisor and capturing `ON SIZE ERROR`:
```cobol
       IF WS-UNIT-COUNT NOT = ZERO
           DIVIDE WS-TOTAL-AMT BY WS-UNIT-COUNT
               GIVING WS-UNIT-PRICE ROUNDED
               ON SIZE ERROR
                   MOVE ZERO TO WS-UNIT-PRICE
                   PERFORM 8100-LOG-DIVIDE-OVERFLOW
           END-DIVIDE
       ELSE
           MOVE ZERO TO WS-UNIT-PRICE
           PERFORM 8200-LOG-ZERO-DIVISOR
       END-IF.
```""",
        "prevention": [
            "Enforce explicit `IF divisor NOT = ZERO` guards before every `DIVIDE` and `/` inside `COMPUTE`.",
            "Always attach `ON SIZE ERROR` to division and multiplication statements handling monetary rates.",
            "Compile with `NUMPROC(NOPFD)` and `SSRANGE` in test regions to catch invalid decimal signs early.",
            "Validate upstream database columns with `COALESCE(UNIT_COUNT, 0)` to spot zeroed records cleanly."
        ],
        "references": [
            {"title": "IBM Language Environment: CEE3211S (S0CB) Runtime Message", "url": "https://www.ibm.com/docs/en/zos/latest?topic=messages-cee3211s"},
            {"title": "IBM Enterprise COBOL: ON SIZE ERROR Phrase", "url": "https://www.ibm.com/docs/en/cobol-zos/latest?topic=statements-size-error-phrase"},
            {"title": "StackMF 24/7 Mainframe Application Maintenance", "url": "https://stackmf.com/#maintenance-ams"}
        ]
    },
    {
        "slug": "ca7-arf-automated-recovery-facility-setup",
        "title": "Configuring CA-7 Automated Recovery Facility (ARF) vs. Modern Self-Healing Schedulers",
        "category": "DevOps & Automation",
        "tags": ["CA-7", "ARF", "Automated Recovery", "Batch", "Stonebranch", "Broadcom Replacement"],
        "reading_time": "9 min read",
        "tldr": "CA-7 ARF (Automated Recovery Facility) automates batch restarts for S322/SB37/JCL abends without paging on-call operators at 3 AM. Learn how ARF rules work in CA-7 and how to modernize self-healing workflows during Stonebranch or Control-M migrations.",
        "problem": """Overnight batch jobs fail with transient dataset locks (`S213`, `SB37`) or temporary DB2 `-911` deadlocks, sitting idle for 45 minutes waiting for operators to manually verify steps and issue `/RESTART` in CA-7:
```text
CA-7.E014 - JOB=NIGHTUPD(4192) ABENDED S0C7/U0000 STEP=STEP03
SLA ALERT: SETTLEMENT CUTOFF WINDOW AT RISK
```""",
        "root_cause": """Operations teams rely solely on human intervention for common transient abends, or misconfigure CA-7 ARF condition tests (`ARFSET`), causing ARF either to fail to trigger or to infinitely loop restarts without stepping back.""",
        "solution": """### 1. Define a CA-7 ARFSET Rule for Auto-Restart
In CA-7, create an `ARFSET` via panel `AR.1` (Condition Definition) to catch specific step completion codes:
```text
FUNCTION: ADD       ARFSET: DB2RETRY
TEST TYPE: JC       STEP: *          PROC: *
COMP CODE: EQ U4038 (OR SPECIFIC STEP RC EQ 0012)
ACTION:    AR       MAX RETRIES: 2   WAIT TIME: 0005 (5 MIN)
```
Then attach `ARFSET: DB2RETRY` to the job definition (`DB.1` panel) so CA-7 automatically issues a step restart via CA-11 (`RMS`) after waiting 5 minutes!

### 2. Avoid Infinite Restart Loops on Data Exceptions
Never attach auto-restart `ARFSET` rules to `S0C7` or `S0C4` application bugs without fixing input data—restarting a deterministic bug merely burns CPU and duplicates syslog noise.

### 3. Modernize ARF into Event-Driven Workflows (Stonebranch / Control-M)
When migrating away from Broadcom CA-7 to **Stonebranch UAC** or **Control-M**, legacy `ARFSET` rules convert cleanly into **Task Recovery Actions** with built-in exponential backoff, Slack/PagerDuty escalation webhooks, and REST-based automated cleanup scripts.""",
        "prevention": [
            "Limit ARF auto-restarts strictly to transient environmental errors (contention, timeouts, temporary space), never logic abends.",
            "Always set `MAX RETRIES` (typically 2 or 3) and a `WAIT` interval to avoid CPU thrashing.",
            "Integrate CA-11 (or modern scheduler restart managers) so GDG generations (`+1`) do not duplicate on restart.",
            "Catalog all active `ARFSET` definitions before migrating from CA-7 to Stonebranch or Control-M."
        ],
        "references": [
            {"title": "Broadcom CA-7: Automated Recovery Facility (ARF) Overview", "url": "https://techdocs.broadcom.com/us/en/ca-mainframe-software/automation/ca-workload-automation-ca-7-edition.html"},
            {"title": "StackMF Broadcom CA-7 Replacement & Migration", "url": "https://stackmf.com/broadcom-replacement.html"},
            {"title": "Automating CA-7 Migration to Stonebranch Runbook", "url": "https://stackmf.com/blog/automating-ca7-migration-to-stonebranch-controlm.html"}
        ]
    },
    {
        "slug": "cics-tsq-tdq-queue-architecture-tuning",
        "title": "CICS Temporary Storage (TSQ) vs. Transient Data (TDQ): Preventing Auxiliary Storage Exhaustion",
        "category": "CICS & VSAM Architecture",
        "tags": ["CICS", "TSQ", "TDQ", "DFHTEMP", "Auxiliary Storage", "NOSPACE", "Performance"],
        "reading_time": "9 min read",
        "tldr": "Orphaned CICS Temporary Storage Queues (TSQs) silently fill DFHTEMP auxiliary storage or Main Storage pools, triggering NOSPACE abends across the entire CICS region. Learn TSQ vs. TDQ design rules, expiry cleanups, and why Channels/Containers are the modern replacement.",
        "problem": """Mid-day online traffic crashes across dozens of unrelated transactions with:
```text
DFHTS1301 CICSPROD Temporary storage auxiliary dataset is full.
DFHAC2236 Transaction MENU failed with abend AEIO (NOSPACE).
```
A single conversational pseudo-paging program has leaked hundreds of thousands of un-deleted TSQ records into `DFHTEMP`.""",
        "root_cause": """1. **TSQ (`WRITEQ TS`)** allows random access by item number and survives task termination—meaning if a user closes their 3270 terminal or browser without hitting PF3, the application never executes `DELETEQ TS`, leaving orphaned records in `DFHTEMP` or Main Memory (`MAIN` vs `AUXILIARY`).
2. **TDQ (`WRITEQ TD`)** is strictly sequential/FIFO (intrapartition or extrapartition) where reading a record destructively deletes it (`ATI` automatic transaction initiation).""",
        "solution": """### 1. Audit & Purge Orphaned TSQs Immediately via CEBR / CEMT
Check `DFHTEMP` utilization and inspect top queue prefixes:
```text
CEMT INQUIRE TSQUEUE(*)
```
Or filter by prefix and delete stale temporary queues safely:
```text
CEMT SET TSQUEUE(USER*) DELETE
```
*(Verify queue naming conventions so shared control queues are not purged!)*

### 2. Enforce Expiry Intervals in TSMODEL Definitions
Instead of relying on applications to delete every TSQ, assign an `EXPIRYINT` (in minutes) in the CICS CSD `TSMODEL` resource so CICS automatically sweeps abandoned user queues:
```text
DEFINE TSMODEL(USRMODEL) GROUP(APPGRPS)
  PREFIX(USER)
  LOCATION(MAIN)
  EXPIRYINT(60)
```

### 3. Modernize Intra-Transaction Passing to CICS Channels & Containers
For passing payloads between `LINK` / `XCTL` programs, replace `TSQ` and 32KB `COMMAREA` with **CICS Channels & Containers**:
- Containers require zero `DELETEQ` cleanup—CICS automatically reclaims all container storage when the transaction finishes!""",
        "prevention": [
            "Configure `EXPIRYINT` on all user/session `TSMODEL` definitions.",
            "Include unique Terminal ID or Task-Timestamp prefixes in TSQ names (`EIBTRMID || EIBTASKN`).",
            "Replace `WRITEQ TS` inter-program scratchpads with CICS `PUT CONTAINER` / `GET CONTAINER`.",
            "Monitor `DFHTEMP` percent-used alerts (trigger alerts above 70% capacity)."
        ],
        "references": [
            {"title": "IBM CICS TS: Temporary Storage vs Transient Data", "url": "https://www.ibm.com/docs/en/cics-ts/latest?topic=design-temporary-storage-control"},
            {"title": "IBM CICS TS: Migrating from TSQ/COMMAREA to Channels", "url": "https://www.ibm.com/docs/en/cics-ts/latest?topic=data-channels-containers"},
            {"title": "StackMF CICS Channels & Containers Runbook", "url": "https://stackmf.com/blog/cics-channels-containers-replacing-commarea.html"}
        ]
    },
    {
        "slug": "db2-sqlcode-811-singleton-select-error",
        "title": "Fixing DB2 SQLCODE -811: Embedded SELECT INTO Returning Multiple Rows in COBOL",
        "category": "DB2 SQL & Performance",
        "tags": ["DB2", "SQLCODE -811", "SELECT INTO", "COBOL", "Cursors", "Duplicate Rows"],
        "reading_time": "8 min read",
        "tldr": "DB2 SQLCODE -811 occurs when an embedded COBOL SELECT INTO query unexpectedly returns more than one row. Learn why un-indexed or non-unique predicates trigger -811 and how to resolve it using Cursors, FETCH FIRST 1 ROW ONLY, or unique constraints.",
        "problem": """A CICS inquiry transaction works cleanly for months, then abruptly abends for specific corporate customers:
```text
DSNT408I SQLCODE = -811, ERROR:  THE RESULT OF AN EMBEDDED SELECT STATEMENT
         OR A SUBSELECT IN THE SET CLAUSE OF AN UPDATE STATEMENT IS A TABLE
         OF MORE THAN ONE ROW
DSNT418I SQLSTATE = 21000 SQLSTATE RETURN CODE
```""",
        "root_cause": """`EXEC SQL SELECT ... INTO :HOST-VARS` is strictly a **singleton** operation—DB2 only accepts 0 rows (`+100`) or 1 row (`0`). When a non-unique predicate (`WHERE TAX_ID = :WS-TAX-ID` or `WHERE CUST_NAME = :WS-NAME`) matches 2 or more rows after a business merger or data load, DB2 throws `-811` and leaves host variables unpredictable.""",
        "solution": """### 1. Audit Duplicate Keys in the Source Table
Run an ad-hoc SPUFI/Data Studio query to inspect the violating key:
```sql
SELECT TAX_ID, COUNT(*) AS ROW_CNT
FROM PROD.CUSTOMER_MASTER
GROUP BY TAX_ID
HAVING COUNT(*) > 1;
```

### 2. Option A: Use a Cursor When Multiple Rows Are Valid Business Data
If multiple rows can legitimately exist, convert the singleton `SELECT INTO` to a `DECLARE CURSOR` / `OPEN` / `FETCH` loop.

### 3. Option B: Enforce Deterministic Single-Row Selection
If you only need the most recent active record (e.g., latest effective date), use `ORDER BY` with `FETCH FIRST 1 ROW ONLY` (`OPTIMIZE FOR 1 ROW`):
```cobol
       EXEC SQL
           SELECT ACCOUNT_STATUS, UPDATED_TS
           INTO :WS-STATUS, :WS-UPD-TS
           FROM PROD.CUSTOMER_MASTER
           WHERE TAX_ID = :WS-TAX-ID
           ORDER BY UPDATED_TS DESC
           FETCH FIRST 1 ROW ONLY
       END-EXEC.
```""",
        "prevention": [
            "Only use `SELECT ... INTO` when `WHERE` filters strictly on a defined `PRIMARY KEY` or `UNIQUE INDEX`.",
            "Check for `-811` explicitly in COBOL SQL error paragraphs alongside `0` and `+100`.",
            "Use `FETCH FIRST 1 ROW ONLY` combined with deterministic `ORDER BY` whenever latest-snapshot lookup is intended.",
            "Enforce database-level `UNIQUE` indexes instead of relying on application code to guarantee uniqueness."
        ],
        "references": [
            {"title": "IBM Db2 13 for z/OS Codes: SQLCODE -811", "url": "https://www.ibm.com/docs/en/db2-for-zos/13?topic=codes-811"},
            {"title": "IBM Db2 13 for z/OS SQL: FETCH FIRST Clause", "url": "https://www.ibm.com/docs/en/db2-for-zos/13?topic=clauses-fetch-clause"},
            {"title": "StackMF DB2 Application Tuning Pods", "url": "https://stackmf.com/#mainframe-developers"}
        ]
    },
    {
        "slug": "s213-s913-dataset-open-security-abends",
        "title": "Diagnosing ABEND S213 (Dataset Not Found on Volume) & S913 (RACF Authorization Failure)",
        "category": "ABENDS & Diagnostics",
        "tags": ["S213", "S913", "IEC143I", "IEC150I", "RACF", "ICH408I", "JCL", "ABEND"],
        "reading_time": "9 min read",
        "tldr": "ABEND S213 and S913 both crash batch jobs at dataset OPEN time, but have completely different causes: S213 means a missing VTOC entry or wrong VOLSER, while S913 means a RACF/ACF2/Top Secret security denial. Learn how to inspect IEC143I and ICH408I messages.",
        "problem": """Batch execution stops immediately during step initialization or first file OPEN with:
```text
IEC143I 213-04,IFG0194D,JOBFIN01,STEP02,OUTDD,A401,PROD02,PROD.LEDGER.DATA
```
or:
```text
ICH408I USER(APPBATCH) GROUP(FINGRP) NAME(FINANCE BATCH)
  PROD.CONFIDENTIAL.PAYROLL CL(DATASET ) VOL(VOL009)
  INSUFFICIENT ACCESS AUTHORITY
  FROM PROD.CONFIDENTIAL.* (G)
  ACCESS INTENT(UPDATE ) ACCESS ALLOWED(READ   )
IEC150I 913-38,IFG0194E,JOBFIN01,STEP02,PAYDD
```""",
        "root_cause": """- **S213-04**: The z/OS catalog points to volume `PROD02` (or JCL explicitly coded `VOL=SER=PROD02`), but the dataset's Format-1 DSCB does not exist in that volume's VTOC—often caused by uncataloged manual deletions, SMS volume migration drift, or coding `DISP=(OLD,PASS)` on an uncreated dataset.
- **S913-38**: The user ID (or job `USER=` surrogate) lacks the required RACF/ACF2 access level (`READ`, `UPDATE`, or `ALTER`) for the profile protecting the dataset.""",
        "solution": """### 1. Resolving ABEND S213-04 (Catalog vs. VTOC Mismatch)
First verify where the dataset actually resides via TSO `LISTCAT`:
```text
LISTCAT ENTRIES('PROD.LEDGER.DATA') ALL
```
- If the dataset was deleted off the volume without uncataloging (`UNCATALOG`), delete the stale catalog pointer via `IDCAMS DELETE 'PROD.LEDGER.DATA' NOSCRATCH` and restore from HSM/DFSMS backup (`HRECALL` or `RESTORE`).
- If JCL hardcoded an obsolete `VOL=SER=`, remove `VOL=SER` and let the system catalog locate it.

### 2. Resolving ABEND S913-38 (RACF Access Denial)
Read the companion `ICH408I` message directly above `IEC150I`:
- Identify **User**: `APPBATCH`
- Identify **Access Intent**: `UPDATE` (currently only has `READ`)
- Identify **Protecting Profile**: `PROD.CONFIDENTIAL.*`
Submit a ticket or have Security Admin grant proper profile access:
```text
PERMIT 'PROD.CONFIDENTIAL.*' ID(APPBATCH) ACCESS(UPDATE)
SETROPTS GENERIC(DATASET) REFRESH
```""",
        "prevention": [
            "Never hardcode `VOL=SER=` in production JCL unless writing to uncataloged tape or scratch DASD.",
            "Always read `ICH408I` carefully before escalating `S913`—it tells the security team the exact profile and missing access level.",
            "Use DFSMShsm and SMS storage classes rather than manual `IEFBR14` volume pinning.",
            "Test new batch jobs in pre-production using production-mirrored RACF group permissions."
        ],
        "references": [
            {"title": "IBM z/OS MVS System Codes: ABEND S213 & S913", "url": "https://www.ibm.com/docs/en/zos/latest?topic=codes-s213"},
            {"title": "IBM z/OS Security Server RACF: Understanding ICH408I", "url": "https://www.ibm.com/docs/en/zos/latest?topic=messages-ich408i"},
            {"title": "StackMF 24/7 Mainframe Production Support", "url": "https://stackmf.com/#maintenance-ams"}
        ]
    },
    {
        "slug": "db2-rid-pool-failures-list-prefetch-tuning",
        "title": "Fixing DB2 RID Pool Failures (DSNB409I / List Prefetch Fallback) in Complex Queries",
        "category": "DB2 SQL & Performance",
        "tags": ["DB2", "RID Pool", "List Prefetch", "MAXRBLK", "SQL Tuning", "Performance"],
        "reading_time": "9 min read",
        "tldr": "When DB2 List Prefetch or Hybrid Joins exhaust the RID Pool (MAXRBLK), DB2 silently falls back to sluggish tablespace scans, multiplying query CPU by 20x. Learn how to monitor IFCID 125/RID failures and size MAXRBLK cleanly.",
        "problem": """Analytical batch queries and multi-index OR predicates abruptly degrade from 4 seconds to 18 minutes without any change in SQL or index definitions:
```text
OMEGAMON / IFCID 125 REPORT:
RID LIST TERMINATED - NO STORAGE IN RID POOL:   1,420
RID LIST TERMINATED - > 25% TABLE LIMIT:          380
FALLBACK TO FULL TABLESPACE SCAN DETECTED
```""",
        "root_cause": """DB2 uses **Record Identifier (RID) lists** in memory (`RID Pool`) during List Prefetch (`PREFETCH='L'`), Multi-Index Access (`ACCESSTYPE='M'/'MX'/'MI'`), and Hybrid Joins (`METHOD=4`). When concurrent batch reports sort large RID lists simultaneously, DB2 hits `MAXRBLK` (or `MAXTEMPS_RID`) and aborts list prefetch, silently degrading to synchronous tablespace scans.""",
        "solution": """### 1. Check EXPLAIN PLAN_TABLE for List Prefetch & Multi-Index Paths
```sql
SELECT QUERYNO, ACCESSTYPE, PREFETCH, METHOD
FROM PLAN_TABLE
WHERE PREFETCH = 'L' OR ACCESSTYPE IN ('M', 'MI', 'MX', 'MU');
```

### 2. Increase MAXRBLK & Enable RID Overflow to Workfile
In DSNZPARM, resize `MAXRBLK` (e.g., from default 8MB/128MB up to `400000` KB or `1000000` KB depending on 64-bit real storage) and allow overflow to 32K workfiles (`MAXTEMPS_RID` > 0):
```text
-DB2P SET SYSPARM LOAD(ZPARMNEW)
```

### 3. Eliminate Unnecessary RID Sorts via Composite Indexes
Add an index whose key order matches `WHERE` + `ORDER BY` so DB2 uses pure sequential prefetch without sorting RIDs at all!""",
        "prevention": [
            "Monitor `RID TERMINATED - NO STORAGE` counters in weekly DB2 SMF 100 statistics reports.",
            "Replace multi-index `OR` intersections with targeted composite covering indexes.",
            "Ensure DB2 `WORKFILE` database has sufficient 32KB tablespaces for RID overflow.",
            "Verify `PREFETCH='L'` queries in pre-production under realistic concurrency."
        ],
        "references": [
            {"title": "IBM Db2 13 for z/OS Performance: Monitoring RID Pool Usage", "url": "https://www.ibm.com/docs/en/db2-for-zos/13?topic=pools-rid-pool"},
            {"title": "IBM Db2 13 for z/OS DSNZPARM: MAXRBLK Parameter", "url": "https://www.ibm.com/docs/en/db2-for-zos/13?topic=parameters-maxrblk"},
            {"title": "StackMF DB2 SQL & Optimization Practice", "url": "https://stackmf.com/#mainframe-modernization"}
        ]
    },
    {
        "slug": "zowe-cli-db2-plugin-devops-automation",
        "title": "Automating DB2 for z/OS Schema Checks & SQL Queries in CI/CD with Zowe CLI DB2 Plugin",
        "category": "DevOps & Automation",
        "tags": ["Zowe CLI", "DB2", "CI/CD", "DevOps", "Automation", "SQL", "GitHub Actions"],
        "reading_time": "9 min read",
        "tldr": "Manual SPUFI/QMF validation slows mainframe database deployments. Learn how to install and configure @zowe/db2-for-zowe-cli to run automated DDL verification, BIND status checks, and catalog queries directly inside CI/CD pipelines.",
        "problem": """Every DB2 schema migration requires manual DBA login to 3270 SPUFI/BMC Catalog Manager to check package timestamps and verify indexes:
```text
DEPLOYMENT HOLD: WAITING ON DBA MANUAL SPUFI VERIFICATION FOR COLLID 'PRODCOLL'
```
Without automated DB2 queries in Git pipelines, teams suffer deployment bottlenecks and human verification errors.""",
        "root_cause": """Traditional DB2 utilities run inside TSO (`IKJEFT01` / `DSNTEP2`), isolating database checks from workstation Git and CI/CD runners. Zowe CLI's DB2 plugin bridges IBM DB2 ODBC/CLI drivers directly into bash/YAML pipelines.""",
        "solution": """### 1. Install Zowe CLI & the DB2 Plugin
```bash
npm install -g @zowe/cli
zowe plugins install @zowe/db2-for-zowe-cli
```

### 2. Configure the DB2 Profile in `zowe.config.json`
```json
"db2": {
  "type": "db2",
  "properties": {
    "host": "zos.corp.internal",
    "port": 5025,
    "database": "DB2PLOC"
  }
}
```

### 3. Automate Pre-Deploy Verification in CI/CD
Query `SYSIBM.SYSPACKAGE` and `SYSIBM.SYSTABLES` directly from GitHub Actions or Jenkins:
```bash
zowe db2 execute sql \\
  --query "SELECT NAME, VALID, OPERATIVE FROM SYSIBM.SYSPACKAGE WHERE COLLID='PRODCOLL' AND VALID <> 'Y'" \\
  --rff json
```
Fail the pipeline automatically if any invalidated packages (`VALID <> 'Y'`) are detected after DDL changes!""",
        "prevention": [
            "Use read-only service credentials with strict `SELECT` privileges on `SYSIBM` catalog views for CI verification.",
            "Combine Zowe DB2 checks with automated `REBIND` JCL submission via `zowe zos-jobs submit`.",
            "Keep `zowe.config.json` free of plaintext credentials using Zowe Secure Credential Store.",
            "Run automated EXPLAIN `PLAN_TABLE` regression checks on every Pull Request modifying SQL."
        ],
        "references": [
            {"title": "Open Mainframe Project: Zowe CLI DB2 Database Plugin", "url": "https://docs.zowe.org/stable/user-guide/cli-db2plugin"},
            {"title": "IBM Db2 13 for z/OS Catalog Tables Reference", "url": "https://www.ibm.com/docs/en/db2-for-zos/13?topic=reference-db2-catalog-tables"},
            {"title": "StackMF Full-Stack Mainframe DevOps", "url": "https://stackmf.com/#mainframe-developers"}
        ]
    },
    {
        "slug": "ims-dc-mfs-to-modern-rest-api-modernization",
        "title": "Modernizing IMS DC Message Format Service (MFS) Screens to REST & React Without Rewriting COBOL",
        "category": "Modernisation & Cloud",
        "tags": ["IMS DC", "IMS TM", "MFS", "COBOL", "REST API", "React", "Modernisation"],
        "reading_time": "11 min read",
        "tldr": "Thousands of mission-critical banking and insurance workflows still run behind 3270 IMS DC MFS screens. Learn how to bypass MFS terminal formatting cleanly using IMS Connect REST APIs and Zowe to power React/TypeScript web UIs without rewriting backend COBOL MPPs.",
        "problem": """Enterprises running IMS Transaction Manager (IMS TM / IMS DC) want to replace 3270 green screens with modern React web apps, but application logic is buried behind 40-year-old MFS (`MID`/`MOD`/`DIF`/`DOF`) formatting blocks:
```text
MFS DIAGNOSTIC: SCREEN MAPS COUPLED TO CO-ORDINATE POS=(05,12) 3270 FIELDS
ESTIMATED MANUAL REWRITE TIME: 36 MONTHS (HIGH BUSINESS RISK)
```""",
        "root_cause": """IMS Message Format Service (MFS) sits between the 3270 terminal and the COBOL Message Processing Program (MPP), formatting raw byte segments via Message Input Descriptors (`MID`) and Message Output Descriptors (`MOD`). Because the COBOL MPP receives clean structured fields via `GU` / `ISRT` to the `IOPCB`, you can bypass MFS terminal rendering entirely and invoke the exact same COBOL transaction via IMS Connect!""",
        "solution": """### 1. Inspect the Existing MFS MID/MOD Copybook Mapping
Extract the exact `MSG TYPE=INPUT` (`MID`) field lengths and order that the COBOL MPP expects from `IOPCB` (`LL`, `ZZ`, `TRANCODE`, `PAYLOAD`):
```cobol
       01  WS-IMS-INPUT-MSG.
           05  IN-LL            PIC S9(4) COMP.
           05  IN-ZZ            PIC S9(4) COMP.
           05  IN-TRANCODE      PIC X(08).
           05  IN-CUST-ID       PIC X(10).
           05  IN-ACTION        PIC X(04).
```

### 2. Expose the MPP via z/OS Connect EE or IMS Connect Gateway
Map `WS-IMS-INPUT-MSG` and output `MOD` structure to OpenAPI JSON schemas using z/OS Connect / IMS Enterprise Suite:
- Modern React UI sends `POST /api/v1/ims/customer-inquiry` with `{"custId": "0001234567", "action": "INQ "}`.
- Gateway serializes UTF-8 JSON into EBCDIC fixed-length byte stream (`LL+ZZ+TRANCODE+DATA`) over OTMA/IMS Connect, executing the native COBOL MPP at sub-10ms latency with zero COBOL code rewrites!""",
        "prevention": [
            "Catalog all MFS `MID`/`MOD` source definitions and match them byte-for-byte with COBOL `WORKING-STORAGE` segments.",
            "Retain transaction-level RACF security (`OTMA` / PassTickets) through the API gateway.",
            "Handle conversational IMS `SPA` (Scratchpad Area) state cleanly in stateless REST wrappers.",
            "Gradually retire 3270 MFS maps screen-by-screen once React feature parity is validated."
        ],
        "references": [
            {"title": "IBM IMS 15.3: IMS Connect and OTMA JSON/API Enablement", "url": "https://www.ibm.com/docs/en/ims/15.3?topic=communications-ims-connect"},
            {"title": "IBM z/OS Connect: Exposing IMS Transactions as REST APIs", "url": "https://www.ibm.com/docs/en/zosconnect/latest"},
            {"title": "StackMF Full-Stack Mainframe Bridge Architecture", "url": "https://stackmf.com/#fullstack-bridge"}
        ]
    },
    {
        "slug": "cobol-s0c6-specification-exception-diagnostics",
        "title": "Debugging ABEND S0C6 (Specification Exception) in COBOL & Assembler Subroutines",
        "category": "ABENDS & Diagnostics",
        "tags": ["COBOL", "S0C6", "0C6", "Specification Exception", "Assembler", "Alignment", "ABEND"],
        "reading_time": "8 min read",
        "tldr": "ABEND S0C6 triggers when a CPU instruction encounters invalid boundary alignment, an odd register specification, or corrupted CALL parameters passed between COBOL and Assembler. Learn how to trace the PSW and resolve alignment mismatches.",
        "problem": """A batch interface calling legacy Assembler or C routines suddenly abends in production:
```text
CEE3206S The system detected a specification exception (System Completion Code=0C6).
         From compile unit INTFCBL at entry point INTFCBL at offset +000004E8
```""",
        "root_cause": """IBM Z hardware raises Program Interruption Code `0006` (`S0C6`) when an instruction violates operand rules:
1. **Boundary alignment violation**: Passing an unaligned `01`/`05` working-storage address to an Assembler routine expecting halfword (`2`), fullword (`4`), or doubleword (`8`) alignment, or executing `BALR`/`BASR` to an odd memory address.
2. **Invalid `CALL ... BY VALUE` vs `BY REFERENCE` mismatch**: Mixing pointer depth or passing 31-bit/64-bit parameter lists inconsistently across AMODE boundaries.""",
        "solution": """### 1. Inspect the Failing Machine Instruction in CEEDUMP
Locate the PSW and Next Sequential Instruction address in `CEEDUMP`:
```text
PSW: 078D1000 8004A216  ILC: 4  INTC: 0006
FAILING INSTRUCTION: L  R4,0(R1)  where R1 = X'0004B103' (ODD ADDRESS!)
```
Notice `R1` ends in `3` (unaligned) or the branch address was overwritten by a 1-byte string overflow in the preceding COBOL `MOVE`.

### 2. Enforce Boundary Alignment with SYNCHRONIZED (SYNC)
On COBOL group structures passed to Assembler/system APIs (such as SMF, Enqueue, or Cryptographic ICSF calls), declare explicit word alignment:
```cobol
       01  WS-API-PARAM-BLOCK.
           05  WS-FUNC-CODE    PIC S9(9) COMP SYNC.
           05  WS-RET-CODE     PIC S9(9) COMP SYNC.
           05  WS-DATA-PTR     USAGE POINTER SYNC.
```

### 3. Verify AMODE / RMODE Compatibility
Verify link-edit (`IEWL`) attributes so callers and callees match `AMODE(31)` / `RMODE(ANY)` cleanly without truncated high-order pointer bits.""",
        "prevention": [
            "Always apply `SYNC` to binary `COMP`/`POINTER` structures passed to non-COBOL routines.",
            "Validate table bounds with `SSRANGE` in QA to ensure character `MOVE`s don't corrupt adjacent procedure pointers.",
            "Verify `BY REFERENCE` vs `BY VALUE` clauses match the callee's linkage convention.",
            "Inspect `AMBLIST` link-edit attributes whenever integrating new Assembler or C/C++ object modules."
        ],
        "references": [
            {"title": "IBM Language Environment: CEE3206S (S0C6) Diagnostics", "url": "https://www.ibm.com/docs/en/zos/latest?topic=messages-cee3206s"},
            {"title": "IBM Enterprise COBOL: SYNCHRONIZED Clause", "url": "https://www.ibm.com/docs/en/cobol-zos/latest?topic=clause-synchronized"},
            {"title": "StackMF Core Mainframe Systems Engineering", "url": "https://stackmf.com/#mainframe-developers"}
        ]
    },
    {
        "slug": "db2-histogram-statistics-skewed-data-tuning",
        "title": "Fixing Skewed Data Query Plans in DB2 for z/OS Using RUNSTATS HISTOGRAM & FREQVAL",
        "category": "DB2 SQL & Performance",
        "tags": ["DB2", "RUNSTATS", "HISTOGRAM", "FREQVAL", "Data Skew", "Optimizer", "SQL Tuning"],
        "reading_time": "10 min read",
        "tldr": "Uniform-distribution assumptions trick the DB2 optimizer into terrible tablespace scans when 99% of rows share a single status like 'CLOSED'. Learn how RUNSTATS COLGROUP FREQVAL and HISTOGRAM statistics give DB2 exact visibility into data skew.",
        "problem": """A batch query searching for `WHERE STATUS = 'PENDING'` (which matches only 400 rows out of 80 million) inexplicably performs a 20-minute full tablespace scan instead of using the index on `STATUS`:
```text
EXPLAIN PLAN_TABLE:
  ACCESSTYPE = 'R' (TABLESPACE SCAN)  -- ESTIMATED FILTER FACTOR = 0.33 (26M ROWS!)
  ACTUAL MATCHING ROWS = 412
```""",
        "root_cause": """Basic `RUNSTATS` only records `COLCARD` (number of distinct values, e.g., `3`: `'CLOSED'`, `'ARCHIVED'`, `'PENDING'`). Without frequency or histogram statistics, DB2 assumes uniform distribution (`1 / 3 = 33.3%` per value) and refuses to use an index for a predicate it estimates will match 26 million rows!""",
        "solution": """### 1. Collect Frequency Statistics on Low-Cardinality Skewed Columns
Run `RUNSTATS` with `COLGROUP` + `FREQVAL` so DB2 stores exact counts for top values in `SYSIBM.SYSCOLDIST`:
```jcl
//RUNSTAT EXEC DSNUPROC,SYSTEM=DB2P
//SYSIN   DD *
  RUNSTATS TABLESPACE PRODDB.ORDTS
    TABLE(PROD.ORDERS)
    COLGROUP(STATUS) FREQVAL COUNT(10) MOST
    UPDATE ALL
    HISTORY ALL
/*
```

### 2. Collect HISTOGRAM Statistics for Range Skew (Dates, Amounts)
For range predicates (`WHERE ORDER_AMT > 100000`), collect quantile histograms:
```text
  RUNSTATS TABLESPACE PRODDB.ORDTS
    TABLE(PROD.ORDERS)
    COLGROUP(ORDER_AMT) HISTOGRAM NUMQUANTILES(20)
```

### 3. Rebind with REOPT(ONCE) or REOPT(VARS) for Host Variables
Because COBOL uses host variables (`WHERE STATUS = :WS-STATUS`), DB2 doesn't know the literal value at static `BIND` time! Bind packages accessing skewed columns with `REOPT(VARS)` (or `REOPT(ONCE)` if first execution represents typical behavior) so DB2 inspects `:WS-STATUS` at runtime and picks index scan for `'PENDING'` while scanning for `'CLOSED'`!""",
        "prevention": [
            "Always run `FREQVAL` statistics on status, flag, country, and type columns with uneven row distributions.",
            "Pair `FREQVAL` with `REOPT(VARS)` on packages querying skewed predicates via COBOL host variables.",
            "Avoid `REOPT(ALWAYS)` on ultra-high-frequency sub-millisecond OLTP SQL to prevent dynamic prepare CPU spikes.",
            "Re-run `EXPLAIN` after collecting `COLGROUP` stats to verify `ACCESSTYPE='I'`."
        ],
        "references": [
            {"title": "IBM Db2 13 for z/OS Utilities: RUNSTATS HISTOGRAM & FREQVAL", "url": "https://www.ibm.com/docs/en/db2-for-zos/13?topic=runstats-syntax-options"},
            {"title": "IBM Db2 13 for z/OS Performance: REOPT Bind Options", "url": "https://www.ibm.com/docs/en/db2-for-zos/13?topic=paths-reoptimization-access"},
            {"title": "StackMF DB2 SQL & Performance Optimization", "url": "https://stackmf.com/#mainframe-modernization"}
        ]
    },
    {
        "slug": "endevor-quick-edit-vs-batch-scl-promotions",
        "title": "Endevor Promotion Bottlenecks: Batch SCL Packages vs. Quick Edit & Git Workflow Migration",
        "category": "DevOps & Automation",
        "tags": ["Broadcom Endevor", "SCL", "Quick Edit", "Packages", "Git Migration", "DevOps"],
        "reading_time": "9 min read",
        "tldr": "Developers relying on Endevor Quick Edit dialogs trigger package lock contention and manual approvals during release windows. Learn how to automate Endevor promotion via Batch SCL (`ENBP1000`) and transition cleanly to Git Pull Requests.",
        "problem": """On release night, dozens of developers wait in line behind Endevor Quick Edit (`EQ`) ISPF screens to move elements from Stage 1 to Stage 2, encountering element lockouts:
```text
C1G0221E ELEMENT CUST01 IN ENV 'DEV' IS SIGNED OUT TO USER DEV99 / LOCKED BY PKG0412
SMGR108E PACKAGE CAST FAILED - APPROVER GROUP SIGNOFF MISSING
```""",
        "root_cause": """Endevor's interactive Quick Edit locks elements per-user at checkout (`SIGNOUT`) and processes promotions sequentially on TSO. When multiple developers modify shared copybooks or forget to release signouts, batch casts halt until administrators run manual overrides.""",
        "solution": """### 1. Automate Multi-Element Promotions via Batch SCL (`NDVRC1`)
Replace interactive ISPF promotion screens with repeatable Batch SCL jobs (`ENBP1000` / `NDVRC1`):
```jcl
//ENDPROM EXEC PGM=NDVRC1,PARM='C1BM3000'
//STEPLIB  DD DSN=ENDEVOR.CSIQLOAD,DISP=SHR
//C1MSGS1  DD SYSOUT=*
//BSTIPT01 DD *
  MOVE ELEMENT '*'
    FROM ENVIRONMENT 'QA' SYSTEM 'FINANCE' SUBSYSTEM 'AR'
         TYPE '*' STAGE NUMBER 1
    WHERE CCID EQ 'REL2612'
    OPTIONS CCID 'REL2612'
            COMMENTS 'Automated release promotion'
            WITH HISTORY .
/*
```

### 2. Inspect Element Locks via Batch List Element
Identify stale signouts quickly without blocking other developers:
```scl
LIST ELEMENT '*'
  FROM ENVIRONMENT 'DEV' SYSTEM 'FINANCE' SUBSYSTEM 'AR'
  WHERE SIGNID NE ' ' .
```

### 3. Eliminate Endevor Signout Contention Permanently with Git
Migrating from Broadcom Endevor to **Git + Zowe + IBM Dependency Based Build (DBB)** eliminates `SIGNOUT` element locks completely: multiple developers work concurrently on feature branches and merge cleanly via GitHub/GitLab Pull Requests!""",
        "prevention": [
            "Enforce `CCID` tagging on every Endevor action so batch SCL can promote release slices cleanly.",
            "Run automated weekly audits for stale `SIGNOUT` locks in `DEV` environments.",
            "Use Endevor `SYNC` / `VALIDATE` package options in pre-cast steps before freeze cutoffs.",
            "Plan phased migration from Endevor to Git + DBB to remove proprietary SCM licensing costs."
        ],
        "references": [
            {"title": "Broadcom Endevor: Batch SCL Action Reference", "url": "https://techdocs.broadcom.com/us/en/ca-mainframe-software/devops/ca-endevor-software-change-manager.html"},
            {"title": "StackMF Replacing Broadcom Endevor with Git & Zowe", "url": "https://stackmf.com/blog/replacing-broadcom-endevor-with-git-zowe.html"},
            {"title": "StackMF Broadcom Replacement Hub", "url": "https://stackmf.com/broadcom-replacement.html"}
        ]
    },
    {
        "slug": "cics-json-web-services-pipeline-tuning",
        "title": "Troubleshooting CICS JSON Web Services Pipelines: DFHPI0401 & Codepage Translation Errors",
        "category": "Modernisation & Cloud",
        "tags": ["CICS", "JSON", "REST API", "DFHPI0401", "PIPELINE", "CCSID", "Modernisation"],
        "reading_time": "9 min read",
        "tldr": "Native CICS JSON pipelines (DFHJS2LS) connect cloud REST consumers directly to COBOL COMMAREAs/Channels, but CCSID mismatches and schema truncation trigger DFHPI0401 failures. Learn how to debug CICS URIMAPs, WEBSERVICEs, and CCSID conversion.",
        "problem": """Cloud microservices calling a CICS JSON API endpoint receive HTTP 500 Internal Server Error, while the CICS region log prints:
```text
DFHPI0401 11:22:08 CICS01 Pipeline JSONPIPE encountered an error transforming JSON to data.
          Conversion error at offset 0042: Unexpected UTF-8 character or field length overflow.
```""",
        "root_cause": """CICS JSON pipelines parse incoming UTF-8 (`CCSID=1208`) payloads and map them to EBCDIC (`CCSID=037` or `1140`) COBOL structures via generated `.wsbind` metadata (`DFHJS2LS`). Errors occur when:
1. Incoming JSON strings exceed fixed `PIC X(n)` lengths defined in the `.wsbind` JSON schema.
2. Special Unicode characters (smart quotes, accented names, emojis) fail strict `1208 -> 037` single-byte translation.
3. The CICS `TCPIPSERVICE` or `PIPELINE` config specifies a mismatched `CCSID`.""",
        "solution": """### 1. Inspect the PIPELINE and WEBSERVICE Status via CEMT
```text
CEMT INQUIRE PIPELINE(JSONPIPE)
CEMT INQUIRE WEBSERVICE(ORDWS01)
CEMT INQUIRE URIMAP(ORDURI01)
```
Verify all three show `Inservice` / `Enabled` and inspect `DFHPI*` message numbers in `MSGUSR`.

### 2. Re-Generate `.wsbind` with Safe JSON Mapping Level & String Truncation Controls
In your `DFHJS2LS` JCL generator, set `MAPPING-LEVEL=4.3` (or higher) and `DATA-TRUNCATION=ENABLED` (where safe) or expand array/string capacities using `CHAR-VARYING=COLLAPSE`:
```jcl
//JS2LS   EXEC DFHJS2LS
//INPUT.SYSUT1 DD *
  PDSLIB=//PROD.COBOL.COPYLIB
  REQMEM=ORDREQ
  RESPMEM=ORDRESP
  MAPPING-LEVEL=4.3
  CCSID=037
  WSBIND=/u/cics/wsbind/ORDWS01.wsbind
  JSON-SCHEMA-REQUEST=/u/cics/schemas/ordreq.json
/*
```

### 3. Enable Temporary PIPELINE Trace for Payload Inspection
```text
CETR  (Enable PI trace level 1-2 in Dev/QA only)
```
Inspect `DFHPI` trace entries in `DFHAUXT` to see the exact failing JSON property key!""",
        "prevention": [
            "Validate request string lengths at the API gateway (Kong/Apigee/Zowe APIML) before forwarding to CICS.",
            "Always specify explicit `CCSID=037` or `1140` (Euro-enabled) consistently across `DFHJS2LS` and CICS SIT `LOCALCCSID`.",
            "Prefer `CICS Channels & Containers` (`DFHJSON-DATA` / `DFHJSON-TRANSFRM`) over legacy 32KB `COMMAREA`.",
            "Automate `.wsbind` regeneration in CI/CD whenever COBOL request/response copybooks change."
        ],
        "references": [
            {"title": "IBM CICS TS: Troubleshooting JSON Web Services (DFHPI Messages)", "url": "https://www.ibm.com/docs/en/cics-ts/latest?topic=services-troubleshooting-json-web"},
            {"title": "IBM CICS TS: DFHJS2LS JSON Schema to Language Structure", "url": "https://www.ibm.com/docs/en/cics-ts/latest?topic=utilities-dfhjs2ls"},
            {"title": "StackMF CICS to Cloud Full-Stack Bridge", "url": "https://stackmf.com/#fullstack-bridge"}
        ]
    },
    {
        "slug": "cobol-file-status-46-47-read-past-eof",
        "title": "Fixing COBOL File Status 46 & 47: Sequential READ Past EOF and Closed-File Operations",
        "category": "ABENDS & Diagnostics",
        "tags": ["COBOL", "File Status 46", "File Status 47", "READ", "EOF", "QSAM", "VSAM"],
        "reading_time": "7 min read",
        "tldr": "COBOL File Status 46 and 47 occur when a program issues READ after reaching end-of-file (status 10) or attempts READ/START on an unopened file. Learn how to structure prime-read loops cleanly so file control errors never corrupt batch runs.",
        "problem": """A batch report or file-merge COBOL module terminates unexpectedly or enters a phantom loop emitting:
```text
IGZ0020S A logic error occurred. Neither FILE STATUS nor a declarative was specified for file INFILE,
         status code was 46.
```""",
        "root_cause": """1. **File Status 46**: A sequential `READ` was attempted after a previous `READ` already hit `AT END` (`FILE STATUS = '10'`) and no `CLOSE`/`OPEN` or `START` repositioned the file cursor. Typically caused by flawed `PERFORM UNTIL EOF` ordering where `READ` runs after the flag changed.
2. **File Status 47**: A `READ` or `START` was executed while the file was closed—either `OPEN` failed silently (e.g., `FILE STATUS 35` ignored) or a subprogram executed `CLOSE` prematurely.""",
        "solution": """### 1. Implement the Standard Prime-Read Loop Pattern
Never `READ` and `PROCESS` blindly inside the same `PERFORM UNTIL` without a priming read first:
```cobol
       1000-MAIN-PROCESS.
           OPEN INPUT CUST-FILE
           IF WS-CUST-STAT NOT = '00'
               PERFORM 9000-OPEN-ERROR-ABORT
           END-IF

           PERFORM 2100-READ-CUST-FILE
           PERFORM UNTIL CUST-EOF
               PERFORM 2200-PROCESS-RECORD
               PERFORM 2100-READ-CUST-FILE
           END-PERFORM

           CLOSE CUST-FILE.

       2100-READ-CUST-FILE.
           READ CUST-FILE INTO WS-CUST-REC
               AT END
                   SET CUST-EOF TO TRUE
               NOT AT END
                   IF WS-CUST-STAT NOT = '00'
                       PERFORM 9100-READ-ERROR-ABORT
                   END-IF
           END-READ.
```

### 2. Guard Multi-File Merge Logic Against Status 46
In 2-way master/transaction file match-merge programs, initialize empty EOF keys to `HIGH-VALUES` (`X'FF'`) instead of issuing another `READ` once a file hits `EOF`!""",
        "prevention": [
            "Always check `FILE STATUS` immediately after `OPEN`—never proceed to `READ` if `OPEN` returned non-zero.",
            "Strictly adopt the **Priming Read + Process + Read Next** pattern in every sequential batch module.",
            "Move `HIGH-VALUES` to match-merge keys at `AT END` so completed files never re-enter `READ` paragraphs.",
            "Declare `FILE STATUS` on every `SELECT` statement so LE issues diagnostic logs instead of opaque runtime abends."
        ],
        "references": [
            {"title": "IBM Enterprise COBOL: File Status Key 46 & 47", "url": "https://www.ibm.com/docs/en/cobol-zos/latest?topic=status-file-key-values"},
            {"title": "IBM Enterprise COBOL: Sequential File Processing Best Practices", "url": "https://www.ibm.com/docs/en/cobol-zos/latest?topic=files-processing-sequential"},
            {"title": "StackMF Core COBOL Maintenance Pods", "url": "https://stackmf.com/#mainframe-developers"}
        ]
    },
    {
        "slug": "db2-sqlcode-180-181-invalid-date-timestamp",
        "title": "Resolving DB2 SQLCODE -180 & -181: Invalid Date, Time, and Timestamp Strings in COBOL",
        "category": "DB2 SQL & Performance",
        "tags": ["DB2", "SQLCODE -180", "SQLCODE -181", "DATE", "TIMESTAMP", "COBOL", "Data Validation"],
        "reading_time": "8 min read",
        "tldr": "DB2 SQLCODE -180 and -181 halt batch ETL jobs when COBOL host variables pass malformed date strings, spaces, or impossible calendar dates like Feb 30. Learn how to validate dates using COBOL INTRINSIC FUNCTIONS and ISO-8601 formatting.",
        "problem": """Nightly data ingestion into DB2 halts mid-batch on a bad feed record:
```text
DSNT408I SQLCODE = -180, ERROR:  THE DATE, TIME, OR TIMESTAMP VALUE *N IS INVALID
DSNT408I SQLCODE = -181, ERROR:  THE STRING REPRESENTATION OF A DATETIME VALUE
         IS NOT A VALID DATETIME VALUE
```""",
        "root_cause": """- **SQLCODE -180**: Syntax of a date/time/timestamp literal or host variable does not match recognized formats (`YYYY-MM-DD`, `MM/DD/YYYY`, `YYYY-MM-DD-HH.MM.SS.NNNNNN`), e.g., passing spaces `'          '`, `'0000-00-00'`, or `'20261208'` (missing hyphens) into a DB2 `DATE` column.
- **SQLCODE -181**: Format syntax is valid, but the calendar value is out of range (e.g., `'2026-02-29'` in a non-leap year, month `13`, or hour `25`).""",
        "solution": """### 1. Standardize ISO Date Strings Before EXEC SQL
DB2 always expects ISO format `'YYYY-MM-DD'` (10 bytes) for `DATE` and `'YYYY-MM-DD-HH.MM.SS.MMMMMM'` (26 bytes) for `TIMESTAMP`. Convert raw `YYYYMMDD` inputs before executing SQL:
```cobol
       01  WS-RAW-DATE     PIC X(08).
       01  WS-DB2-DATE.
           05  WS-D-YYYY   PIC X(04).
           05  FILLER      PIC X(01) VALUE '-'.
           05  WS-D-MM     PIC X(02).
           05  FILLER      PIC X(01) VALUE '-'.
           05  WS-D-DD     PIC X(02).
```

### 2. Validate Calendar Dates Using COBOL Intrinsic Function TEST-DATE-YYYYMMDD
Prevent `-181` abends cleanly by testing calendar validity in COBOL before hitting DB2:
```cobol
       IF WS-RAW-DATE IS NUMERIC
           IF FUNCTION TEST-DATE-YYYYMMDD(FUNCTION NUMVAL(WS-RAW-DATE)) = 0
               MOVE WS-RAW-DATE(1:4) TO WS-D-YYYY
               MOVE WS-RAW-DATE(5:2) TO WS-D-MM
               MOVE WS-RAW-DATE(7:2) TO WS-D-DD
               MOVE 0 TO WS-DATE-IND
           ELSE
               MOVE -1 TO WS-DATE-IND   *> Route invalid date to NULL or reject file!
           END-IF
       END-IF.
```""",
        "prevention": [
            "Validate external feed dates with `FUNCTION TEST-DATE-YYYYMMDD` before issuing `INSERT`/`UPDATE`.",
            "Map blank or `'00000000'` sentinel dates cleanly to DB2 `NULL` via a `-1` indicator variable.",
            "Always store and pass 10-byte `YYYY-MM-DD` ISO date strings instead of regional `MM/DD/YY` formats.",
            "Use DB2 `CURRENT TIMESTAMP` / `CURRENT DATE` special registers for audit columns."
        ],
        "references": [
            {"title": "IBM Db2 13 for z/OS Codes: SQLCODE -180 & -181", "url": "https://www.ibm.com/docs/en/db2-for-zos/13?topic=codes-180"},
            {"title": "IBM Enterprise COBOL: TEST-DATE-YYYYMMDD Intrinsic Function", "url": "https://www.ibm.com/docs/en/cobol-zos/latest?topic=functions-test-date-yyyymmdd"},
            {"title": "StackMF DB2 Data Engineering Pods", "url": "https://stackmf.com/#mainframe-developers"}
        ]
    },
    {
        "slug": "telon-to-cobol-cics-modernization-strategy",
        "title": "Decommissioning Broadcom Telon: Converting Telon TDF Screens & Batch Drivers to Native COBOL/CICS",
        "category": "Modernisation & Cloud",
        "tags": ["Telon", "COBOL", "CICS", "BMS", "Modernisation", "Broadcom Replacement"],
        "reading_time": "11 min read",
        "tldr": "Broadcom Telon locks legacy banking applications behind proprietary TDF generators and obscure custom exits. Learn a proven, zero-downtime strategy to freeze Telon code generation, extract readable native COBOL/CICS programs, and retire Telon licenses.",
        "problem": """Teams maintaining legacy Telon applications face skyrocketing ISV maintenance costs and developer scarcity because no modern engineer knows Telon's `TDF` screen painters or generator macros:
```text
ARCHITECTURAL RISK: 1,200 ONLINE & BATCH MODULES GENERATED VIA TELON MACROS
CHALLENGE: RETIRE TELON LICENSES WITHOUT INTRODUCING TRANSACTION BUGS
```""",
        "root_cause": """Telon generates COBOL (or PL/I) source code from proprietary Telon Design Facility (`TDF`) definitions and embeds rigid Telon structural paragraphs (`A-100-OUTPUT-INIT`, `B-100-EDIT-DATA`, `C-100-PROCESS-TRANS`). However, once generated, the resulting COBOL + BMS maps can be decoupled from Telon entirely!""",
        "solution": """### 1. Freeze TDF Modifications & Promote Generated COBOL as Source of Truth
Extract the latest compiled COBOL source and CICS BMS mapsets generated by Telon (`TLNUX*` procs) and commit them directly into **Git** or **Endevor** as standalone native COBOL/BMS components—removing the Telon pre-compile/generation step (`ADPAC` / `TELON`) from your build pipeline.

### 2. Strip Runtime Telon Dependencies (TLNIIS / ADLA)
Identify any calls to Telon runtime load modules (`TLN*` routines for date conversion, screen attribute formatting, or paging) in `SYSLIB`:
```cobol
      * REPLACE PROPRIETARY TELON DATE CALL:
      * CALL 'TLNDATE' USING ...
      * WITH STANDARD ENTERPRISE COBOL INTRINSIC:
        COMPUTE WS-INTEGER-DATE = FUNCTION INTEGER-OF-DATE(WS-YYYYMMDD).
```

### 3. Refactor Online Modules Toward CICS Channels or REST APIs
Once standalone COBOL is clean in Git, incrementally refactor business logic paragraphs out of UI formatting routines, enabling instant React UI exposure via **Zowe / z/OS Connect**!""",
        "prevention": [
            "Audit `SYSLIB` and `STEPLIB` across all JCL and CICS DFHRPL to detect every lingering `TLN*` runtime module.",
            "Replace Telon screen attribute copybooks (`ATTR-*`) with standard IBM `DFHBMSCA` constants.",
            "Build automated unit/regression screen test baselines before decoupling Telon runtime stubs.",
            "Decommission Telon generator licenses immediately once parallel native COBOL builds pass QA."
        ],
        "references": [
            {"title": "IBM CICS TS: Basic Mapping Support (BMS) Reference", "url": "https://www.ibm.com/docs/en/cics-ts/latest?topic=interfaces-basic-mapping-support-bms"},
            {"title": "StackMF Broadcom Tool Replacement Hub", "url": "https://stackmf.com/broadcom-replacement.html"},
            {"title": "Telon Screen Generator to CICS BMS Migration Guide", "url": "https://stackmf.com/blog/telon-screen-generator-to-cics-bms-migration.html"}
        ]
    },
    {
        "slug": "changeman-zmf-audit-return-codes-troubleshooting",
        "title": "Resolving Rocket ChangeMan ZMF Audit Return Codes (RC=04, RC=08, RC=12) Before Freeze",
        "category": "DevOps & Automation",
        "tags": ["ChangeMan ZMF", "CMN", "Audit", "Return Code 12", "Promotion", "DevOps"],
        "reading_time": "9 min read",
        "tldr": "ChangeMan ZMF blocks package freeze and promotion when the Audit utility (CMNAUDIT) returns RC=08 or RC=12 due to out-of-sync copybooks, missing subprograms, or regression conflicts. Learn how to decode audit reports cleanly.",
        "problem": """During a scheduled production change window, engineers run ChangeMan ZMF Audit (`AU`) prior to Freeze (`FR`), and the job fails with:
```text
CMN5310I AUDIT COMPLETED WITH HIGHEST RETURN CODE = 12
SYNCH01! COMPONENT CUST01 (STAGING) USES COPYBOOK CUSTCPY (BASELINE) - OUT-OF-SYNC!
```
ChangeMan blocks package freeze until every `SYNCH` conflict is resolved.""",
        "root_cause": """ChangeMan ZMF's `CMNAUDIT` validates baseline/staging integrity across all modules inside a package (plus participating complex/super packages):
- **RC=04**: Informational warning (e.g., module in staging matches baseline identically, or missing inactive source).
- **RC=08**: Out-of-sync copybook/subroutine (`SYNCH5`, `SYNCH7`)—a staging COBOL program was compiled with an older copybook timestamp than the copybook sitting in baseline or another staged package!
- **RC=12**: Critical regression hazard—another concurrent package also staged the same component or missing required load module (`SYNCH15` / `SYNCH16`).""",
        "solution": """### 1. Read the CMNAUDIT SYSPRINT Report Sections
Jump straight to the `SYNCH` code lines in the `CMNAUDIT` spool output:
- **`SYNCH5` / `SYNCH7` (Copybook / Include Out of Sync):** Recompile the staged COBOL program in ChangeMan (`RECOMP`) so it picks up the newest copybook version in baseline or the current package.
- **`SYNCH8` (Unresolved External Call / Load):** Verify the called subprogram (`LOD`) is staged in the same package or exists in baseline `LOD` libraries.
- **`SYNCH12` / `SYNCH14` (Regression / Concurrent Checkout):** Two packages modified the same module! Coordinate a three-way merge using ChangeMan compare or Git merge tooling before re-staging.

### 2. Re-Run Audit After Recompile
Once recompiled, trigger Audit (`Option A` on Package `CMNPKGAU`) to confirm `RETURN CODE = 00` or acceptable `04` before freezing.""",
        "prevention": [
            "Never modify shared copybooks without checking `Query Component Impact` (Bill of Materials) across active packages.",
            "Run preliminary Audit checks days ahead of production freeze windows rather than at cutover.",
            "Use ChangeMan `SUPER` / `COMPLEX` package groups when coordinating interdependent cross-application changes.",
            "Consider modern Git branching + automated dependency builds (IBM DBB) to eliminate manual `SYNCH` freeze bottlenecks."
        ],
        "references": [
            {"title": "Rocket Software ChangeMan ZMF: Audit Return Codes & Synch Rules", "url": "https://www.rocketsoftware.com/"},
            {"title": "IBM Dependency Based Build (DBB): Automated Impact Rebuilds", "url": "https://www.ibm.com/products/dependency-based-build"},
            {"title": "StackMF Mainframe DevOps & SCM Modernization", "url": "https://stackmf.com/#mainframe-modernization"}
        ]
    },
    {
        "slug": "ezt-db2-sql-cursors-to-imu-migration",
        "title": "Migrating Easytrieve Embedded DB2 SQL Cursors (SQL SELECT / FETCH) to IBM IMU",
        "category": "Modernisation & Cloud",
        "tags": ["Easytrieve", "IMU", "EZT to IMU", "DB2", "SQL Cursors", "COBOL", "Modernisation"],
        "reading_time": "10 min read",
        "tldr": "Easytrieve Plus programs embedding SQL INCLUDE, DECLARE CURSOR, and SQLCODE checks require careful EASYTRAN DB2 bind configurations when translated to COBOL via IBM Migration Utility (IMU). Learn how to prevent DBRM/SQLCA mismatches.",
        "problem": """An Easytrieve program reading DB2 tables translates cleanly with IMU (`FSYACC00`), but fails during precompile or DB2 BIND with:
```text
DSNH104I E DSNHPARS - ILLEGAL SYMBOL ":SQL-DATA". SOME SYMBOLS MIGHT BE LEGAL
DSNT408I SQLCODE = -805 - DBRM GENERATED WITH WRONG COLLECTION ID
```""",
        "root_cause": """Easytrieve Plus connects to DB2 via `PAN/SQL` (`PANSQLLIB` / `SQL DECLARE`) and automatically synthesizes null indicators, host variable lengths, and `SQLCA` fields. When IMU generates standard Enterprise COBOL from Easytrieve SQL statements, it injects an `SQLCA` and translates `SQL` directives into `EXEC SQL` blocks that must pass through the DB2 COBOL Coprocessor (`SQL` compiler option) and bind a matching DBRM.""",
        "solution": """### 1. Enable DB2 Translation in EASYTRAN Directives
Add `SQL` and `SSID` options at the top of the Easytrieve source or site options:
```easytrieve
* EASYTRAN: SQL=YES,SSID=DB2P,SQLMODE=BIND
PARM SSID('DB2P') SQLID('PRODUSER')
FILE SQLFILE SQL
  SELECT CUST_ID, CUST_NAME, BALANCE
    FROM PROD.CUSTOMERS
    WHERE STATUS = 'A'
```

### 2. Compile Generated COBOL with DB2 Integrated Coprocessor
Ensure your IMU compile/link JCL proc (`FSYDB2J` or custom DBB script) passes the `SQL` option to `IGYCRCTL`:
```jcl
//COBSTEP EXEC PGM=IGYCRCTL,
// PARM=('SQL("HOST(COBOL),APOST,APOSTSQL")','RENT','NODYNAM')
//DBRMLIB DD DSN=PROD.DBRMLIB.DATA(EZTRPT01),DISP=SHR
```

### 3. Bind Generated DBRM into Target Plan/Collection
Run `BIND PACKAGE` cleanly on the generated DBRM using your standard DB2 package collection, eliminating `PAN/SQL` Broadcom runtime licensing entirely!""",
        "prevention": [
            "Inventory every Easytrieve program containing `PARM SSID` or `SQL` directives prior to migration planning.",
            "Include automated `BIND PACKAGE` steps inside your IMU translation JCL procs.",
            "Test null-value handling (`SQLCODE -305`) carefully, as Easytrieve `PAN/SQL` and COBOL differ in default null indicator behavior.",
            "Retire Broadcom PAN/SQL runtime libraries once all DB2 Easytrieve jobs migrate to native IMU COBOL."
        ],
        "references": [
            {"title": "IBM Migration Utility (IMU): Translating Easytrieve SQL Programs", "url": "https://www.ibm.com/docs/en/migration-utility/5.1"},
            {"title": "IBM Enterprise COBOL: Integrated DB2 SQL Coprocessor", "url": "https://www.ibm.com/docs/en/cobol-zos/latest?topic=programming-using-sql-coprocessor"},
            {"title": "StackMF EZT to IMU Migration Experts", "url": "https://stackmf.com/blog/ezt-to-imu-automated-migration-guide.html"}
        ]
    },
    {
        "slug": "db2-query-parallelism-degree-any-cpu-tuning",
        "title": "Harnessing DB2 Query Parallelism (DEGREE = ANY) on zIIP Engines to Accelerate Batch Windows",
        "category": "DB2 SQL & Performance",
        "tags": ["DB2", "Query Parallelism", "DEGREE ANY", "zIIP", "Batch Window", "CPU Tuning"],
        "reading_time": "9 min read",
        "tldr": "Long-running DB2 batch analytical queries run single-threaded by default (DEGREE 1), starving multi-core IBM Z processors and missing SLA windows. Learn how CURRENT DEGREE = 'ANY' splits heavy scans across parallel tasks with up to 80% zIIP offload.",
        "problem": """A nightly DB2 reporting job aggregating 150 million rows takes 2 hours and 40 minutes while the LPAR's general processors and zIIP engines sit mostly idle:
```text
STEP01 ELAPSED TIME: 02:41:12
CPU TIME:            00:19:45 (SINGLE-THREADED READS STALLED ON DASD/PREFETCH)
```""",
        "root_cause": """By default, DB2 binds packages with `DEGREE(1)`, disabling query parallelism. When a large tablespace scan or join runs sequentially on a single TCB, it cannot overlap I/O or exploit multiple IBM Z CP/zIIP cores concurrently.""",
        "solution": """### 1. Bind Analytical Batch Packages with DEGREE(ANY)
Enable DB2 sysplex/CP query parallelism for heavy batch reporting packages:
```jcl
//BINDPAR EXEC PGM=IKJEFT01
//SYSTSIN DD *
  DSN SYSTEM(DB2P)
  BIND PACKAGE(BATCHCOL) MEMBER(BIGRPT01) -
       ACTION(REPLACE) DEGREE(ANY) ISOLATION(UR)
  END
/*
```
*(Or dynamically inside SQL/SPUFI: `SET CURRENT DEGREE = 'ANY';`)*

### 2. Verify Parallelism & Partition Splitting in EXPLAIN
Check `PLAN_TABLE`:
```sql
SELECT QUERYNO, ACCESS_DEGREE, JOIN_DEGREE, PARALLELISM_MODE
FROM PLAN_TABLE
WHERE QUERYNO = 500;
```
`PARALLELISM_MODE = 'C'` (CP parallelism) confirms DB2 splits the query across parallel child tasks—and a major portion of those parallel child tasks automatically execute on zero-MLC **zIIP** engines!

### 3. Keep Buffer Pools & MAXDEGREE Balanced
Set `PARAMDEG` in DSNZPARM to prevent runaway parallelism from flooding small buffer pools during peak OLTP hours.""",
        "prevention": [
            "Enable `DEGREE(ANY)` strictly for batch/reporting/BI queries—keep OLTP sub-second packages at `DEGREE(1)` to avoid task setup overhead.",
            "Partition huge tables by date or key range so DB2 can assign dedicated parallel tasks per partition.",
            "Verify adequate zIIP processor capacity and monitor `zIIP-on-CP` spill rates in RMF reports.",
            "Pair `DEGREE(ANY)` with `ISOLATION(UR)` on read-only reconciliation reports when uncommitted reads are acceptable."
        ],
        "references": [
            {"title": "IBM Db2 13 for z/OS Performance: Query Parallelism Tuning", "url": "https://www.ibm.com/docs/en/db2-for-zos/13?topic=performance-query-parallelism"},
            {"title": "IBM Db2 13 for z/OS: zIIP Offload for Parallel Queries", "url": "https://www.ibm.com/docs/en/db2-for-zos/13"},
            {"title": "StackMF 4HRA & Batch Window Compression", "url": "https://stackmf.com/#maintenance-ams"}
        ]
    },
    {
        "slug": "cobol-u4083-le-abend-traceback-corruption",
        "title": "Diagnosing LE ABEND U4083 (CEE3250C / Corrupted Call Chain or Save Area Overwrite)",
        "category": "ABENDS & Diagnostics",
        "tags": ["U4083", "Language Environment", "CEEDUMP", "Save Area", "COBOL", "S0C4", "ABEND"],
        "reading_time": "9 min read",
        "tldr": "User ABEND U4083 occurs when Language Environment (LE) cannot walk the dynamic save area (DSA) stack during error handling—typically due to a wild branch or Linkage Section overwrite. Learn how to recover the true root exception before U4083.",
        "problem": """A production COBOL batch job crashes with an obscure LE stack failure instead of showing a clean line-numbered S0C4 or S0C7:
```text
CEE0802C Heap storage control information was damaged.
CEE3798I ATTEMPTING TO TAKE A DUMP FOR ABEND U4083 TO DATA SET...
IEF450I JOB042 STEP01 - ABEND=S000 U4083 REASON=00000002
```
Even the `CEEDUMP` traceback prints `Traceback incomplete — DSA chain corrupted`.""",
        "root_cause": """Language Environment requires intact 18-word Register Save Areas (`R13` DSA back-chain pointers) to unwind the call stack when an error occurs or produce a `CEEDUMP`.
`U4083` (`Reason 02` / `03` / `04`) means an application bug **overwrote the DSA chain or heap control block** (for example, writing past the end of a `LINKAGE SECTION` item, uninitialized `OCCURS` subscript, or corrupting `R13` in an Assembler subprogram)—so when LE tries to report the original exception, LE itself crashes with `U4083`!""",
        "solution": """### 1. Disable LE Condition Interception Temporarily via TRAP(OFF)
To capture the **original** hardware abend (`S0C4` or `S0C1`) at the exact failing machine instruction before LE attempts to unwind the corrupted stack, add `TRAP(OFF,NOSPIE)` in `CEEOPTS` (in Dev/QA):
```jcl
//STEP01  EXEC PGM=MYPROG
//CEEOPTS DD *
  TRAP(OFF,NOSPIE)
/*
//SYSUDUMP DD SYSOUT=*
```
*(Remember to remove `TRAP(OFF)` before production!)*

### 2. Enable STORAGE Heap & SSRANGE Bounds Checking
Recompile suspected modules in QA with array bounds checking and use LE `STORAGE` initialization to flush uninitialized pointers:
```jcl
//STEP01  EXEC PGM=MYPROG
//CEEOPTS DD *
  STORAGE(00,NONE,00,0)
  CHECK(ON)
/*
```
And compile COBOL with `SSRANGE` so any table write exceeding `OCCURS` immediately abends on the exact violating line instead of silently corrupting adjacent save areas!""",
        "prevention": [
            "Compile all new and modified COBOL programs with `SSRANGE` during integration testing (in Enterprise COBOL v6, runtime overhead is minimal, or keep `SSRANGE(ZLEN)` active in QA).",
            "Never modify `R13` save area chaining without standard IBM linkage macros (`SAVE` / `RETURN`) in Assembler modules.",
            "Verify `CALL` parameter sizes (`01` lengths) match exactly between caller and callee.",
            "Include `//SYSMDUMP DD` or `//CEEDUMP DD` on critical batch steps so first-failure data capture succeeds."
        ],
        "references": [
            {"title": "IBM Language Environment Debugging Guide: Abend U4083 Reason Codes", "url": "https://www.ibm.com/docs/en/zos/latest?topic=codes-u4083"},
            {"title": "IBM Language Environment: Using TRAP and STORAGE Runtime Options", "url": "https://www.ibm.com/docs/en/zos/latest?topic=options-trap"},
            {"title": "StackMF Mainframe Core Systems Diagnostics", "url": "https://stackmf.com/#maintenance-ams"}
        ]
    }
]

