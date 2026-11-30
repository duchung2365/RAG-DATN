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
import shutil
import sys
import tempfile
import unicodedata
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parent.parent
LAYOUTS = ("page-text", "slides-2x2")
REGION_PROVENANCE_FIELDS = (
    "text_origin",
    "content_type",
    "review_id",
    "extraction_config_sha256",
    "review_status",
    "review_reasons",
)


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
        if region.get("review_status") == "excluded":
            continue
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
            for key in (
                "version_id",
                "subject_ids",
                "original_source_path",
                *REGION_PROVENANCE_FIELDS,
            ):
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


def ocr_config(mode="auto"):
    if mode not in ("auto", "off"):
        raise ValueError("OCR phai la auto hoac off")
    models = ROOT / "runtime/ocr_models/tessdata_fast"
    return dict(
        algorithm="partial-ocr-v1",
        mode=mode,
        dpi=300,
        language="vie+eng",
        engine=load_pymupdf().VersionBind,
        models={
            name: hashlib.sha256((models / f"{name}.traineddata").read_bytes()).hexdigest()
            for name in ("vie", "eng")
            if (models / f"{name}.traineddata").is_file()
        },
    )


def ocr_page_regions(page, native, areas, fingerprint):
    """Keep native text; add only OCR spans outside native word boxes."""
    pdf = load_pymupdf()
    words = page.get_text("words")
    images = page.get_image_info()
    drawings = page.get_drawings()
    # Short native titles alone are not evidence that OCR is needed.
    if not images and len(drawings) < 10:
        return []
    models = ROOT / "runtime/ocr_models/tessdata_fast"
    if not all((models / f"{name}.traineddata").is_file() for name in ("vie", "eng")):
        raise RuntimeError("Thieu model OCR vie/eng trong runtime/ocr_models/tessdata_fast")
    pinned = json.loads((models / "manifest.json").read_text(encoding="utf-8"))
    for model in pinned["models"]:
        path = models / f"{model['language']}.traineddata"
        if hashlib.sha256(path.read_bytes()).hexdigest() != model["sha256"]:
            raise RuntimeError("Model OCR khong khop hash trong manifest")
    textpage = page.get_textpage_ocr(language="vie+eng", dpi=300, full=False, tessdata=str(models))
    raw = page.get_text("dict", textpage=textpage)
    result = []
    native_boxes = [pdf.Rect(word[:4]) for word in words]
    for block in raw["blocks"]:
        for area, bounds in areas:
            clip = pdf.Rect(bounds)
            lines, boxes = [], []
            for line in block.get("lines", []):
                parts = []
                for span in line["spans"]:
                    box = pdf.Rect(span["bbox"])
                    if "GlyphLessFont" not in span["font"] or not clip.contains(
                        (box.tl + box.br) / 2
                    ):
                        continue
                    if any((box & old).get_area() > box.get_area() * 0.5 for old in native_boxes):
                        continue
                    if span["text"].strip():
                        parts.append(span["text"])
                        boxes.append(list(box))
                if parts:
                    lines.append(" ".join(parts))
            text = unicodedata.normalize("NFC", "\n".join(lines)).strip()
            if not text:
                continue
            reasons = []
            if len(text) < 80:
                reasons.append("short_text_or_diagram_labels")
            if re.search(r"[$={}<>]|#include|\b(?:mov|add|sub|printf|cout)\b", text, re.I):
                reasons.append("code_or_mathematical_symbols")
            if "\ufffd" in text or any(0xE000 <= ord(c) <= 0xF8FF for c in text):
                reasons.append("unrecognized_characters")
            if len(drawings) >= 10:
                reasons.append("diagram_table_or_vector_content")
            box = pdf.Rect(boxes[0])
            for item in boxes[1:]:
                box |= pdf.Rect(item)
            template = next(row for row in native if row["region"] == area)
            result.append(
                dict(
                    template,
                    region=f"{area}_ocr_{len(result) + 1}",
                    bbox=list(box),
                    text=text,
                    original_text=text,
                    spacing_candidate=text,
                    text_origin="ocr",
                    review_status="pending" if reasons else "candidate",
                    review_reasons=reasons,
                    extraction_config_sha256=fingerprint,
                    ocr_span_boxes=boxes,
                    lines=[],
                    inserted_spaces=[],
                    removed_footer_lines=[],
                    warnings=[
                        "ocr_accuracy_not_verified",
                        "figures_relations_not_verified",
                        *reasons,
                    ],
                )
            )
    return result


def ocr_review_counts(regions):
    rows = [r for r in regions if r.get("text_origin", "").startswith("ocr")]
    return dict(
        ocr_enabled=bool(rows),
        ocr_regions=len(rows),
        ocr_pending_regions=sum(r.get("review_status") == "pending" for r in rows),
        ocr_pages=len({(r["document_id"], r["page"]) for r in rows}),
    )


def ingest(source, output, layout, chunk_size=180, overlap=30, subject=None, ocr="auto"):
    config = ocr_config(ocr)
    fingerprint = hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()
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
    ocr_attempted_pages = 0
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
                page_regions = []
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
                            text_origin="native",
                        )
                    )
                    page_regions.append(regions[-1])
                if ocr == "auto" and (page.get_image_info() or len(page.get_drawings()) >= 10):
                    ocr_attempted_pages += 1
                    regions.extend(ocr_page_regions(page, page_regions, areas, fingerprint))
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
        extraction_config=config,
        extraction_config_sha256=fingerprint,
        ocr_attempted_pages=ocr_attempted_pages,
        **ocr_review_counts(regions),
        individually_verified=False,
    )
    output.mkdir(parents=True, exist_ok=False)
    for name, records in [("manifest", manifest), ("regions", regions), ("chunks", chunks)]:
        write_jsonl(output / f"{name}.jsonl", records)
    (output / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def ingest_registered(
    source,
    output,
    layout,
    store,
    subject_ids,
    chunk_size=180,
    overlap=30,
    document_id=None,
    ocr="auto",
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
            summary = ingest(source, stage, layout, chunk_size, overlap, ocr=ocr)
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
            or region.get("bbox") != chunk.get("bbox")
            or region.get("review_status") == "excluded"
            or any(
                (key in region) != (key in chunk) or region.get(key) != chunk.get(key)
                for key in REGION_PROVENANCE_FIELDS
            )
            or not 1 <= chunk["page"] <= source["pages"]
            or not 0 <= chunk["char_start"] < chunk["char_end"] <= len(region["text"])
            or region["text"][chunk["char_start"] : chunk["char_end"]] != chunk["text"]
        ):
            errors.append(f"chunk_provenance:{chunk['chunk_id']}")
        seen.add(chunk["chunk_id"])
        by_version[chunk.get("version_id")] += 1
    summary_path = output / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.is_file() else {}
    if summary.get("reviewed_import") or (output / "review.json").is_file():
        errors.extend(validate_review_manifest(output, manifest, regions))
    return dict(
        errors=errors,
        documents=len(manifest),
        chunks=len(chunks),
        chunks_by_version=dict(by_version),
        no_text_regions=sum(not r["text"].strip() for r in regions),
    )


REVIEW_FILES = (
    "manifest.jsonl",
    "regions.jsonl",
    "chunks.jsonl",
    "summary.json",
    "coverage.json",
    "source_notes.json",
)


def validate_review_manifest(output, manifest, regions):
    """Check a source-reviewed package, including declared exclusions, before adoption."""
    output = Path(output)
    errors = []
    try:
        review = json.loads((output / "review.json").read_text(encoding="utf-8"))
        if review.get("schema") != 1 or not str(review.get("reviewer", "")).strip():
            errors.append("review_identity")
        if set(review.get("files", {})) != set(REVIEW_FILES):
            errors.append("review_file_set")
        for name in REVIEW_FILES:
            path = output / name
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != review.get(
                "files", {}
            ).get(name):
                errors.append(f"review_checksum:{name}")
        if (
            len(manifest) != 1
            or review.get("version_id") != manifest[0].get("version_id")
            or review.get("source_sha256") != manifest[0].get("sha256")
        ):
            errors.append("review_source")
        coverage = json.loads((output / "coverage.json").read_text(encoding="utf-8"))
        pages = [entry["page"] for entry in coverage]
        if len(manifest) != 1 or sorted(pages) != list(range(1, manifest[0]["pages"] + 1)):
            errors.append("review_page_coverage")
        allowed = {
            "included",
            "included_with_exclusions",
            "excluded_non_learning",
            "excluded_ambiguous_source",
        }
        for entry in coverage:
            actual = sorted(r["region"] for r in regions if r["page"] == entry["page"])
            if entry.get("status") not in allowed or sorted(entry.get("region_ids", [])) != actual:
                errors.append(f"review_page_regions:{entry['page']}")
            if entry.get("status") == "included" and not actual:
                errors.append(f"review_empty_page:{entry['page']}")
            if entry.get("status") != "included" and not entry.get("exclusions"):
                errors.append(f"review_exclusion_reason:{entry['page']}")
            if str(entry.get("status", "")).startswith("excluded_") and actual:
                errors.append(f"review_excluded_page_has_regions:{entry['page']}")
        if any(not r.get("text_origin") or not r.get("review_id") for r in regions):
            errors.append("review_region_metadata")
        notes = json.loads((output / "source_notes.json").read_text(encoding="utf-8"))
        if any(
            n.get("disposition") not in ("excluded_from_index", "source_bound_description")
            for n in notes
        ):
            errors.append("review_unresolved_note")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        errors.append("review_manifest_invalid")
    return errors


def import_reviewed_artifact(store, artifact):
    """Adopt an immutable, reviewed single-source package; approval/publication stay explicit."""
    artifact = Path(artifact).resolve()
    checked = validate_artifact(artifact)
    summary = json.loads((artifact / "summary.json").read_text(encoding="utf-8"))
    if checked["errors"] or not checked["chunks"] or not summary.get("reviewed_import"):
        raise ValueError("Goi artifact da doi chieu khong hop le")
    review = json.loads((artifact / "review.json").read_text(encoding="utf-8"))
    version_id = review["version_id"]
    version = store.get_version(version_id)
    if version["status"] not in ("needs_review", "processed"):
        raise ValueError("Phien ban chua san sang nhan artifact da doi chieu")
    manifest = json.loads((artifact / "manifest.jsonl").read_text(encoding="utf-8").strip())
    if (
        version["checksum"] != review["source_sha256"]
        or version["document_id"] != manifest["document_id"]
        or not version["immutable_path"]
        or Path(version["immutable_path"]).resolve() != Path(manifest["source_path"]).resolve()
    ):
        raise ValueError("Goi artifact khong khop nguon da dang ky")
    previous = store.artifact_for(version_id)
    for name in REVIEW_FILES + ("review.json",):
        if (artifact / name).is_symlink():
            raise ValueError("Khong nhan symlink trong goi artifact")
    import uuid

    parent = store.path.parent / "artifacts" / version_id
    parent.mkdir(parents=True, exist_ok=True)
    final = parent / uuid.uuid4().hex
    with tempfile.TemporaryDirectory(prefix=".reviewed-", dir=parent) as directory:
        stage = Path(directory) / "artifact"
        stage.mkdir()
        for name in REVIEW_FILES + ("review.json",):
            shutil.copyfile(artifact / name, stage / name)
        if validate_artifact(stage)["errors"]:
            raise ValueError("Artifact thay doi trong luc sao chep")
        stage.rename(final)
    with store.connection:
        store.connection.execute("BEGIN IMMEDIATE")
        if (
            store.artifact_for(version_id) != previous
            or store.get_version(version_id)["status"] != version["status"]
        ):
            raise ValueError("Phien ban thay doi trong luc nhap artifact")
        store.record_artifact(version_id, final, summary)
    return dict(version_id=version_id, artifact_path=str(final), summary=summary)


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


def ingest_one(store, source, subject_ids, layout, document_id=None, ocr="auto"):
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
        protected = summary.get("reviewed_import") and store.artifact_approved(
            info["version_id"], previous
        )
        if protected or (
            summary["layout"] == layout and summary.get("extraction_config") == ocr_config(ocr)
        ):
            return dict(info, artifact_path=str(previous), summary=summary, reused=True)
    import uuid

    output = store.path.parent / "artifacts" / info["version_id"] / uuid.uuid4().hex
    summary = ingest_registered(
        source, output, layout, store, subject_ids, document_id=document_id, ocr=ocr
    )
    return dict(info, artifact_path=str(output), summary=summary, reused=False)


def import_corpus(store, plan_path, review_native=False, ocr="auto"):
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
            info = ingest_one(store, path, item["subject_ids"], item["layout"], ocr=ocr)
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
                    not info["summary"].get("ocr_attempted_pages")
                    and not checked["errors"]
                    and checked["chunks"] > 0
                    and bool(page_counts)
                    and low / len(page_counts) <= 0.15
                )
                from storage import AUTOMATED_REVIEW_PREFIX

                reason = (
                    f"{AUTOMATED_REVIEW_PREFIX}: exact source/offset checks; "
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


def review_ocr_region(store, version_id, page, region_name, text, reason, exclude=False):
    """Write a new artifact; published snapshots retain their original content."""
    import uuid

    if not reason.strip() or (not exclude and not text.strip()):
        raise ValueError("Can noi dung va ly do doi chieu")
    previous = store.artifact_for(version_id)
    summary = json.loads((previous / "summary.json").read_text(encoding="utf-8"))
    if summary.get("reviewed_import"):
        raise ValueError("Goi da dong dau can quy trinh nhap reviewed-artifact")
    regions = [
        json.loads(line)
        for line in (previous / "regions.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    target = next(
        (
            r
            for r in regions
            if r["page"] == page
            and r.get("version_id") == version_id
            and r["region"] == region_name
            and r.get("text_origin", "").startswith("ocr")
        ),
        None,
    )
    if target is None:
        raise ValueError("Khong tim thay vung OCR")
    target.update(
        text=text.strip(),
        review_status="excluded" if exclude else "accepted",
        text_origin="ocr_reviewed" if text.strip() == target["original_text"] else "ocr_corrected",
        review_id=uuid.uuid4().hex,
        review_reason=reason.strip(),
    )
    chunks = make_chunks(regions, summary["chunk_size"], summary["overlap"])
    summary.update(
        ocr_review_counts(regions), chunks=len(chunks), status="needs_review", active=False
    )
    output = previous.parent / uuid.uuid4().hex
    with tempfile.TemporaryDirectory(prefix=".ocr-review-", dir=previous.parent) as temp:
        stage = Path(temp) / "artifact"
        shutil.copytree(previous, stage)
        write_jsonl(stage / "regions.jsonl", regions)
        write_jsonl(stage / "chunks.jsonl", chunks)
        (stage / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        (stage / "ocr_review.json").write_text(
            json.dumps(
                dict(
                    parent=str(previous),
                    page=page,
                    region=region_name,
                    reason=reason.strip(),
                    exclude=exclude,
                )
            ),
            encoding="utf-8",
        )
        checked = validate_artifact(stage)
        if checked["errors"]:
            raise ValueError("Artifact sau hieu dinh khong hop le")
        with store.connection:
            store.connection.execute("BEGIN IMMEDIATE")
            if store.artifact_for(version_id) != previous:
                raise ValueError("Artifact da thay doi; tai lai truoc khi sua")
            stage.rename(output)
            store.record_artifact(version_id, output, summary)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path)
    parser.add_argument(
        "--ocr",
        choices=("auto", "off"),
        default="auto",
        help="OCR cuc bo vung anh/net ve; mac dinh auto",
    )
    parser.add_argument(
        "--subject", help="Ten mon cho file/nhom file; mac dinh lay ten thu muc cha"
    )
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--layout",
        choices=LAYOUTS,
        help="page-text: doc toan trang; slides-2x2: tach 4 slide.",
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
        "--reviewed-artifact", type=Path, help="Nhap goi noi dung da doi chieu nguon"
    )
    parser.add_argument("--review-reason", help="Ly do chap nhan goi da doi chieu sau khi nhap")
    parser.add_argument(
        "--review-native",
        action="store_true",
        help="Duyet corpus phat trien theo gate chu native; khong xac minh hinh/cong thuc",
    )
    parser.add_argument(
        "--publish", action="store_true", help="Cong bo cac phien ban da duyet thanh snapshot BM25"
    )
    args = parser.parse_args()
    if args.reviewed_artifact:
        if not args.db or any(
            (
                args.source,
                args.output,
                args.layout,
                args.subject_id,
                args.subject,
                args.document_id,
                args.import_plan,
                args.publish,
                args.review_native,
            )
        ):
            parser.error("--reviewed-artifact can --db; khong ket hop luong nap/publish khac")
        from storage import Storage

        with Storage(args.db) as store:
            result = import_reviewed_artifact(store, args.reviewed_artifact)
            if args.review_reason:
                store.review_version(result["version_id"], True, args.review_reason)
            result["status"] = store.get_version(result["version_id"])["status"]
            print(json.dumps(result, ensure_ascii=False))
        return
    if args.review_reason:
        parser.error("--review-reason can --reviewed-artifact")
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
            report = import_corpus(store, args.import_plan, args.review_native, args.ocr)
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
                    args.ocr,
                )
        else:
            result = ingest(
                args.source,
                args.output,
                args.layout,
                args.chunk_size,
                args.overlap,
                args.subject,
                args.ocr,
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
