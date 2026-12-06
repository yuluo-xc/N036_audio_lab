import pymupdf
import pathlib

pdf = r"E:\hyc\study\program\Python\N036_audio_lab\s11042-022-12719-0.pdf"
doc = pymupdf.open(pdf)
print("pages:", doc.page_count)
out = []
for i, page in enumerate(doc, 1):
    out.append(f"===== PAGE {i} =====")
    out.append(page.get_text("text", sort=True))

work = pathlib.Path(r"E:\hyc\study\program\Python\N036_audio_lab\work")
work.mkdir(exist_ok=True)
(work / "paper_text.txt").write_text("\n".join(out), encoding="utf-8")
print("done, chars:", sum(len(x) for x in out))
