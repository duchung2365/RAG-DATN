"""PyMuPDF extraction and chunking with an explicitly selected layout.

This is a development artifact builder, not a document lifecycle service.
"""

import argparse
from collections import Counter
import hashlib
import importlib
import json
from pathlib import Path
import re
import sys
import tempfile
import unicodedata
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parent.parent
LAYOUTS = ("page-text", "slides-2x2")


def load_pymupdf():
    """Import only when extracting, so CLI/help do not need the PDF runtime."""
    try:
        module = importlib.import_module("pymupdf")
    except ImportError:
        local_dependencies = Path(__file__).resolve().parent / ".deps"
        if local_dependencies.is_dir() and str(local_dependencies) not in sys.path:
            sys.path.insert(0, str(local_dependencies))
        module = importlib.import_module("pymupdf")
    if not hasattr(module, "open"):
        raise RuntimeError("PyMuPDF khong doc duoc; kiem tra moi truong/cai dat thu vien.")
    return module


def write_jsonl(path, rows):
    path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8"
    )


def make_chunks(regions, size=180, overlap=30):
    if size <= 0 or not 0 <= overlap < size:
        raise ValueError("Can 0 <= overlap < chunk size")
    chunks = []
    for region in regions:
        text = region["text"]
        words = list(re.finditer(r"\S+", text))
        for start in range(0, len(words), size - overlap):
            end = min(start + size, len(words))
            a, b = words[start].start(), words[end - 1].end()
            meta = {
                key: region[key]
                for key in (
                    "document_id",
                    "version",
                    "file",
                    "source_path",
                    "subject",
                    "page",
                    "region",
                    "bbox",
                    "warnings",
                )
            }
            for key in ("version_id", "subject_ids", "original_source_path"):
                if key in region:
                    meta[key] = region[key]
            chunks.append(
                dict(
                    meta,
                    chunk_id=(
                        f"{region['document_id']}:"
                        f"{region['version']}:{region['page']}:{region['region']}:{start}"
                    ),
                    char_start=a,
                    char_end=b,
                    text=text[a:b],
                )
            )
            if end == len(words):
                break
    return chunks


def ingest(source, output, layout, chunk_size=180, overlap=30, subject=None):
    source, output = Path(source).resolve(), Path(output).resolve()
    if layout not in LAYOUTS:
        raise ValueError("Chon page-text hoac slides-2x2; chua co tu nhan dang bo cuc.")
    if chunk_size <= 0 or not 0 <= overlap < chunk_size:
        raise ValueError("Can 0 <= overlap < chunk size")
    if not source.exists():
        raise ValueError("Nguon khong ton tai")
    if output.exists():
        raise FileExistsError("Thu muc ket qua da ton tai; chon thu muc moi")
    if source.is_file():
        if source.suffix.lower() != ".pdf":
            raise ValueError("File nguon phai la PDF")
        files, source_root = [source], source.parent
    else:
        files = sorted(p for p in source.rglob("*") if p.is_file() and p.suffix.lower() == ".pdf")
        source_root = source
    if not files:
        raise ValueError("Khong co PDF trong thu muc nguon")
    pdf = load_pymupdf()
    manifest, regions = [], []
    for path in files:
        relative = path.relative_to(source_root).as_posix()
        subject_name = subject if subject is not None else path.parent.name
        checksum = hashlib.sha256(path.read_bytes()).hexdigest()
        doc_id = hashlib.sha256(relative.encode()).hexdigest()[:16]
        with pdf.open(path) as doc:
            if doc.needs_pass:
                raise ValueError(f"PDF can mat khau: {relative}; chua tao output.")
            if len(doc) == 0:
                raise ValueError(f"PDF khong co trang: {relative}")
            manifest.append(
                dict(
                    document_id=doc_id,
                    file=relative,
                    subject=subject_name,
                    sha256=checksum,
                    pages=len(doc),
                    source_url=None,
                    usage_permission="chua_xac_nhan",
                )
            )
            for page in doc:
                w, h = page.rect.width, page.rect.height
                areas = [
                    ("tren_trai", (0, 0, w / 2, h / 2)),
                    ("duoi_trai", (0, h / 2, w / 2, h)),
                    ("tren_phai", (w / 2, 0, w, h / 2)),
                    ("duoi_phai", (w / 2, h / 2, w, h)),
                ]
                if layout == "page-text":
                    areas = [("whole_page", (0, 0, w, h))]
                for order, (name, bounds) in enumerate(areas, 1):
                    clip = pdf.Rect(bounds)
                    original = page.get_text("text", clip=clip, sort=True).strip()
                    if layout == "slides-2x2":
                        candidate, insertions, cleaned, removed, lines = text_with_geometric_spaces(
                            page, clip
                        )
                    else:
                        # Whole-page text: avoid slide-specific spacing/footer heuristics.
                        candidate = original
                        cleaned = "\n".join(
                            line.rstrip()
                            for line in unicodedata.normalize("NFC", original).splitlines()
                        ).strip()
                        insertions, removed, lines = [], [], []
                    private_count = sum(0xE000 <= ord(c) <= 0xF8FF for c in cleaned)
                    warnings = [
                        "layout_and_text_not_individually_verified",
                        "formulas_and_figures_not_validated",
                    ]
                    if layout == "page-text":
                        warnings.append("whole_page_reading_order_unverified")
                    if not cleaned.strip():
                        warnings.append("no_extractable_text_needs_review_or_ocr")
                    if len(cleaned.strip()) < 80:
                        warnings.append("low_text_or_unused_region")
                    if private_count:
                        warnings.append("private_use_font_characters")
                    regions.append(
                        dict(
                            document_id=doc_id,
                            version=checksum,
                            file=relative,
                            source_path=str(path),
                            subject=subject_name,
                            page=page.number + 1,
                            region=name,
                            region_order=order,
                            bbox=list(bounds),
                            layout=layout,
                            original_text=original,
                            spacing_candidate=candidate,
                            text=cleaned,
                            inserted_spaces=insertions,
                            removed_footer_lines=removed,
                            lines=lines,
                            private_use_character_count=private_count,
                            warnings=warnings,
                        )
                    )
    chunks = make_chunks(regions, chunk_size, overlap)
    summary = dict(
        extractor="PyMuPDF",
        version=pdf.VersionBind,
        layout=layout,
        documents=len(manifest),
        pages=sum(m["pages"] for m in manifest),
        regions=len(regions),
        chunks=len(chunks),
        chunk_size=chunk_size,
        overlap=overlap,
        chunk_unit="whitespace_words",
        gap_ratio=0.12 if layout == "slides-2x2" else None,
        no_text_regions=sum(
            "no_extractable_text_needs_review_or_ocr" in r["warnings"] for r in regions
        ),
        low_text_regions=sum("low_text_or_unused_region" in r["warnings"] for r in regions),
        ocr_enabled=False,
        individually_verified=False,
    )
    output.mkdir(parents=True, exist_ok=False)
    for name, records in [("manifest", manifest), ("regions", regions), ("chunks", chunks)]:
        write_jsonl(output / f"{name}.jsonl", records)
    (output / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def ingest_registered(
    source, output, layout, store, subject_ids, chunk_size=180, overlap=30, document_id=None
):
    """Register, extract into staging, map stable IDs and record a reviewed-needed artifact.

    No index is activated. If DB publication fails after rename, keep the orphan
    output for diagnosis; it has no committed artifact pointer.
    """
    source, output = Path(source).resolve(), Path(output).resolve()
    if output.exists():
        raise FileExistsError("Thu muc ket qua da ton tai")
    if layout not in LAYOUTS or chunk_size <= 0 or not 0 <= overlap < chunk_size:
        raise ValueError("Bo cuc hoac chunking khong hop le")
    if isinstance(subject_ids, str) or not subject_ids:
        raise ValueError("Can danh sach subject_id da dang ky")
    known = {s["subject_id"] for s in store.list_subjects()}
    if not set(subject_ids) <= known:
        raise ValueError("subject_id chua co trong danh muc")
    files = (
        [source]
        if source.is_file() and source.suffix.lower() == ".pdf"
        else sorted(p for p in source.rglob("*") if p.is_file() and p.suffix.lower() == ".pdf")
    )
    if not files:
        raise ValueError("Khong co PDF trong nguon")
    if document_id is not None and len(files) != 1:
        raise ValueError("Thay phien ban chi nhan mot file PDF")
    registered, claimed, expected_files = {}, set(), {}
    try:
        for path in files:
            info = store.register_document(path, subject_ids, document_id=document_id)
            store.freeze_source(info["version_id"])
            version = store.get_version(info["version_id"])
            expected_files[path] = version["checksum"]
            if version["checksum"] not in registered:
                registered[version["checksum"]] = version
                if store.begin_processing(version["version_id"]):
                    claimed.add(version["version_id"])
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".ingestion-", dir=output.parent) as temporary:
            stage = Path(temporary) / "artifact"
            summary = ingest(source, stage, layout, chunk_size, overlap)
            if any(
                hashlib.sha256(path.read_bytes()).hexdigest() != checksum
                for path, checksum in expected_files.items()
            ):
                raise ValueError("File da thay doi trong luc xu ly; can nap lai")
            regions = [
                json.loads(line)
                for line in (stage / "regions.jsonl").read_text(encoding="utf-8").splitlines()
            ]
            manifest = [
                json.loads(line)
                for line in (stage / "manifest.jsonl").read_text(encoding="utf-8").splitlines()
            ]
            if {row["sha256"] for row in manifest} != set(registered):
                raise ValueError("Danh sach file da thay doi trong luc xu ly")
            for row in [*regions, *manifest]:
                checksum = row.get("sha256", row.get("version"))
                if checksum not in registered:
                    raise ValueError("File da thay doi trong luc xu ly; can nap lai")
                version = registered[checksum]
                row["document_id"] = version["document_id"]
                row["version_id"] = version["version_id"]
                row["subject_ids"] = store.document_subject_ids(version["document_id"])
                row["original_source_path"] = row.get("source_path", version["source_path"])
                row["source_path"] = version["immutable_path"]
            # Same bytes from multiple paths produce one source, not duplicate context.
            manifest = list({r["version_id"]: r for r in manifest}.values())
            regions = list({(r["version_id"], r["page"], r["region"]): r for r in regions}.values())
            chunks = make_chunks(regions, chunk_size, overlap)
            summary.update(
                documents=len(manifest),
                pages=sum(r["pages"] for r in manifest),
                regions=len(regions),
                chunks=len(chunks),
                storage_schema=3,
                status="needs_review",
                active=False,
                no_text_regions=sum(not r["text"].strip() for r in regions),
                low_text_regions=sum("low_text_or_unused_region" in r["warnings"] for r in regions),
            )
            for name, rows in [("manifest", manifest), ("regions", regions), ("chunks", chunks)]:
                write_jsonl(stage / f"{name}.jsonl", rows)
            (stage / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
            stage.rename(output)
        with store.connection:
            for version in registered.values():
                store.record_artifact(version["version_id"], output, summary)
                if version["version_id"] in claimed:
                    store.connection.execute(
                        """
                        UPDATE document_versions SET status='needs_review', error=NULL,
                        updated_at=CURRENT_TIMESTAMP WHERE version_id=? AND status='processing'
                    """,
                        (version["version_id"],),
                    )
        return summary
    except Exception as error:
        for version_id in claimed:
            if store.get_version(version_id)["status"] == "processing":
                store.set_version_status(version_id, "failed", str(error) or type(error).__name__)
        raise


def validate_artifact(output):
    """Check provenance and exact offsets without re-extracting PDFs."""
    output = Path(output)
    errors = []
    manifest = [
        json.loads(line)
        for line in (output / "manifest.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    regions = [
        json.loads(line)
        for line in (output / "regions.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    chunks = [
        json.loads(line)
        for line in (output / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    sources = {r["version_id"]: r for r in manifest}
    mapping = {(r.get("version_id"), r["page"], r["region"]): r for r in regions}
    for version_id, source in sources.items():
        path = Path(source["source_path"])
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != source["sha256"]:
            errors.append(f"source_checksum:{version_id}")
    seen = set()
    by_version = Counter()
    for chunk in chunks:
        region = mapping.get((chunk.get("version_id"), chunk["page"], chunk["region"]))
        source = sources.get(chunk.get("version_id"))
        if (
            region is None
            or source is None
            or chunk["chunk_id"] in seen
            or source["document_id"] != chunk["document_id"]
            or source["sha256"] != chunk["version"]
            or source["source_path"] != chunk["source_path"]
            or not 1 <= chunk["page"] <= source["pages"]
            or not 0 <= chunk["char_start"] < chunk["char_end"] <= len(region["text"])
            or region["text"][chunk["char_start"] : chunk["char_end"]] != chunk["text"]
        ):
            errors.append(f"chunk_provenance:{chunk['chunk_id']}")
        seen.add(chunk["chunk_id"])
        by_version[chunk.get("version_id")] += 1
    return dict(
        errors=errors,
        documents=len(manifest),
        chunks=len(chunks),
        chunks_by_version=dict(by_version),
        no_text_regions=sum(not r["text"].strip() for r in regions),
    )


def register_catalogue(store, source_root=ROOT / "datamonhoc"):
    """Import actual source folders and syllabus titles; never seed example subjects."""
    existing = store.list_subjects()
    rows = []
    for folder in sorted(Path(source_root).iterdir()):
        if not folder.is_dir():
            continue
        name, code = folder.name, None
        for syllabus in sorted(folder.glob("IT*.docx")):
            with zipfile.ZipFile(syllabus) as z:
                xml = ET.fromstring(z.read("word/document.xml"))
                ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
                for paragraph in xml.iter(ns + "p"):
                    text = "".join(t.text or "" for t in paragraph.iter(ns + "t")).strip()
                    match = re.match(r"^(IT\d+)\s*-\s*(.+)", text)
                    if match:
                        code, name = match.groups()
                        break
            if code:
                break
        subject_id = (
            code.lower()
            if code
            else re.sub(
                r"[^a-z0-9]+",
                "-",
                unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower(),
            ).strip("-")
        )
        known = next(
            (
                s
                for s in existing
                if s["subject_id"] == subject_id or (code and s["course_code"] == code)
            ),
            None,
        )
        if known:
            subject_id = known["subject_id"]
        else:
            store.add_subject(name, subject_id, code, aliases=[folder.name])
        rows.append(
            dict(
                subject_id=subject_id,
                name=name,
                course_code=code,
                source_folder=str(folder.resolve()),
            )
        )
    return rows


def ingest_one(store, source, subject_ids, layout, document_id=None):
    """Idempotent document-service entry point for batch jobs and the UI."""
    source = Path(source).resolve()
    info = store.register_document(source, subject_ids, document_id=document_id)
    version = store.get_version(info["version_id"])
    try:
        previous = store.artifact_for(info["version_id"])
    except ValueError:
        previous = None
    if previous and previous.is_dir() and version["status"] in ("needs_review", "processed"):
        summary = json.loads((previous / "summary.json").read_text(encoding="utf-8"))
        if summary["layout"] == layout:
            return dict(info, artifact_path=str(previous), summary=summary, reused=True)
    import uuid

    output = store.path.parent / "artifacts" / info["version_id"] / uuid.uuid4().hex
    summary = ingest_registered(source, output, layout, store, subject_ids, document_id=document_id)
    return dict(info, artifact_path=str(output), summary=summary, reused=False)


def import_corpus(store, plan_path, review_native=False):
    """Execute a reviewed file/layout plan; failures stay visible and do not stop other files."""
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    if plan.get("schema") != 1:
        raise ValueError("Ke hoach nap khong duoc ho tro")
    report = []
    for item in plan["documents"]:
        path = (ROOT / item["source"]).resolve()
        if not path.is_relative_to((ROOT / "datamonhoc").resolve()):
            raise ValueError("Nguon nam ngoai kho hoc lieu")
        try:
            info = ingest_one(store, path, item["subject_ids"], item["layout"])
            version = store.get_version(info["version_id"])
            accepted = version["status"] == "processed" and store.artifact_approved(
                info["version_id"], info["artifact_path"]
            )
            if review_native and not accepted:
                checked = validate_artifact(info["artifact_path"])
                page_counts = Counter()
                with (Path(info["artifact_path"]) / "regions.jsonl").open(
                    encoding="utf-8"
                ) as stream:
                    for line in stream:
                        region = json.loads(line)
                        page_counts[region["page"]] += sum(c.isalnum() for c in region["text"])
                # Explicit conservative native-text gate. This approves only a partial-text
                # development corpus, not formula/image fidelity or production completeness.
                low = sum(n < 40 for n in page_counts.values())
                accepted = (
                    not checked["errors"]
                    and checked["chunks"] > 0
                    and bool(page_counts)
                    and low / len(page_counts) <= 0.15
                )
                reason = (
                    f"Automated development review: exact source/offset checks; "
                    f"{low}/{len(page_counts)} pages below 40 alphanumeric characters; "
                    "midpoint layout inspected in full-source audit. "
                    "Figures, formulas and missing image text remain unverified. "
                    + (
                        "Native-text gate passed (<=15% low-text pages)."
                        if accepted
                        else "Held for further text/OCR/content review."
                    )
                )
                store.review_version(info["version_id"], accepted, reason)
            report.append(
                dict(
                    source=item["source"],
                    version_id=info["version_id"],
                    accepted=accepted,
                    chunks=info["summary"]["chunks"],
                )
            )
            print(
                f"{len(report)}/{len(plan['documents'])} {path.name}: "
                f"{info['summary']['chunks']} chunks; {'processed' if accepted else 'needs_review'}",
                flush=True,
            )
        except (OSError, ValueError, RuntimeError) as error:
            report.append(dict(source=item["source"], accepted=False, error=str(error)))
            print(f"{path.name}: {type(error).__name__}", flush=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path)
    parser.add_argument(
        "--subject", help="Ten mon cho file/nhom file; mac dinh lay ten thu muc cha"
    )
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--layout",
        choices=LAYOUTS,
        help="page-text: doc toan trang; slides-2x2: tach 4 slide. Chua co auto/OCR.",
    )
    parser.add_argument("--chunk-size", type=int, default=180)
    parser.add_argument("--overlap", type=int, default=30)
    parser.add_argument("--db", type=Path, help="Noi SQLite; bo qua de chay thu khong ghi DB")
    parser.add_argument(
        "--subject-id",
        action="append",
        help="ID mon da co trong SQLite; lap lai de lien ket nhieu mon",
    )
    parser.add_argument(
        "--document-id", help="ID tai lieu khi nap phien ban thay the, chi mot file"
    )
    parser.add_argument("--import-plan", type=Path, help="Nap danh sach file/bo cuc da kiem tra")
    parser.add_argument(
        "--review-native",
        action="store_true",
        help="Duyet corpus phat trien theo gate chu native; khong xac minh hinh/cong thuc",
    )
    parser.add_argument(
        "--publish", action="store_true", help="Cong bo cac phien ban da duyet thanh snapshot BM25"
    )
    args = parser.parse_args()
    if args.import_plan:
        if (
            not args.db
            or args.source
            or args.output
            or args.layout
            or args.subject_id
            or args.document_id
        ):
            parser.error("--import-plan can --db va khong ket hop tham so nap mot nguon")
        from storage import Storage

        with Storage(args.db) as store:
            report = import_corpus(store, args.import_plan, args.review_native)
            if args.publish:
                from retrieval import publish_corpus

                accepted = [r["version_id"] for r in report if r["accepted"]]
                published = publish_corpus(store, accepted)
                print(
                    json.dumps(
                        dict(snapshot_id=published["snapshot_id"], config=published["config"])
                    )
                )
        return
    if not args.source or not args.output or not args.layout:
        parser.error("Can --source, --output, --layout hoac --import-plan")
    if args.db is None and (args.subject_id or args.document_id):
        parser.error("--subject-id/--document-id can --db")
    if args.db is not None and (not args.subject_id or args.subject is not None):
        parser.error("Voi --db, dung --subject-id thay cho --subject")
    try:
        if args.db is not None:
            from storage import Storage

            with Storage(args.db) as store:
                result = ingest_registered(
                    args.source,
                    args.output,
                    args.layout,
                    store,
                    args.subject_id,
                    args.chunk_size,
                    args.overlap,
                    args.document_id,
                )
        else:
            result = ingest(
                args.source, args.output, args.layout, args.chunk_size, args.overlap, args.subject
            )
    except (ValueError, FileExistsError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))


def text_with_geometric_spaces(page, clip, gap_ratio=0.12):
    """Chen khoang trang theo khe ho, khong doan tu bang LLM/tu dien.

    Nguong chi la ung vien cho mau; giu nguyen ky tu goc va ghi log moi lan chen.
    """
    raw = page.get_text("rawdict", clip=clip)
    lines, insertions, positioned_lines = [], [], []
    for block in raw["blocks"]:
        for line in block.get("lines", []):
            chars = [(char, span["size"]) for span in line["spans"] for char in span["chars"]]
            result = []
            previous = None
            for char, size in chars:
                if previous:
                    before, previous_size = previous
                    gap = char["bbox"][0] - before["bbox"][2]
                    # Chi xu ly dong ngang va ranh gioi chu cai.
                    if (
                        line["dir"] == (1.0, 0.0)
                        and before["c"].isalpha()
                        and char["c"].isalpha()
                        and gap > gap_ratio * min(size, previous_size)
                    ):
                        result.append(" ")
                        insertions.append(
                            dict(
                                left=before["c"],
                                right=char["c"],
                                gap=round(gap, 4),
                                bbox=char["bbox"],
                            )
                        )
                result.append(char["c"])
                previous = (char, size)
            lines.append("".join(result).strip())
            positioned_lines.append(dict(text=lines[-1], bbox=list(line["bbox"])))
    # Footer rule is deliberately narrow: a standalone PDF page number,
    # matching this page, within the bottom 8% of the complete page.
    removed = [
        line
        for line in positioned_lines
        if line["text"] == str(page.number + 1) and line["bbox"][1] > page.rect.height * 0.92
    ]
    kept = [line for line in positioned_lines if line not in removed]
    kept.sort(key=lambda line: (line["bbox"][1], line["bbox"][0]))
    rows = []
    for line in kept:
        if rows:
            anchor = rows[-1][0]["bbox"]
            box = line["bbox"]
            same_row = abs(box[1] - anchor[1]) < 0.5 * min(box[3] - box[1], anchor[3] - anchor[1])
        else:
            same_row = False
        if same_row:
            rows[-1].append(line)
        else:
            rows.append([line])
    kept = [line for row in rows for line in sorted(row, key=lambda item: item["bbox"][0])]
    cleaned = "\n".join(line["text"] for line in kept).strip()
    assert Counter("".join(cleaned.split())) + Counter(
        "".join("".join(line["text"].split()) for line in removed)
    ) == Counter("".join("".join(lines).split()))
    return "\n".join(lines).strip(), insertions, cleaned, removed, kept


if __name__ == "__main__":
    main()
