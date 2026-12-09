"""Document layout analysis service for InvoiceAI Pro.

Performs spatial and structural analysis on OCR word bounding boxes and digital PDF text:
- Partitioning document into functional regions: Header, Body / Metadata, Table Area, Footer
- Detecting tabular structures using horizontal and vertical bounding-box alignment
- Identifying column headers via generalized semantic keywords
- Grouping text lines into logical reading blocks
- Detecting horizontal rules and section breaks
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import logging
import re
from typing import Any, Dict, List, Optional, Tuple, Union

logger = logging.getLogger(__name__)

# General keywords that indicate tabular line item headers
TABLE_HEADER_KEYWORDS = [
    "description", "item", "product", "service", "particulars", "details",
    "specification", "qty", "quantity", "qnty", "units", "nos", "hours",
    "rate", "price", "unit price", "unit cost", "unit rate", "amount",
    "total", "ext price", "line total", "net amount", "tax", "vat", "gst",
    "hsn", "sac", "sku", "part #", "code"
]

# Keywords that commonly terminate tabular line items and signal start of totals/footer
TABLE_TERMINATION_KEYWORDS = [
    "subtotal", "sub total", "total", "grand total", "balance due", "amount due",
    "tax total", "total tax", "vat total", "vat amount", "gst total",
    "notes", "terms and conditions", "thank you", "payment instructions",
    "remittance", "bank details", "authorized signatory"
]


@dataclass
class BoundingBox:
    """Axis-aligned spatial bounding box (x_min, y_min, x_max, y_max)."""
    x_min: float
    y_min: float
    x_max: float
    y_max: float

    @property
    def width(self) -> float:
        return max(0.0, self.x_max - self.x_min)

    @property
    def height(self) -> float:
        return max(0.0, self.y_max - self.y_min)

    @property
    def center_y(self) -> float:
        return (self.y_min + self.y_max) / 2.0

    @property
    def center_x(self) -> float:
        return (self.x_min + self.x_max) / 2.0

    def intersects(self, other: "BoundingBox") -> bool:
        return not (
            self.x_max < other.x_min or
            self.x_min > other.x_max or
            self.y_max < other.y_min or
            self.y_min > other.y_max
        )

    def to_tuple(self) -> Tuple[float, float, float, float]:
        return (self.x_min, self.y_min, self.x_max, self.y_max)


@dataclass
class TableColumn:
    """Detected column within a document table."""
    name: str
    x_min: float
    x_max: float
    confidence: float = 1.0


@dataclass
class TableStructure:
    """Detected tabular line item area with headers and bounding box."""
    bbox: Tuple[float, float, float, float]
    columns: List[TableColumn] = field(default_factory=list)
    headers: List[str] = field(default_factory=list)
    row_count: int = 0
    confidence: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "bbox": list(self.bbox),
            "headers": self.headers,
            "columns": [{"name": c.name, "x_min": c.x_min, "x_max": c.x_max} for c in self.columns],
            "row_count": self.row_count,
            "confidence": round(self.confidence, 4),
        }


@dataclass
class DocumentRegion:
    """A semantic region of a document (e.g. Header, Body, Table, Footer)."""
    name: str
    bbox: Tuple[float, float, float, float]
    text: str = ""
    lines: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "bbox": list(self.bbox),
            "line_count": len(self.lines),
            "text": self.text,
        }


@dataclass
class LayoutInfo:
    """Complete layout analysis summary for a document page."""
    regions: List[DocumentRegion] = field(default_factory=list)
    tables: List[TableStructure] = field(default_factory=list)
    header_zone: Optional[DocumentRegion] = None
    body_zone: Optional[DocumentRegion] = None
    table_zone: Optional[DocumentRegion] = None
    footer_zone: Optional[DocumentRegion] = None
    blocks: List[Dict[str, Any]] = field(default_factory=list)
    page_width: float = 0.0
    page_height: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "page_width": self.page_width,
            "page_height": self.page_height,
            "regions": [r.to_dict() for r in self.regions],
            "tables": [t.to_dict() for t in self.tables],
            "header_zone": self.header_zone.to_dict() if self.header_zone else None,
            "body_zone": self.body_zone.to_dict() if self.body_zone else None,
            "table_zone": self.table_zone.to_dict() if self.table_zone else None,
            "footer_zone": self.footer_zone.to_dict() if self.footer_zone else None,
            "blocks_count": len(self.blocks),
        }


class LayoutAnalyzer:
    """Analyzes document layout from spatial OCR coordinates or structured page text."""

    def __init__(self, line_tolerance_px: float = 12.0) -> None:
        self.line_tolerance_px = line_tolerance_px

    def analyze_layout(
        self,
        ocr_results: Optional[List[Any]] = None,
        page_text: str = "",
        page_width: float = 0.0,
        page_height: float = 0.0,
    ) -> LayoutInfo:
        """Perform comprehensive layout analysis on the page.

        Args:
            ocr_results: List of OCRWordResult objects or dictionary entries with 'rect' or 'bbox'.
            page_text: Raw plain text of the page.
            page_width: Width of the document in pixels or points.
            page_height: Height of the document in pixels or points.

        Returns:
            LayoutInfo with regions, table structures, and text blocks.
        """
        # If we have OCR bounding box results with spatial data
        if ocr_results and len(ocr_results) > 0:
            return self._analyze_spatial_layout(ocr_results, page_width, page_height)

        # Fallback to text line analysis if no bounding boxes are available
        return self._analyze_text_layout(page_text, page_width, page_height)

    def _analyze_spatial_layout(
        self,
        ocr_results: List[Any],
        page_width: float,
        page_height: float,
    ) -> LayoutInfo:
        """Analyze layout using 2D coordinates of OCR text elements."""
        # 1. Normalize items into (rect, text, confidence)
        normalized_items = []
        max_x = page_width
        max_y = page_height

        for item in ocr_results:
            rect = getattr(item, "rect", None)
            text = getattr(item, "text", "")
            conf = getattr(item, "confidence", 1.0)

            if not rect and hasattr(item, "bbox"):
                bbox = getattr(item, "bbox")
                if bbox and len(bbox) >= 4:
                    xs = [pt[0] for pt in bbox]
                    ys = [pt[1] for pt in bbox]
                    rect = (float(min(xs)), float(min(ys)), float(max(xs)), float(max(ys)))

            if isinstance(item, dict):
                rect = item.get("rect")
                text = item.get("text", "")
                conf = item.get("confidence", 1.0)
                if not rect and "bbox" in item:
                    b = item["bbox"]
                    if len(b) >= 4:
                        if isinstance(b[0], (list, tuple)):
                            xs = [pt[0] for pt in b]
                            ys = [pt[1] for pt in b]
                            rect = (float(min(xs)), float(min(ys)), float(max(xs)), float(max(ys)))
                        else:
                            rect = (float(b[0]), float(b[1]), float(b[2]), float(b[3]))

            if rect and text:
                normalized_items.append((rect, text.strip(), float(conf)))
                max_x = max(max_x, rect[2])
                max_y = max(max_y, rect[3])

        if not normalized_items:
            return LayoutInfo(page_width=page_width, page_height=page_height)

        if page_width <= 0:
            page_width = max_x * 1.05
        if page_height <= 0:
            page_height = max_y * 1.05

        # 2. Group items into horizontal text lines
        # Sort primarily by vertical Y center, secondarily by X min
        normalized_items.sort(key=lambda item: (item[0][1] + item[0][3]) / 2.0)

        lines: List[List[Tuple[Tuple[float, float, float, float], str, float]]] = []
        for item in normalized_items:
            item_rect = item[0]
            item_cy = (item_rect[1] + item_rect[3]) / 2.0

            placed = False
            for line in lines:
                line_cy = sum((i[0][1] + i[0][3]) / 2.0 for i in line) / len(line)
                if abs(item_cy - line_cy) <= self.line_tolerance_px:
                    line.append(item)
                    placed = True
                    break

            if not placed:
                lines.append([item])

        # Sort items inside each line from left to right
        for line in lines:
            line.sort(key=lambda item: item[0][0])

        # 3. Detect Table Header Line
        table_header_y_min = -1.0
        table_header_y_max = -1.0
        table_columns: List[TableColumn] = []
        table_headers: List[str] = []

        for line in lines:
            line_text = " ".join(item[1].lower() for item in line)
            # Count distinct header keywords
            matches = [kw for kw in TABLE_HEADER_KEYWORDS if re.search(r"\b" + re.escape(kw) + r"\b", line_text)]
            # If 2 or more table keywords in a single line, high confidence table header!
            if len(matches) >= 2:
                table_header_y_min = min(item[0][1] for item in line)
                table_header_y_max = max(item[0][3] for item in line)
                table_headers = [item[1] for item in line]
                table_columns = [
                    TableColumn(name=item[1], x_min=item[0][0], x_max=item[0][2])
                    for item in line
                ]
                break

        # 4. Detect Table Termination / Footer start
        table_end_y = page_height * 0.82  # Default to 82% if no explicit total
        if table_header_y_max > 0:
            for line in lines:
                line_y = min(item[0][1] for item in line)
                if line_y <= table_header_y_max:
                    continue
                line_text = " ".join(item[1].lower() for item in line)
                if any(re.search(r"\b" + re.escape(t_kw) + r"\b", line_text) for t_kw in TABLE_TERMINATION_KEYWORDS):
                    table_end_y = line_y
                    break

        # 5. Build Regions
        tables: List[TableStructure] = []
        table_zone = None

        if table_header_y_min > 0 and table_end_y > table_header_y_min:
            t_bbox = (0.0, table_header_y_min, page_width, table_end_y)
            # Count lines inside table area
            table_lines = [
                line for line in lines
                if min(item[0][1] for item in line) >= table_header_y_min
                and max(item[0][3] for item in line) <= table_end_y
            ]
            tbl = TableStructure(
                bbox=t_bbox,
                columns=table_columns,
                headers=table_headers,
                row_count=max(0, len(table_lines) - 1),
                confidence=0.9 if len(table_columns) >= 3 else 0.75,
            )
            tables.append(tbl)
            table_text = "\n".join(" ".join(i[1] for i in l) for l in table_lines)
            table_zone = DocumentRegion(name="table_area", bbox=t_bbox, text=table_text, lines=[
                " ".join(i[1] for i in l) for l in table_lines
            ])

        # Header zone: Top of page down to table header (or top 25%)
        header_cutoff_y = table_header_y_min if table_header_y_min > 0 else (page_height * 0.25)
        header_lines = [
            line for line in lines if max(item[0][3] for item in line) <= header_cutoff_y
        ]
        header_text = "\n".join(" ".join(i[1] for i in l) for l in header_lines)
        header_zone = DocumentRegion(
            name="header",
            bbox=(0.0, 0.0, page_width, header_cutoff_y),
            text=header_text,
            lines=[" ".join(i[1] for i in l) for l in header_lines],
        )

        # Footer zone: After table end down to bottom (or bottom 20%)
        footer_cutoff_y = table_end_y if table_header_y_min > 0 else (page_height * 0.80)
        footer_lines = [
            line for line in lines if min(item[0][1] for item in line) >= footer_cutoff_y
        ]
        footer_text = "\n".join(" ".join(i[1] for i in l) for l in footer_lines)
        footer_zone = DocumentRegion(
            name="footer",
            bbox=(0.0, footer_cutoff_y, page_width, page_height),
            text=footer_text,
            lines=[" ".join(i[1] for i in l) for l in footer_lines],
        )

        # Body zone: Between header and table (buyer/vendor address metadata block)
        body_lines = [
            line for line in lines
            if min(item[0][1] for item in line) > header_cutoff_y
            and max(item[0][3] for item in line) < (table_header_y_min if table_header_y_min > 0 else footer_cutoff_y)
        ]
        body_text = "\n".join(" ".join(i[1] for i in l) for l in body_lines)
        body_zone = DocumentRegion(
            name="body",
            bbox=(0.0, header_cutoff_y, page_width, table_header_y_min if table_header_y_min > 0 else footer_cutoff_y),
            text=body_text,
            lines=[" ".join(i[1] for i in l) for l in body_lines],
        )

        # Build logical blocks
        blocks = []
        for l in lines:
            if not l:
                continue
            line_str = " ".join(item[1] for item in l)
            b_min_x = min(item[0][0] for item in l)
            b_min_y = min(item[0][1] for item in l)
            b_max_x = max(item[0][2] for item in l)
            b_max_y = max(item[0][3] for item in l)
            blocks.append({
                "bbox": [b_min_x, b_min_y, b_max_x, b_max_y],
                "text": line_str,
            })

        regions = [header_zone, body_zone]
        if table_zone:
            regions.append(table_zone)
        regions.append(footer_zone)

        return LayoutInfo(
            regions=regions,
            tables=tables,
            header_zone=header_zone,
            body_zone=body_zone,
            table_zone=table_zone,
            footer_zone=footer_zone,
            blocks=blocks,
            page_width=page_width,
            page_height=page_height,
        )

    def _analyze_text_layout(
        self,
        page_text: str,
        page_width: float,
        page_height: float,
    ) -> LayoutInfo:
        """Heuristic line-based layout analysis when spatial OCR bounding boxes are not available."""
        raw_lines = [ln.strip() for ln in page_text.splitlines() if ln.strip()]
        total_lines = len(raw_lines)

        if total_lines == 0:
            return LayoutInfo(page_width=page_width, page_height=page_height)

        # Find table header index
        table_start_idx = -1
        table_end_idx = total_lines

        for idx, line in enumerate(raw_lines):
            line_lower = line.lower()
            matches = [kw for kw in TABLE_HEADER_KEYWORDS if re.search(r"\b" + re.escape(kw) + r"\b", line_lower)]
            if len(matches) >= 2 and table_start_idx == -1:
                table_start_idx = idx
                break

        if table_start_idx != -1:
            for idx in range(table_start_idx + 1, total_lines):
                line_lower = raw_lines[idx].lower()
                if any(re.search(r"\b" + re.escape(t_kw) + r"\b", line_lower) for t_kw in TABLE_TERMINATION_KEYWORDS):
                    table_end_idx = idx
                    break

        header_lines = raw_lines[:table_start_idx] if table_start_idx != -1 else raw_lines[:max(1, total_lines // 4)]
        table_lines = raw_lines[table_start_idx:table_end_idx] if table_start_idx != -1 else []
        footer_lines = raw_lines[table_end_idx:] if table_start_idx != -1 else raw_lines[max(1, total_lines * 3 // 4):]

        header_zone = DocumentRegion(
            name="header",
            bbox=(0.0, 0.0, page_width, page_height * 0.25),
            text="\n".join(header_lines),
            lines=header_lines,
        )
        footer_zone = DocumentRegion(
            name="footer",
            bbox=(0.0, page_height * 0.75, page_width, page_height),
            text="\n".join(footer_lines),
            lines=footer_lines,
        )

        tables: List[TableStructure] = []
        table_zone = None
        if table_lines:
            header_str = table_lines[0]
            detected_headers = [p.strip() for p in re.split(r"\s{2,}|\t|\|", header_str) if p.strip()]
            tbl = TableStructure(
                bbox=(0.0, page_height * 0.3, page_width, page_height * 0.75),
                headers=detected_headers,
                row_count=len(table_lines) - 1,
                confidence=0.8,
            )
            tables.append(tbl)
            table_zone = DocumentRegion(
                name="table_area",
                bbox=(0.0, page_height * 0.3, page_width, page_height * 0.75),
                text="\n".join(table_lines),
                lines=table_lines,
            )

        regions = [header_zone]
        if table_zone:
            regions.append(table_zone)
        regions.append(footer_zone)

        return LayoutInfo(
            regions=regions,
            tables=tables,
            header_zone=header_zone,
            table_zone=table_zone,
            footer_zone=footer_zone,
            page_width=page_width,
            page_height=page_height,
        )
