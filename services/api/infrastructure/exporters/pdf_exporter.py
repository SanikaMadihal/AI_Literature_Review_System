from __future__ import annotations
import os
from datetime import datetime
from pathlib import Path
from reportlab.lib.pagesizes import letter
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    PageBreak,
    Table,
    TableStyle
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_JUSTIFY, TA_CENTER, TA_LEFT

from services.api.domain.entities.literature_review import LiteratureReview
from services.api.infrastructure.repositories.postgres_paper_repo import PostgresPaperRepository
from shared.config import Settings
from shared.logging import get_logger

logger = get_logger("infrastructure.exporters.pdf")


class PDFExporter:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or Settings()

    async def export(self, review: LiteratureReview) -> str:
        logger.info("pdf_export.started", review_id=review.id)
        
        # 1. Fetch papers from DB for references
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
                logger.error("pdf_export.fetch_paper_failed", paper_id=pid, error=str(e))
        await postgres_repo.close()

        # 2. Output Path Setup
        output_dir = self.settings.export_dir
        output_dir.mkdir(parents=True, exist_ok=True)
        file_path = output_dir / f"{review.id}.pdf"

        # 3. SimpleDocTemplate config (Letter size: 612 x 792 pts, 72 pt = 1 inch margins)
        doc = SimpleDocTemplate(
            str(file_path),
            pagesize=letter,
            leftMargin=72,
            rightMargin=72,
            topMargin=72 + 20,  # extra space for running header
            bottomMargin=72
        )

        # 4. Styles Definition
        styles = getSampleStyleSheet()
        
        title_style = ParagraphStyle(
            'CoverTitle',
            parent=styles['Normal'],
            fontName='Times-Bold',
            fontSize=24,
            leading=28,
            alignment=TA_CENTER,
            spaceAfter=20
        )

        meta_style = ParagraphStyle(
            'CoverMeta',
            parent=styles['Normal'],
            fontName='Times-Roman',
            fontSize=12,
            leading=14,
            alignment=TA_CENTER,
            spaceAfter=10
        )

        heading_style = ParagraphStyle(
            'SectionHeading',
            parent=styles['Heading1'],
            fontName='Times-Bold',
            fontSize=14,
            leading=18,
            alignment=TA_LEFT,
            spaceAfter=12,
            keepWithNext=True
        )

        body_style = ParagraphStyle(
            'SectionBody',
            parent=styles['Normal'],
            fontName='Times-Roman',
            fontSize=11,
            leading=14,
            alignment=TA_JUSTIFY,
            spaceAfter=8
        )

        ref_title_style = ParagraphStyle(
            'RefHeading',
            parent=styles['Heading1'],
            fontName='Times-Bold',
            fontSize=14,
            leading=18,
            alignment=TA_LEFT,
            spaceAfter=12,
            keepWithNext=True
        )

        ref_text_style = ParagraphStyle(
            'RefBodyText',
            parent=styles['Normal'],
            fontName='Times-Roman',
            fontSize=9,
            leading=11,
            alignment=TA_LEFT
        )

        story = []

        # 5. Build Cover Page
        story.append(Spacer(1, 150))
        story.append(Paragraph(review.title, title_style))
        story.append(Spacer(1, 100))
        
        review_date = review.created_at or datetime.now()
        story.append(Paragraph(f"Date: {review_date.strftime('%Y-%m-%d')}", meta_style))
        story.append(Paragraph(f"Paper Count: {len(review.paper_ids)}", meta_style))
        story.append(PageBreak())

        # 6. Build Structured Sections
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
                story.append(Paragraph(section_name, heading_style))
                content = review.sections[section_name]
                for block in content.split("\n"):
                    block = block.strip()
                    if block:
                        story.append(Paragraph(block, body_style))
                story.append(PageBreak())

        # 7. Build References Section
        if papers:
            story.append(Paragraph("References", ref_title_style))
            
            table_data = []
            for idx, paper in enumerate(papers, 1):
                doi_str = f" DOI: {paper.doi}" if paper.doi else "No DOI available"
                ref_p = Paragraph(f"{paper.title} — {doi_str}", ref_text_style)
                table_data.append([Paragraph(f"{idx}.", ref_text_style), ref_p])

            ref_table = Table(table_data, colWidths=[20, 448])
            ref_table.setStyle(TableStyle([
                ('VALIGN', (0,0), (-1,-1), 'TOP'),
                ('BOTTOMPADDING', (0,0), (-1,-1), 4),
                ('TOPPADDING', (0,0), (-1,-1), 4),
            ]))
            story.append(ref_table)

        # 8. Header / Footer Canvas Callback Setup
        def page_canvas_callback(canvas, document):
            canvas.saveState()
            # Running Header (pages > 1)
            if document.page > 1:
                canvas.setFont("Times-Bold", 9)
                truncated_title = review.title[:60] + "..." if len(review.title) > 60 else review.title
                canvas.drawString(72, 750, truncated_title)
                canvas.setStrokeColorRGB(0.7, 0.7, 0.7)
                canvas.setLineWidth(0.5)
                canvas.line(72, 742, 540, 742)
                
            # Running Footer (centered page number on all pages)
            canvas.setFont("Times-Roman", 9)
            canvas.drawCentredString(306, 36, str(document.page))
            canvas.restoreState()

        # 9. Build Document
        doc.build(
            story,
            onFirstPage=page_canvas_callback,
            onLaterPages=page_canvas_callback
        )
        
        logger.info("pdf_export.completed", file_path=str(file_path))
        return str(file_path)
