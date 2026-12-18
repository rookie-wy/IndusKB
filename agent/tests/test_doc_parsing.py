"""文档解析链路验证：MinerU 调用序列、降级链、各格式真实解析、入库全链路。

与 test_parser_utils 之类的纯单测不同，本文件**尽可能使用真实依赖**：
- 用 PyMuPDF(fitz) 现场生成真实 PDF，用 pdfplumber / python-docx / openpyxl 真实解析；
- 用真实的 `PymuDocDataset` / `SupportedPdfParseMethod`；
- 仅 mock 必须依赖模型权重的那一步（`doc_analyze` 需要 ultralytics，当前环境未安装）。

这样做的价值：`_parse_pdf_mineru` 曾在**没有任何真实 PDF 参与**的情况下被"修复"，
实际调用的是 `PymuDocDataset` 上不存在的 `analyze()` 方法，导致 MinerU 分支永远静默失败。
下面的用例把「调用序列」和「降级路径」都钉住，避免同类问题复发。
"""
from __future__ import annotations

import sys
import types
import uuid

import pytest

from agent.core.exceptions import UnsupportedFormatError
from agent.services.ingestion import doc_parser as dp

# ---------------------------------------------------------------------------
# 测试素材生成（真实文件）
# ---------------------------------------------------------------------------

# 注：PyMuPDF 内置字体无法编码 CJK，写入中文会变成替换字符，
# 导致"提取不到中文"的假失败。生成测试 PDF 统一使用 ASCII 文本。
PDF_LINES = [
    "Injection Molding Machine AH-850 hydraulic pressure unstable",
    "1. Check relief valve setting 140-160 bar",
    "2. Measure pump outlet pressure; below 120 bar means pump worn",
]


def make_text_pdf(path, lines=None):
    """生成带可提取文本层的真实 PDF。"""
    import fitz

    doc = fitz.open()
    page = doc.new_page()
    y = 100
    for line in lines or PDF_LINES:
        page.insert_text((72, y), line, fontsize=11)
        y += 24
    doc.save(str(path))
    doc.close()
    return path


def make_image_only_pdf(path):
    """生成只有图像、无文本层的 PDF（模拟扫描件）。"""
    import fitz

    doc = fitz.open()
    page = doc.new_page()
    page.draw_rect(fitz.Rect(50, 50, 400, 300), color=(0, 0, 0), fill=(0.8, 0.8, 0.8))
    doc.save(str(path))
    doc.close()
    return path


class FakePipeResult:
    def __init__(self, markdown: str):
        self._markdown = markdown
        self.markdown_dirs: list[str] = []

    def get_markdown(self, image_dir: str = "") -> str:
        self.markdown_dirs.append(image_dir)
        return self._markdown


class FakeInferResult:
    """模拟 magic_pdf 的推理结果：提供 pipe_txt_mode / pipe_ocr_mode。"""

    _PIPE_METHODS = ("pipe_txt_mode", "pipe_ocr_mode")

    def __init__(self, markdown: str, recorder: list):
        self._markdown = markdown
        self._recorder = recorder

    def __getattr__(self, name):
        if name not in FakeInferResult._PIPE_METHODS:
            raise AttributeError(name)

        def _pipe(writer, *args, **kwargs):
            self._recorder.append(name)
            return FakePipeResult(self._markdown)

        return _pipe


@pytest.fixture
def mineru_stub(monkeypatch):
    """注入可用的 doc_analyze（真实实现需 ultralytics + 权重，当前环境不可用）。

    返回 (recorder, set_markdown)，recorder 记录真实调用顺序。
    magic-pdf 属 pyproject [ocr] 可选重型依赖，未安装时跳过依赖真实 PymuDocDataset 的用例。
    """
    pytest.importorskip("magic_pdf", reason="可选重型依赖 magic-pdf 未安装（pip install -e agent[ocr]）")
    recorder: list = []
    state = {"markdown": "# MinerU markdown\n\nrelief valve 140-160 bar"}

    def fake_doc_analyze(dataset, ocr=False, **kwargs):
        recorder.append(f"doc_analyze(ocr={ocr})")
        return FakeInferResult(state["markdown"], recorder)

    module = types.ModuleType("magic_pdf.model.doc_analyze_by_custom_model")
    module.doc_analyze = fake_doc_analyze
    monkeypatch.setitem(sys.modules, "magic_pdf.model.doc_analyze_by_custom_model", module)
    return recorder, state


def force_classify(monkeypatch, method_name: str):
    """把真实的 classify() 固定为指定分支（TXT / OCR），其余逻辑保持真实。"""
    from magic_pdf.data.dataset import PymuDocDataset, SupportedPdfParseMethod

    target = getattr(SupportedPdfParseMethod, method_name)
    monkeypatch.setattr(PymuDocDataset, "classify", lambda self: target, raising=True)


# ---------------------------------------------------------------------------
# A. 证据性测试：固化"原实现为何必然失败"
# ---------------------------------------------------------------------------


def test_pymudocdataset_has_no_analyze_method():
    """原实现调用 `ds.classify() and ds.analyze()`，但该类没有 analyze()。

    这是 MinerU 分支长期静默失败的直接原因；若未来 magic_pdf 真的添加了该方法，
    此断言会失败并提醒重新评估调用序列。
    """
    pytest.importorskip("magic_pdf", reason="可选重型依赖 magic-pdf 未安装（pip install -e agent[ocr]）")
    from magic_pdf.data.dataset import PymuDocDataset

    assert not hasattr(PymuDocDataset, "analyze"), (
        "magic_pdf 新增了 analyze()，请重新核对 _parse_pdf_mineru 的调用序列"
    )


def test_real_magic_pdf_exposes_expected_api():
    """确保我们依赖的 magic_pdf 接口仍然存在（版本漂移告警）。"""
    pytest.importorskip("magic_pdf", reason="可选重型依赖 magic-pdf 未安装（pip install -e agent[ocr]）")
    from magic_pdf.config.enums import SupportedPdfParseMethod
    from magic_pdf.data.data_reader_writer import FileBasedDataWriter
    from magic_pdf.data.dataset import PymuDocDataset

    assert hasattr(PymuDocDataset, "apply")
    assert hasattr(PymuDocDataset, "classify")
    assert hasattr(FileBasedDataWriter, "write")
    assert {m.name for m in SupportedPdfParseMethod} >= {"OCR", "TXT"}


# ---------------------------------------------------------------------------
# B. MinerU 调用序列
# ---------------------------------------------------------------------------


def test_mineru_txt_branch_uses_pipe_txt_mode(tmp_path, mineru_stub, monkeypatch, caplog):
    recorder, state = mineru_stub
    force_classify(monkeypatch, "TXT")
    pdf = make_text_pdf(tmp_path / "manual.pdf")

    text = dp._parse_pdf_mineru(pdf)

    assert text == state["markdown"], f"MinerU 未返回 markdown，调用记录={recorder}"
    assert "doc_analyze(ocr=False)" in recorder, f"TXT 分支应传 ocr=False，实际={recorder}"
    assert "pipe_txt_mode" in recorder, f"TXT 分支应走 pipe_txt_mode，实际={recorder}"
    assert "pipe_ocr_mode" not in recorder


def test_mineru_ocr_branch_uses_pipe_ocr_mode(tmp_path, mineru_stub, monkeypatch):
    recorder, state = mineru_stub
    force_classify(monkeypatch, "OCR")
    pdf = make_image_only_pdf(tmp_path / "scan.pdf")

    text = dp._parse_pdf_mineru(pdf)

    assert text == state["markdown"]
    assert "doc_analyze(ocr=True)" in recorder, f"OCR 分支应传 ocr=True，实际={recorder}"
    assert "pipe_ocr_mode" in recorder, f"OCR 分支应走 pipe_ocr_mode，实际={recorder}"
    assert "pipe_txt_mode" not in recorder


def test_mineru_writes_markdown_artifact(tmp_path, mineru_stub, monkeypatch):
    """解析产物应落盘为 {stem}.minerd.md，便于人工核对 MinerU 输出。"""
    mineru_stub
    force_classify(monkeypatch, "TXT")
    pdf = make_text_pdf(tmp_path / "manual.pdf")

    dp._parse_pdf_mineru(pdf)

    artifact = tmp_path / "manual.minerd.md"
    assert artifact.exists(), f"MinerU 产物未落盘，目录内容={list(tmp_path.iterdir())}"
    assert "relief valve" in artifact.read_text(encoding="utf-8")


def test_mineru_reports_real_reason_when_unavailable(tmp_path, caplog):
    """doc_analyze 依赖 ultralytics；缺失时必须**如实上报原因**而不是含糊的"无有效输出"。"""
    import logging

    pdf = make_text_pdf(tmp_path / "manual.pdf")
    with caplog.at_level(logging.WARNING, logger="agent"):
        text = dp._parse_pdf_mineru(pdf)

    assert text == ""
    joined = " ".join(r.getMessage() for r in caplog.records)
    assert "MinerU" in joined, f"应记录 MinerU 不可用，实际日志={joined}"

    # 1) 消息本身要带异常类型：纯文本 sink / docker logs 也能直接看出根因
    assert any(t in joined for t in ("ModuleNotFoundError", "ImportError", "FileNotFoundError")), (
        f"日志消息未包含异常类型：{joined}"
    )

    # 2) 结构化字段要带完整原因（含缺失模块名），供日志系统检索
    extras = [
        getattr(r, "extra_fields", None)
        for r in caplog.records
        if getattr(r, "extra_fields", None)
    ]
    assert extras, "应输出结构化 extra_fields"
    err_text = " ".join(str(e.get("error", "")) for e in extras)
    assert "ultralytics" in err_text or "Error" in err_text, f"结构化字段缺少原因：{extras}"
    assert any(e.get("file") == "manual.pdf" for e in extras), f"应记录文件名：{extras}"


# ---------------------------------------------------------------------------
# C. 降级链（真实 PDF + 真实 pdfplumber）
# ---------------------------------------------------------------------------


def test_pdf_falls_back_to_pdfplumber_when_mineru_unavailable(tmp_path):
    """MinerU 不可用时应由 pdfplumber 接管，文本内容完整可提取。"""
    pdf = make_text_pdf(tmp_path / "manual.pdf")

    text = dp._parse_pdf(pdf)

    assert text, "降级链未产出内容"
    assert "relief valve" in text, f"pdfplumber 结果异常：{text[:200]!r}"


def test_parse_document_text_pdf_end_to_end(tmp_path):
    pdf = make_text_pdf(tmp_path / "manual.pdf")

    text = dp.parse_document(str(pdf))

    assert "AH-850" in text
    assert len(text) > 50


# ---------------------------------------------------------------------------
# D. 各格式真实解析
# ---------------------------------------------------------------------------


def test_parse_txt_and_md(tmp_path):
    txt = tmp_path / "notes.txt"
    txt.write_text("液压压力不足\n检查溢流阀", encoding="utf-8")
    assert "溢流阀" in dp.parse_document(str(txt))

    md = tmp_path / "notes.md"
    md.write_text("# 手册\n\n## 压力排查", encoding="utf-8")
    assert "压力排查" in dp.parse_document(str(md))


def test_parse_docx_with_table(tmp_path):
    """真实 docx：段落 + 表格都应被提取。"""
    import docx

    path = tmp_path / "manual.docx"
    document = docx.Document()
    document.add_paragraph("液压系统压力不稳排查")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "故障代码"
    table.cell(0, 1).text = "含义"
    table.cell(1, 0).text = "E-107"
    table.cell(1, 1).text = "冷却水流量不足"
    document.save(str(path))

    text = dp.parse_document(str(path))

    assert "液压系统压力不稳排查" in text
    assert "E-107" in text, f"表格内容未提取：{text!r}"
    assert "|" in text, "表格应转为 Markdown 行"


def test_parse_xlsx_fault_code_table(tmp_path):
    """真实 xlsx：逐行拼接故障代码表。"""
    import openpyxl

    path = tmp_path / "codes.xlsx"
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(["故障代码", "含义", "处理"])
    sheet.append(["E-107", "冷却水流量不足", "检查水泵"])
    sheet.append(["E-201", "压力传感器异常", "校准传感器"])
    workbook.save(str(path))

    text = dp.parse_document(str(path))

    assert "E-107" in text and "E-201" in text
    assert "冷却水流量不足" in text


def test_xlsx_handle_is_released(tmp_path):
    """read_only 模式会持句柄；未 close 会导致文件无法删除（Windows 尤其明显）。"""
    import openpyxl

    path = tmp_path / "codes.xlsx"
    workbook = openpyxl.Workbook()
    workbook.active.append(["E-107", "冷却水流量不足"])
    workbook.save(str(path))

    dp.parse_document(str(path))

    # 句柄未释放时，删除/覆盖会抛 PermissionError
    path.unlink()
    assert not path.exists()


def test_unsupported_and_missing_file(tmp_path):
    bad = tmp_path / "a.exe"
    bad.write_bytes(b"MZ")
    with pytest.raises(UnsupportedFormatError):
        dp.parse_document(str(bad))

    doc = tmp_path / "old.doc"
    doc.write_bytes(b"\xd0\xcf\x11\xe0")
    with pytest.raises(UnsupportedFormatError) as exc:
        dp.parse_document(str(doc))
    assert "docx" in str(exc.value), "应提示转存为 .docx"

    with pytest.raises(UnsupportedFormatError):
        dp.parse_document(str(tmp_path / "missing.pdf"))


# ---------------------------------------------------------------------------
# E. 入库全链路：真实 PDF → 解析 → 分块 → 向量化
# ---------------------------------------------------------------------------


def test_pdf_to_vectors_end_to_end(tmp_path, monkeypatch, fake_chroma):
    """打通 解析 → 分块 → 向量化 → 元数据 的完整链路（不涉及 LLM）。"""
    from agent.services.ingestion import vectorizer as vec
    from agent.services.ingestion.chunking import chunk_text

    monkeypatch.setattr(vec, "get_chroma_collection", lambda name=None: fake_chroma)
    monkeypatch.setattr(vec, "get_embedding_client", lambda: type("E", (), {
        "embed": staticmethod(lambda texts: [[0.1] * 8 for _ in texts])})())
    monkeypatch.setattr(vec, "invalidate_index", lambda tenant_id=None: None)

    pdf = make_text_pdf(tmp_path / "manual.pdf", lines=[
        f"Fault code E-{100 + i}: hydraulic pressure drop step {i}. " * 3
        for i in range(30)
    ])

    text = dp.parse_document(str(pdf))
    chunks = chunk_text(text)
    assert len(chunks) > 1, f"长文档应切分为多块，实际 {len(chunks)}"

    tenant, doc_id = "t-e2e", str(uuid.uuid4())
    count = vec.vectorize_chunks(chunks, tenant, doc_id, chunk_type="manual")

    assert count == len(chunks)
    stored = [d for d in fake_chroma.docs if d["metadata"]["document_id"] == doc_id]
    assert len(stored) == count
    meta = stored[0]["metadata"]
    assert meta["tenant_id"] == tenant
    assert meta["chunk_type"] == "manual"
    assert meta["language"] == "zh"
    # 分块 id 必须稳定可推导，便于按文档整体清理
    assert stored[0]["id"] == f"{doc_id}_chunk_0"
