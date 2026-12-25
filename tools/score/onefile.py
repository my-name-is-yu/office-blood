"""Converts one file and finds out everything about the result."""
import cache
import judge
import metrics
import pdfread
import source
import thumbnail


def score_file(item, engine, pdf, work, store, png=False):
    """The record of one file: converts it to `pdf` and compares that with the source and the reference."""
    digest = cache.file_hash(item["source"])
    src, source_error, foreign = cache.read_source(store, item["source"], digest)
    rec = {"id": item["id"], "ext": item["ext"], "name": item["name"], "has_ref": item["ref"] is not None}
    rec["foreign"] = foreign
    r = engine.convert(item, item["source"], pdf, work)
    rec.update(outcome=r["outcome"], status=r.get("status"), wall=r["wall"], cpu=r["cpu"], rss=r["rss"])
    if r["stderr"].strip():
        rec["stderr"] = r["stderr"].strip()[-1500:]
    report = r["report"]
    if isinstance(report, dict):
        if "error" in report:
            rec["error"] = report["error"]
        else:
            found = [w if isinstance(w, dict) else {"kind": str(w)} for w in report.get("warnings") or ()]
            counted = [w for w in found if w.get("level") != "Info" or w.get("kind") not in judge.INFORMATION]
            rec["report"] = {"clean": report.get("clean") is True and not counted, "kinds": sorted({str(w.get("kind")) for w in counted}),
                             "warnings": found[:40]}
    if src is not None:
        rec["features"], rec["tracked"] = src.features, src.tracked and not item.get("accepted", False)
        rec["saved_pages"] = src.saved_pages
    else:
        rec["source_error"] = source_error
    if rec["outcome"] != "ok":
        return rec
    made = cache.file_hash(pdf)
    key = made, cache.file_hash(item["ref"]) if item["ref"] else None, digest
    # The same output as in an earlier run has the same result.
    known = store.get("result", *key)
    cand = None
    try:
        if known is None:
            cand = pdfread.Document(pdf)
            if png:
                cand.keep = dict.fromkeys(metrics.png_pages(cand.n, cand.n))
            known = compare_pdf(cand, item, src, cache.open_reference(store, item["ref"], key[1]) if item["ref"] else None)
            store.put("result", known, *key)
        rec.update(known["record"])
        if png and hasattr(engine, "png"):
            drawn = engine.png(item["source"], work)
            rec["png"] = {"outcome": drawn["outcome"], "pages": len(drawn["files"]), "expected": known["pages"]}
            if drawn["outcome"] == "ok":
                files = drawn["files"]
                looked_at = metrics.png_pages(known["pages"], len(files))
                key = "png", made, len(files), *(cache.file_hash(files[i]) for i in looked_at)
                difference = store.get("result", *key)
                if difference is None:
                    cand = cand or pdfread.Document(pdf)
                    difference = round(metrics.compare_png(cand, files), 4)
                    store.put("result", difference, *key)
                rec["png"]["difference"] = difference
    except pdfread.Unopened as e:
        rec["unreadable"] = str(e)
    finally:
        if cand is not None:
            cand.close()
    return rec


def check_stable(item, engine, pdf, work, png):
    """The part of a record that item 1 needs."""
    r = engine.convert(item, item["source"], pdf, work)
    rec = {"id": item["id"], "ext": item["ext"], "name": item["name"], "outcome": r["outcome"], "wall": r["wall"], "rss": r["rss"],
           "stderr": r["stderr"][-500:]}
    if png and r["outcome"] == "ok":
        rec["png"] = {"outcome": engine.png(item["source"], work)["outcome"]}
    return rec


def compare_pdf(cand, item, src, ref):
    """All that is said about an output PDF: its number of pages and what goes into the record."""
    record, ref_text = {}, None
    if ref is not None:
        record["compare"], text, ref_text = metrics.compare(cand, ref)
        picture = thumbnail.saved(item["source"]) if item["ext"] == "pptx" and cand.n and ref.n else None
        if picture is not None:
            whole = pdfread.Document(item["ref"])
            record["thumbnail"] = {"output": thumbnail.difference(cand, picture), "reference": thumbnail.difference(whole, picture)}
            whole.close()
        ref.close()
    else:
        text = metrics.look(cand)
        record["loose_fonts"] = sorted(cand.loose_fonts)[:20]
    if src is not None:
        record["text"] = source.compare_text(src, text, pdfread.fold_text, ref_text)
    elif ref is not None:
        record["text"] = {"recall": round(record["compare"]["aligned"], 4), "extra": 0.0, "bad_share": 0.0, "lost": []}
    return {"pages": cand.n, "record": record}
