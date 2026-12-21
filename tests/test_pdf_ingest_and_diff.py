import ezdxf
import pymupdf
import pytest

from insaat_autocad_mcp.aec.pdf_ingest import drawing_diff, extract_pdf
from insaat_autocad_mcp.aec.renderer import render


def test_pdf_page_and_revision(tmp_path):
    def make(name, text):
        file = tmp_path / name
        with pymupdf.open() as pdf:
            page = pdf.new_page()
            page.draw_line((20, 20), (200, 20))
            page.draw_rect((25, 25, 90, 90))
            page.insert_text((100, 130), text)
            page.add_text_annot((40, 60), "Review outlet")
            pdf.save(file)
        return file

    file = make("rev.pdf", "REV 01")
    a, png = extract_pdf(file)
    b, _ = extract_pdf(make("rev2.pdf", "REV 02"))
    assert len(a["lines"]) == 5 and len(a["paths"]) >= 2
    assert a["revisions"][0]["text"] == "REV 01"
    assert a["annotations"][0]["text"] == "Review outlet" and png.startswith(b"\x89PNG")
    diff = drawing_diff(a, b)
    assert diff["added"] == diff["removed"] == 1 and diff["unchanged"] >= 2
    with pytest.raises(ValueError):
        extract_pdf(file, 0)


def test_dxf_diff_and_pdf_export(tmp_path):
    before = ezdxf.new()
    after = ezdxf.new()
    for doc in (before, after):
        doc.modelspace().add_line((0, 0), (100, 100))
    after.modelspace().add_line((0, 0), (100, 100))
    delta = drawing_diff(before, after)
    assert (delta["removed"], delta["added"], delta["unchanged"]) == (0, 1, 1)
    data, _ = render(after, fmt="pdf")
    file = tmp_path / "view.pdf"
    file.write_bytes(data)
    assert extract_pdf(file, include_render=False)[0]["paths"]


def test_paper_space_title_change():
    from insaat_autocad_mcp.aec.critique import inspect_drawing

    def sheet(revision):
        doc = ezdxf.new()
        block = doc.blocks.new("TITLE")
        block.add_attdef("REV", (0, 0))
        page = doc.layouts.get("Layout1")
        page.add_blockref("TITLE", (0, 0)).add_auto_attribs({"REV": revision})
        return doc

    before = sheet("01")
    after = sheet("02")
    delta = drawing_diff(before, after)
    assert delta["added"] == delta["removed"] == 1
    assert inspect_drawing(after)["title_blocks"][0]["layout"] == "Layout1"
