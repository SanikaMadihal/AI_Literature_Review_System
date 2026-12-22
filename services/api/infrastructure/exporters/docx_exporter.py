from __future__ import annotations
import os
from datetime import datetime
from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from services.api.domain.entities.literature_review import LiteratureReview
from services.api.infrastructure.repositories.postgres_paper_repo import PostgresPaperRepository
from shared.config import Settings
from shared.logging import get_logger

logger = get_logger("infrastructure.exporters.docx")


class DOCXExporter:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or Settings()

    async def export(self, review: LiteratureReview) -> str:
        logger.info("docx_export.started", review_id=review.id)
        
        # 1. Fetch papers from DB to populate references
        db_url = str(self.settings.database_url).replace("postgresql+psycopg://", "postgresql://")
        postgres_repo = PostgresPaperRepository(db_url)
        await postgres_repo.connect()
        
        papers = []
        for pid in review.paper_ids:
            try:
                paper = await postgres_repo.get_by_id(pid)
                if paper:
                    papers.append(paper)
            except Exception as e:
                logger.error("docx_export.fetch_paper_failed", paper_id=pid, error=str(e))
        await postgres_repo.close()

        # 2. Generate DOCX
        doc = Document()
        
        # Margins (1 inch all sides)
        for section in doc.sections:
            section.top_margin = Inches(1)
            section.bottom_margin = Inches(1)
            section.left_margin = Inches(1)
            section.right_margin = Inches(1)

        # Base Typography Styles
        # Normal Body Text
        style_normal = doc.styles['Normal']
        font_normal = style_normal.font
        font_normal.name = 'Times New Roman'
        font_normal.size = Pt(12)

        # Heading 1 Style
        style_h1 = doc.styles['Heading 1']
        font_h1 = style_h1.font
        font_h1.name = 'Times New Roman'
        font_h1.size = Pt(14)
        font_h1.bold = True

        # Heading 2 Style (used for TOC)
        style_h2 = doc.styles['Heading 2']
        font_h2 = style_h2.font
        font_h2.name = 'Times New Roman'
        font_h2.size = Pt(13)
        font_h2.bold = True

        # 3. Cover Page
        # Spacing at the top of the cover page
        for _ in range(4):
            doc.add_paragraph()
            
        title_p = doc.add_paragraph()
        title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        title_run = title_p.add_run(review.title)
        title_run.font.size = Pt(24)
        title_run.font.bold = True
        
        for _ in range(5):
            doc.add_paragraph()
            
        date_p = doc.add_paragraph()
        date_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        review_date = review.created_at or datetime.now()
        date_run = date_p.add_run(f"Date: {review_date.strftime('%Y-%m-%d')}")
        date_run.font.size = Pt(12)
        
        count_p = doc.add_paragraph()
        count_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        count_run = count_p.add_run(f"Paper Count: {len(review.paper_ids)}")
        count_run.font.size = Pt(12)
        
        doc.add_page_break()

        # 4. Table of Contents
        doc.add_heading("Table of Contents", level=2)
        toc_p = doc.add_paragraph()
        run = toc_p.add_run()
        
        # Insert Field TOC
        fldChar1 = OxmlElement('w:fldChar')
        fldChar1.set(qn('w:fldCharType'), 'begin')
        instrText = OxmlElement('w:instrText')
        instrText.set(qn('xml:space'), 'preserve')
        instrText.text = 'TOC \\o "1-3" \\h \\z \\u'
        fldChar2 = OxmlElement('w:fldChar')
        fldChar2.set(qn('w:fldCharType'), 'separate')
        fldChar3 = OxmlElement('w:fldChar')
        fldChar3.set(qn('w:fldCharType'), 'end')
        
        run._r.append(fldChar1)
        run._r.append(instrText)
        run._r.append(fldChar2)
        run._r.append(fldChar3)
        
        doc.add_page_break()

        # 5. Add Structured Sections
        ordered_sections = [
            "Introduction",
            "Methodology Comparison",
            "Key Findings",
            "Thematic Analysis",
            "Trend Analysis",
            "Research Gaps",
            "Conclusion"
        ]
        
        for section_name in ordered_sections:
            if section_name in review.sections:
                doc.add_heading(section_name, level=1)
                content = review.sections[section_name]
                # Add content splitting by paragraphs
                for block in content.split("\n"):
                    block = block.strip()
                    if block:
                        p = doc.add_paragraph(block)
                        p.paragraph_format.line_spacing = 1.15
                        p.paragraph_format.space_after = Pt(6)

        # 6. References Section
        if papers:
            doc.add_heading("References", level=1)
            for idx, paper in enumerate(papers, 1):
                doi_str = f" DOI: {paper.doi}" if paper.doi else "No DOI available"
                ref_text = f"{idx}. {paper.title} — {doi_str}"
                p = doc.add_paragraph(ref_text)
                p.paragraph_format.line_spacing = 1.15
                p.paragraph_format.space_after = Pt(6)

        # 7. Add Page Numbers in Footer (to all sections)
        def add_page_number_field(run_obj):
            fldChar1 = OxmlElement('w:fldChar')
            fldChar1.set(qn('w:fldCharType'), 'begin')
            instrText = OxmlElement('w:instrText')
            instrText.set(qn('xml:space'), 'preserve')
            instrText.text = "PAGE"
            fldChar2 = OxmlElement('w:fldChar')
            fldChar2.set(qn('w:fldCharType'), 'separate')
            fldChar3 = OxmlElement('w:fldChar')
            fldChar3.set(qn('w:fldCharType'), 'end')
            
            run_obj._r.append(fldChar1)
            run_obj._r.append(instrText)
            run_obj._r.append(fldChar2)
            run_obj._r.append(fldChar3)

        for sec in doc.sections:
            footer = sec.footer
            footer_p = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
            footer_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            footer_run = footer_p.add_run()
            add_page_number_field(footer_run)

        # 8. Save
        output_dir = self.settings.export_dir
        output_dir.mkdir(parents=True, exist_ok=True)
        file_path = output_dir / f"{review.id}.docx"
        
        doc.save(str(file_path))
        logger.info("docx_export.completed", file_path=str(file_path))
        return str(file_path)
