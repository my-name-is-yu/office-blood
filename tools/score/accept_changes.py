"""Makes the references of documents with tracked changes again, with all changes accepted.

LibreOffice exports deleted text and change bars, while SCOPE.md wants the changes accepted, in the reference as well. LibreOffice
accepts them itself here. The PDFs go to `ref/SET-accepted`, where `sets.load` looks first; the first references stay.

    python3 tools/score/accept_changes.py [--set dev|holdout] [--data DIR]

It needs LibreOffice and its Python module `uno`, so it runs without `-I`. Only counts are printed."""
import argparse
import os
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sets
import source


def tracked(items):
    """The items with a reference whose source has tracked changes."""
    found = []
    for i in items:
        if i["ext"] != "docx" or not i["ref"]:
            continue
        try:
            if source.read(i["source"]).tracked:
                found.append(i)
        except Exception:           # the scorer reports sources that it cannot read
            pass
    return found


def connect(pipe, uno):
    context = uno.getComponentContext()
    resolver = context.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", context)
    for _ in range(120):
        try:
            return resolver.resolve("uno:pipe,name=%s;urp;StarOffice.ComponentContext" % pipe)
        except Exception:
            time.sleep(0.5)
    raise SystemExit("LibreOffice does not answer")


def export(office, uno, value, target_of, items):
    """Exports each item with its changes accepted. Returns how many came out."""
    desktop = office.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", office)
    dispatcher = office.ServiceManager.createInstanceWithContext("com.sun.star.frame.DispatchHelper", office)
    made = 0
    for i in items:
        try:
            doc = desktop.loadComponentFromURL(uno.systemPathToFileUrl(os.path.abspath(i["source"])), "_blank", 0, (value("Hidden", True),))
            dispatcher.executeDispatch(doc.getCurrentController().getFrame(), ".uno:AcceptAllTrackedChanges", "", 0, ())
            target = target_of(i)
            doc.storeToURL(uno.systemPathToFileUrl(target + ".part"), (value("FilterName", "writer_pdf_Export"),))
            doc.close(True)
            os.replace(target + ".part", target)
            made += 1
        except Exception:
            pass
    try:
        desktop.terminate()
    except Exception:
        pass
    return made


def main():
    import uno
    from com.sun.star.beans import PropertyValue

    def value(name, v):
        p = PropertyValue()
        p.Name, p.Value = name, v
        return p

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--set", default="dev", choices=("dev", "holdout"))
    ap.add_argument("--data")
    a = ap.parse_args()
    folder = sets.accepted_dir(os.path.join(sets.data_dir(a.data), "ref", a.set))
    items = tracked(sets.load(a.set, a.data)[0])
    os.makedirs(folder, exist_ok=True)
    with tempfile.TemporaryDirectory() as profile:
        pipe = "office-score-%d" % os.getpid()
        process = subprocess.Popen(["soffice", "-env:UserInstallation=file://" + profile, "--headless", "--norestore",
                                    "--accept=pipe,name=%s;urp;" % pipe], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            made = export(connect(pipe, uno), uno, value, lambda i: os.path.join(os.path.abspath(folder), i["id"] + ".pdf"), items)
            process.wait(30)
        finally:
            process.terminate()
    print("%d files with tracked changes, %d references made" % (len(items), made))


if __name__ == "__main__":
    main()
